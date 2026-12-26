"""What the desk commands tell a person to do next, done as it is printed."""

import contextlib
import io
import re
import shlex
import unittest
from collections.abc import Callable

from tests.desk_case import STAMP, DeskCase
from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES
from x32scene import Scene
from x32scene._views_show_desk import CAUTION
from x32scene.cli import main
from x32scene.services.channelfx import set_eq_band
from x32scene.services.iem import set_iem_send

CLEAN = {"accept": [*BLUE_LEAVES, *RED_LEAVES]}


class NotSavedTest(DeskCase):
    """What ``show-save`` says of a change it does not take, held against the desk and the file."""

    def told(self, under: str, plan: str, band: str, rows: tuple[int, ...], change: Callable[[Scene], object]) -> None:
        """``change``, made with ``rows`` on the desk, is told under the heading ``under``."""
        desk = self.ready(plan, 1, *rows)
        was = desk.scene()
        self.by_hand(desk, change)
        mix = desk.scene()
        moved = [ln.path for ln in mix.lines if ln.args != was.get(ln.path).args]
        self.assertNotEqual(moved, [])
        rc, out, err = self.run_on(desk, "show-save", plan, band)
        self.assertEqual((rc, err), (0, ""), out)
        self.assertRegex(out, rf"(?m)^{under}.*\n(  ch .*\n)*  still on the desk, and in the file just kept$")
        for held in (desk.scene(), Scene.load(str(self.pulls()[-1]))):
            self.assertEqual([held.get(p).args for p in moved], [mix.get(p).args for p in moved])

    def test_the_engineers_own(self):
        plan = self.plan(**CLEAN, protect=[{"filter": ["EQ"], "strips": ["ch1"]}])
        self.told("the engineer's own: 1 line", plan, "blue", (3, 2), lambda sc: set_eq_band(sc, 1, 1, gain=2.0))

    def test_a_row_cut_from_another_band(self):
        bands = {**PLAN["bands"], "red": {"scene": "red.scn", "recall": ["Red strips", "Blue sends"]}}
        plan = self.plan(accept=["*"], bands=bands)
        self.told('not saved: row 2 "Blue sends" is blue\'s', plan, "red", (4, 2),
                  lambda sc: set_iem_send(sc, 6, 1, level_db=-17.0))


class CutOffTest(DeskCase):
    def test_the_mix_is_put_back_before_another_push(self):
        plan, desk = self.plan(**CLEAN), self.desk()
        mix = desk.scene().dump()

        def waiting(_seconds):
            if ("/-action/gocue", [0]) in desk.received:
                raise KeyboardInterrupt
        rc, _, err = self.run_on(desk, "show-push", plan, waiting=waiting)
        (load,) = re.findall(r" puts it back, before another show-push:\n  x32scene (.*)$", err, re.M)
        self.assertEqual(rc, 130)
        self.assertNotEqual(desk.scene().dump(), mix)
        now = STAMP.search(self.pulls()[0].name)[0]
        for step in (load.replace("<now>", now), shlex.join(["show-push", plan])):
            rc, out, err = self.run_on(desk, *shlex.split(step))
            self.assertEqual((rc, err), (0, ""), out)
        self.assertEqual(desk.scene().dump(), mix)


class CautionTest(unittest.TestCase):
    def test_the_help_warns_as_the_push_does(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            main(["show-push", "--help"])
        self.assertIn(CAUTION.rpartition(": ")[2], " ".join(out.getvalue().split()))


if __name__ == "__main__":
    unittest.main()
