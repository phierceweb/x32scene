"""What ``show-edit`` tells of a line the desk gets part of, or gets by its own patch, against what the
desk then holds."""

import unittest

from tests.desk_case import DeskCase
from tests.night_bands import PLAN, base, blue, red
from tests.test_show_change import ChangeCase, linking, without
from tests.test_show_edit_report import ReportCase
from x32scene import Scene
from x32scene.model import Line
from x32scene.orchestrators.show_change import change
from x32scene.services.channelfx import set_eq_band
from x32scene.services.iem import set_iem_send
from x32scene.services.routing import channel_headamp_index
from x32scene.services.routing_userpatch import set_user_in
from x32scene.services.transforms import rename_strip, set_fader

ONTO_9 = ("--edit", "set-user-in 9 'aes50-a 22'", "--edit", "set-input 20 'aes50-a 22'", "--to", "blue")
INPUT = {   # blue with a row for the input of ch 20
    "cues": [*PLAN["cues"], {"name": "Blue input", "from": "blue", "filter": ["Config"], "strips": ["ch20"]}],
    "bands": {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue input"]}}}


class CopiedMixTest(DeskCase):
    """Red's mix 3 copied into blue, whose send of ch 8 is off, for a desk that has it on at -6."""

    whole = True

    def setUp(self):
        super().setUp()
        self.scenes = {"base": base(), "blue": blue(), "red": red()}
        for key, on, level in (("base", True, -6.0), ("blue", False, -12.5), ("red", True, -12.5)):
            set_iem_send(self.scenes[key], 8, 3, on=on, level_db=level)

    def told_and_held(self, **keys) -> tuple[str, list[str]]:
        """What it says of blue, and ch 8's send on the desk once blue is up."""
        plan = self.plan(self.scenes, accept=["*"], **keys)
        rc, out, err = self.run_cli("show-edit", plan, "--from", "red", "--bus", "3", "--to", "blue")
        self.assertEqual((rc, err), (0, ""), out)
        desk = self.desk()
        for words in (["show-push", plan], ["show-go", plan, "blue", "--reset"]):
            self.assertEqual(self.run_on(desk, *words)[0], 0)
        return out, desk.scene().get("/ch/08/mix/03").args[:2]

    def test_a_send_the_desk_has_at_another_level_is_in_the_file_only(self):
        out, held = self.told_and_held()
        self.assertIn("  in the file only: 1 line no row of blue carries\n"
                      "    ch 08 Rack 4   in Drums L -12.5 (was off)\n"
                      '    a row that carries it: "filter": ["Send 1-8"], "strips": ["ch8"]\n', out)
        self.assertNotIn("  row 1 ", out)
        self.assertEqual(held, ["ON", "-6.0"])

    def test_the_row_it_offers_brings_it(self):
        cues = [*PLAN["cues"], {"name": "Blue rack", "from": "blue", "filter": ["Send 1-8"], "strips": ["ch8"]}]
        bands = {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue rack"]}}
        out, held = self.told_and_held(cues=cues, bands=bands)
        self.assertIn('  row 5 "Blue rack" brings 1\n    ch 08 Rack 4   in Drums L -12.5 (was off)\n', out)
        self.assertNotIn("in the file only", out)
        self.assertEqual(held, ["ON", "-12.5"])


class SourceTest(ReportCase):
    """A channel put on a user-in slot that blue alone has on another input."""

    def test_a_row_brings_the_input_the_slot_has_on_the_desk(self):
        self.plan(accept=["*"], **INPUT)
        said = self.said("plan.json", *ONTO_9)
        self.assertIn('  row 5 "Blue input" brings 1\n    ch 20 Gtr 1   source Local input 9 (was AES50-A input 4)\n'
                      "  in the file only: 1 line no row of blue carries\n"
                      "    routing   user-in slot 9 AES50-A input 22 (was Local input 9)\n", said)

    def test_with_no_row_for_it_it_is_told_as_the_file_has_it(self):
        self.plan(accept=["*"])
        said = self.said("plan.json", *ONTO_9)
        self.assertIn("  in the file only: 2 lines no row of blue carries\n"
                      "    ch 20 Gtr 1   source AES50-A input 22 (was AES50-A input 4)\n"
                      "    routing       user-in slot 9 AES50-A input 22 (was Local input 9)\n", said)

    def test_a_line_the_base_gets_too_is_the_input_it_has_there(self):
        own, source = blue(), red()
        set_user_in(own, 9, "aes50-a 22")
        source.get("/ch/20/config").set_arg(3, "9")
        self.plan({"blue": own, "red": source}, accept=["*"])
        said = self.said("plan.json", "--from", "red", "--path", "/ch/20/config")
        self.assertEqual(said.count('  row 1 "House" brings 1, with the whole desk\n'
                                    "    ch 20 Gtr 1   source Local input 9 (was AES50-A input 4)\n"), 2, said)

    def test_the_input_by_another_slot_is_on_the_desk(self):
        own = blue()
        set_user_in(own, 12, "aux 2")
        set_user_in(own, 13, "local 12")
        self.plan({"blue": own}, accept=["*"])
        self.assertIn('  row 1 "House" brings 1, with the whole desk\n'
                      "    ch 12 OH R   source Local input 12 (was Aux In 2)\n",
                      self.said("plan.json", "--edit", "set-input 12 'local 12'", "--to", "blue"))

    def test_a_bands_lines_go_by_its_own_names(self):
        source = red()
        rename_strip(source, 6, "Pad")
        self.plan({"red": source})
        self.assertIn("    ch 06 Pad   fader -9.0 (was -4.6)\n",
                      self.said("plan.json", "--edit", "set-fader 6 -9", "--to", "red"))


class LandsTest(ChangeCase):
    def test_an_effects_settings_by_the_effect_the_desk_then_has(self):
        """Slot 3's settings made the base's, in a band with that effect there and in one with a hall."""
        cues = [*PLAN["cues"], {"name": "Blue hall", "from": "blue", "filter": ["FX 3"]}]
        bands = {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue hall"]}}
        for case, kind, rows, where in (("the base's", None, {}, "base"), ("the band's own", "HALL", {}, "nowhere"),
                                        ("the band's own, by its row", "HALL", {"cues": cues, "bands": bands}, 5)):
            source = blue()
            source.get("/fx/3").set_arg(0, kind or source.get("/fx/3").args[0])
            source.get("/fx/3/par").set_arg(0, "99")
            with self.subTest(case):
                got = self.changed(self.plan({"blue": source}, accept=["*"], **rows), ["blue"],
                                   lambda sc: sc.get("/fx/3/par").take(base().get("/fx/3/par")))
                self.assertEqual(self.lands(got, "blue"), {where: ["/fx/3/par"]})

    def test_a_head_amp_goes_by_the_channel_that_reads_it_once_changed(self):
        six = blue().get("/ch/06/config").args[3]
        plan = self.plan(accept=["*"], protect=[{"filter": ["Preamp HA"], "strips": ["ch20"]}])
        got = self.changed(plan, ["blue"], lambda sc: sc.get("/ch/20/config").set_arg(3, six),
                           lambda sc: sc.get("/headamp/005").set_arg(0, "+33.0"))
        self.assertEqual(self.lands(got, "blue"), {"own": ["/headamp/005"], "nowhere": ["/ch/20/config"]})

    def test_a_row_carries_a_head_amp_by_the_channel_that_reads_it_once_changed(self):
        self.assertNotIn(82, [channel_headamp_index(blue(), ch) for ch in range(1, 33)])
        got = self.changed(self.plan(), ["blue"], lambda sc: set_user_in(sc, 26, "aes50-b 3"),
                           lambda sc: sc.get("/ch/26/config").set_arg(3, "26"),
                           lambda sc: sc.get("/headamp/082").set_arg(0, "+33.0"))
        self.assertIn("/headamp/082", self.lands(got, "blue")["nowhere"])
        self.assertNotIn("/headamp/082", got.targets[0].lands.carrier.beyond)

    def test_the_row_offered_has_both_sides_of_a_pair_the_base_links(self):
        house = base()
        linking("/config/chlink", 1, "ON")(house)
        got = self.changed(self.plan({"base": house}), ["blue"], lambda sc: set_fader(sc, 3, -9.0))
        self.assertEqual(self.lands(got, "blue"), {"nowhere": ["/ch/03/mix/fader"]})
        self.assertEqual(got.targets[0].lands.carrier.header.channels, 0b1100)

    def test_a_line_added_or_cut_short_before_what_moved(self):
        path, cut, raised = "/ch/01/eq/1", base(), blue()
        set_eq_band(raised, 1, 1, gain=2.0)
        cut.lines[cut.lines.index(cut.get(path))] = Line.parse(cut.get(path).raw.rsplit(" ", 2)[0])
        for name, scenes in (("a value the desk has not, on a new line", {"blue": without(blue(), path)}),
                             ("the desk's line ends before it", {"base": Scene(cut.lines)})):
            with self.subTest(name):
                got = change(self.night(self.plan(scenes)), ["blue"], lambda key, source: (raised, []))
                self.assertEqual(self.lands(got, "blue"), {"nowhere": [path]})

    def test_a_value_moved_within_one_step_of_another_than_the_desks(self):
        source = red()
        set_eq_band(source, 5, 2, gain=1.0)
        got = self.changed(self.plan({"red": source}), ["red"], lambda sc: sc.get("/ch/05/eq/2").set_arg(2, "+1.10"))
        self.assertEqual(self.lands(got, "red"), {"nowhere": ["/ch/05/eq/2"]})


if __name__ == "__main__":
    unittest.main()
