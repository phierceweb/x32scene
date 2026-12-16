"""``Line.set_args`` and ``Line.take``: a whole line written at once, or not at all."""

import unittest

from x32scene.model import HEADER_WIDTH, Line

MIX = "/ch/01/mix ON   0.0 ON +0 OFF   -oo"


def state(ln):
    return ln.raw, list(ln.args), ln.dirty


class SetArgsTest(unittest.TestCase):
    def test_writes_every_value_and_rebuilds_once(self):
        ln = Line.parse(MIX)
        self.assertTrue(ln.set_args(["OFF", "-5.0", "ON", "+0", "OFF", "-oo"]))
        self.assertEqual(state(ln), ("/ch/01/mix OFF -5.0 ON +0 OFF -oo",
                                     ["OFF", "-5.0", "ON", "+0", "OFF", "-oo"], True))

    def test_equal_values_leave_the_line_verbatim_and_clean(self):
        ln = Line.parse(MIX)
        self.assertFalse(ln.set_args(list(ln.args)))
        self.assertEqual(state(ln), (MIX, Line.parse(MIX).args, False))

    def test_a_refused_token_leaves_the_line_as_it_was(self):
        for i, bad in ((0, ""), (1, "two words"), (2, 'a"b'), (3, '"open'), (5, "a\nb")):
            with self.subTest(field=i, token=bad):
                ln = Line.parse(MIX)
                values = ["OFF", "-5.0", "OFF", "+1", "ON", "-9.0"]
                values[i] = bad
                with self.assertRaises(ValueError):
                    ln.set_args(values)
                self.assertEqual(state(ln), (MIX, Line.parse(MIX).args, False))

    def test_another_count_is_refused_naming_the_line(self):
        for values in ([], ["OFF"], ["OFF", "-5.0", "ON", "+0", "OFF", "-oo", "7"]):
            for resize in ({}, {"resize": False}):
                with self.subTest(values=values, **resize):
                    ln = Line.parse(MIX)
                    with self.assertRaisesRegex(
                            ValueError, rf"^/ch/01/mix carries 6 value\(s\), not {len(values)}$"):
                        ln.set_args(values, **resize)
                    self.assertEqual(state(ln), (MIX, Line.parse(MIX).args, False))

    def test_resize_takes_another_count_and_still_checks_tokens(self):
        ln = Line.parse("/fx/1 PLAT 7")
        self.assertTrue(ln.set_args(["HALL"], resize=True))
        self.assertEqual(state(ln), ("/fx/1 HALL", ["HALL"], True))
        ln = Line.parse("/fx/1 PLAT 7")
        with self.assertRaises(ValueError):
            ln.set_args(["two words"], resize=True)
        self.assertEqual(state(ln), ("/fx/1 PLAT 7", ["PLAT", "7"], False))

    def test_the_line_keeps_no_reference_to_the_callers_list(self):
        ln, values = Line.parse("/fx/1/source MIX1 MIX1"), ["MIX2", "MIX3"]
        ln.set_args(values)
        values[0] = "INS"
        self.assertEqual(ln.args, ["MIX2", "MIX3"])

    def test_a_header_keeps_its_width(self):
        ln = Line.parse('#4.0# "A" "" %000000000 1'.ljust(HEADER_WIDTH))
        ln.set_args(['"Longer"', '""', "%000000000", "1"])
        self.assertEqual(ln.raw, '#4.0# "Longer" "" %000000000 1'.ljust(HEADER_WIDTH))


class TakeTest(unittest.TestCase):
    def test_adopts_the_other_lines_text_verbatim(self):
        ln, other = Line.parse(MIX), Line.parse("/ch/01/mix OFF  -7.9 ON +0 OFF   -oo  ")
        self.assertTrue(ln.take(other))
        self.assertEqual(state(ln), (other.raw, other.args, True))
        self.assertIsNot(ln.args, other.args)
        self.assertFalse(other.dirty)

    def test_a_line_that_differs_in_spacing_only_is_taken(self):
        ln = Line.parse(MIX)
        self.assertTrue(ln.take(Line.parse("/ch/01/mix ON 0.0 ON +0 OFF -oo")))
        self.assertEqual(ln.raw, "/ch/01/mix ON 0.0 ON +0 OFF -oo")

    def test_the_same_text_changes_nothing(self):
        ln = Line.parse(MIX)
        self.assertFalse(ln.take(Line.parse(MIX)))
        self.assertFalse(ln.dirty)

    def test_another_path_is_refused_with_the_line_as_it_was(self):
        ln = Line.parse(MIX)
        with self.assertRaisesRegex(ValueError, "^/ch/01/mix cannot take the line /ch/02/mix$"):
            ln.take(Line.parse("/ch/02/mix OFF -oo ON +0 OFF -oo"))
        self.assertEqual(state(ln), (MIX, Line.parse(MIX).args, False))


if __name__ == "__main__":
    unittest.main()
