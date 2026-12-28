"""Where a line changed in the scenes behind a night lands, and what the change adds to what stops a
build (``orchestrators/show_change.py``)."""

import unittest

from tests.night_bands import PLAN, base, blue, red
from tests.show_edit_case import ShowEditCase
from x32scene import Scene
from x32scene.model import Line
from x32scene.orchestrators.show_change import Edited, change, keys
from x32scene.orchestrators.show_night import pull_path
from x32scene.services.channelfx import set_eq_band
from x32scene.services.iem import set_iem_send, set_send_tap
from x32scene.services.routing import channel_headamp_index
from x32scene.services.transforms import rename_strip, set_fader, set_mute, set_scribble

SHARED = {**PLAN["bands"], "red": {"scene": "red.scn", "recall": ["Red strips", "Blue sends"]}}


def linking(line: str, pair: int, state: str):
    return lambda sc: sc.get(line).set_arg(pair, state)


def without(scene: Scene, path: str) -> Scene:
    return Scene([line for line in scene.lines if line.path != path], scene.trailing_newline)


def paths(changes) -> list[str]:
    return [c.path for c in changes]


class ChangeCase(ShowEditCase):
    def changed(self, plan: str, to: list[str], *edits) -> Edited:
        """``edits`` made on the scene of each of ``to``."""
        def step(key, source):
            for one in edits:
                one(source.scene)
            return source.scene, [key]
        return change(self.night(plan), to, step)

    def linked(self) -> Scene:
        sc = base()
        linking("/config/chlink", 4, "ON")(sc)
        return sc

    def lands(self, edited: Edited, key: str) -> dict:
        """What brings each line to the desk: a row by number, or the name of its case."""
        lands = next(t for t in edited.targets if t.key == key).lands
        return {row.number: paths(changes) for row, changes in lands.rows.items()} | {
            f"not {row.number}": paths(changes) for row, changes in lands.others.items()} | {
            case: paths(changes) for case in ("base", "own", "nowhere") if (changes := getattr(lands, case))}


