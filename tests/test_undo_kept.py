"""What is kept for ``undo``, for how long, and the show commands it stops at."""

import json
import os
import shlex
import unittest
from unittest import mock

from tests.desk_case import DeskCase
from tests.live_case import EXAMPLE, DyingDesk, UndoCase
from tests.test_moved_meanwhile import hand, just_before, silent
from x32scene.model import Scene


class Kept(UndoCase):
    def test_what_a_run_holds(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.edit(desk, "set-fader 5 -3", "rename 6 X")
        (run,) = self.runs()
        self.assertEqual({name: run[name] for name in ("ip", "lines", "undone", "no_before")},
                         {"ip": "127.0.0.1", "lines": True, "undone": False, "no_before": []})
        self.assertEqual(run["command"][:3], ["live", "set-fader 5 -3", "rename 6 X"])
        for name, lines in (("before", was), ("after", desk.lines)):
            with self.subTest(name=name):
                scene = Scene.load(str(run["folder"] / f"{name}.scn"))
                self.assertEqual([ln.raw for ln in scene.lines[1:]], [lines[p] for p in ("/ch/05/mix", "/ch/06/config")])

    def test_nothing_of_a_run_that_wrote_nothing(self):
        desk = self.desk()
        self.on(desk, "load", str(EXAMPLE))
        self.on(desk, "load", self.file("a.scn", "/ch/05/mix ON -9.0 ON +0 OFF -oo"), "--dry-run")
        self.on(desk, "undo")
        self.assertEqual(self.runs(), [])

    def test_the_newest_ten(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -1")
        first = self.runs()[0]["folder"]
        (first / "mine.txt").write_text("mine")
        (self.kept / "my notes").mkdir()
        for n in range(11):
            self.edit(desk, f"set-fader 5 -{n + 2}")
        left = sorted(d.name[:6] for d in self.kept.iterdir() if (d / "run.json").exists())
        self.assertEqual(left, [f"{n:06d}" for n in range(3, 13)])
        self.assertEqual([p.name for p in first.iterdir()], ["mine.txt"])
        self.assertTrue((self.kept / "my notes").is_dir())

    def test_a_run_on_another_desk(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        run = self.runs()[0]
        (run["folder"] / "run.json").write_text(json.dumps(
            {k: v for k, v in run.items() if k != "folder"} | {"ip": "192.0.2.9"}))
        rc, _, err = self.on(desk, "undo")
        self.assertEqual(rc, 1)
        self.assertIn("nothing to undo", err)

    def test_a_run_that_cannot_be_read_stops_it(self):
        desk = self.desk()
        self.edit(desk, "set-fader 5 -3")
        self.edit(desk, "set-fader 5 -4")
        writes = list(desk.writes)
        for name in ("run.json", "before.scn", "after.scn"):
            with self.subTest(name=name):
                path = self.runs()[0]["folder"] / name
                text = path.read_text()
                path.write_bytes(b"\xff\xfe{")
                rc, out, err = self.on(desk, "undo")
                self.assertEqual((rc, out, desk.writes), (1, "", writes))
                self.assertIn(f"{path.parent}: this kept run cannot be read", err)
                path.write_text(text)

    def test_a_load_says_where(self):
        desk = self.desk()
        file = self.file("a.scn", "/ch/05/mix ON -9.0 ON +0 OFF -oo")
        _, out, _ = self.on(desk, "load", file, "--json")
        self.assertEqual(json.loads(out)["undo"], str(self.runs()[0]["folder"]))
        _, out, _ = self.on(desk, "load", file, "--json")
        self.assertIsNone(json.loads(out)["undo"])
        dying = self.desk(kind=DyingDesk, after=1)
        file = self.file("b.scn", "/ch/05/mix ON -9.0 ON +0 OFF -oo", "/ch/06/mix ON -9.0 ON +0 OFF -oo")
        rc, _, err = self.on(dying, "load", file, timeout="0.02")
        self.assertEqual(rc, 2)
        self.assertIn("run load again to finish, or undo to put the desk back", err)

    def test_the_folder_when_none_is_named_and_one_under_home(self):
        for named, folder in ((None, ".x32scene/undo"), ("~/other/runs", "other/runs")):
            home, desk = self.dir / f"home of {folder.partition('/')[0]}", self.desk()
            home.mkdir()
            with self.subTest(named=named), mock.patch.dict("os.environ", {"HOME": str(home)}):
                os.environ.pop("X32SCENE_UNDO")
                if named:
                    os.environ["X32SCENE_UNDO"] = named
                self.edit(desk, "set-fader 5 -3")
                self.assertEqual(len(list((home / folder).glob("*/run.json"))), 1)
                self.assertEqual(self.on(desk, "undo")[0], 0)

    def test_a_load_goes_on_when_it_cannot_be_kept(self):
        self.kept.write_text("a file")
        desk = self.desk()
        rc, out, err = self.on(desk, "load", self.file("a.scn", "/ch/05/mix ON -9.0 ON +0 OFF -oo"))
        self.assertEqual((rc, len(desk.writes)), (0, 1))
        self.assertIn("\nnot kept for undo: ", err)
        self.assertNotIn("undo", out)


class ShowCommands(DeskCase):
    """What an undo of the mix alone would leave behind it stops at."""

    def setUp(self):
        super().setUp()
        patched = mock.patch.dict("os.environ", {"X32SCENE_UNDO": str(self.dir / "undo")})
        patched.start()
        self.addCleanup(patched.stop)

    whole = True

    def undo(self, desk, *flags) -> tuple[int, str, str]:
        return self.run_on(desk, "undo", *flags)

    def test_a_show_go(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1)
        self.assertEqual(self.run_on(desk, "live", "set-fader 20 -33")[0], 0)
        was = dict(desk.lines)
        self.assertEqual(self.run_on(desk, "show-go", plan, "blue", "--dry-run")[0], 0)
        self.run_on(desk, "show-go", plan, "blue")
        writes = list(desk.writes)
        rc, out, _ = self.undo(desk)
        self.assertEqual((rc, desk.writes), (1, writes))
        said = " ".join(out.split())
        self.assertIn(f"x32scene show-go {shlex.quote(plan)} blue --ip", said)
        self.assertIn("the kept run before it:", said)
        self.assertIn("x32scene live 'set-fader 20 -33'", said)
        rc, out, _ = self.undo(desk, "--anyway")
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(desk.lines["/ch/20/mix"].split(), was["/ch/20/mix"].split())

    def test_a_show_save_that_brought_a_change(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.assertEqual(self.run_on(desk, "live", "set-fader 20 -33")[0], 0)
        self.assertEqual(self.run_cli("show-edit", plan, "--edit", "set-eq 9 2 --gain 1")[0], 0)
        self.assertEqual(self.run_on(desk, "show-save", plan, "blue", "--bring")[0], 0)
        rc, out, _ = self.undo(desk)
        self.assertEqual(rc, 1)
        self.assertIn(f"x32scene show-save {shlex.quote(plan)} blue --bring", " ".join(out.split()))

    def test_a_show_command_stopped_before_it_wrote(self):
        """By a hand or by a line the desk does not answer for: the live edit before it is still the one to undo."""
        path, config = "/ch/09/eq/2", "/ch/30/config"
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.assertEqual(self.run_cli("show-edit", plan, "--edit", "set-eq 9 2 --gain 1")[0], 0)
        eq, name = desk.lines[path], desk.lines[config]
        for argv in (("show-edit", plan, "--edit", "set-eq 9 2 --gain 3", "--up", "blue"),
                     ("show-save", plan, "blue", "--bring")):
            for why, act in (("silent", silent(desk, path)), ("moved", hand(desk, path, f"{path} PEQ 200.0 -9.00 2.0"))):
                with self.subTest(argv[0], why=why):
                    self.assertEqual(self.run_on(desk, "live", "rename 30 X")[0], 0)
                    with just_before(act):
                        self.assertNotEqual(self.run_on(desk, *argv)[0], 0)
                    desk.muted.clear()
                    desk.lines[path] = eq
                    rc, out, _ = self.undo(desk)
                    self.assertEqual((rc, desk.lines[config].split(), desk.lines[path]), (0, name.split(), eq), out)

    def test_the_runs_still_to_undo_end_at_a_show_command(self):
        desk = self.ready(self.plan(accept=["*"]), 1)
        for fader in (-31, -32, -33):
            self.assertEqual(self.run_on(desk, "live", f"set-fader 20 {fader}")[0], 0)
            if fader == -31:
                self.run_on(desk, "show-go", self.plan(accept=["*"]), "blue")
        for left, code in (("1 run", 0), ("0 runs", 0), ("", 1)):
            rc, out, _ = self.undo(desk)
            self.assertEqual(rc, code, out)
            self.assertIn(f"; {left} before this one can be undone" if left else "not one undo puts back", out)

    def test_a_show_push_with_no_run_before(self):
        plan = self.plan(accept=["*"])
        desk = self.desk()
        self.run_on(desk, "show-push", plan, "--dry-run")
        self.assertFalse((self.dir / "undo").exists())
        self.assertEqual(self.run_on(desk, "show-push", plan)[0], 0)
        for flags in ([], ["--anyway"]):
            rc, out, _ = self.undo(desk, *flags)
            self.assertEqual(rc, 1)
            self.assertIn("and no run before it is kept: nothing written", out)

    def test_a_show_save_leaves_the_mix_to_undo(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 2, 3)
        self.assertEqual(self.run_on(desk, "live", "set-fader 20 -33")[0], 0)
        self.run_on(desk, "show-save", plan, "blue", "--anyway")
        self.assertEqual(self.undo(desk)[0], 0)


if __name__ == "__main__":
    unittest.main()
