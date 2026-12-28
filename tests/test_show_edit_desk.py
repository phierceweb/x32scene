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
from tests.test_show_example import PAGE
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

    def test_a_save_before_them_keeps_the_desks_old_values(self):
        desk = self.ready("plan.json", 1, 3, 2)
        out = self.edited()
        self.assertIn("a show-save before that keeps the desk's old values as that band's scene\n", out)
        self.assertEqual(self.run_on(desk, "show-save", "plan.json", "blue")[0], 0)
        kept, old = as_written(self.newest("blue")), as_written(Scene.load(str(self.old["blue"])))
        self.assertEqual([kept[p] for p in ROWS + BASE], [old[p] for p in ROWS + BASE])

    def test_a_changeover_before_them_names_the_lines(self):
        desk = self.ready("plan.json", 1, 4)
        self.edited()
        rc, out, _ = self.run_on(desk, "show-go", "plan.json", "blue", "--reset")
        self.assertEqual(rc, 1)
        self.assertIn("rows 1 and 3 did not land", out)

    def test_moving_the_files_out_takes_it_back(self):
        was = self.night("plan.json").files()
        out = self.edited()
        self.assertNotEqual(self.night("plan.json").files(), was)
        for path in re.findall(r"^ +wrote +(\S+ \S+ \S+\.scn)   ", out, re.M):
            shutil.move(path, self.dir)
        self.assertEqual(self.night("plan.json").files(), was)


class BandUpTest(EditCase):
    """The page's commands for a change made while a band is up."""

    def commands(self) -> list[str]:
        section = PAGE.split("### With a band up\n")[1].split("\n## ")[0]
        return re.findall(r"^    x32scene (.*)$", section, re.M)

    def up(self, *edit: str) -> tuple[ShowDesk, str]:
        """A desk with blue on it, once ``show-edit`` was run and the page followed for blue."""
        desk = self.ready("plan.json", 1, 3, 2)
        rc, self.report, _ = self.run_cli("show-edit", "plan.json", *edit)
        self.assertEqual(rc, 0, self.report)
        return desk, self.followed(desk, "blue")

    def followed(self, desk: ShowDesk, band: str) -> str:
        block = self.report[self.report.index(f"{band} "):]
        files = {"OLD": re.search(r"made on +(\S+\.scn)", block)[1], "NEW": re.search(r"wrote +(pulls/.*\.scn)", block)[1]}
        said = []
        for line in self.commands():
            words = [files.get(w, w.replace("opener", band)) for w in shlex.split(line)]
            rc, out, err = self.run_cli(*words) if words[0] == "snippet" else self.run_on(desk, *words)
            self.assertEqual((rc, err), (0, ""), out)
            said.append(out)
        self.assertEqual([line.split()[0] for line in self.commands()], ["snippet", "load", "show-save"])
        return "\n".join(said)

    def test_the_next_band_after_it(self):
        desk, _ = self.up(*EDITS)
        rc, out, _ = self.run_on(desk, "show-go", "plan.json", "red", "--reset")
        self.assertEqual((rc, "rows 1 and 4 did not land" in out), (1, True), out)
        self.followed(desk, "red")
        self.assertEqual(self.holds(desk, self.newest("red"), ROWS + BASE), ROWS + BASE)

    def test_it_is_on_the_desk_in_the_bands_slots_and_in_its_scene(self):
        desk, _ = self.up(*EDITS)
        want = self.newest("blue")
        self.assertEqual(self.holds(desk, want, ROWS + BASE), ROWS + BASE)
        gains = [as_written(Scene.load(str(p)))["/ch/09/eq/2"][2] for p in (self.old["blue"], max(self.dir.glob("pulls/blue *")))]
        self.assertEqual(gains, ["+4.00", "+1.00"])
        self.assertEqual(desk.held["snippet/001"].get("/ch/09/eq/2").args[2], "+1.00")
        with self.subTest("row 1 and red's rows are the old ones until a push"):
            self.assertEqual(desk.held["scene/000"].get("/ch/06/mix").raw, Scene.load(str(self.old["base"])).get("/ch/06/mix").raw)
            self.assertEqual(desk.held["snippet/002"].get("/ch/09/eq/2").args[2], "-6.00")
            desk.fire(0)
            self.assertEqual(self.holds(desk, want, BASE), [])

    def test_a_line_no_snippet_carries_is_named_and_not_in_the_scene_kept(self):
        source = Scene.load(str(self.old["red"]))
        source.get("/config/buslink").set_arg(6, "ON")
        source.save(str(self.old["red"]))
        _, said = self.up("--from", "red", "--path", "/config/buslink", "--path", "/ch/09/eq/2", "--to", "blue")
        self.assertIn("/config/buslink", said.split("\n\n")[0])
        self.assertEqual(self.newest("blue").get("/config/buslink").args[6], "OFF")


if __name__ == "__main__":
    unittest.main()