class LandsTest(ChangeCase):
    def test_a_bands_own_row_and_the_base(self):
        got = self.changed(self.plan(), ["base", "blue", "red"], lambda sc: set_eq_band(sc, 9, 2, gain=1.0),
                           lambda sc: set_fader(sc, 6, -9.0))
        self.assertEqual({key: self.lands(got, key) for key in keys(got.before)}, {
            "base": {"base": ["/ch/06/mix/fader", "/ch/09/eq/2"]},
            "blue": {3: ["/ch/09/eq/2"], "base": ["/ch/06/mix/fader"]},
            "red": {4: ["/ch/09/eq/2"], "base": ["/ch/06/mix/fader"]}})

    def test_a_line_no_row_writes_and_the_base_does_not_get(self):
        got = self.changed(self.plan(), ["blue"], lambda sc: set_fader(sc, 6, -9.0),
                           lambda sc: set_iem_send(sc, 1, 9, level_db=-12.0))
        self.assertEqual(self.lands(got, "blue"), {"nowhere": ["/ch/01/mix/09", "/ch/06/mix/fader"]})
        header = got.targets[0].lands.carrier.header
        self.assertEqual(sorted(got.targets[0].lands.carrier.lines)[:1], ["/ch/01/mix/09"])
        self.assertEqual(header.channels, 1 << 0 | 1 << 5)

    def test_the_bases_value_given_to_a_band_that_had_another_is_row_1s(self):
        scenes = {"red": self.red_rack_down()}
        got = self.changed(self.plan(scenes), ["red"], lambda sc: sc.get("/ch/06/mix").take(base().get("/ch/06/mix")))
        self.assertEqual(self.lands(got, "red"), {"base": ["/ch/06/mix/fader"]})

    def test_a_value_the_desk_keeps_as_the_bases(self):
        """The base's 1.00 is where the desk keeps 1.10."""
        house = base()
        set_eq_band(house, 5, 2, gain=1.0)
        got = self.changed(self.plan({"base": house}), ["red"], lambda sc: sc.get("/ch/05/eq/2").set_arg(2, "+1.10"))
        self.assertEqual(self.lands(got, "red")["base"], ["/ch/05/eq/2"])

    def red_rack_down(self) -> Scene:
        sc = red()
        set_fader(sc, 6, -20.0)
        return sc

    def test_a_protected_line(self):
        plan = self.plan(protect=[{"filter": ["EQ"], "strips": ["ch1"]}])
        alone = self.changed(plan, ["blue"], lambda sc: set_eq_band(sc, 1, 1, gain=2.0))
        self.assertEqual(self.lands(alone, "blue"), {"own": ["/ch/01/eq/1"]})
        with_base = self.changed(plan, ["base", "blue"], lambda sc: set_eq_band(sc, 1, 1, gain=2.0))
        self.assertEqual(self.lands(with_base, "blue"), {"base": ["/ch/01/eq/1"]})

    def test_a_protected_head_amp_is_the_one_the_bands_own_channel_reads(self):
        source = blue()
        source.get("/ch/20/config").set_arg(3, source.get("/ch/06/config").args[3])
        plan = self.plan({"blue": source}, accept=["*"], protect=[{"filter": ["Preamp HA"], "strips": ["ch20"]}])
        self.assertNotEqual(channel_headamp_index(base(), 20), 5)
        got = self.changed(plan, ["blue"], lambda sc: sc.get("/headamp/005").set_arg(0, "+33.0"))
        self.assertEqual(self.lands(got, "blue"), {"own": ["/headamp/005"]})

    def test_a_row_that_would_carry_a_protected_line_too(self):
        plan = self.plan(protect=[{"filter": ["Mute"], "strips": ["ch1"]}])
        got = self.changed(plan, ["blue"], lambda sc: set_eq_band(sc, 1, 1, gain=2.0), lambda sc: set_mute(sc, 3))
        self.assertEqual(self.lands(got, "blue"), {"nowhere": ["/ch/01/eq/1", "/ch/03/mix/on"]})
        self.assertEqual(got.targets[0].lands.carrier.protected, ["/ch/01/mix/on"])

    def test_a_row_cut_from_another_band(self):
        plan = self.plan(accept=["*"], bands=SHARED)
        def send(sc):
            set_iem_send(sc, 6, 1, level_db=-17.0)
        alone = self.changed(plan, ["red"], send)
        self.assertEqual(self.lands(alone, "red"), {"not 2": ["/ch/06/mix/01"]})
        both = self.changed(plan, ["blue", "red"], send)
        self.assertEqual([self.lands(both, key) for key in ("blue", "red")], [{2: ["/ch/06/mix/01"]}] * 2)

    def test_a_value_the_desk_gets_beside_others_the_band_alone_has(self):
        """Red's own name, frequency and level stay in its file; what the change set need not."""
        source = red()
        rename_strip(source, 6, "Pad")
        set_eq_band(source, 1, 1, freq=90.0)
        set_iem_send(source, 6, 1, level_db=-20.0)
        plan = self.plan({"red": source}, accept=["*"], bands=SHARED, protect=[{"filter": ["EQ"], "strips": ["ch1"]}])
        edits = (lambda sc: set_scribble(sc, 6, colour="RD"), lambda sc: set_eq_band(sc, 1, 1, gain=2.0),
                 lambda sc: set_send_tap(sc, 6, 1, "POST"))
        everywhere = self.changed(plan, ["base", "blue", "red"], *edits)
        self.assertEqual(self.lands(everywhere, "red"), {2: ["/ch/06/mix/01"], "base": ["/ch/01/eq/1", "/ch/06/config"]})
        alone = self.changed(plan, ["red"], *edits)
        self.assertEqual(self.lands(alone, "red"), {"not 2": ["/ch/06/mix/01"], "own": ["/ch/01/eq/1"],
                                                    "nowhere": ["/ch/06/config"]})

    def test_a_line_of_two_new_values_the_desk_gets_one_of(self):
        source, gain = red(), float(base().get("/ch/05/eq/2").args[2])
        set_eq_band(source, 5, 2, gain=gain + 3)
        got = self.changed(self.plan({"red": source}), ["red"], lambda sc: set_eq_band(sc, 5, 2, gain=gain, freq=90.0))
        self.assertEqual(self.lands(got, "red"), {"nowhere": ["/ch/05/eq/2"]})

    def test_a_line_that_is_missing_or_cut_short_somewhere(self):
        path, cut, raised = "/ch/01/eq/1", base(), blue()
        set_eq_band(raised, 1, 1, gain=2.0)
        cut.lines[cut.lines.index(cut.get(path))] = Line.parse(cut.get(path).raw.rsplit(" ", 1)[0])
        for scenes, made, where in (
                ({"base": without(base(), path)}, raised, "nowhere"),
                ({"base": Scene(cut.lines)}, raised, "nowhere"),
                ({}, without(blue(), path), "nowhere"),
                ({"blue": without(blue(), path)}, blue(), "base")):
            got = change(self.night(self.plan(scenes)), ["blue"], lambda key, source, made=made: (made, []))
            self.assertEqual(self.lands(got, "blue"), {where: [path]})

    def test_a_protected_line_another_bands_row_writes_is_told_as_that_rows(self):
        plan = self.plan(accept=["*"], bands=SHARED, protect=[{"filter": ["Send 1-8"], "strips": ["ch6"]}])
        got = self.changed(plan, ["red"], lambda sc: set_iem_send(sc, 6, 1, level_db=-17.0))
        self.assertEqual(self.lands(got, "red"), {"not 2": ["/ch/06/mix/01"]})

    def test_the_last_of_two_rows_that_write_a_line(self):
        cues = [*PLAN["cues"], {"name": "Blue again", "from": "blue", "filter": ["EQ"], "strips": ["ch9"]}]
        bands = {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue again", "Blue strip", "Blue sends"]}}
        got = self.changed(self.plan(cues=cues, bands=bands), ["blue"], lambda sc: set_eq_band(sc, 9, 2, gain=1.0))
        self.assertEqual(self.lands(got, "blue"), {3: ["/ch/09/eq/2"]})

    def test_a_line_no_snippet_carries(self):
        got = self.changed(self.plan(), ["blue"], linking("/config/buslink", 0, "OFF"))
        self.assertEqual(self.lands(got, "blue"), {"nowhere": ["/config/buslink"]})
        self.assertEqual(got.targets[0].lands.carrier.beyond, ["/config/buslink"])

    def test_a_band_no_cue_is_cut_from(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Red strips"]},
                 "red": {"scene": "red.scn", "recall": ["Red strips"]},
                 "guest": {"scene": "blue.scn", "recall": ["Blue strip"]}}
        got = self.changed(self.plan(accept=["*"], bands=bands), ["guest"], lambda sc: set_eq_band(sc, 9, 2, gain=1.0),
                           lambda sc: set_fader(sc, 6, -9.0))
        self.assertEqual(self.lands(got, "guest"), {"not 3": ["/ch/09/eq/2"], "nowhere": ["/ch/06/mix/fader"]})


class AddedTest(ChangeCase):
    """What stops a build, told apart by whether it was there before."""

    def test_a_line_a_band_leaves(self):
        got = self.changed(self.plan(settled=False), ["red"], lambda sc: set_mute(sc, 9))
        self.assertEqual({pair: sorted(left.lines) for pair, left in got.added.left.items() if left.lines},
                         {("red", "blue"): ["/ch/09/mix/on"]})
        self.assertEqual({pair: sorted(left.lines) for pair, left in got.unsettled.left.items() if left.lines},
                         {("blue", "red"): ["/ch/05/mix/03", "/ch/05/mix/04", "/ch/09/mix/fader", "/headamp/008"],
                          ("red", "blue"): ["/ch/02/mix/on", "/ch/10/eq/3"]})
        self.assertEqual(got.added.left["red", "blue"].carrier.lines, ["/ch/09/mix/on"])
        self.assertTrue(got.leaves)

    def test_a_line_left_before_at_another_value_is_not_new(self):
        got = self.changed(self.plan(settled=False), ["red"], lambda sc: set_eq_band(sc, 10, 3, gain=5.0))
        self.assertEqual((got.added.blocking, got.leaves), ([], False))
        self.assertEqual(len(got.unsettled.blocking), 2)

    def test_settling_one_finding_leaves_the_other(self):
        got = self.changed(self.plan(settled=False), ["red"], lambda sc: set_mute(sc, 2, False),
                           lambda sc: set_eq_band(sc, 10, 3, gain=3.25))
        self.assertEqual(got.added.blocking, [])
        self.assertEqual(got.unsettled.blocking, ["blue leaves lines in 1 band that nobody has accepted"])
        self.assertTrue(got.leaves)

    def test_a_pair_a_row_splits(self):
        plan = self.plan()
        self.assertEqual(self.night(plan).pairs, [])
        got = self.changed(plan, ["base"], linking("/config/chlink", 4, "ON"))
        self.assertEqual([(p.row.number, p.strip) for p in got.added.pairs], [(3, "/ch/09"), (4, "/ch/09")])
        again = self.changed(self.plan({"base": self.linked()}), ["base"], lambda sc: set_fader(sc, 6, -9.0))
        self.assertEqual((again.added.pairs, len(again.unsettled.pairs)), ([], 2))

    def test_a_protected_line_a_row_carries(self):
        """A channel moved onto the input another one's row carries the gain of."""
        plan = self.plan(accept=["*"], protect=[{"filter": ["Preamp HA"], "strips": ["ch20"]}])
        self.assertEqual(self.night(plan).protected, [])
        source = blue().get("/ch/09/config").args[3]
        got = self.changed(plan, ["blue"], lambda sc: sc.get("/ch/20/config").set_arg(3, source))
        self.assertEqual([(row.number, lines) for row, lines in got.added.protected], [(3, ["/headamp/008"])])
        self.assertEqual(got.unsettled.protected, [])


class SameElsewhereTest(ChangeCase):
    """What the change adds, where the same line, strip or row was in the way in another place."""

    def test_a_line_another_band_left_before(self):
        cues = [*PLAN["cues"], {"name": "Guest mute", "from": "guest", "filter": ["Mute"], "strips": ["ch2"]}]
        bands = {**PLAN["bands"], "guest": {"scene": "guest.scn", "recall": ["Guest mute"]}}
        got = self.changed(self.plan({"guest": base()}, settled=False, cues=cues, bands=bands), ["guest"],
                           lambda sc: set_mute(sc, 2))
        self.assertEqual({pair: list(left.lines) for pair, left in got.added.left.items() if left.lines},
                         {("guest", "blue"): ["/ch/02/mix/on"]})
        self.assertIn("/ch/02/mix/on", got.unsettled.left["red", "blue"].lines)

    def test_a_protected_line_another_row_carried_before(self):
        cues = [*PLAN["cues"], {"name": "Red gain", "from": "red", "filter": ["Preamp HA"], "strips": ["ch9"]}]
        bands = {**PLAN["bands"], "red": {"scene": "red.scn", "recall": ["Red strips", "Red gain"]}}
        source, input_9 = red(), red().get("/ch/09/config").args[3]
        source.get("/ch/20/config").set_arg(3, input_9)
        plan = self.plan({"red": source}, accept=["*"], cues=cues, bands=bands,
                         protect=[{"filter": ["Preamp HA"], "strips": ["ch20"]}])
        got = self.changed(plan, ["blue"], lambda sc: sc.get("/ch/20/config").set_arg(3, input_9))
        self.assertEqual([[(row.name, lines) for row, lines in night.protected] for night in (got.added, got.unsettled)],
                         [[("Blue strip", ["/headamp/008"])], [("Red gain", ["/headamp/008"])]])

    def test_a_protected_line_of_a_row_that_carried_another_before(self):
        plan = self.plan(accept=["*"], protect=[{"filter": ["Preamp HA"], "strips": ["ch20"]},
                                                {"filter": ["EQ"], "strips": ["ch9"]}])
        source = blue().get("/ch/09/config").args[3]
        got = self.changed(plan, ["blue"], lambda sc: sc.get("/ch/20/config").set_arg(3, source))
        self.assertEqual([(row.name, lines) for row, lines in got.added.protected], [("Blue strip", ["/headamp/008"])])
        self.assertEqual([row.name for row, _ in got.unsettled.protected], ["Blue strip", "Red strips"])

    def test_a_pair_of_a_row_that_split_another_before(self):
        plan = self.plan({"base": self.linked()}, accept=["*"])
        got = self.changed(plan, ["base"], linking("/config/chlink", 0, "ON"))
        self.assertEqual([[(p.row.number, p.strip) for p in night.pairs] for night in (got.added, got.unsettled)],
                         [[(4, "/ch/02")], [(3, "/ch/09"), (4, "/ch/09")]])

    def test_a_pair_another_row_split_before(self):
        source = red()
        for line in source.find("/ch/09/"):
            source.get(line.path.replace("/ch/09", "/ch/10")).set_fields(line.padded_fields())
        plan = self.plan({"base": self.linked(), "red": source}, accept=["*"])
        got = self.changed(plan, ["red"], lambda sc: set_eq_band(sc, 9, 2, gain=1.0))
        self.assertEqual([[(p.row.number, p.strip) for p in night.pairs] for night in (got.added, got.unsettled)],
                         [[(4, "/ch/09")], [(3, "/ch/09")]])


class NightTest(ChangeCase):
    def test_it_is_the_night_the_next_command_builds(self):
        """The second change is made on a night that has pulls."""
        plan, pulls = self.plan(), self.dir / "pulls"
        pulls.mkdir()
        for gain in (1.0, 2.0):
            got = self.changed(plan, ["base", "red"], lambda sc, gain=gain: set_eq_band(sc, 9, 2, gain=gain))
            for target in got.targets:
                target.scene.save(str(pull_path(pulls, target.key)))
            night = self.night(plan)
            self.assertEqual({key: night.bands[key].source.pulled for key in night.bands}, {"blue": False, "red": True})
            self.assertEqual(got.after.files(), night.files())

    def test_a_scene_no_line_of_which_changes(self):
        got = self.changed(self.plan(), ["blue"], lambda sc: set_eq_band(sc, 9, 2, gain=4.0))
        self.assertEqual((got.targets[0].changed, got.targets[0].changes, got.leaves), (False, [], False))

    def test_a_night_that_cannot_be_built_names_the_scene_it_was_made_on(self):
        def without(sc):
            sc.lines.append(type(sc.lines[1]).parse("/nowhere 1"))
        with self.assertRaises(ValueError) as cm:
            self.changed(self.plan(), ["blue"], without)
        self.assertRegex(str(cm.exception), rf"^with the change made, blue's scene {self.dir}/blue\.scn: .*/nowhere")

    def test_nothing_is_left_behind(self):
        before = self.held()
        self.changed(self.plan(), ["base", "blue", "red"], lambda sc: set_fader(sc, 6, -9.0))
        self.assertEqual({p.name for p in self.held()} - {p.name for p in before},
                         {"plan.json", "base.scn", "blue.scn", "red.scn"})


if __name__ == "__main__":
    unittest.main()
