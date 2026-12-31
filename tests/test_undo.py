"""``undo``: what the last ``live`` or ``load`` wrote, put back as the desk held it."""

import unittest
from pathlib import Path
from unittest import mock

from tests.live_case import EXAMPLE, DyingDesk, UndoCase
from x32scene.model import Scene
from x32scene.orchestrators import live
from x32scene.services import osc_pull

MUTED = "/ch/07/mix OFF -7.0 ON +0 OFF -oo"


class PutBack(UndoCase):
    def test_each_run_back_to_the_desk_as_it_was(self):
        desk = self.desk(MUTED)
        states = [dict(desk.lines)]
        for edits in (["set-fader 5 -3", "rename 5 Tom"], ["set-mute 7 off"], ["set-headamp 1 --gain 11"]):
            self.edit(desk, *edits)
            states.append(dict(desk.lines))
        for left, state in ((2, states[2]), (1, states[1]), (0, states[0])):
            rc, out, err = self.on(desk, "undo")
            self.assertEqual((rc, err, self.moved(state, desk)), (0, "", {}))
            runs = "1 run" if left == 1 else f"{left} runs"
            self.assertIn(f"the desk holds it; {runs} before this one can be undone", out)
        rc, out, err = self.on(desk, "undo")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn(f"nothing to undo: no run on 127.0.0.1 is kept in {self.kept}", err)

    def test_what_is_said_first(self):
        desk = self.desk(MUTED)
        self.edit(desk, "set-headamp 1 --gain 11", "set-mute 7 off")
        self.edit(desk, "set-mute 7 on")
        _, out, _ = self.on(desk, "undo")
        self.assertRegex(out, r"^undo of \d{4}-\d\d-\d\d \d\d:\d\d:\d\d  x32scene live 'set-mute 7 on' --careful")
        self.assertIn('  opens audio  ch 07 "', out)
        _, out, _ = self.on(desk, "undo")
        self.assertIn("  head amp     /headamp/000\n", out)
        self.assertIn("putting back 2 lines:", out)

    def test_a_load_of_a_scene(self):
        desk = self.desk()
        was = dict(desk.lines)
        file = self.file("a.scn", "/ch/05/config \"New\" 1 RD 5", "/ch/05/eq/1 PEQ 100.0 +3.00 2.0", "/headamp/004 +11.0 ON")
        rc, out, _ = self.on(desk, "load", file)
        self.assertEqual((rc, len(self.moved(was, desk))), (0, 3))
        self.assertIn(f"x32scene undo puts the desk back as it was (kept in {self.runs()[0]['folder']})", out)
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertEqual(self.moved(was, desk), {})

    def test_a_load_of_a_snippets_fields(self):
        desk = self.desk()
        was = dict(desk.lines)
        file = str(self.dir / "a.snp")
        self.run_cli("snippet", str(EXAMPLE), "-o", file, "--edit", "set-fader 5 -20", "--edit", "set-mute 5 on",
                     "--edit", "set-eq 6 1 --gain -7")
        self.assertIn("\n/ch/05/mix/fader ", Path(file).read_text())
        rc, out, err = self.on(desk, "load", file)
        self.assertEqual((rc, err), (0, ""), out)
        self.assertEqual(set(self.moved(was, desk)), {"/ch/05/mix", "/ch/06/eq/1"})
        desk.drop = {"/ch/05/mix/fader": 3}
        rc, out, _ = self.on(desk, "undo")
        self.assertEqual((rc, set(self.moved(was, desk)), "moved besides" in out), (1, {"/ch/05/mix"}, False), out)
        rc, out, _ = self.on(desk, "undo")
        self.assertEqual((rc, self.moved(was, desk)), (0, {}), out)
        self.assertNotIn("moved besides", out)

    def test_a_line_written_again_because_the_first_pass_moved_it(self):
        """The partner of a linked pair: written in the second pass, and kept as it was before the first."""
        desk = self.desk("/ch/11/mix ON -4.0 ON +0 OFF -oo", "/ch/12/mix ON -4.0 ON +0 OFF -oo",
                         "/config/chlink " + " ".join(["ON"] * 16))
        was = dict(desk.lines)
        file = self.file("a.scn", "/ch/11/mix ON -9.0 ON +0 OFF -oo", "/ch/12/mix ON -4.0 ON +0 OFF -oo")
        self.on(desk, "load", file, "--passes", "2")
        run = self.runs()[0]["folder"]
        self.assertEqual({ln.path: ln.args[1] for ln in Scene.load(str(run / "before.scn")).lines[1:]},
                         {"/ch/11/mix": "-4.0", "/ch/12/mix": "-4.0"})
        self.on(desk, "undo", "--anyway")
        self.assertEqual(self.moved(was, desk), {})

    def test_by_hand_from_what_is_kept(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.edit(desk, "set-fader 5 -3", "set-fx 1 --type HALL")
        self.assertEqual(self.on(desk, "load", str(self.runs()[0]["folder"] / "before.scn"))[0], 0)
        self.assertEqual(self.moved(was, desk), {})

    def test_an_undo_of_a_load_that_put_it_back(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        now = dict(desk.lines)
        self.on(desk, "load", str(EXAMPLE))
        self.assertTrue(self.moved(now, desk))
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertEqual(self.moved(now, desk), {})

    def test_dry_run(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        now = dict(desk.lines)
        writes = list(desk.writes)
        rc, out, _ = self.on(desk, "undo", "--dry-run")
        self.assertEqual((rc, desk.writes, self.moved(now, desk), self.runs()[0]["undone"]), (0, writes, {}, False))
        self.assertRegex(out, r"would put back 1 line:\n  ch 05 .*fader \S+ \(was -3\.0\)\n")
        self.assertTrue(out.endswith("dry run: nothing written\n"))

    def test_already_as_it_was(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.edit(desk, "set-fader 5 -3")
        desk.lines = dict(was)
        writes = list(desk.writes)
        nothing = "the desk is as it was before it: nothing to write\n"
        rc, out, _ = self.on(desk, "undo", "--dry-run")
        self.assertEqual((rc, self.runs()[0]["undone"]), (0, False))
        self.assertTrue(out.endswith(nothing + "dry run: nothing written\n"), out)
        rc, out, _ = self.on(desk, "undo")
        self.assertEqual((rc, desk.writes), (0, writes))
        self.assertIn(nothing, out)
        self.assertNotIn("dry run", out)
        self.assertTrue(self.runs()[0]["undone"])


class MovedSince(UndoCase):
    HAND = "/ch/05/mix ON -11.0 ON +0 OFF -oo"

    def test_it_stops_and_names_the_line(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.edit(desk, "set-fader 5 -3", "rename 6 X")
        wrote, writes = dict(desk.lines), list(desk.writes)
        desk.lines["/ch/05/mix"] = self.HAND
        for flags, code in (([], 1), (["--dry-run"], 0)):
            with self.subTest(flags=flags):
                rc, out, _ = self.on(desk, "undo", *flags)
                self.assertEqual((rc, desk.writes), (code, writes))
                self.assertIn("\n1 line the desk holds neither as that run wrote nor as before it (as it was, as written, now):\n", out)
                self.assertIn(f"  /ch/05/mix\n    {was['/ch/05/mix']}\n    {wrote['/ch/05/mix']}\n    {self.HAND}\n", out)
        self.assertFalse(self.runs()[0]["undone"])
        rc, _, _ = self.on(desk, "undo", "--anyway")
        self.assertEqual((rc, self.moved(was, desk)), (0, {}))

    def test_a_line_that_is_not_the_runs_stays(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        desk.lines["/ch/09/mix"] = "/ch/09/mix ON -11.0 ON +0 OFF -oo"
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertIn("-11.0", desk.lines["/ch/09/mix"])

    def test_a_line_that_moves_meanwhile_is_told(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        desk.effects = {"/ch/05/mix": {"/ch/09/mix": "/ch/09/mix OFF -9.0 ON +0 OFF -oo"}}
        rc, out, _ = self.on(desk, "undo")
        self.assertEqual(rc, 0)
        self.assertIn("1 line moved besides, by the desk itself or by a hand on it:\n"
                      'ch 09 "Floor 1"\n  mix                on ON -> OFF, fader -1.0 -> -9.0, pan +44 -> +0\n', out)


class InPart(UndoCase):
    def test_a_line_never_known(self):
        desk = self.desk(mute_first_read=["/ch/05/mix"])
        was = dict(desk.lines)
        file = self.file("a.scn", "/ch/05/mix ON -9.0 ON +0 OFF -oo", "/ch/06/eq/1 PEQ 100.0 +3.00 2.0")
        self.assertEqual(self.on(desk, "load", file, timeout="0.05")[0], 0)
        rc, out, _ = self.on(desk, "undo")
        self.assertIn("not known as it was, so left as it is: /ch/05/mix", out)
        self.assertEqual((rc, set(self.moved(was, desk))), (0, {"/ch/05/mix"}))
        self.assertTrue(self.runs()[0]["undone"])

    def test_a_line_not_held_is_gone_on_with(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.edit(desk, "set-fader 5 -3", "rename 6 X")
        desk.drop = {"/ch/05/mix": 3}
        rc, out, _ = self.on(desk, "undo")
        self.assertEqual((rc, set(self.moved(was, desk)), self.runs()[0]["undone"]), (1, {"/ch/05/mix"}, False))
        self.assertIn(f"not held: 1 line, as it was and as the desk answers:\n  /ch/05/mix\n    - {was['/ch/05/mix']}\n"
                      f"    + {desk.lines['/ch/05/mix']}\n", out)
        self.assertIn("run undo again to go on with it", out)
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertEqual(self.moved(was, desk), {})

    def test_a_desk_that_goes_silent(self):
        desk = self.desk(kind=DyingDesk, after=99)
        self.edit(desk, "set-fader 5 -3", "rename 6 X")
        desk.after = 0
        rc, _, err = self.on(desk, "undo", timeout="0.02")
        self.assertEqual(rc, 2)
        self.assertIn("nothing was written", err)
        desk.after = len(desk.writes) + 1
        rc, _, err = self.on(desk, "undo", timeout="0.02")
        self.assertEqual((rc, self.runs()[0]["undone"]), (2, False))
        self.assertIn("the desk may hold part of it; run undo again to finish", err)

    def test_stopped_by_hand(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3", "rename 6 X")
        n = len(desk.writes)

        def stop(_):
            if len(desk.writes) > n:
                raise KeyboardInterrupt
        with mock.patch.object(live, "pull_whole_scene", wraps=live.pull_whole_scene) as reads:
            rc, _, err = self.on(desk, "undo", waiting=stop)
        self.assertEqual((rc, len(desk.writes), reads.call_count, self.runs()[0]["undone"]), (130, n + 1, 1, False))
        self.assertIn("stopped: the desk may hold part of it; run undo again to finish", err)
        was = Scene.load(str(self.runs()[0]["folder"] / "before.scn"))
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertEqual({ln.path: ln.raw for ln in was.lines[1:]}, {ln.path: desk.lines[ln.path] for ln in was.lines[1:]})


class TimeoutTest(UndoCase):
    def test_every_read_waits_as_long_as_asked(self):
        desk, waited, real = self.desk(), [], osc_pull.pull_lines

        def pull_lines(*args, **kw):
            waited.append(kw["timeout"])
            return real(*args, **kw)
        with mock.patch.object(osc_pull, "pull_lines", pull_lines):
            for argv in (("live", "set-fader 5 -33"), ("undo",)):
                waited.clear()
                self.assertEqual(self.on(desk, *argv, timeout="0.31")[0], 0)
                self.assertEqual((len(waited), set(waited)), (4, {0.31}), argv[0])   # the desk, the lines before and after, the desk


if __name__ == "__main__":
    unittest.main()
