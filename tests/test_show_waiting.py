"""Lines a band's newest file has changed and the desk does not have: ``show-go`` brings them and saves
their rows again."""

import shlex
import shutil
import unittest

from tests.desk_case import DeskCase
from tests.live_case import DyingDesk
from tests.night_bands import PLAN
from tests.show_desk import ShowDesk
from x32scene.model import Line
from x32scene.services.channelfx import set_eq_band
from x32scene.services.transforms import set_fader

FLOOR, KICK = ["--edit", "set-eq 9 2 --gain 1"], ["--edit", "set-eq 9 3 --gain -5"]


class WaitingCase(DeskCase):
    def edit(self, plan: str, *argv: str) -> None:
        rc, out, err = self.run_cli("show-edit", plan, *argv)
        self.assertEqual((rc, err), (0, ""), out)

    def go(self, desk, plan, key, *flags, code=0, **kw) -> str:
        rc, out, err = self.run_on(desk, "show-go", plan, key, *flags, **kw)
        self.assertEqual((rc, err), (code, ""), out)
        return out

    def slot(self, desk, n: int, path: str) -> list[str]:
        return desk.held[f"snippet/{n:03d}"].get(path).args

    def gain(self, desk, path="/ch/09/eq/2") -> str:
        return Line.parse(desk.lines[path]).args[2]

    def saves(self, desk) -> list[int]:
        return [args[1] for addr, args in desk.sent if addr == "/save"]


