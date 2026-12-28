"""``show-go``: a band's rows fired on the desk, read back, and what else the desk still holds."""

import re
import unittest

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, base, blue
from tests.show_desk import ShowDesk
from x32scene.services.channelfx import set_eq_band
from x32scene.services.headamp import set_channel_headamp
from x32scene.services.iem import set_iem_send
from x32scene.services.transforms import set_fader

CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}
KICK_EQ = [{"filter": ["EQ"], "strips": ["ch1"]}]
GO = """\
row 3     Blue strip: 3 lines to move
row 2     Blue sends: 2 lines to move
firing    rows 3 and 2, then reading the desk back
row 3     Blue strip landed
row 2     Blue sends landed
"""
ON = "blue is on the desk: every row landed\n"


class Deaf(ShowDesk):
    """Two lines never move, whatever row is fired."""
    def fire(self, row: int) -> None:
        before = dict(self.lines)
        super().fire(row)
        for path in ("/ch/09/mix", "/ch/05/mix/03"):
            self.lines[path] = before[path]


class GoCase(DeskCase):
    def go(self, desk, plan, key, *flags, **kw) -> tuple[int, str]:
        rc, out, err = self.run_on(desk, "show-go", plan, key, *flags, **kw)
        self.assertEqual((err, desk.writes, self.pulls()), ("", [], []))
        return rc, out

    def fired(self, desk) -> list[int]:
        """The rows fired, and that nothing else was sent."""
        self.assertEqual({addr for addr, _ in desk.sent} - {"/-action/gocue"}, set())
        return [args[0] + 1 for _, args in desk.sent]


