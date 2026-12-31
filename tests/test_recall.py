"""A fired snippet slot put into a state: its lines land, nothing else moves, and a line with no
place in the state is refused whole. The form every comparison is made in."""

import os
import unittest

from x32scene import Scene
from x32scene.services.diff import Change, diff
from x32scene.services.recall import apply_snippet, as_written, differs, same
from x32scene.services.snippet_filter import filtered_snippet, header_from_names

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
HEADER = '#4.0# "small" "" %000000000 1'
SMALL = "\n".join([HEADER,
                   "/config/chlink OFF ON",
                   "/config/routing/IN UIN1-8 UIN9-16 A1-8 UIN25-32 AUX1-4",
                   '/ch/01/config "Kick In" 2 YEi 1',
                   "/ch/01/mix ON  -4.8 ON +0 OFF   -oo",
                   "/ch/01/mix/01 ON  -7.9 +0 PRE 0",
                   "/ch/01/mix/02 ON  -7.9",
                   "/main/st/mix ON   -oo +0",
                   "/main/m/mix ON   0.0",
                   "/dca/1 ON   0.0"]) + "\n"
FILTERS = {
    "sends": (["Send 9-12", "Config"], ["ch3-20", "bus5-6"]),
    "levels": (["Fader, Pan", "Mute", "Send M/C, LR"], ["ch", "auxin", "bus", "main/st", "dca"]),
    "processing": (["Preamp HA", "EQ", "Gate & Comp"], ["ch1-16", "bus1-4"]),
    "patch": (["Routing", "Out Patch", "User In", "User Out"], []),
    "everything": (["strip", "FX 1", "FX 8", "Monitor", "Talkback", "Routing", "Out Patch"],
                   ["ch", "auxin", "fxrtn", "bus", "mtx", "main/st", "main/m", "dca"]),
}


def fixture(name: str) -> Scene:
    return Scene.load(os.path.join(FIX, name))


def snippet(*lines: str) -> Scene:
    return Scene.parse("\n".join(['#4.0# "row" 0 0 0 0 1', *lines]) + "\n")


class ApplySnippetTest(unittest.TestCase):
    def test_a_slice_moves_the_lines_it_holds_and_no_other(self):
        source = fixture("example-alt.scn")
        for name, (cats, strips) in FILTERS.items():
            for state in (fixture("example.scn"), fixture("example-alt.scn")):
                with self.subTest(filter=name, state=state.name):
                    row = filtered_snippet(source, header_from_names(name, cats, strips)).scene
                    before, held = as_written(state), as_written(row)
                    moved = apply_snippet(state, row)
                    after = as_written(state)
                    self.assertEqual({p: after[p] for p in held}, held)
                    self.assertEqual({p: v for p, v in after.items() if p not in held},
                                     {p: v for p, v in before.items() if p not in held})
                    self.assertEqual(moved, [p for p in held if before[p] != after[p]])
                    self.assertEqual(bool(moved), state.name != source.name)
                    self.assertEqual(Scene.parse(state.dump()).dump(), state.dump())

    def test_a_row_carrying_whole_strips_leaves_their_lines_as_the_source_spells_them(self):
        state, source = fixture("example.scn"), fixture("example-alt.scn")
        header = header_from_names("strips", ["strip"], ["ch17-22", "bus3"])
        apply_snippet(state, filtered_snippet(source, header).scene)
        for ln in source.lines:
            if ln.path.startswith(("/ch/17/", "/ch/22/", "/bus/03/")) and "automix" not in ln.path:
                self.assertEqual(state.get(ln.path).raw, ln.raw)

    def test_each_kind_of_line_lands_in_its_field(self):
        state = Scene.parse(SMALL)
        moved = apply_snippet(state, snippet(
            '/ch/01/config "Kick Out" 2 YEi 1', "/ch/01/mix/fader -12.0", "/ch/01/mix/on ON",
            "/ch/01/mix/mlevel  -9.0", "/ch/01/mix/02 OFF  -7.9", "/main/st/mix/pan -3",
            "/main/m/mix/fader  -1.5", "/dca/1/on OFF", "/config/routing/IN/17-24 AN17-24"))
        self.assertEqual(moved, ["/ch/01/config", "/ch/01/mix/fader", "/ch/01/mix/mlevel",
                                 "/ch/01/mix/02", "/main/st/mix/pan", "/main/m/mix/fader",
                                 "/dca/1/on", "/config/routing/IN/17-24"])
        self.assertEqual([c.after for c in diff(Scene.parse(SMALL), state)],
                         ['/ch/01/config "Kick Out" 2 YEi 1',
                          "/ch/01/mix ON -12.0 ON +0 OFF  -9.0",
                          "/ch/01/mix/02 OFF  -7.9",
                          "/config/routing/IN UIN1-8 UIN9-16 AN17-24 UIN25-32 AUX1-4",
                          "/dca/1 OFF   0.0",
                          "/main/m/mix ON  -1.5",
                          "/main/st/mix ON   -oo -3"])

    def test_the_header_stays_the_states_own(self):
        state = Scene.parse(SMALL)
        apply_snippet(state, snippet("/dca/1/on OFF"))
        self.assertEqual(state.lines[0].raw, HEADER)

    def test_a_line_with_no_place_is_refused_and_nothing_moves(self):
        for line, said in {
                "/ch/02/mix/fader  -1.0": "/ch/02/mix/fader",
                "/ch/02/mix/01 ON  -1.0 +0 PRE 0": "/ch/02/mix/01",
                "/headamp/000 +10.0 OFF": "/headamp/000",
                "/dca/2/on OFF": "/dca/2/on",
                "/config/routing/OUT/1-4 OUT1-4": "/config/routing/OUT/1-4",
                "/main/m/mix/pan +0": "/main/m/mix/pan",
                "/ch/01/mix/fader": "/ch/01/mix/fader",
                "/ch/01/mix/fader  -1.0 ON": "/ch/01/mix/fader"}.items():
            with self.subTest(line=line):
                state = Scene.parse(SMALL)
                with self.assertRaisesRegex(ValueError, said):
                    apply_snippet(state, snippet("/dca/1/on OFF", "/ch/01/mix/02 OFF  -7.9", line))
                self.assertEqual(state.dump(), SMALL)

    def test_a_field_the_states_line_is_too_short_for_is_refused(self):
        text = SMALL.replace("/main/st/mix ON   -oo +0", "/main/st/mix ON   -oo")
        state = Scene.parse(text)
        with self.assertRaisesRegex(ValueError, "/main/st/mix/pan"):
            apply_snippet(state, snippet("/dca/1/on OFF", "/main/st/mix/pan -3"))
        self.assertEqual(state.dump(), text)


