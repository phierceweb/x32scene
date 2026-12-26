"""``show-save``: what the desk holds saved into the slots cut from a band, and pulled as that band's
newest scene."""

import unittest

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, alt, base, blue
from tests.show_desk import ROOT
from x32scene import Scene
from x32scene.services.channelfx import set_eq_band
from x32scene.services.iem import set_iem_send

CLEAN = {"accept": [*BLUE_LEAVES, *RED_LEAVES, "/ch/06/mix/01"]}
KICK_EQ = [{"filter": ["EQ"], "strips": ["ch1"]}]
HAND = [lambda sc: set_iem_send(sc, 6, 1, level_db=-17.0), lambda sc: set_eq_band(sc, 9, 2, gain=1.5),
        lambda sc: set_iem_send(sc, 22, 5, level_db=-11.5),
        lambda sc: set_iem_send(sc, 22, 6, level_db=-11.5), lambda sc: set_eq_band(sc, 1, 1, gain=2.0)]
NEXT = """
saved, not recalled: the next show-go to blue proves it
the files show-setup wrote before this save are out of date
"""


class SaveCase(DeskCase):
    def save(self, desk, plan, key, *flags, **kw) -> tuple[int, str]:
        rc, out, err = self.run_on(desk, "show-save", plan, key, *flags, **kw)
        self.assertEqual(err, "")
        self.assertNotIn("/-action/gocue", [addr for addr, _ in desk.sent])
        self.assertEqual(desk.writes, [])
        return rc, out

    def kept(self, key: str) -> str:
        return f"kept      the desk as it is in {self.dir}/pulls/{key} <now>.scn\n"


class BandTest(SaveCase):
    def test_a_soundcheck(self):
        plan = self.plan(**CLEAN, protect=KICK_EQ)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, *HAND)
        mix = desk.scene().dump()
        rc, out = self.save(desk, plan, "blue")
        with self.subTest("what it says"):
            self.assertEqual((rc, out), (0, f"""\
row 2     Blue sends saved, 1 line changed
row 3     Blue strip saved, 1 line changed
{self.kept("blue")}
not saved: 2 lines none of blue's rows carries
  ch 22 Gtr 2   in Guitar 2 -11.5 (base   0.0)
  a row that carries them: "filter": ["Send 1-8"], "strips": ["ch22"]
      cut from blue: 8 lines, none protected
the engineer's own: 1 line, in no row by design
  still on the desk, and in the file just kept

leaves    in blue      in red
blue      -            5 accepted
red       2 accepted   -
{NEXT}"""))
        with self.subTest("the slots cut from it hold what the desk held, and no other is touched"):
            night = self.night(plan)
            self.assertEqual([args[:2] for addr, args in desk.sent if addr == "/save"],
                             [["snippet", 0], ["snippet", 1]])
            self.assertEqual({addr.split("/")[4] for addr, _ in desk.sent if addr.startswith(ROOT)},
                             {"000", "001"})
            self.assertEqual(desk.held["snippet/000"].get("/ch/06/mix/01").args[1], "-17.0")
            self.assertEqual(desk.held["snippet/001"].get("/ch/09/eq/2").args[2], "+1.50")
            for n in range(3):
                self.assertEqual(desk.held[f"snippet/{n:03d}"].dump().split("\n", 1)[1],
                                 night.rows[n].slice.scene.dump().split("\n", 1)[1])
        with self.subTest("the pull is the desk, and the band's scene from now on"):
            (file,) = self.pulls()
            self.assertEqual(Scene.load(str(file)).dump().split("\n", 1)[1], mix)
            self.assertRegex(file.read_text(encoding="utf-8"), r'^#4\.0# "blue" ')
            self.assertEqual(night.bands["blue"].source.path, file)
        with self.subTest("the mix is not touched"):
            self.assertEqual(desk.scene().dump(), mix)

    def test_a_second_save_has_nothing_new_to_say(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, HAND[0])
        self.save(desk, plan, "blue")
        self.assertEqual(self.save(desk, plan, "blue"), (0, (
            f"row 2     Blue sends saved, as it was\nrow 3     Blue strip saved, as it was\n{self.kept('blue')}{NEXT}")))
        self.assertEqual(len(self.pulls()), 2)

    def test_a_pulls_folder_that_is_not_there_yet_is_made(self):
        plan = self.plan(pulls="kept/tonight", **CLEAN)
        self.assertEqual(self.save(self.ready(plan, 1, 3, 2), plan, "blue")[0], 0)
        self.assertRegex(next((self.dir / "kept" / "tonight").iterdir()).name, r"^blue .*\.scn$")

    def test_one_of_the_desks_steps_the_file_spells_another_way_is_no_change(self):
        scene = blue()
        scene.get("/ch/09/eq/1").set_arg(2, "+3.30")
        plan = self.plan({"blue": scene}, **CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: sc.get("/ch/09/eq/1").set_arg(2, "+3.25"))   # what it keeps
        self.assertIn("\nrow 3     Blue strip saved, as it was\n", self.save(desk, plan, "blue")[1])

    def test_what_it_now_leaves_in_another_band_is_told_and_exits_1(self):
        plan = self.plan(accept=BLUE_LEAVES + RED_LEAVES)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, HAND[0])
        rc, out = self.save(desk, plan, "blue")
        self.assertEqual((rc, out.partition(self.kept("blue"))[2]), (1, f"""
leaves    in blue      in red
blue      -            1 line (4 accepted)
red       2 accepted   -

blue leaves 1 line in red, until row 1 is fired:
written by row 2 "Blue sends"; none of red's rows carries it
  ch 06 Rack 2   in Guitar L -17.0 (base   -oo)
  a row that carries it: "filter": ["Send 1-8"], "strips": ["ch6"]
      cut from red: 8 lines
  or add to "accept": "/ch/06/mix/01"
{NEXT}still to settle: blue leaves lines in 1 band that nobody has accepted
"""))

    def test_a_plan_with_something_to_settle_is_saved_all_the_same(self):
        plan = self.plan()
        desk = self.ready(plan, 1, 4)
        rc, out = self.save(desk, plan, "red")
        self.assertEqual((rc, out), (1, f"""\
row 4     Red strips saved, as it was
{self.kept("red")}{NEXT.replace("blue", "red")}still to settle: blue leaves lines in 1 band that nobody has accepted
                 red leaves lines in 1 band that nobody has accepted
"""))

    def test_a_line_another_bands_row_carries(self):
        """The last of the two rows that write it is the one named."""
        cues = [*(c for c in PLAN["cues"] if c["name"] != "Blue strip"),
                {"name": "Red eq", "from": "red", "filter": ["EQ"], "strips": ["ch10"]}]
        for recall, row in ((["Red eq", "Red strips"], '3 "Red strips"'), (["Red strips", "Red eq"], '4 "Red eq"')):
            with self.subTest(row):
                bands = {"blue": {"scene": "blue.scn", "recall": [*recall, "Blue sends"]}, "red": PLAN["bands"]["red"]}
                plan = self.plan(bands=bands, cues=cues, accept=["*"])
                desk = self.ready(plan, 1, 3, 4, 2)
                self.by_hand(desk, lambda sc: set_eq_band(sc, 10, 3, gain=-1.0))
                rc, out = self.save(desk, plan, "blue")
                self.assertEqual((rc, out.partition(self.kept("blue"))[2]), (0, f"""
not saved: row {row} is red's
  ch 10 Floor 2   eq 3 gain -1.00 (row {row[0]} +2.00)
  still on the desk, and in the file just kept
{NEXT}"""))

    def test_what_another_band_left(self):
        plan = self.plan(accept=[*BLUE_LEAVES, "/ch/10/eq/3"])
        desk = self.ready(plan, 1, 4, 3, 2)
        rc, out = self.save(desk, plan, "blue")
        self.assertEqual(rc, 1)
        self.assertIn(f"""{self.kept("blue")}
left by red, until row 1 is fired:
  ch 02 Kick Sub   mute on (base off)
left by red, accepted: 1 line

saved, not recalled""", out)