class ChangeoverTest(GoCase):
    def test_from_one_band_to_another(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 4)
        self.assertEqual(self.go(desk, plan, "blue"), (0, f"{GO}left by red, accepted: 2 lines\n{ON}"))
        self.assertEqual(self.fired(desk), [3, 2])
        want = self.night(plan).bands["blue"].reference
        self.assertEqual([p for p, raw in desk.lines.items() if raw != want.get(p).raw],
                         ["/ch/02/mix", "/ch/10/eq/3"])

    def test_what_either_of_two_bands_left(self):
        plan = self.plan(**CLEAN, bands=PLAN["bands"] | {"rose": PLAN["bands"]["red"]})
        out = self.go(self.ready(plan, 1, 4), plan, "blue")[1]
        self.assertIn("\nleft by red or rose, accepted: 2 lines\n", out)

    def test_what_is_on_the_desk_and_not_the_bands(self):
        plan = self.plan(accept=[*BLUE_LEAVES, "/ch/10/eq/3"], protect=KICK_EQ)
        desk = self.ready(plan, 1, 4)
        self.by_hand(desk, lambda sc: set_iem_send(sc, 22, 5, level_db=-11.5), lambda sc: set_fader(sc, 30, -4.0),
                     lambda sc: set_iem_send(sc, 22, 6, level_db=-11.5), lambda sc: set_eq_band(sc, 1, 1, gain=2.0))
        rc, out = self.go(desk, plan, "blue")
        self.assertEqual((rc, out.partition("Blue sends landed\n")[2]), (0, f"""\
left by red, until row 1 is fired:
  ch 02 Kick Sub   mute on (base off)
left by red, accepted: 1 line
moved on the desk, in none of blue's rows:
  ch 22 Gtr 2   in Guitar 2 -11.5 (base   0.0)
  ch 30 Click   fader        -4.0 (base -14.5)
the engineer's own: 1 line, in no row by design
{ON}"""))

    def test_reset_fires_row_1_first(self):
        plan = self.plan(**CLEAN, protect=KICK_EQ)
        desk = self.ready(plan, 1, 4)
        self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0), lambda sc: set_eq_band(sc, 1, 1, gain=2.0))
        self.assertEqual(self.go(desk, plan, "blue", "--reset"), (0, f"""\
row 1     House: 5 lines to move, 1 of them the engineer's own
row 3     Blue strip: 3 lines to move
row 2     Blue sends: 2 lines to move
firing    rows 1, 3 and 2, then reading the desk back
row 1     House landed
row 3     Blue strip landed
row 2     Blue sends landed
{ON}"""))
        self.assertEqual(self.fired(desk), [1, 3, 2])
        self.assertEqual(desk.scene().dump(), self.night(plan).bands["blue"].reference.dump().split("\n", 1)[1])

    def test_two_spellings_of_one_of_the_desks_steps_are_no_line_to_move(self):
        scenes = {"base": base(), "blue": blue()}
        for name, gain in (("base", "+3.30"), ("blue", "+3.25")):   # a desk keeps +3.25 for both
            scenes[name].get("/ch/09/eq/1").set_arg(2, gain)
        plan = self.plan(scenes, **CLEAN)
        _, out = self.go(self.ready(plan, 1, 4), plan, "blue", "--reset", "--dry-run")
        self.assertIn("\nrow 3     Blue strip: 3 lines to move\n", out)

    def test_row_1_when_all_it_moves_is_the_engineers(self):
        plan = self.plan(**CLEAN, protect=KICK_EQ)
        desk = self.ready(plan, 1)
        self.by_hand(desk, lambda sc: set_eq_band(sc, 1, 1, gain=2.0))
        self.assertTrue(self.go(desk, plan, "blue", "--reset", "--dry-run")[1].startswith(
            "row 1     House: 1 line to move, the engineer's own\n"))

    def test_a_row_that_carries_the_engineers_own(self):
        plan = self.plan(**CLEAN, protect=[{"filter": ["EQ"], "strips": ["ch10"]}])
        rc, out = self.go(self.ready(plan, 1), plan, "red", "--dry-run")
        self.assertEqual((rc, out), (0, """\
still to settle: row 4 "Red strips" carries 5 protected lines
row 4     Red strips: 3 lines to move, 1 of them the engineer's own
dry run: nothing fired
"""))

    def test_a_dry_run_fires_nothing(self):
        plan = self.plan(**CLEAN)
        for flags, rows in (((), GO.splitlines()[:2]),
                            (("--reset",), ["row 1     House: 3 lines to move", *GO.splitlines()[:2]])):
            with self.subTest(flags=flags):
                desk = self.ready(plan, 1, 4)
                rc, out = self.go(desk, plan, "blue", "--dry-run", *flags)
                self.assertEqual((rc, out.splitlines()), (0, [*rows, "dry run: nothing fired"]))
                self.assertEqual(desk.sent, [])

    def test_a_band_already_on_the_desk(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        rc, out = self.go(desk, plan, "blue")
        self.assertEqual((rc, out.splitlines()[:2]), (0, ["row 3     Blue strip: nothing to move",
                                                          "row 2     Blue sends: nothing to move"]))
        self.assertEqual(self.fired(desk), [3, 2])

    def test_a_plan_with_something_to_settle_goes_on(self):
        plan = self.plan()
        desk = self.ready(plan, 1, 4)
        rc, out = self.go(desk, plan, "blue")
        self.assertEqual((rc, out.splitlines()[:2]), (0, [
            "still to settle: blue leaves lines in 1 band that nobody has accepted",
            "                 red leaves lines in 1 band that nobody has accepted"]))
        self.assertTrue(out.endswith(ON))

    def test_the_desk_has_the_settle_time_after_each_row(self):
        plan, waits = self.plan(**CLEAN), []
        desk = self.ready(plan, 1, 4)
        self.go(desk, plan, "blue", "--settle", "2.5", waiting=lambda s: waits.append(s))
        self.assertEqual(waits, [2.5, 2.5])


class NotLandedTest(GoCase):
    def test_lines_a_row_should_have_moved(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, kind=Deaf)
        desk.lines = {ln.path: ln.raw for ln in self.sized(base()).lines[1:]}
        self.assertEqual(self.go(desk, plan, "blue"), (1, """\
row 3     Blue strip: 3 lines to move
row 2     Blue sends: 2 lines to move
firing    rows 3 and 2, then reading the desk back
row 3     Blue strip: 1 line off
            ch 09 Floor 1   fader -1.0 (the show -3.0)
row 2     Blue sends: 1 line off
            ch 05 Rack 1   in Drums L  -9.8 (the show -20.0)
rows 3 and 2 did not land: run show-go again
"""))

    def test_a_line_two_rows_write_is_the_last_ones(self):
        cues = [*PLAN["cues"], {"name": "Blue fader", "from": "blue", "filter": ["Fader, Pan"], "strips": ["ch9"]}]
        for recall, last in ((["Blue fader", "Blue strip"], "row 3     Blue strip"),
                             (["Blue strip", "Blue fader"], "row 5     Blue fader")):
            with self.subTest(last):
                plan = self.plan(accept=["*"], cues=cues, bands=PLAN["bands"] | {
                    "blue": {"scene": "blue.scn", "recall": [*recall, "Blue sends"]}})
                desk = self.ready(plan, kind=Deaf)
                desk.lines = {ln.path: ln.raw for ln in self.sized(base()).lines[1:]}
                rc, out = self.go(desk, plan, "blue")
                self.assertEqual(rc, 1)
                self.assertEqual(re.findall(r"^(row .*): 1 line off$", out, re.M), [last, "row 2     Blue sends"])

    def test_a_row_the_desk_never_heard(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, meddle=lambda _d, addr, args: (addr, args) == ("/-action/gocue", [1]))
        rc, out = self.go(desk, plan, "blue")
        self.assertEqual(rc, 1)
        self.assertIn("\nrow 3     Blue strip landed\nrow 2     Blue sends: 2 lines off\n", out)
        self.assertTrue(out.endswith("\nrow 2 did not land: run show-go again\n"), out)

    def test_a_line_no_row_writes_that_moved_meanwhile(self):
        """A hand on the desk, or a linked pair."""
        plan = self.plan(**CLEAN)

        def meddle(desk, addr, args):
            if (addr, args) == ("/-action/gocue", [1]):
                self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0))
        desk = self.ready(plan, 1, meddle=meddle)
        rc, out = self.go(desk, plan, "blue")
        self.assertEqual((rc, out.partition("Blue sends landed\n")[2]), (1, """\
moved meanwhile, by a hand on the desk or by the desk itself:
  ch 30 Click   fader  -4.0 (before -14.5)
blue's rows landed, and 1 line they do not write moved
"""))

    def test_row_1_after_a_safe_kept_it_from_a_strip(self):
        class Safe(ShowDesk):
            def fire(self, row):
                before = self.lines["/ch/30/mix"]
                super().fire(row)
                self.lines["/ch/30/mix"] = before
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, kind=Safe, safes=[0, 0, 0, 0, 0, 1 << 13, 0, 0, 0, 0])
        desk.lines = {ln.path: ln.raw for ln in self.sized(base()).lines[1:]}
        self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0))
        rc, out = self.go(desk, plan, "blue", "--reset")
        self.assertEqual((rc, out.splitlines()[0]),
                         (1, "safes     the desk keeps ch 30 safe, which row 1 will not move"))
        self.assertIn("\nrow 1     House: 1 line off\n            ch 30 Click   fader  -4.0 (the show -14.5)\n", out)
        self.assertNotIn("moved on the desk", out)
        self.assertTrue(out.endswith("\nrow 1 did not land: clear the desk's safes and run show-go again\n"), out)

    def test_only_row_1_is_held_up_by_a_safe(self):
        class Stiff(ShowDesk):
            def fire(self, row):
                before = self.lines[self.stiff]
                super().fire(row)
                self.lines[self.stiff] = before
        plan = self.plan(**CLEAN)
        for stiff, safe, end in (("/ch/30/mix", 0, "row 1 did not land: run show-go again\n"),
                                 ("/ch/09/mix", 64, "row 3 did not land: run show-go again\n")):
            with self.subTest(end):
                desk = self.ready(plan, kind=Stiff, safes=[0, 0, 0, 0, safe, 0, 0, 0, 0, 0])
                desk.stiff, desk.lines = stiff, {ln.path: ln.raw for ln in self.sized(base()).lines[1:]}
                self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0))
                rc, out = self.go(desk, plan, "blue", "--reset")
                self.assertEqual((rc, out.splitlines(keepends=True)[-1]), (1, end))

    def test_a_head_amp_that_reads_late_has_landed(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1)
        old = desk.lines["/headamp/008"]

        def waiting(seconds):
            if seconds == 1.0:
                self.by_hand(desk, lambda sc: set_channel_headamp(sc, 9, gain_db=30.0))
            elif desk.sent:
                desk.lines["/headamp/008"] = old
        rc, out = self.go(desk, plan, "blue", waiting=waiting)
        self.assertEqual((rc, out.endswith(ON)), (0, True))


if __name__ == "__main__":
    unittest.main()
