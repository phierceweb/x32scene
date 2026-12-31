"""What the desk looks like stops a ``show-save``: another band, row 1 alone, or a row never fired."""

import unittest

from tests.night_bands import PLAN, base, blue
from tests.save_case import CLEAN, SaveCase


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

    def test_a_row_never_fired(self):
        plan = self.plan(**CLEAN)
        for rows, lines, why in (((1, 3), 33, '2 "Blue sends"'), ((1, 2), 33, '3 "Blue strip"'), ((1, 4, 2), 33, '3 "Blue strip"')):
            with self.subTest(rows=rows):
                desk = self.ready(plan, *rows)
                rc, out = self.save(desk, plan, "blue")
                self.assertEqual(rc, 1)
                self.assertRegex(out, rf"""^not saved: the desk looks like blue with row {why} never fired \(0 of {lines} lines off\) more than blue \(\d+ off\)
fire row {why[0]} at the desk, over the mix it has, and save then;
--anyway saves the desk as it is
$""")
                self.assertEqual(desk.sent, [])
                desk.fire(int(why[0]) - 1)
                self.assertEqual(self.save(desk, plan, "blue")[0], 0)

    def test_the_rows_to_fire_again_after_it(self):
        """Blue recalls red's row, and then its own, which writes the same lines otherwise."""
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        rc, out = self.save(self.ready(plan, 1, 3, 2), plan, "blue")
        self.assertEqual(rc, 1)
        self.assertIn('blue with row 4 "Red strips" never fired', out)
        self.assertIn("\nfire row 4 at the desk, then row 3 again, over the mix it has, and save then;\n", out)

    def test_the_two_rows_to_fire_again_after_it(self):
        """The last row writes nothing the one never fired would put otherwise."""
        cues = [*PLAN["cues"][:2],
                {"name": "Red strips", "from": "red", "filter": ["EQ", "Mute", "Send 1-8"], "strips": ["ch2", "ch5-7", "ch9-12"]},
                {"name": "Blue hats", "from": "blue", "filter": ["EQ"], "strips": ["ch12"]}]
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends", "Blue hats"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(cues=cues, bands=bands, accept=["*"])
        rc, out = self.save(self.ready(plan, 1, 3, 2, 5), plan, "blue")
        self.assertEqual(rc, 1)
        self.assertIn("\nfire row 4 at the desk, then rows 3 and 2 again, over the mix it has, and save then;\n", out)

    def test_slots_older_than_the_file(self):
        """A file ``show-edit`` did not make: the desk has what the one before it holds."""
        bands = {"blue": {"scene": "blue.scn", "recall": ["Red strips", "Blue strip", "Blue sends"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        desk = self.ready(plan, 1, 4, 3, 2)
        newer = blue()
        for ch in (5, 6, 7):
            for bus in range(1, 9):
                newer.get(f"/ch/{ch:02d}/mix/{bus:02d}").set_arg(1, f"-{30 + bus}.0")
        (self.dir / "pulls").mkdir()
        newer.save(str(self.dir / "pulls" / "blue 2026-01-01 010101.scn"))
        rc, out = self.save(desk, plan, "blue")
        self.assertEqual(rc, 0, out)

    def test_as_near_to_both_is_near_enough(self):
        """Red's own scene is the base's on every line its rows write."""
        plan = self.plan({"red": base()}, accept=["*"])
        self.assertEqual(self.save(self.ready(plan, 1), plan, "red")[0], 0)


if __name__ == "__main__":
    unittest.main()
