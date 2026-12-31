"""A hand moves a line between a command's read of the desk and its first write, or the desk does not answer for
it then: nothing is written over it."""

import re
import unittest
from collections.abc import Callable
from unittest import mock

from tests.live_case import UndoCase
from tests.night_bands import PLAN
from tests.show_desk import ShowDesk
from tests.test_show_edit_up import UpCase
from tests.test_show_waiting import FLOOR
from x32scene.model import Line
from x32scene.orchestrators import live
from x32scene.orchestrators.show_band import Go
from x32scene.services import load
from x32scene.services.desk_show import DeskShow
from x32scene.services.osc import OscError

SAID = "the desk moved after it was read: {}; nothing was written: run it again\n"
STOPPED = f"x32scene: {SAID}"


def just_before(act: Callable[[], object], owner: object = load, name: str = "plan_load"):
    """``act`` is done as the first call of ``owner``'s ``name`` begins: ``plan_load`` reads the lines a
    command is about to write."""
    real, left = getattr(owner, name), [act]

    def call(*args, **kw):
        if left:
            left.pop()()
        return real(*args, **kw)
    return mock.patch.object(owner, name, call)


def hand(desk: ShowDesk, path: str, raw: str) -> Callable[[], object]:
    return lambda: desk.lines.update({path: raw})


def silent(desk: ShowDesk, *paths: str, asks: int = 99) -> Callable[[], object]:
    return lambda: desk.muted.update(dict.fromkeys(paths, asks))