class NearerTest(SaveCase):
    def test_the_desk_looks_like_another_band(self):
        self.dir = self.dir / "a night"
        self.dir.mkdir()
        plan = self.plan(**CLEAN)
        for rows, like in (((1, 4), "red"), ((1,), 'row 1 "House"')):
            with self.subTest(like):
                desk = self.ready(plan, *rows)
                self.assertEqual(self.save(desk, plan, "blue"), (1, (
                    f"not saved: the desk looks like {like} (0 of 33 lines off) more than blue (5 off)\n"
                    f"show-go '{plan}' blue puts blue on it first, over the mix it has;\n"
                    "--anyway saves the desk as it is\n")))
                self.untouched(desk)

    def test_anyway(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 4)
        rc, out = self.save(desk, plan, "blue", "--anyway")
        self.assertEqual(rc, 0)
        self.assertIn("row 2     Blue sends saved, 2 lines changed\n", out)
        self.assertEqual(len(self.pulls()), 1)

    def test_as_near_to_both_is_near_enough(self):
        """Red's own scene is the base's on every line its rows write."""
        plan = self.plan({"red": base()}, accept=["*"])
        self.assertEqual(self.save(self.ready(plan, 1), plan, "red")[0], 0)


class BaseTest(SaveCase):
    def test_the_base(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1)
        self.by_hand(desk, HAND[0], HAND[4])
        mix = desk.scene().dump()
        rc, out = self.save(desk, plan, "base")
        self.assertEqual((rc, out), (0, f"""\
row 1     House saved, 2 lines changed
{self.kept("base")}
row 1 now brings back:
  ch 01 Kick     eq 1 gain   +2.00 (before +4.75)
  ch 06 Rack 2   in Guitar L -17.0 (before   -oo)

leaves    in blue      in red
blue      -            5 accepted
red       2 accepted   -

saved, not recalled: a show-go with --reset proves it
the files show-setup wrote before this save are out of date
"""))
        self.assertEqual(desk.sent, [("/save", ["scene", 0, "House", ""])])
        self.assertEqual(desk.held["scene/000"].dump(), mix)
        (file,) = self.pulls()
        self.assertEqual(Scene.load(str(file)).dump().split("\n", 1)[1], mix)
        self.assertRegex(file.read_text(encoding="utf-8"), r'^#4\.0# "House" ')
        self.assertEqual(self.night(plan).base.path, file)

    def test_a_base_saved_with_a_band_on_the_desk(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, HAND[4])
        rc, out = self.save(desk, plan, "base")
        self.assertEqual(rc, 1)
        self.assertIn("""
row 1 now brings back:
  ch 01 Kick   eq 1 gain +2.00 (before +4.75)
and what blue's rows write, which is now the base for every band:
  ch 05 Rack 1    in Drums L -20.0   in Drums R -21.5 (before -9.8 each)
  ch 09 Floor 1   eq 2 gain  +4.00 (before -2.75)   fader       -3.0 (before  -1.0)
                  head amp +30.0 (before +27.0)
  to take it back: move the file just kept out of its folder and run show-push
""", out)


