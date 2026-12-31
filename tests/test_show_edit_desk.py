"""What ``show-edit`` and ``docs/show-plan.md`` tell a person to do next, done as it is printed, on the
fake desk."""

import re
import shlex
import shutil
import unittest
from contextlib import chdir

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES
from tests.show_desk import ShowDesk
from x32scene import Scene
from x32scene.services.recall import as_written

CLEAN = {"accept": [*BLUE_LEAVES, *RED_LEAVES]}
EDITS = ["--edit", "set-eq 9 2 --gain 1", "--edit", "set-fader 6 -9", "--edit", "set-eq 1 1 --gain 2"]
ROWS, BASE = ["/ch/09/eq/2"], ["/ch/06/mix/fader", "/ch/01/eq/1"]


class EditCase(DeskCase):
    def setUp(self):
        super().setUp()
        self.plan(**CLEAN, protect=[{"filter": ["EQ"], "strips": ["ch1"]}])
        self.old = {key: self.dir / f"{key}.scn" for key in ("base", "blue", "red")}
        here = chdir(self.dir)
        here.__enter__()
        self.addCleanup(here.__exit__, None, None, None)

    def edited(self, *flags: str) -> str:
        rc, out, err = self.run_cli("show-edit", "plan.json", *EDITS, *flags)
        self.assertEqual((rc, err), (0, ""), out)
        return out

    def newest(self, key: str) -> Scene:
        return Scene.load(str(max((self.dir / "pulls").glob(f"{key} *.scn"))))

    def holds(self, desk: ShowDesk, want: Scene, paths: list[str]) -> list[str]:
        """Those of ``paths`` the desk has as ``want`` does."""
        has, wants = as_written(desk.scene()), as_written(want)
        return [path for path in paths if has[path] == wants[path]]


class PrintedStepsTest(EditCase):
    def steps(self, out: str) -> list[list[str]]:
        return [shlex.split(line.split("    ")[0]) for line in re.findall(r"^  x32scene (.*)$", out, re.M)]

    def test_every_line_told_under_a_row_is_on_the_desk_once_they_are_done(self):
        before = self.desk()
        mix = before.scene().dump()
        push, go = self.steps(self.edited())
        self.assertEqual(self.run_on(before, *push)[0], 0)
        self.assertEqual(before.scene().dump(), mix)   # and not before: a push puts the mix back
        for key in PLAN["bands"]:
            rc, out, _ = self.run_on(before, *[key if word == "BAND" else word for word in go])
            self.assertEqual(rc, 0, out)
            self.assertEqual(self.holds(before, self.newest(key), ROWS + BASE), ROWS + BASE)

    def test_they_run_as_printed_for_a_plan_with_a_space_in_its_name(self):
        shutil.move("plan.json", "my show.json")
        rc, out, _ = self.run_cli("show-edit", "my show.json", *EDITS)
        self.assertEqual(rc, 0, out)
        desk = self.desk()
        for step in self.steps(out):
            self.assertEqual(self.run_on(desk, *["blue" if word == "BAND" else word for word in step])[0], 0)
        self.assertEqual(self.holds(desk, self.newest("blue"), ROWS + BASE), ROWS + BASE)

    def test_the_lines_told_as_in_no_row_are_not(self):
        out = self.edited("--to", "blue")
        self.assertIn("the engineer's own, in no row by design: 1 line; the desk gets the base's", out)
        self.assertIn("in the file only: 1 line", out)
        desk, (push, go) = self.desk(), self.steps(out)
        for step in (push, [("blue" if word == "BAND" else word) for word in go]):
            self.assertEqual(self.run_on(desk, *step)[0], 0)
        self.assertEqual(self.holds(desk, self.newest("blue"), ROWS + BASE), ROWS)
        self.assertEqual(self.holds(desk, Scene.load(str(self.old["base"])), BASE), BASE)

    def test_a_save_before_them_stops_and_brings(self):
        desk = self.ready("plan.json", 1, 3, 2)
        self.edited()
        rc, out, _ = self.run_on(desk, "show-save", "plan.json", "blue")
        self.assertEqual((rc, "not saved: 1 line changed in blue's newest scene" in out), (1, True), out)
        self.assertEqual(self.run_on(desk, "show-save", "plan.json", "blue", "--bring")[0], 0)
        self.assertEqual(self.holds(desk, self.newest("blue"), ROWS), ROWS)

    def test_a_changeover_before_them_brings_what_the_rows_carry(self):
        desk = self.ready("plan.json", 1, 4)
        out = self.edited()
        self.assertIn("with no push, show-go brings a band what its own rows carry of it, and saves those rows\n", out)
        rc, out, _ = self.run_on(desk, "show-go", "plan.json", "blue")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.holds(desk, self.newest("blue"), ROWS + BASE), ROWS)

    def test_moving_the_files_out_takes_it_back(self):
        was = self.night("plan.json").files()
        out = self.edited()
        self.assertNotEqual(self.night("plan.json").files(), was)
        for path in re.findall(r"^ +wrote +(\S+ \S+ \S+ edit\.scn)   ", out, re.M):
            shutil.move(path, self.dir)
        self.assertEqual(self.night("plan.json").files(), was)


if __name__ == "__main__":
    unittest.main()
