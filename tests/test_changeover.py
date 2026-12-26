"""What a changeover between bands leaves on the desk, worked out from their rows."""

import random
import unittest
from fnmatch import fnmatchcase

from tests.night_bands import alt, base, blue, red
from x32scene import Scene
from x32scene.services.changeover import (accept_patterns, carrier, cut, leaves, moved,
                                          not_carried, protected, reference, split_pairs, writes)
from x32scene.services.diff import Change
from x32scene.services.recall import apply_snippet, as_written
from x32scene.services.routing_edit import set_input
from x32scene.services.snippet_filter import header_from_names


def without(scene: Scene, path: str) -> Scene:
    return Scene([ln for ln in scene.lines if ln.path != path])


def row(number: int, name: str, filters: list[str], strips: list[str], band: str, source: Scene):
    return cut(base(), source, number=number, band=band,
               header=header_from_names(name, filters, strips))


def blue_rows(source: Scene | None = None) -> list:
    source = source or blue()
    return [row(3, "Blue strip", ["Preamp HA", "EQ", "Fader, Pan"], ["ch9"], "blue", source),
            row(2, "Blue sends", ["Send 1-8"], ["ch5-7"], "blue", source)]


def red_rows() -> list:
    return [row(4, "Red strips", ["EQ", "Mute"], ["ch2", "ch9-10"], "red", red())]


def alt_rows() -> list:
    return [row(5, "Alt mixes", ["Send 9-12", "Config"], ["ch1-20"], "alt", alt()),
            row(6, "Alt levels", ["Fader, Pan", "Mute"], ["ch", "bus"], "alt", alt())]


class CutTest(unittest.TestCase):
    def test_a_row_is_its_number_its_band_and_the_lines_its_filter_selects(self):
        sends = blue_rows()[1]
        self.assertEqual((sends.number, sends.name, sends.band), (2, "Blue sends", "blue"))
        self.assertEqual(list(sends.lines), [f"/ch/{c:02d}/mix/{m:02d}" for c in (5, 6, 7)
                                             for m in range(1, 9)])
        self.assertEqual(sends.lines["/ch/05/mix/03"].raw, blue().get("/ch/05/mix/03").raw)

    def test_a_filter_that_selects_nothing_is_refused(self):
        with self.assertRaisesRegex(ValueError, "cue 'None'.* no line of blue's scene"):
            row(2, "None", ["Send 1-8"], ["mtx1"], "blue", blue())

    def test_a_line_the_base_has_no_place_for_is_refused(self):
        short = without(base(), "/mtx/02/grp")
        with self.assertRaisesRegex(ValueError, "cue 'Groups'.*blue's scene has /mtx/02/grp"):
            cut(short, blue(), number=2, band="blue",
                header=header_from_names("Groups", ["Groups"], ["mtx", "ch1"]))
        cut(short, blue(), number=2, band="blue",
            header=header_from_names("Groups", ["Groups"], ["mtx1", "ch1"]))

    def test_a_channel_whose_head_amp_cannot_be_read_names_the_cue_and_band(self):
        source = Scene.parse(blue().dump().replace('/ch/30/config "Click" 1 WHi 30',
                                                   '/ch/30/config "Click" 1 WHi'))
        with self.assertRaisesRegex(ValueError, "cue 'Amps'.*blue's scene.*/ch/30/config"):
            row(2, "Amps", ["Preamp HA"], ["ch30"], "blue", source)


class ReferenceTest(unittest.TestCase):
    def test_a_band_ends_as_the_base_with_its_rows_lines_put_in(self):
        rows, held = blue_rows(), as_written(base())
        state = as_written(reference(base(), rows))
        own = as_written(blue())
        for path, value in held.items():
            self.assertEqual(state[path], own[path] if path in writes(rows) else value, path)

    def test_the_base_is_not_touched(self):
        scene = base()
        reference(scene, blue_rows())
        self.assertEqual(scene.dump(), base().dump())

    def test_a_line_two_rows_write_ends_as_the_later_one_has_it(self):
        first = row(2, "Loud", ["Send 1-8"], ["ch5"], "blue", blue())
        then = row(3, "Plain", ["Send 1-8"], ["ch5"], "red", red())
        for rows, last in (([first, then], then), ([then, first], first)):
            self.assertIs(writes(rows)["/ch/05/mix/03"], last)
            self.assertEqual(as_written(reference(base(), rows))["/ch/05/mix/03"],
                             last.lines["/ch/05/mix/03"].args)