class NotThePlansTest(SaveCase):
    """A desk whose show is not the plan's: nothing is sent."""

    def test_each_way_it_can_differ(self):
        plan = self.plan(**CLEAN)

        def held(slot, name, *fields):
            return lambda desk: desk.hold(slot, name, *fields)

        def emptied(slot, *row):
            return lambda desk: desk.memory.__setitem__(slot, list(row))
        for change, why in (
                (held("cue/002", "Walk on"), 'row 3 is "Walk on", not "Blue strip"'),
                (emptied("cue/003", 0, "", 0, -1, -1, 0, 1, 0, 0), 'row 4 is empty, not "Red strips"'),
                (held("cue/002", "Blue strip", 0, -1, 7), 'row 3 "Blue strip" recalls snippet 7'),
                (held("cue/000", "House", 0, 4, 9), 'row 1 "House" recalls scene 4 and snippet 9'),
                (held("cue/001", "Blue sends", 0, -1, -1), 'row 2 "Blue sends" recalls nothing'),
                (held("cue/002", "Blue strip", 0, 3, 1), 'row 3 "Blue strip" recalls scene 3 and snippet 1'),
                (held("snippet/002", "Encore"), 'snippet 2 is "Encore", not "Red strips"'),
                (emptied("snippet/002", "Red strips", 0, 0, 0, 0, 0), 'snippet 2 is empty, not "Red strips"'),
                (held("snippet/001", "Blue strip", 4, 1, 0, 0), 'snippet 1 "Blue strip" is saved with another filter'),
                (lambda desk: desk.memory["snippet/002"].__setitem__(4, 1),
                 'snippet 2 "Red strips" is saved with another filter'),
                (held("scene/000", "Soundcheck"), 'scene 0 is "Soundcheck", not "House"')):
            with self.subTest(why):
                desk = self.ready(plan, 1, 3, 2)
                change(desk)
                self.assertEqual(self.save(desk, plan, "blue"), (1, f"not saved: {why}. Run show-push first.\n"))
                self.untouched(desk)

    def test_what_is_the_engineers_to_set_is_not_held_against_it(self):
        """The show's name, a row's number, skip and MIDI, and a row after the plan's last."""
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        desk.memory["show"][0] = "Tour"
        desk.memory["cue/002"] = [150, "Blue strip", 1, -1, 1, 1, 9, 12, 0]
        desk.hold("cue/004", "Walk-out", 0, -1, 40)
        self.assertEqual(self.save(desk, plan, "blue")[0], 0)

    def test_safes_are_told_and_do_not_stop_it(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2, safes=[0, 0, 0, 0, 64, 0, 0, 0, 0, 0])
        rc, out = self.save(desk, plan, "blue")
        self.assertEqual((rc, out.splitlines()[0]),
                         (0, "safes     the desk keeps ch 07 safe, which row 1 will not move"))


class RefusedTest(SaveCase):
    """What stops a save before the desk is asked anything."""

    def test_each(self):
        bands = {**PLAN["bands"], "twin": {"scene": "red.scn", "recall": ["Blue strip", "Red strips"]}}
        for keys, band, why in (
                ({"pulls": None}, "blue", 'the plan needs "pulls"'),
                ({}, "green", "the plan has no band 'green': name blue, red or base"),
                ({"bands": bands, "accept": ["*"]}, "twin", "no cue is cut from twin: its rows are blue and "
                                                            "red's, and are saved as theirs")):
            with self.subTest(why):
                desk = self.desk(alt())
                rc, out, err = self.run_on(desk, "show-save", self.plan(**CLEAN | keys), band)
                self.assertEqual((rc, out, desk.received), (1, "", []))
                self.assertIn(why, err)


if __name__ == "__main__":
    unittest.main()