class AsWrittenTest(unittest.TestCase):
    def test_a_scene_reads_in_the_form_a_snippet_writes(self):
        self.assertEqual(as_written(Scene.parse(SMALL)), {
            "/config/chlink": ["OFF", "ON"],
            "/config/routing/IN/1-8": ["UIN1-8"], "/config/routing/IN/9-16": ["UIN9-16"],
            "/config/routing/IN/17-24": ["A1-8"], "/config/routing/IN/25-32": ["UIN25-32"],
            "/config/routing/IN/AUX": ["AUX1-4"],
            "/ch/01/config": ['"Kick In"', "2", "YEi", "1"],
            "/ch/01/mix/fader": ["-4.8"], "/ch/01/mix/pan": ["+0"], "/ch/01/mix/on": ["ON"],
            "/ch/01/mix/st": ["ON"], "/ch/01/mix/mono": ["OFF"], "/ch/01/mix/mlevel": ["-oo"],
            "/ch/01/mix/01": ["ON", "-7.9", "+0", "PRE", "0"], "/ch/01/mix/02": ["ON", "-7.9"],
            "/main/st/mix/fader": ["-oo"], "/main/st/mix/pan": ["+0"], "/main/st/mix/on": ["ON"],
            "/main/m/mix/fader": ["0.0"], "/main/m/mix/on": ["ON"],
            "/dca/1/fader": ["0.0"], "/dca/1/on": ["ON"]})

    def test_a_snippet_reads_as_its_own_body(self):
        row = snippet("/ch/01/mix/fader -12.0", "/ch/01/mix/02 OFF  -7.9")
        self.assertEqual(as_written(row), {"/ch/01/mix/fader": ["-12.0"],
                                           "/ch/01/mix/02": ["OFF", "-7.9"]})