class GoTest(WaitingCase):
    def test_a_change_is_brought_and_its_row_saved_again(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *FLOOR)
        self.assertEqual(self.go(desk, plan, "red"), """\
row 4     Red strips: 3 lines to move
firing    row 4, then reading the desk back
row 4     Red strips landed
brought   1 line changed since its row was saved, read back:
  ch 09 Floor 1   eq 2 gain +1.00 (was -6.00)
row 4     Red strips saved again
left by blue, accepted: 4 lines
red is on the desk: every row landed
""")
        self.assertEqual((self.gain(desk), self.slot(desk, 2, "/ch/09/eq/2")[2], self.saves(desk)), ("+1.00", "+1.00", [2]))
        self.assertEqual(self.slot(desk, 1, "/ch/09/eq/2")[2], "+4.00")   # blue's, until it is up
        self.assertNotIn("brought", self.go(desk, plan, "red"))
        self.assertIn("\nbrought   1 line", self.go(desk, plan, "blue"))
        self.assertEqual(self.saves(desk), [2, 1])
        self.assertEqual(self.pulls()[-1].name[:3], "red")   # and no file is written

    def test_two_changes_before_the_band_comes_up(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *FLOOR)
        self.edit(plan, *KICK, "--edit", "set-eq 9 2 --gain 2")
        self.assertIn("brought   2 lines changed since their rows were saved", self.go(desk, plan, "red"))
        self.assertEqual((self.gain(desk), self.gain(desk, "/ch/09/eq/3")), ("+2.00", "-5.00"))

    def test_nothing_is_brought_of_lines_that_no_one_file_had_so(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *KICK)
        self.edit(plan, *FLOOR)
        self.edit(plan, "--edit", "set-eq 9 2 --gain 2", "--edit", "set-eq 9 3 --gain -3")
        desk.held["snippet/002"].get("/ch/09/eq/2").set_arg(2, "+1.00")   # the second change, without the first
        self.assertNotIn("\nbrought", self.go(desk, plan, "red", code=1))
        self.assertEqual((self.saves(desk), desk.writes), ([], []))

    def test_nothing_is_brought_when_one_line_is_not_waiting(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *FLOOR, *KICK)
        desk.held["snippet/002"].get("/ch/10/eq/3").set_arg(2, "+7.00")   # saved at the desk itself
        out = self.go(desk, plan, "red", code=1)
        self.assertNotIn("brought", out)
        self.assertIn(f"\n2 lines changed in red's newest scene are not on the desk: show-save "
                      f"{shlex.quote(plan)} red --bring writes them\nrow 4 did not land: run show-go again\n", out)
        self.assertEqual((self.saves(desk), desk.writes), ([], []))

    def test_nothing_is_brought_when_one_row_of_two_is_not_waiting(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 4)
        self.edit(plan, *FLOOR, "--to", "blue")
        path, args = next((ln.path, ln.args) for ln in desk.held["snippet/000"].lines if ln.path.endswith("/mix/01"))
        desk.held["snippet/000"].get(path).set_arg(1, "-3.0" if args[1] != "-3.0" else "-4.0")
        out = self.go(desk, plan, "blue", code=1)
        self.assertNotIn("brought", out)
        self.assertIn("rows 3 and 2 did not land", out)
        self.assertEqual((self.saves(desk), desk.writes), ([], []))

    def test_what_did_not_land_with_no_earlier_file_is_told_as_ever(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        desk.held["snippet/002"].get("/ch/09/eq/2").set_arg(2, "+1.00")
        out = self.go(desk, plan, "red", code=1)
        self.assertNotIn("changed in", out)
        self.assertEqual(desk.writes, [])

    def test_a_row_saved_at_the_desk_since_stays_as_it_is(self):
        """A hand puts a value back to what an older file of the band has, and saves it with the desk's own key."""
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: set_eq_band(sc, 9, 2, gain=7.0))
        self.assertEqual(self.run_on(desk, "show-save", plan, "blue")[0], 0)
        self.assertEqual(self.slot(desk, 1, "/ch/09/eq/2")[2], "+7.00")
        desk.held["snippet/001"].get("/ch/09/eq/2").set_arg(2, "+4.00")
        saves = self.saves(desk)
        self.assertNotIn("a real run", self.go(desk, plan, "blue", "--dry-run"))
        out = self.go(desk, plan, "blue", code=1)
        self.assertIn("eq 2 gain +4.00 (the show +7.00)", out)
        self.assertTrue(out.endswith("row 3 did not land: run show-go again\n"), out)
        self.assertEqual((self.gain(desk), self.slot(desk, 1, "/ch/09/eq/2")[2], self.saves(desk)), ("+4.00", "+4.00", saves))

    def test_a_row_cut_from_another_band(self):
        """Its lines are judged by that band's files, and its slot is saved again."""
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, cues=[c for c in PLAN["cues"] if c["name"] != "Blue strip"], accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, *FLOOR, "--to", "red")
        self.assertIn("\na real run also writes", self.go(desk, plan, "blue", "--dry-run"))
        self.assertIn("Red strips saved again", self.go(desk, plan, "blue"))
        self.assertEqual((self.gain(desk), self.slot(desk, 1, "/ch/09/eq/2")[2]), ("+1.00", "+1.00"))

    def test_a_row_the_desk_holds_in_part_is_not_saved(self):
        """Blue's own row writes the eq of channel 9 over red's: a save of red's from here would keep blue's."""
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, "--edit", "set-eq 10 3 --gain 5", "--to", "red")
        for _ in range(2):
            out = self.go(desk, plan, "blue")
            self.assertIn("row 4     Red strips not saved again: the desk holds part of it otherwise, by a later row "
                          "or a source no row carries\n"
                          "          each show-go brings its lines, until a show-push\n", out)
            self.assertEqual((self.gain(desk, "/ch/10/eq/3"), self.gain(desk), self.saves(desk)), ("+5.00", "+4.00", []))
        self.assertEqual(self.slot(desk, 2, "/ch/09/eq/2")[2], "-6.00")
        self.assertIn("Red strips saved again", self.go(desk, plan, "red"))

    def test_a_row_that_has_the_line_with_another_value_is_not_told_of(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, *FLOOR, "--to", "blue")
        out = self.go(desk, plan, "blue")
        self.assertIn("\nrow 3     Blue strip saved again\n", out)
        self.assertEqual(out.count("Red strips"), 2, out)   # to be fired, and landed

    def test_a_row_the_desk_would_cut_short_is_not_saved(self):
        """Channel 9 reads no jack by a hand's patch, so a save would take the row without its head amp."""
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1)
        self.by_hand(desk, lambda sc: sc.get("/ch/09/config").set_arg(3, "0"))
        self.edit(plan, *FLOOR, "--to", "blue")
        self.assertIn("row 3     Blue strip not saved again: ", self.go(desk, plan, "blue"))
        self.assertEqual((self.gain(desk), self.saves(desk)), ("+1.00", []))

    def test_row_1_is_not_brought(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, *FLOOR, "--edit", "set-fader 6 -9")
        out = self.go(desk, plan, "red", "--reset", code=1)
        self.assertIn("row 4     Red strips saved again\n", out)
        self.assertTrue(out.endswith("row 1 did not land: run show-go again\n"), out)
        self.assertNotIn("/ch/06/mix", " ".join(desk.writes))

    def test_a_dry_run(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.assertNotIn("a real run", self.go(desk, plan, "red", "--dry-run"))
        self.edit(plan, *FLOOR, "--to", "red")
        self.assertTrue(self.go(desk, plan, "red", "--dry-run").endswith(
            "\na real run also writes, and saves in their slots, lines changed since those were saved\ndry run: nothing fired\n"))
        self.assertNotIn("a real run", self.go(desk, plan, "blue", "--dry-run"))
        self.assertEqual((desk.sent, desk.writes), ([], []))

    def test_a_line_brought_that_the_desk_does_not_take(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2, drop_writes=["/ch/09/eq/2"])
        desk.drop["/ch/09/eq/2"] = 3
        self.edit(plan, *FLOOR)
        out = self.go(desk, plan, "red", code=1)
        self.assertIn("1 line changed since its row was saved, written to the desk and not all held; no slot was saved:", out)
        self.assertEqual(self.saves(desk), [])
        self.assertIn("Red strips saved again", self.go(desk, plan, "red"))

    def test_no_row_is_saved_when_another_ones_line_is_not_taken(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 4)
        self.edit(plan, *FLOOR, "--edit", "set-send-tap 5 1 POST", "--to", "blue")
        desk.drop["/ch/09/eq/2"] = 3
        out = self.go(desk, plan, "blue", code=1)
        self.assertIn("2 lines changed since their rows were saved, written to the desk and not all held; no slot", out)
        self.assertEqual(self.saves(desk), [])
        out = self.go(desk, plan, "blue")
        self.assertEqual(self.saves(desk), [1, 0], out)

    def test_a_saved_line_that_moves_meanwhile(self):
        plan = self.plan(accept=["*"])

        def hand(desk, addr, args):
            if addr == "/save":
                desk.lines["/ch/10/eq/3"] = "/ch/10/eq/3 PEQ 1000.0 +9.00 2.0"
        desk = self.ready(plan, 1, 3, 2, meddle=hand)
        self.edit(plan, *FLOOR)
        out = self.go(desk, plan, "red", code=1)
        self.assertIn("not finished: 1 line of what was saved moved meanwhile, so what the slots hold is not known:\n"
                      "  ch 10 Floor 2   eq 3 freq 1000.0 (at first 3k21)   eq 3 gain +9.00 (at first +2.00)\n", out)
        self.assertTrue(out.endswith("Put them right at the desk and run show-save for red.\n"), out)

    def test_a_band_with_two_rows_saved_is_named_once(self):
        plan = self.plan(accept=["*"])

        def hand(desk, addr, args):
            if addr == "/save":
                desk.lines["/ch/09/eq/3"] = "/ch/09/eq/3 PEQ 1000.0 +9.00 2.0"
        desk = self.ready(plan, 1, 4, meddle=hand)
        self.edit(plan, *FLOOR, "--edit", "set-send-tap 5 1 POST", "--to", "blue")
        out = self.go(desk, plan, "blue", code=1)
        self.assertEqual(self.saves(desk), [1, 0], out)
        self.assertTrue(out.endswith("Put them right at the desk and run show-save for blue.\n"), out)

    def test_a_line_of_none_of_the_rows_that_moves_meanwhile(self):
        plan = self.plan(accept=["*"])

        def hand(desk, addr, args):
            if addr == "/save":
                self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0))
        desk = self.ready(plan, 1, 3, 2, meddle=hand)
        self.edit(plan, *FLOOR)
        out = self.go(desk, plan, "red", code=1)
        self.assertNotIn("not finished", out)
        self.assertTrue(out.endswith("\nred's rows landed, and 1 line they do not write moved\n"), out)

    def test_a_save_the_desk_does_not_take_after_another(self):
        class Full(ShowDesk):
            """Has room for ``room`` saves, and says of a later one that it was not made."""
            def save(self, *args) -> int:
                self.room -= 1
                return super().save(*args) if self.room >= 0 else 0
        plan = self.plan(accept=["*"])
        for room, saved in ((0, "no slot was"), (1, "row 3 was")):
            with self.subTest(room=room):
                shutil.rmtree(self.dir / "pulls", ignore_errors=True)
                desk = self.ready(plan, 1, 4, kind=Full)
                desk.room = room
                self.edit(plan, *FLOOR, "--edit", "set-send-tap 5 1 POST", "--to", "blue")
                out = self.go(desk, plan, "blue", code=1)
                self.assertRegex(out, "\nstopped: .*; rows 3 and 2 were fired, 2 lines changed since written to the desk, "
                                      f"and {saved} saved again: run show-go again\n$")

    def test_a_desk_lost_or_a_ctrl_c_on_the_way(self):
        plan = self.plan(accept=["*"])
        for after in (1, 2):
            for stop in (False, True):
                with self.subTest(after=after, stop=stop):
                    shutil.rmtree(self.dir / "pulls", ignore_errors=True)
                    desk = self.ready(plan, 1, 3, 2, kind=DyingDesk, after=99 if stop else after)
                    self.edit(plan, *FLOOR, *KICK)

                    def waiting(_, desk=desk, after=after, stop=stop):
                        if stop and len(desk.writes) >= after:
                            raise KeyboardInterrupt
                    rc, _, err = self.run_on(desk, "show-go", plan, "red", timeout="0.05", waiting=waiting)
                    self.assertEqual((rc, self.saves(desk)), (130 if stop else 2, []))
                    self.assertRegex(err, r"row 4 was fired, \d lines? changed since written to the desk, and no slot was "
                                          r"saved again: run show-go again\n$")
                    desk.after = 999
                    self.assertIn("Red strips saved again", self.go(desk, plan, "red"))


if __name__ == "__main__":
    unittest.main()
