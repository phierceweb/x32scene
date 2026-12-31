"""What ``show-push`` does when something goes wrong once the desk is being written to: the mix goes
back, or the user is told how to put it back."""

import socket
import unittest
from unittest import mock

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, RED_LEAVES, alt, base, small
from tests.show_desk import ROOT, ShowDesk
from x32scene import _views_show_desk as view
from x32scene.orchestrators.show_desk import Pushed
from x32scene.services import osc as O

CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}
FOUND = "found     the mix is back as it was"


def was(desk: ShowDesk) -> bool:
    return desk.scene().dump() == small(alt()).dump().split("\n", 1)[1]


class Meddler(ShowDesk):
    """``after`` is called with each row's place once it is fired."""

    def __init__(self, text, *, after, **kw):
        super().__init__(text, **kw)
        self.after = after

    def fire(self, row):
        super().fire(row)
        self.after(self, row)


class PutBackTest(DeskCase):
    """A step that fails while the desk still answers: the mix goes back, exit 1."""

    def push(self, desk, *flags: str) -> str:
        rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN), *flags)
        self.assertEqual((rc, err), (1, ""))
        self.assertTrue(was(desk))
        return out

    def test_a_base_the_desk_does_not_hold(self):
        line = "/ch/03/mix"
        desk = self.desk(snap={line: alt().get(line).raw})
        out = self.push(desk)
        self.assertEqual(desk.sent, [])
        self.assertIn("""\
base.scn is not on the desk as it is in the file:
pass 1: 201 line(s) written
pass 2: 1 line(s) written
pass 3: 1 line(s) written
""", out)
        self.assertIn(f"""\
1 path(s) the desk answers with another value after 3 pass(es):
  {line}
    - {base().get(line).raw}
    + {alt().get(line).raw}
""", out)
        self.assertTrue(out.endswith("""\
stopped   the desk does not hold base.scn
found     the mix is back as it was (200 lines)
the show on the desk is not finished: run show-push again
"""), out[-300:])

    def test_a_bands_scene_the_desk_does_not_hold(self):
        def meddle(desk, addr, args):
            return addr == "/" and args[0].startswith("/ch/09/eq/2 ") and "scene/000" in desk.held
        desk = self.desk(meddle=meddle)
        desk.lines["/ch/09/eq/2"] = base().get("/ch/09/eq/2").raw
        rc, out, _ = self.run_on(desk, "show-push", self.plan(**CLEAN))
        self.assertEqual(rc, 1)
        self.assertEqual(desk.sent, [("/save", ["scene", 0, "House", ""])])
        self.assertIn("\nblue.scn is not on the desk as it is in the file:\n", out)
        self.assertIn(f"\n{FOUND}", out)

    def test_a_save_the_desk_refuses(self):
        class Full(ShowDesk):
            def save(self, kind, *args):
                return 0 if kind == "snippet" else super().save(kind, *args)
        desk = self.desk(kind=Full)
        with mock.patch.object(view, "closing", wraps=view.closing) as closing:
            out = self.push(desk)
        self.assertEqual(closing.call_args.args[0], Pushed(finished=False, off=[], back=True))
        self.assertIn(f"\nstopped   the desk did not save snippet slot 0\n{FOUND}", out)
        self.assertTrue(out.endswith(")\nthe show on the desk is not finished: run show-push again\n"))
        self.assertNotIn("/-action/gocue", [addr for addr, _ in desk.sent])

    def test_a_row_the_desk_does_not_take(self):
        desk = self.desk(meddle=lambda _d, addr, _a: addr == f"{ROOT}cue/002/name")
        out = self.push(desk)
        self.assertIn('\nstopped   row 3 was written as 300 "Blue strip" 0 -1 1 0 1 0 0 and reads 300 "" 0 -1', out)
        self.assertNotIn("/-action/gocue", [addr for addr, _ in desk.sent])

    def test_a_row_that_does_not_land(self):
        def after(desk, row):
            if row == 2:
                desk.lines["/ch/09/mix"] = base().get("/ch/09/mix").raw
                desk.lines["/ch/30/mix/05"] = "/ch/30/mix/05 ON -20.0 +0 POST 0"
        desk = self.desk(kind=Meddler, after=after)
        out = self.push(desk)
        self.assertIn("""\
row 1     House landed
row 3     Blue strip: 2 lines off
            ch 09 Floor 1   fader          -1.0 (the show  -3.0)
            ch 30 Click     in Guitar 2 L -20.0 (the show  -9.3)   in Guitar 2 tap POST (the show PRE)
""", out)
        self.assertIn("\nrow 2     Blue sends landed\nrow 4     Red strips landed\n", out)
        self.assertTrue(out.endswith(f"{FOUND} (204 lines)\n"
                                     "the show is on the desk; row 3 did not land\n"), out[-300:])

    def test_row_1_that_does_not_land(self):
        def after(desk, row):
            if row == 0:
                desk.lines["/ch/03/mix"] = alt().get("/ch/03/mix").raw
        out = self.push(self.desk(kind=Meddler, after=after))
        self.assertIn("\nrow 1     House: ", out)
        self.assertTrue(out.endswith("the show is on the desk; row 1 did not land\n"))

    def test_a_head_amp_that_reads_late_has_landed(self):
        class Late(ShowDesk):
            """Answers head amp 8 as it was before the row that moved it, for a second."""
            new = None

            def fire(self, row):
                before = self.lines["/headamp/008"]
                super().fire(row)
                if self.lines["/headamp/008"] != before:
                    self.new, self.lines["/headamp/008"] = self.lines["/headamp/008"], before

            def after(self, seconds):
                if seconds == 1.0 and self.new:
                    self.lines["/headamp/008"], self.new = self.new, None
        desk = self.desk(kind=Late)
        rc, out, _ = self.run_on(desk, "show-push", self.plan(**CLEAN), waiting=desk.after)
        self.assertEqual((rc, out.count(" landed\n")), (0, 5))

    def test_a_mix_that_cannot_be_put_back(self):
        fired = []

        def meddle(_desk, addr, args):
            fired.extend(args if addr == "/-action/gocue" else [])
            return addr == "/" and args[0].startswith("/ch/03/mix ") and 3 in fired
        desk = self.desk(meddle=meddle)
        rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN))
        self.assertEqual((rc, err), (1, ""))
        self.assertIn("\n_found <now>.scn is not on the desk as it is in the file:\npass 1: ", out)
        self.assertTrue(out.endswith(f"""\
the show is on the desk and every row landed
the mix is not back as it was; this puts it back, before another show-push:
  x32scene load '{self.dir}/pulls/_found <now>.scn' --ip 127.0.0.1
"""), out[-400:])