class SameTest(unittest.TestCase):
    def test_two_values_the_desk_keeps_as_one(self):
        def band(gain: str) -> list[str]:
            return ["PEQ", "124.7", gain, "2.0"]
        for a, b, want in (("+1.10", "+1.10", True), ("+1.10", "+1.00", True),
                           ("+1.00", "+1.10", True), ("+0.95", "+1.10", True),
                           ("+1.10", "+1.25", False)):
            with self.subTest(a=a, b=b):
                self.assertIs(same("/ch/01/eq/1", band(a), band(b)), want)
        self.assertFalse(same("/ch/01/mix/02", ["ON", "-7.9"], ["ON"]))


class DiffersTest(unittest.TestCase):
    EQ = "/ch/01/eq/1 PEQ 124.7 {} 2.0"

    def desk(self, *lines: str) -> Scene:
        return Scene.parse("\n".join(['#4.0# "desk" "" %000000000 1', *lines]) + "\n")

    def test_a_value_on_the_desks_nearest_step_is_no_difference(self):
        want = self.desk(self.EQ.format("+1.10"))
        self.assertEqual(differs(want, self.desk(self.EQ.format("+1.10"))), [])
        self.assertEqual(differs(want, self.desk(self.EQ.format("+1.00"))), [])

    def test_a_fader_and_an_odd_pan_on_their_steps_are_no_difference(self):
        want = self.desk("/ch/01/mix ON -33.0 ON +33 OFF -7.9", "/ch/01/mix/01 ON -7.9 -7 PRE 0", "/dca/1 ON -33.0")
        for pan, sent in (("+32", "-6"), ("+34", "-8")):
            desk = self.desk(f"/ch/01/mix ON -32.9 ON {pan} OFF -8.0", f"/ch/01/mix/01 ON -8.0 {sent} PRE 0", "/dca/1 ON -32.9")
            self.assertEqual(differs(want, desk), [])
        moved = self.desk("/ch/01/mix ON -32.9 ON +36 OFF -8.0", "/ch/01/mix/01 ON -8.0 -4 PRE 0", "/dca/1 ON -32.7")
        self.assertEqual([c.path for c in differs(want, moved)], ["/ch/01/mix/pan", "/ch/01/mix/01", "/dca/1/fader"])

    def test_two_values_the_desk_can_keep_as_one_are_the_same(self):
        for path, a, b, one in (("/ch/01/mix/pan", "+33", "+32", True), ("/ch/01/mix/pan", "+34", "+33", True),
                                ("/ch/01/mix/pan", "+32", "+34", False), ("/ch/01/mix/pan", "+31", "+35", False),
                                ("/ch/01/mix/pan", "+31", "+33", True), ("/ch/01/mix/fader", "-33.0", "-32.9", True),
                                ("/ch/01/mix/fader", "-90", "-oo", True), ("/ch/01/mix/on", "ON", "OFF", False)):
            with self.subTest(path=path, a=a, b=b):
                self.assertEqual((same(path, [a], [b]), same(path, [b], [a])), (one, one))
        self.assertFalse(same("/ch/01/mix/01", ["ON", "-8.0"], ["ON", "-8.0", "+0"]))

    def test_another_value_is_a_difference_wanted_first(self):
        want, desk = self.EQ.format("+1.10"), self.EQ.format("+1.25")
        self.assertEqual(differs(self.desk(want), self.desk(desk)),
                         [Change("/ch/01/eq/1", want, desk)])

    def test_a_combined_line_differs_field_by_field(self):
        want = self.desk("/ch/01/mix ON  -4.8 ON +0 OFF   -oo", "/dca/1 ON   0.0")
        desk = self.desk("/ch/01/mix OFF  -4.8 ON +0 OFF   -oo", "/dca/1 ON  -0.5")
        self.assertEqual(differs(want, desk),
                         [Change("/ch/01/mix/on", "/ch/01/mix/on ON", "/ch/01/mix/on OFF"),
                          Change("/dca/1/fader", "/dca/1/fader   0.0", "/dca/1/fader  -0.5")])

    def test_a_line_the_desk_did_not_give_is_a_difference(self):
        self.assertEqual(differs(self.desk("/headamp/003 +10.0 OFF"), self.desk()),
                         [Change("/headamp/003", "/headamp/003 +10.0 OFF", None)])

    def test_names_spacing_and_lines_the_desk_has_besides_are_none(self):
        want = self.desk("/ch/01/mix/02 ON  -7.9")
        desk = Scene.parse('#4.0# "other" "" %000000000 1\n/ch/01/mix/02 ON -7.9\n/dca/1 ON 0.0\n')
        self.assertEqual(differs(want, desk), [])


if __name__ == "__main__":
    unittest.main()