class LiveTest(UndoCase):
    MUTED = "/ch/05/mix OFF -6.0 ON +0 OFF -oo"

    def test_live(self):
        desk = self.desk("/ch/05/mix ON -6.0 ON +0 OFF -oo")
        with just_before(hand(desk, "/ch/05/mix", self.MUTED)):
            rc, out, err = self.on(desk, "live", "set-pan 5 20", "rename 6 Tom")
        self.assertEqual((rc, err), (1, STOPPED.format("/ch/05/mix")), out)
        self.assertEqual((desk.writes, desk.lines["/ch/05/mix"], self.runs()), ([], self.MUTED, []))
        self.edit(desk, "set-pan 5 20", "rename 6 Tom")
        self.assertEqual(desk.lines["/ch/05/mix"].split(), "/ch/05/mix OFF -6.0 ON +20 OFF -oo".split())

    def test_each_line_that_moved_is_named(self):
        desk = self.desk()
        first, second = hand(desk, "/ch/05/mix", self.MUTED), hand(desk, "/ch/06/eq/1", "/ch/06/eq/1 PEQ 100.2 +9.00 2.0")
        with just_before(lambda: (first(), second())):
            rc, _, err = self.on(desk, "live", "set-pan 5 20", "set-pan 7 20", "set-eq 6 1 --gain -7")
        self.assertEqual((rc, err, desk.writes), (1, STOPPED.format("/ch/05/mix, /ch/06/eq/1"), []))

    def test_a_hand_that_made_the_change_itself(self):
        """The line is then written only after another moves it, which is this command's doing."""
        want = "/ch/06/mix ON -3.0 ON +0 OFF -oo"
        desk = self.desk("/ch/06/mix ON -9.0 ON +0 OFF -oo",
                         effects={"/ch/05/mix": {"/ch/06/mix": "/ch/06/mix ON -4.0 ON +0 OFF -oo"}})
        with just_before(hand(desk, "/ch/06/mix", want)):
            rc, out, err = self.on(desk, "live", "set-fader 5 -3", "set-fader 6 -3")
        self.assertEqual((rc, err), (0, ""), out)
        self.assertEqual(desk.lines["/ch/06/mix"].split(), want.split())

    def test_an_undo_of_a_line_a_hand_put_back_itself(self):
        """Written only once another line the undo writes has moved it."""
        was, other = "/ch/06/mix ON -9.0 ON +0 OFF -oo", "/ch/06/mix ON -4.0 ON +0 OFF -oo"
        desk = self.desk(was)
        self.edit(desk, "set-fader 5 -3", "set-fader 6 -3")
        desk.effects = {"/ch/05/mix": {"/ch/06/mix": other}}
        with just_before(hand(desk, "/ch/06/mix", was)):
            rc, out, err = self.on(desk, "undo")
        self.assertEqual((rc, err), (0, ""), out)
        self.assertEqual(desk.lines["/ch/06/mix"].split(), was.split())

    def test_undo(self):
        desk = self.desk("/ch/05/mix ON -6.0 ON +0 OFF -oo")
        self.edit(desk, "set-pan 5 20")
        muted, writes = "/ch/05/mix OFF -6.0 ON +20 OFF -oo", list(desk.writes)
        with just_before(hand(desk, "/ch/05/mix", muted)):
            rc, _, err = self.on(desk, "undo")
        self.assertEqual((rc, err), (1, STOPPED.format("/ch/05/mix")))
        self.assertEqual((desk.writes, desk.lines["/ch/05/mix"], self.runs()[0]["undone"]), (writes, muted, False))
        self.assertIn("1 line the desk holds neither", self.on(desk, "undo")[1])

    def test_a_line_not_answered_again(self):
        """What it was is not known, so no undo could put it back."""
        desk = self.desk("/ch/05/mix ON -6.0 ON +0 OFF -oo")
        why = "failed: the desk did not answer {} path(s), asked twice over: {}; nothing was written\n"
        with just_before(silent(desk, "/ch/05/mix", "/ch/06/config")):
            rc, _, err = self.on(desk, "live", "set-pan 5 20", "rename 6 Tom")
        self.assertEqual((rc, err), (2, f"live {why.format(2, 'ch/05/mix, ch/06/config')}"))
        self.assertEqual((desk.writes, self.runs()), ([], []))
        desk.muted.clear()
        self.edit(desk, "set-pan 5 20")
        writes = list(desk.writes)
        with just_before(silent(desk, "/ch/05/mix")):
            rc, _, err = self.on(desk, "undo")
        self.assertEqual((rc, err), (2, f"undo {why.format(1, 'ch/05/mix')}"))
        self.assertEqual((desk.writes, self.runs()[0]["undone"]), (writes, False))

    def test_a_line_that_answers_when_it_is_asked_again(self):
        """The look before a write asks for a line three times."""
        was, muted = "/ch/05/mix ON -6.0 ON +0 OFF -oo", "/ch/05/mix OFF -6.0 ON +0 OFF -oo"
        desk = self.desk(was)
        lost = silent(desk, "/ch/05/mix", "/ch/06/config", asks=3)
        name = desk.lines["/ch/06/config"]
        with just_before(lost):
            rc, out, err = self.on(desk, "live", "set-pan 5 20", "rename 6 Tom")
        self.assertEqual((rc, err), (0, ""), out)
        with just_before(lost):
            rc, out, err = self.on(desk, "undo")
        self.assertEqual((rc, err, desk.lines["/ch/05/mix"].split(), desk.lines["/ch/06/config"].split()),
                         (0, "", was.split(), name.split()), out)
        writes = list(desk.writes)
        with just_before(lambda: (silent(desk, "/ch/05/mix", asks=3)(), hand(desk, "/ch/05/mix", muted)())):
            rc, _, err = self.on(desk, "live", "set-pan 5 20")
        self.assertEqual((rc, err, desk.writes), (1, STOPPED.format("/ch/05/mix"), writes))

    def test_the_sixth_asking_is_answered(self):
        desk = self.desk()
        with just_before(silent(desk, "/ch/05/mix", asks=5)):
            rc, out, err = self.on(desk, "live", "set-pan 5 20", "rename 6 Tom")
        self.assertEqual((rc, err), (0, ""), out)

    def asked_again(self, act: Callable[[], object], lost: str = "/ch/05/mix"):
        """The line ``lost`` is silent at the look before the write; ``act`` is done as it is asked again."""
        real = live.pull_all

        def again(*args, **kw):
            self.waits = kw["timeout"]
            act()
            return real(*args, **kw)
        desk = self.desk("/ch/06/mix ON -9.0 ON +0 OFF -oo")
        return desk, just_before(silent(desk, lost, asks=3)), mock.patch.object(live, "pull_all", again)

    def test_a_hand_on_another_line_while_one_is_asked_again(self):
        muted = "/ch/06/mix OFF -9.0 ON +0 OFF -oo"
        desk, lost, again = self.asked_again(lambda: desk.lines.update({"/ch/06/mix": muted}))
        with lost, again:
            rc, _, err = self.on(desk, "live", "set-pan 5 20", "set-pan 6 20", timeout="0.3")
        self.assertEqual((rc, err, desk.writes, desk.lines["/ch/06/mix"]), (1, STOPPED.format("/ch/06/mix"), [], muted))
        self.assertEqual(self.waits, 0.3)

    def test_ctrl_c_while_a_line_is_asked_again(self):
        """Nothing has gone out, so nothing is kept for ``undo``, and none is called for."""
        def stop():
            raise KeyboardInterrupt
        desk, lost, again = self.asked_again(stop)
        self.edit(desk, "rename 30 Keep")
        writes, runs = list(desk.writes), self.runs()
        for argv in (["live", "set-pan 5 20"], ["undo"]):
            with self.subTest(argv[0]), just_before(silent(desk, "/ch/05/mix", "/ch/30/config", asks=3)), again:
                rc, _, err = self.on(desk, *argv)
                self.assertEqual((rc, err, desk.writes, self.runs()), (130, "stopped before anything was written\n", writes, runs))
            desk.muted.clear()

    def test_every_line_is_looked_at_once_more_after_one_was_asked_again(self):
        """Else twice before the first write, with the read of the whole desk."""
        for lost in ([], ["/ch/05/mix"]):
            desk, asks = self.desk(), []
            with just_before(silent(desk, *lost, asks=3)), mock.patch.object(desk, "handle", wraps=desk.handle) as heard:
                rc, out, err = self.on(desk, "live", "set-pan 5 20", "rename 6 Tom")
            self.assertEqual((rc, err), (0, ""), out)
            for addr, args, _ in (call.args for call in heard.call_args_list):
                if addr == "/":
                    break
                asks += args[:1]
            self.assertEqual((asks.count("ch/06/config"), asks.count("ch/05/mix")), (3, 6) if lost else (2, 2))


