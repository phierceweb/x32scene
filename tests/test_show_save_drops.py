"""``show-save`` and values ``show-edit`` put in a band's files that the desk does not have and nothing would
bring: the desk's are kept, and each of the others is named once, by the save that drops it."""

import shlex
import unittest

from tests.night_bands import PLAN, blue, red
from tests.show_desk import ShowDesk
from tests.test_moved_meanwhile import hand, just_before
from tests.test_show_save_waiting import SaveCase
from tests.test_show_waiting import FLOOR, KICK
from x32scene.model import Line
from x32scene.services.channelfx import set_eq_band
from x32scene.services.desk_show import DeskShow
from x32scene.services.transforms import set_fader, set_pan

DOWN = ["--edit", "set-fader 9 -8", "--to", "blue"]


class EffectDesk(ShowDesk):
    """An effect whose type is written starts from settings of its own."""

    def handle(self, addr: str, args: list, client) -> None:
        super().handle(addr, args, client)
        if addr == "/" and Line.parse(args[0]).path == "/fx/1":
            self.lines["/fx/1/par"] = "/fx/1/par " + " ".join(["1.0"] * 64)


class DropTest(SaveCase):
    def ready_for(self, *argv, hand=(), rows=(1, 3, 2), **keys):
        plan = self.plan(accept=["*"], **keys)
        desk = self.ready(plan, *rows)
        self.edit(plan, *argv)
        self.by_hand(desk, *hand)
        return plan, desk

    def test_one_a_hand_has_moved(self):
        plan, desk = self.ready_for(*DOWN, hand=[lambda sc: set_fader(sc, 9, -6.0)])
        out = self.save(desk, plan)
        self.assertTrue(out.startswith("""\
row 2     Blue sends saved, as it was
row 3     Blue strip saved, 1 line changed
this save drops 1 line changed in blue's newest scene, which the desk does not have:
  ch 09 Floor 1   fader -8.0 (desk -6.0)
kept """), out)
        self.assertEqual((self.newest().get("/ch/09/mix").args[1], desk.writes), ("-6.0", []))
        self.assertEqual(self.drops(self.save(desk, plan)), [])

    def test_beside_one_that_waits(self):
        """The stop names it before anything is written, and the save after it."""
        plan, desk = self.ready_for("--edit", "set-eq 9 2 --freq 2500 --gain -6", *KICK, "--to", "blue",
                                    hand=[lambda sc: set_eq_band(sc, 9, 2, gain=8.0)])
        self.assertEqual(self.save(desk, plan, code=1), f"""\
not saved: 2 lines changed in blue's newest scene, and the desk does not have them:
  ch 09 Floor 1   eq 2 freq 2k50 (desk 417.9)   eq 3 gain -5.00 (desk +3.00)
show-save {shlex.quote(plan)} blue --bring puts them on the desk, heard at once, and saves;
--anyway saves the desk as it is, without them
either way the save drops 1 line changed in blue's newest scene, which the desk does not have:
  ch 09 Floor 1   eq 2 gain -6.00 (desk +8.00)
""")
        self.assertEqual(self.drops(self.save(desk, plan, "--bring")), ["  ch 09 Floor 1   eq 2 gain -6.00 (desk +8.00)"])
        self.assertEqual(self.newest().get("/ch/09/eq/2").args[1:3], ["2k50", "+8.00"])

    def test_with_anyway_it_and_what_waits(self):
        plan, desk = self.ready_for(*KICK, *DOWN, hand=[lambda sc: set_fader(sc, 9, -6.0)])
        self.assertEqual(self.drops(self.save(desk, plan, "--anyway")),
                         ["  ch 09 Floor 1   eq 3 gain -5.00 (desk +3.00)   fader  -8.0 (desk  -6.0)"])

    def test_one_no_row_of_the_band_carries(self):
        plan, desk = self.ready_for("--edit", "set-fader 6 -9", "--to", "blue")
        self.assertEqual(self.drops(self.save(desk, plan)), ["  ch 06 Rack 2   fader -9.0 (desk -4.6)"])
        self.assertEqual(self.newest().get("/ch/06/mix").args[1], "-4.6")

    def test_the_base(self):
        plan, desk = self.ready_for(*FLOOR, hand=[lambda sc: set_eq_band(sc, 9, 2, gain=7.0)], rows=(1,))
        self.assertEqual(self.drops(self.save(desk, plan, key="base")), ["  ch 09 Floor 1   eq 2 gain +1.00 (desk +7.00)"])
        self.assertEqual(self.drops(self.save(desk, plan, key="base")), [])

    def test_the_settings_of_an_effect_cut_short_after_its_type(self):
        theirs = red()
        theirs.get("/fx/1").set_arg(0, "VRM")
        theirs.get("/fx/1/par").set_fields([" 20"] * 64)
        cues = [*PLAN["cues"], {"name": "Blue verb", "from": "blue", "filter": ["FX 1"]}]
        bands = PLAN["bands"] | {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue verb"]}}
        plan = self.plan({"red": theirs, "blue": blue()}, cues=cues, bands=bands, accept=["*"])
        desk = self.ready(plan, 1, 3, 2, 5, kind=EffectDesk)
        self.edit(plan, "--from", "red", "--path", "/fx/1", "--path", "/fx/1/par", "--to", "blue")

        def cut(_: float) -> None:
            if len(desk.writes) == 1:
                raise KeyboardInterrupt
        self.assertEqual(self.run_on(desk, "show-save", plan, "blue", "--bring", waiting=cut)[0], 130)
        self.assertEqual((desk.lines["/fx/1"].split()[1], self.saves(desk)), ("VRM", []))
        self.assertEqual(self.drops(self.save(desk, plan, "--bring")), ["  fx   fx 1 params"])

    def test_nothing_that_was_not_typed_or_is_kept(self):
        """A control nobody typed; a value the desk has on the step nearest it; one a hand has given the desk."""
        plan, desk = self.ready_for("--edit", "set-eq 9 2 --freq 418", hand=[lambda sc: set_pan(sc, 9, 20)])
        self.assertNotIn("drops", self.save(desk, plan))
        self.edit(plan, *FLOOR)
        self.by_hand(desk, lambda sc: set_eq_band(sc, 9, 2, gain=1.0))
        self.assertNotIn("drops", self.save(desk, plan))

    def test_a_save_with_no_file_names_nothing(self):
        plan, desk = self.ready_for(*DOWN, hand=[lambda sc: set_fader(sc, 9, -6.0)])
        with just_before(hand(desk, "/ch/09/eq/2", "/ch/09/eq/2 PEQ 200.0 -9.00 2.0"), DeskShow, "save_snippet"):
            out = self.save(desk, plan, code=1)
        self.assertIn("No file was written.", out)
        self.assertNotIn("drops", out)

    def test_a_hand_on_it_during_the_save(self):
        """What is named is what the file kept lacks."""
        plan, desk = self.ready_for("--edit", "set-fader 6 -9", "--to", "blue")
        pan = desk.lines["/ch/06/mix"].split()[4]
        for level, named in (("-9.0", []), ("-7.0", ["  ch 06 Rack 2   fader -9.0 (desk -7.0)"])):
            with self.subTest(level), just_before(hand(desk, "/ch/06/mix", f"/ch/06/mix ON {level} ON {pan} OFF -oo"),
                                                  DeskShow, "save_snippet"):
                self.assertEqual(self.drops(self.save(desk, plan)), named)
                self.assertEqual(self.newest().get("/ch/06/mix").args[1], level)
            self.edit(plan, "--edit", "set-fader 6 -20", "--to", "blue")
            self.edit(plan, "--edit", "set-fader 6 -9", "--to", "blue")


if __name__ == "__main__":
    unittest.main()
