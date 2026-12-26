"""What a desk holds besides a band's rows, sorted by whose it is, on the bands of
``tests/night_bands.py``."""

import unittest

from tests.desk_case import DeskCase
from tests.night_bands import RED_LEAVES, base
from x32scene.services.changeover import reference
from x32scene.services.channelfx import set_eq_band
from x32scene.services.strays import strays
from x32scene.services.transforms import set_fader


def _paths(changes) -> list[str]:
    return [change.path for change in changes]


class StraysTest(DeskCase):
    def setUp(self):
        super().setUp()
        night = self.night(self.plan(protect=[{"filter": ["Fader, Pan"], "strips": ["ch30"]}]))
        self.bands = {key: band.rows for key, band in night.bands.items()}
        self.want, self.protect = night.bands["blue"].reference, night.plan.protect
        self.desk_ = reference(night.base.scene, [*self.bands["red"], *self.bands["blue"]])

    def sorted_(self, **kw):
        return strays(self.want, self.desk_, self.bands["blue"], self.bands, self.protect, **kw)

    def test_each_line_goes_to_whose_it_is(self):
        set_eq_band(self.desk_, 9, 2, gain=1.0)   # in a row of blue's
        set_fader(self.desk_, 30, -3.0)           # the engineer's
        set_fader(self.desk_, 20, -3.0)           # in nobody's row
        got = self.sorted_()
        self.assertEqual({row.name: _paths(changes) for row, changes in got.rows.items()},
                         {"Blue strip": ["/ch/09/eq/2"]})
        self.assertEqual({by: _paths(changes) for by, changes in got.left.items()}, {("red",): RED_LEAVES})
        self.assertEqual((_paths(got.own), _paths(got.moved)), (["/ch/30/mix/fader"], ["/ch/20/mix/fader"]))
        self.assertEqual([got.moved[0].before.split()[1], got.moved[0].after.split()[1]],
                         [base().get("/ch/20/mix").args[1], "-3.0"])

    def test_a_line_a_band_left_is_that_bands_however_the_desk_spells_its_step(self):
        self.desk_.get("/ch/10/eq/3").set_arg(2, "+2.10")
        self.assertEqual({by: _paths(changes) for by, changes in self.sorted_().left.items()}, {("red",): RED_LEAVES})

    def test_a_line_a_band_left_and_a_hand_moved_since_is_not_that_bands(self):
        set_eq_band(self.desk_, 10, 3, gain=-9.0)
        got = self.sorted_()
        self.assertEqual({by: _paths(changes) for by, changes in got.left.items()}, {("red",): RED_LEAVES[:1]})
        self.assertEqual(_paths(got.moved), RED_LEAVES[1:])

    def test_what_was_told_already_is_left_out(self):
        got = self.sorted_(told=RED_LEAVES)
        self.assertEqual((got.rows, got.left, got.own, got.moved), ({}, {}, [], []))


if __name__ == "__main__":
    unittest.main()