class ShowTest(UpCase):
    PATH, MOVED = "/ch/09/eq/2", "/ch/09/eq/2 PEQ 200.0 -9.00 2.0"

    def test_show_edit_up(self):
        plan, desk, _ = self.ready_on()
        with just_before(hand(desk, self.PATH, self.MOVED)):
            self.up(desk, plan, *FLOOR, code=1, err=STOPPED.format(self.PATH))
        self.assertEqual((desk.writes, desk.lines[self.PATH], self.pulls()), ([], self.MOVED, []))

    def waits(self):
        plan, desk, _ = self.ready_on()
        self.edit(plan, *FLOOR)
        return plan, desk

    def test_show_save_bring(self):
        plan, desk = self.waits()
        files = self.pulls()
        with just_before(hand(desk, self.PATH, self.MOVED)):
            rc, _, err = self.run_on(desk, "show-save", plan, "blue", "--bring")
        self.assertEqual((rc, err), (1, STOPPED.format(self.PATH)))
        self.assertEqual((desk.writes, self.saves(desk), desk.lines[self.PATH], self.pulls()), ([], [], self.MOVED, files))

    def test_show_go_says_so_and_brings_it_the_next_time(self):
        plan, desk = self.waits()
        with just_before(hand(desk, self.PATH, self.MOVED)):
            out = self.go(desk, plan, "blue", code=1)
        self.assertEqual((desk.writes, self.saves(desk), desk.lines[self.PATH]), ([], [], self.MOVED), out)
        self.assertTrue(out.endswith(f"\n{SAID.format(self.PATH)}row 3 did not land: run show-go again\n"), out)
        self.assertNotIn("--bring", out)
        self.assertIn("\nbrought   1 line", self.go(desk, plan, "blue"))

    def test_show_go_and_a_line_of_a_row_it_did_not_save(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, "--edit", "set-eq 10 3 --gain 5", "--to", "red")
        turned = Line.parse(desk.lines["/ch/02/eq/1"])
        turned.set_arg(2, "+9.00")
        with just_before(hand(desk, "/ch/02/eq/1", turned.raw), Go, "_holds"):   # as the rows to save are picked
            out = self.go(desk, plan, "blue", code=1)
        self.assertIn("Red strips not saved again", out)
        self.assertTrue(out.endswith("\nrow 4 did not land: run show-go again\n"), out)

    def test_a_line_not_answered_again(self):
        plan, desk, _ = self.ready_on()
        silence = f"the desk did not answer 1 path(s), asked twice over: {self.PATH[1:]}; nothing was"
        why = f"failed: {silence}"
        with just_before(silent(desk, self.PATH)):
            self.up(desk, plan, *FLOOR, code=2, err=re.escape(f"show-edit {why} written\n"))
        self.assertEqual((desk.writes, self.pulls()), ([], []))
        self.edit(plan, *FLOOR)
        files = self.pulls()
        with just_before(silent(desk, self.PATH)):
            rc, _, err = self.run_on(desk, "show-save", plan, "blue", "--bring")
        self.assertEqual((rc, err), (2, f"show-save {why} saved\n"))
        self.assertEqual((desk.writes, self.saves(desk), self.pulls()), ([], [], files))
        desk.muted.clear()
        whole = self.quiet_go(plan, desk, silent(desk, self.PATH), f"{silence} written")
        self.assertIn("\nrow 2     Blue sends landed\n", whole)
        self.assertIn("\nmoved meanwhile, ", whole)
        desk.muted.clear()
        self.assertIn("\nbrought   1 line", self.go(desk, plan, "blue"))

    def quiet_go(self, plan: str, desk: ShowDesk, act: Callable[[], object], says: str) -> str:
        """``show-go`` with ``act`` just before its write and a hand on ch 30 while the rows are fired: all it
        read of the desk is told, then ``says``."""
        muted = Line.parse(desk.lines["/ch/30/mix"])
        muted.set_arg(0, "OFF")
        with just_before(act), just_before(hand(desk, "/ch/30/mix", muted.raw), DeskShow, "fire"):
            out = self.go(desk, plan, "blue", code=1)
        self.assertEqual((desk.writes, self.saves(desk)), ([], []), out)
        self.assertIn("\nrow 3     Blue strip: 1 line off\n", out)
        self.assertTrue(out.endswith(f"\n{says}\nrow 3 did not land: run show-go again\n"), out)
        return out

    def test_show_go_and_a_desk_that_goes_silent_before_it_writes(self):
        plan, desk = self.waits()
        with mock.patch.object(load, "plan_load", side_effect=OscError("no answer")):
            self.quiet_go(plan, desk, lambda: None, "no answer; nothing was written")

    def test_show_go_tells_what_moved_before_the_write_of_a_line_that_moves_again(self):
        plan, desk = self.waits()
        lines = {path: Line.parse(desk.lines[path]) for path in ("/ch/20/mix", "/ch/20/eq/2")}
        lines["/ch/20/mix"].set_arg(0, "OFF")
        lines["/ch/20/eq/2"].set_arg(1, "2k51")
        before = {path: ln.raw for path, ln in lines.items()}
        lines["/ch/20/mix"].set_arg(1, "-40.0")
        lines["/ch/20/eq/2"].set_arg(2, "-7.00")
        desk.effects = {self.PATH: {path: ln.raw for path, ln in lines.items()}}
        with just_before(lambda: desk.lines.update(before), DeskShow, "fire"):
            out = self.go(desk, plan, "blue", code=1)
        self.assertRegex(out.partition("\nmoved meanwhile, ")[2],
                         r"\n  ch 20 Gtr 1   eq 2 freq 2k51 \(before [^)]*\)   mute on \(before off\)\n")
        self.assertEqual((out.count("-40.0"), out.count("-7.00"), out.count("2k51")), (1, 1, 1), out)

    def test_show_go_tells_once_what_moved_during_the_write(self):
        plan, desk = self.waits()
        during, before, twice = (Line.parse(desk.lines[path]) for path in ("/ch/20/mix", "/ch/06/mix", "/ch/22/mix"))
        during.set_arg(1, "-40.0")
        before.set_arg(1, "-41.0")
        twice.set_arg(1, "-42.0")
        desk.effects = {self.PATH: {"/ch/20/mix": during.raw, "/ch/22/mix": twice.raw}}
        twice.set_arg(1, "-43.0")
        desk.meddle = lambda desk, addr, _: hand(desk, "/ch/22/mix", twice.raw)() if addr == "/save" else None
        with just_before(hand(desk, "/ch/06/mix", before.raw), DeskShow, "fire"):
            out = self.go(desk, plan, "blue", code=1)
        self.assertEqual([out.count(f"-4{n}.0") for n in range(4)], [1, 1, 1, 1], out)
        meanwhile = out.partition("\nmoved meanwhile, ")[2]
        self.assertRegex(meanwhile, r"ch 06 .* fader -41\.0 \(before (.|\n)*ch 22 .* fader -43\.0 \(before ")
        self.assertTrue(out.endswith("blue's rows landed, and 3 lines they do not write moved\n"), out)


if __name__ == "__main__":
    unittest.main()