class GoneTest(DeskCase):
    """A desk that stops answering, exit 2, and Ctrl-C, exit 130: the mix is not put back."""

    AT = {
        "loading the base": lambda addr, args: addr == "/",
        "writing the rows": lambda addr, args: addr == f"{ROOT}cue/000/numb",
        "firing a row": lambda addr, args: (addr, args) == ("/-action/gocue", [2]),
    }

    def put_back(self) -> str:
        return ("this puts it back, before another show-push:\n"
                f"  x32scene load '{self.dir}/pulls/_found <now>.scn' --ip 127.0.0.1\n")

    def test_a_desk_that_stops_answering(self):
        for when, begins in self.AT.items():
            with self.subTest(when):
                gone = []

                def meddle(_desk, addr, args, begins=begins, gone=gone):
                    gone.extend([1] if begins(addr, args) else [])
                    return bool(gone)
                desk = self.desk(meddle=meddle)
                rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN), timeout="0.02")
                self.assertEqual(rc, 2)
                self.assertNotIn("stopped", out)
                self.assertRegex(err, r"^show-push failed: no reply from 127\.0\.0\.1:\d+ .*desk off or unreachable\?\n"
                                      "the desk may hold part of the show, and the mix is not back as it was; ")
                self.assertTrue(err.endswith(self.put_back()), err)

    def test_ctrl_c(self):
        for when, begins in self.AT.items():
            with self.subTest(when):
                desk, told = self.desk(), []

                def waiting(_seconds, desk=desk, begins=begins, told=told):
                    if not told and any(begins(addr, args) for addr, args in desk.received):
                        told.append(len(desk.received))
                        raise KeyboardInterrupt
                rc, _, err = self.run_on(desk, "show-push", self.plan(**CLEAN), waiting=waiting)
                desk.caught_up()
                self.assertEqual((rc, err), (130, "stopped: the desk may hold part of the show, and the mix is not "
                                                  f"back as it was; {self.put_back()}"
                                                  "run show-push again to finish the show\n"))
                self.assertEqual([len(desk.received)], told)

    def test_before_anything_was_written(self):
        silent = self.desk(lacks=["/ch/03/eq/2"])
        rc, _, err = self.run_on(silent, "show-push", self.plan(**CLEAN), timeout="0.05")
        self.assertEqual((rc, err), (2, "show-push failed: the desk did not answer 1 path(s), asked twice "
                                        "over: ch/03/eq/2; nothing was written\n"))
        self.untouched(silent)
        slot = self.desk(lacks=[f"{ROOT}snippet/002"])
        rc, _, err = self.run_on(slot, "show-push", self.plan(**CLEAN), timeout="0.05")
        self.assertEqual((rc, err), (2, "show-push failed: the desk did not answer 1 path(s), asked twice "
                                        "over: -show/showfile/snippet/002; nothing was written\n"))
        self.untouched(slot)
        desk = self.desk()
        with mock.patch("x32scene.services.osc_pull.pull_lines", side_effect=KeyboardInterrupt):
            rc, _, err = self.run_on(desk, "show-push", self.plan(**CLEAN))
        self.assertEqual((rc, err), (130, "stopped before anything was written\n"))
        self.untouched(desk)

    def test_a_network_that_goes_away(self):
        real = socket.socket.sendto

        def run(gone):
            desk = self.desk()

            def sendto(sock, data, addr):
                if gone(desk, *O.decode_message(data)):
                    raise OSError(65, "No route to host")
                return real(sock, data, addr)
            with mock.patch.object(socket.socket, "sendto", sendto):
                rc, _, err = self.run_on(desk, "show-push", self.plan(**CLEAN))
            self.assertEqual(rc, 2)
            return desk, err
        why = "show-push failed: the link to the desk failed ([Errno 65] No route to host)"
        desk, err = run(lambda _desk, addr, _args: addr == "/node")
        self.assertEqual(err, f"{why}; nothing was written\n")
        self.untouched(desk)
        for when, gone in {
                "a slot is saved": lambda _desk, addr, _args: addr == "/save",
                "a row is fired": lambda _desk, addr, _args: addr == "/-action/gocue",
                "a load reads the desk": lambda desk, _addr, args: desk.held and args == ["config/chlink"]}.items():
            with self.subTest(when):
                _, err = run(gone)
                self.assertEqual(err, f"{why}\nthe desk may hold part of the show, and the mix is not "
                                      f"back as it was; {self.put_back()}")
        with self.subTest("a line is written"):
            _, err = run(lambda _desk, addr, _args: addr == "/")
            self.assertTrue(err.startswith("show-push failed: [Errno 65] No route to host\n"), err)
            self.assertTrue(err.endswith(self.put_back()), err)

    def test_the_next_push_takes_up_a_row_cut_short(self):
        """The link went after its number and before its name."""
        gone = []

        def meddle(_desk, addr, args):
            gone.extend([1] if addr == f"{ROOT}cue/002/name" else [])
            return bool(gone)
        plan, desk = self.plan(**CLEAN), self.desk(meddle=meddle)
        self.assertEqual(self.run_on(desk, "show-push", plan, timeout="0.02")[0], 2)
        self.assertEqual(desk.memory["cue/002"][:5], [300, "", 0, -1, -1])
        desk.meddle = None
        self.assertEqual(self.run_on(desk, "show-push", plan)[0], 0)

    def test_a_folder_the_mix_cannot_be_kept_in(self):
        desk, pulls = self.desk(), self.dir / "pulls"
        pulls.mkdir()
        self.addCleanup(pulls.chmod, 0o700)
        pulls.chmod(0o500)
        rc, _, err = self.run_on(desk, "show-push", self.plan(**CLEAN))
        self.assertEqual(rc, 1)
        self.assertRegex(err, r"^x32scene: .*Permission denied")
        self.untouched(desk)

    def test_a_second_push_finishes_a_first(self):
        desk, plan = self.desk(), self.plan(**CLEAN)

        def waiting(_seconds):
            if any(addr == f"{ROOT}cue/001/bit" for addr, _ in desk.received):
                raise KeyboardInterrupt
        self.assertEqual(self.run_on(desk, "show-push", plan, waiting=waiting)[0], 130)
        self.assertEqual(desk.memory["cue/001"][:5], [200, "Blue sends", 0, -1, 0])
        rc, out, err = self.run_on(desk, "show-push", plan)
        self.assertEqual((rc, err, out.splitlines()[-1]),
                         (0, "", "the show is on the desk and every row landed"))


if __name__ == "__main__":
    unittest.main()
