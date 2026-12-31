"""``docs/show-plan.md`` shows what the desk commands really print: ``config/example-show.json`` run on
the fake desk."""

import re
import shlex
import shutil
import unittest
from contextlib import chdir

from tests.desk_case import STAMP, DeskCase
from tests.night_bands import base
from tests.show_desk import ShowDesk
from tests.test_show_example import PAGE, PLAN
from x32scene.services.channelfx import set_eq_band
from x32scene.services.iem import set_iem_send
from x32scene.services.transforms import set_fader


def shown(first: str) -> str:
    """The page's block that starts with ``first``."""
    (block,) = re.findall(rf"^```\n({re.escape(first)}.*?)^```$", PAGE, re.S | re.M)
    return STAMP.sub("<now>", block)


class ExampleOnTheDeskTest(DeskCase):
    whole = True

    def setUp(self):
        super().setUp()
        self.file = str(shutil.copy(PLAN, self.dir / "plan.json"))
        opener, headliner = base(), base()
        for ch, level in ((1, -6.0), (3, -4.5), (9, -8.0)):
            set_fader(opener, ch, level)
        for ch in (21, 22, 23):
            set_iem_send(headliner, ch, 1, level_db=-14.0)
            set_iem_send(headliner, ch, 2, level_db=-14.0)
        set_fader(headliner, 2, -3.5)
        for name, scene in (("base", base()), ("opener", opener), ("headliner", headliner)):
            scene.save(str(self.dir / f"{name}.scn"))

    def says(self, desk: ShowDesk, cmd: str, *args: str) -> tuple[int, str]:
        rc, out, err = self.run_on(desk, cmd, self.file, *args)
        self.assertEqual(err, "")
        return rc, out.replace(f"{self.dir}/", "")

    def test_show_edit(self):
        """The command the page shows above its report, typed in the plan's folder."""
        (line,) = re.findall(r"^    x32scene (show-edit .*--to .*)$", PAGE, re.M)
        with chdir(self.dir):
            rc, out, err = self.run_cli(*shlex.split(line))
        self.assertEqual((rc, err, STAMP.sub("<now>", out)), (0, "", shown("base   ")))

    def test_show_push(self):
        self.assertEqual(self.says(self.desk(), "show-push"), (0, shown("the whole mix moves")))

    def test_show_save(self):
        desk = self.ready(self.file, 1, 2, 3)
        self.by_hand(desk, lambda sc: set_fader(sc, 1, -5.0), lambda sc: set_eq_band(sc, 2, 2, gain=2.0),
                     lambda sc: set_fader(sc, 9, -7.0),
                     *(lambda sc, ch=ch, bus=bus, db=db: set_iem_send(sc, ch, bus, level_db=db)
                       for ch, db in ((19, -12.5), (21, -9.5)) for bus in (3, 4)),
                     *(lambda sc, ch=ch, bus=bus: set_iem_send(sc, ch, bus, level_db=-6.0)
                       for ch in (21, 22) for bus in (9, 10)),
                     *(lambda sc, ch=ch: set_eq_band(sc, ch, 1, gain=-2.0) for ch in (17, 23, 24)))
        self.assertEqual(self.says(desk, "show-save", "opener"), (0, shown("row 2     Opener stage saved")))

    def test_show_go(self):
        desk = self.ready(self.file, 1, 2, 3)
        self.by_hand(desk, *(lambda sc, bus=bus: set_iem_send(sc, 21, bus, level_db=-6.0) for bus in (9, 10)),
                     *(lambda sc, ch=ch: set_eq_band(sc, ch, 1, gain=-2.0) for ch in (17, 23, 24)))
        self.assertEqual(self.says(desk, "show-go", "headliner"),
                         (0, shown("row 4     Headliner stage: ")))


if __name__ == "__main__":
    unittest.main()
