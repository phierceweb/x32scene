"""A row that splits a stereo pair the desk links: one side named, or both sides unequal from a
scene that does not link them. The fixture links ch 11/12, 15/16, 27/28 and 31/32, buses 1/2
to 11/12, and every FX return."""

import os
import unittest

from x32scene import Scene
from x32scene.services.changeover import cut, split_pairs
from x32scene.services.channelfx import set_eq_band
from x32scene.services.snippet_filter import header_from_names

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def scene(unlink: int | None = None) -> Scene:
    """The fixture, with the channel pair ``unlink`` starts unlinked."""
    sc = Scene.load(EXAMPLE)
    if unlink is not None:
        sc.get("/config/chlink").set_arg((unlink - 1) // 2, "OFF")
    return sc


def found(filters: list[str], strips: list[str], source: Scene, links: Scene | None = None):
    row = cut(scene(), source, number=2, band="blue",
              header=header_from_names("Row", filters, strips))
    return [(p.strip, p.other, p.both, p.lines)
            for p in split_pairs(links or scene(), source, row)]


class OneSideNamedTest(unittest.TestCase):
    def test_a_row_that_names_one_side_and_writes_it(self):
        self.assertEqual(found(["Mute", "EQ"], ["ch12"], scene()),
                         [("/ch/12", "/ch/11", False,
                           ["/ch/12/eq", *(f"/ch/12/eq/{n}" for n in range(1, 5)), "/ch/12/mix/on"])])
        self.assertEqual(found(["Fader, Pan"], ["bus3", "ch1-10"], scene()),
                         [("/bus/03", "/bus/04", False, ["/bus/03/mix/fader", "/bus/03/mix/pan"])])

    def test_each_pair_it_splits(self):
        got = found(["Mute"], ["ch1-11", "ch16-31", "fxrtn1-7", "bus12"], scene())
        self.assertEqual([p[:2] for p in got], [
            ("/ch/11", "/ch/12"), ("/ch/16", "/ch/15"), ("/ch/31", "/ch/32"),
            ("/bus/12", "/bus/11"), ("/fxrtn/07", "/fxrtn/08")])

    def test_both_sides_named_from_a_scene_that_links_them_is_whole(self):
        source = scene()
        set_eq_band(source, 11, 1, gain=9.0, linked=False)
        self.assertEqual(found(["strip"], ["ch11-12"], source), [])

    def test_a_side_the_filter_writes_nothing_of(self):
        self.assertEqual(found(["FX 1"], ["ch12"], scene()), [])
        self.assertEqual(found(["Send 1-8"], ["ch1", "bus3"], scene()), [])

    def test_a_pair_the_desk_does_not_link(self):
        self.assertEqual(found(["Mute"], ["ch9"], scene()), [])
        self.assertEqual(found(["Mute"], ["ch12"], scene(), links=scene(unlink=11)), [])


    def test_the_strips_that_would_name_every_pair_whole(self):
        row = cut(scene(), scene(), number=2, band="blue",
                  header=header_from_names("Row", ["Mute"], ["ch1-5", "ch11", "ch16", "bus4"]))
        self.assertEqual([p.strips for p in split_pairs(scene(), scene(), row)],
                         [["ch1-5", "ch11-12", "ch15-16", "bus3-4"]] * 3)


class BothSidesUnequalTest(unittest.TestCase):
    def test_the_lines_the_desk_would_make_equal(self):
        source = scene(unlink=11)
        set_eq_band(source, 11, 1, gain=9.0)
        self.assertEqual(found(["EQ", "Config", "Fader, Pan", "Send 1-8"], ["ch9-14"], source),
                         [("/ch/11", "/ch/12", True, ["/ch/11/eq/1"])])

    def test_names_sources_and_pans_are_each_sides_own(self):
        source = scene(unlink=11)
        self.assertNotEqual(source.get("/ch/11/config").args, source.get("/ch/12/config").args)
        source.get("/ch/11/mix/03").set_arg(2, "-12")
        self.assertEqual(found(["Config", "Fader, Pan", "Send 1-8"], ["ch11-12"], source), [])
        source.get("/ch/11/mix/03").set_arg(1, "-12.0")
        self.assertEqual(found(["Config", "Fader, Pan", "Send 1-8"], ["ch11-12"], source),
                         [("/ch/11", "/ch/12", True, ["/ch/11/mix/03"])])

    def test_a_pair_the_desk_does_not_link_may_differ(self):
        source = scene(unlink=11)
        set_eq_band(source, 11, 1, gain=9.0)
        self.assertEqual(found(["EQ"], ["ch11-12"], source, links=scene(unlink=11)), [])


if __name__ == "__main__":
    unittest.main()