class LeavesTest(unittest.TestCase):
    def test_a_line_one_band_writes_and_the_other_does_not_is_left(self):
        strip, sends = rows = blue_rows()
        self.assertEqual(leaves(base(), rows, red_rows()).lines,
                         {"/ch/09/mix/fader": strip, "/headamp/008": strip,
                          "/ch/05/mix/03": sends, "/ch/05/mix/04": sends})
        reds = red_rows()
        self.assertEqual(leaves(base(), reds, rows).lines,
                         {"/ch/02/mix/on": reds[0], "/ch/10/eq/3": reds[0]})

    def test_what_is_left_is_what_firing_one_band_after_the_other_shows(self):
        bands = {"blue": blue_rows(), "red": red_rows(), "alt": alt_rows()}
        for x, rows in bands.items():
            for c, into in bands.items():
                if x == c:
                    continue
                with self.subTest(left_by=x, into=c):
                    state = base()
                    for fired in [*rows, *into]:
                        apply_snippet(state, fired.slice.scene)
                    want = as_written(reference(base(), into))
                    off = {p for p, v in as_written(state).items() if v != want[p]}
                    self.assertEqual(set(leaves(base(), rows, into).lines), off)
                    self.assertTrue(off)

    def test_a_band_whose_last_row_puts_the_base_back_leaves_nothing_there(self):
        loud = row(2, "Loud", ["Send 1-8"], ["ch5"], "blue", blue())
        plain = row(3, "Plain", ["Send 1-8"], ["ch5"], "red", red())
        self.assertEqual(leaves(base(), [loud, plain], red_rows()).lines, {})
        self.assertEqual(leaves(base(), [plain, loud], red_rows()).lines,
                         {"/ch/05/mix/03": loud, "/ch/05/mix/04": loud})

    def test_a_value_that_is_the_bases_once_the_desk_steps_it_is_not_left(self):
        typed, pulled = "/ch/09/eq/2 PEQ 417.9 +1.10 0.9", "/ch/09/eq/2 PEQ 417.9 +1.00 0.9"
        start, source = base(), base()
        start.get("/ch/09/eq/2").set_args(typed.split()[1:])
        source.get("/ch/09/eq/2").set_args(pulled.split()[1:])
        rows = [row(2, "Pulled", ["EQ"], ["ch9"], "blue", source)]
        self.assertEqual(leaves(start, rows, []).lines, {})
        self.assertEqual(list(leaves(base(), rows, []).lines), ["/ch/09/eq/2"])

    def test_a_left_line_as_a_change_from_the_bases(self):
        got = leaves(base(), blue_rows(), red_rows())
        changes = moved(base(), got.lines)
        self.assertEqual([c.path for c in changes], list(got.lines))
        self.assertEqual((changes[0].before.split(), changes[0].after.split()),
                         (["/ch/09/mix/fader", "-1.0"], ["/ch/09/mix/fader", "-3.0"]))

    def test_an_accepted_line_is_set_aside(self):
        strip, sends = rows = blue_rows()
        got = leaves(base(), rows, red_rows(), accept=["/ch/05/mix/0[1-3]", "/headamp/*"])
        self.assertEqual(got.accepted, {"/ch/05/mix/03": sends, "/headamp/008": strip})
        self.assertEqual(got.lines, {"/ch/05/mix/04": sends, "/ch/09/mix/fader": strip})

    def test_an_accept_pattern_is_read_in_the_case_it_is_typed(self):
        self.assertEqual(leaves(base(), blue_rows(), red_rows(), accept=["/CH/*"]).accepted, {})


class CarrierTest(unittest.TestCase):
    def test_a_filter_of_the_lines_categories_and_strips(self):
        got = carrier(red(), ["/ch/05/mix/03", "/ch/05/mix/04", "/bus/13/mix/fader"], [], base())
        self.assertEqual(got.header, header_from_names("", ["Send 1-8", "Fader, Pan"],
                                                       ["ch5", "bus13"]))
        self.assertEqual(got.lines, ["/ch/05/mix/fader", "/ch/05/mix/pan",
                                     *(f"/ch/05/mix/{n:02d}" for n in range(1, 9)),
                                     "/bus/13/mix/fader", "/bus/13/mix/pan"])
        self.assertEqual((got.protected, got.beyond), ([], []))

    def test_it_names_both_sides_of_a_pair_the_desk_links(self):
        got = carrier(red(), ["/ch/12/mix/on", "/bus/02/mix/on", "/auxin/07/mix/on",
                              "/fxrtn/03/mix/on", "/ch/13/mix/on"], [], base())
        self.assertEqual(got.header, header_from_names(
            "", ["Mute"], ["ch11-13", "auxin7-8", "fxrtn3-4", "bus1-2"]))
        self.assertEqual(split_pairs(base(), red(), cut(base(), red(), number=2, band="red",
                                                        header=got.header)), [])

    def test_what_it_would_carry_of_the_engineers_own(self):
        own = [header_from_names("", ["Send 1-8"], ["ch5"]), header_from_names("", ["EQ"], ["ch9"])]
        got = carrier(red(), ["/ch/05/mix/03", "/ch/06/mix/03"], own, base())
        self.assertEqual(len(got.lines), 16)
        self.assertEqual(got.protected, [f"/ch/05/mix/{n:02d}" for n in range(1, 9)])

    def test_a_head_amp_goes_by_the_channels_that_read_it_in_the_scene_cut_from(self):
        source = red()
        set_input(source, 14, "local 9")
        got = carrier(source, ["/headamp/008"], [], base())
        self.assertEqual(got.header, header_from_names("", ["Preamp HA"], ["ch9", "ch14"]))
        self.assertIn("/headamp/008", got.lines)

    def test_a_line_no_row_could_carry_is_named(self):
        source = red()
        set_input(source, 9, "local 1")
        got = carrier(source, ["/headamp/008", "/config/chlink", "/ch/77/eq/1", "/ch/02/mix/on"],
                      [], base())
        self.assertEqual(got.beyond, ["/headamp/008", "/config/chlink", "/ch/77/eq/1"])
        self.assertEqual(got.header, header_from_names("", ["Mute"], ["ch2"]))
        self.assertEqual(got.lines, ["/ch/02/mix/on"])

    def test_nothing_to_carry_cuts_nothing(self):
        got = carrier(red(), ["/config/chlink"], [], base())
        self.assertEqual((got.lines, got.beyond), ([], ["/config/chlink"]))


class ProtectedTest(unittest.TestCase):
    def test_the_rows_lines_a_protect_entry_selects(self):
        strip, sends = blue_rows()
        own = [header_from_names("", ["Preamp HA", "Fader, Pan"], ["ch9", "ch30"]),
               header_from_names("", ["Config", "Mute"], ["ch5"])]
        self.assertEqual(protected(blue(), own, strip.lines),
                         ["/ch/09/preamp", "/ch/09/mix/fader", "/ch/09/mix/pan", "/headamp/008"])
        self.assertEqual(protected(blue(), own, sends.lines), [])
        self.assertEqual(protected(blue(), [], strip.lines), [])


class NotCarriedTest(unittest.TestCase):
    def test_a_bands_own_lines_no_row_of_its_carries(self):
        """The desk's line, then the band's own."""
        source = blue()
        source.get("/config/chlink").set_arg(0, "ON")
        held = as_written(base())["/ch/06/mix/12"][1]
        self.assertEqual(
            [(c.path, c.before.split()[1:3], c.after.split()[1:3])
             for c in not_carried(source, reference(base(), blue_rows(source)))],
            [("/config/chlink", ["OFF", "OFF"], ["ON", "OFF"]),
             ("/ch/06/mix/12", ["ON", held], ["ON", "-9.0"])])

    def test_a_line_only_one_of_the_two_has(self):
        path = "/mtx/02/grp"
        raw = red().get(path).raw
        self.assertEqual(not_carried(red(), without(red(), path)), [Change(path, None, raw)])
        self.assertEqual(not_carried(without(red(), path), red()), [Change(path, raw, None)])

    def test_a_stepped_value_is_not_one(self):
        source, state = base(), base()
        source.get("/ch/09/eq/2").set_arg(2, "+1.00")
        state.get("/ch/09/eq/2").set_arg(2, "+1.10")
        self.assertEqual(not_carried(source, state), [])


class AcceptPatternsTest(unittest.TestCase):
    def test_neighbours_share_a_pattern(self):
        paths = [f"/ch/05/mix/{n:02d}" for n in (3, 4, 5, 6, 10, 11)]
        self.assertEqual(accept_patterns(paths), ["/ch/05/mix/0[3-6]", "/ch/05/mix/1[01]"])
        self.assertEqual(accept_patterns(["/ch/07/eq", "/ch/07/eq/4", "/ch/07/eq/1", "/ch/07/eq/2"]),
                         ["/ch/07/eq", "/ch/07/eq/[124]"])
        self.assertEqual(accept_patterns(["/bus/02/mix/fader"]), ["/bus/02/mix/fader"])
        self.assertEqual(accept_patterns([f"/headamp/{n:03d}" for n in (7, 8, 9, 10)]),
                         ["/headamp/00[7-9]", "/headamp/010"])

    def test_the_patterns_match_those_paths_and_no_other(self):
        every = list(as_written(base()))
        rng = random.Random(4)
        for n in (1, 3, 20, 200, len(every)):
            for _ in range(5):
                some = rng.sample(every, n)
                patterns = accept_patterns(some)
                self.assertEqual({p for p in every if any(fnmatchcase(p, g) for g in patterns)},
                                 set(some))


if __name__ == "__main__":
    unittest.main()
