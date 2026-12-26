"""What moved on each strip as lines of text: what is shown, what is summed up, where it lines up
and where it breaks."""

import unittest

from x32scene._views_moves import comma, fill, moves_by_strip, things, things_by_strip
from x32scene.services.strip_moves import Move, StripMoves


def send(mix: str, value: str = "-20.0", was: str = "-10.0", field: str = "") -> Move:
    return Move(f"in {mix}", field, value, was, mix=mix)


class FillTest(unittest.TestCase):
    def test_it_breaks_between_words_at_the_width(self):
        self.assertEqual(fill("ab ", ["cd", "ef", "gh"], width=8), ["ab cd ef", "   gh"])
        self.assertEqual(fill("ab ", ["cd", "ef", "gh"], width=7), ["ab cd", "   ef", "   gh"])
        self.assertEqual(fill("ab ", ["cd", "ef"], gap=" - ", width=10), ["ab cd - ef"])
        self.assertEqual(fill("ab ", ["cd", "ef"], gap=" - ", width=9), ["ab cd", "   ef"])

    def test_a_word_wider_than_the_width_stands_alone(self):
        self.assertEqual(fill("a ", ["b", "cdefghij", "k"], width=6), ["a b", "  cdefghij", "  k"])

    def test_commas(self):
        self.assertEqual(comma(["a"]), ["a"])
        self.assertEqual(comma(["a", "b", "c"]), ["a,", "b,", "c"])


class ThingsTest(unittest.TestCase):
    def test_each_is_named_once(self):
        moves = [Move("eq 2", "gain", "+1.00", "+2.00"), Move("eq 3", "gain", "+1.00", "+2.00"),
                 Move("eq", "", "on", "off"), Move("comp", "thr", "-20.0", "-10.0"),
                 Move("comp filter", "", "on", "off"), Move("fader", "", "-3.0", "-4.0"),
                 send("Drums"), send("Drums", field="tap", value="POST", was="PRE")]
        self.assertEqual(things(moves), ["eq", "comp", "fader", "in Drums"])

    def test_more_than_four_mixes_are_counted(self):
        mixes = [send(name) for name in ("Guitar", "Drums", "Bass", "Vox")]
        self.assertEqual(things(mixes), ["in Guitar", "in Drums", "in Bass", "in Vox"])
        self.assertEqual(things([Move("mute", "", "on", "off"), *mixes, send("Room")]),
                         ["mute", "in 5 mixes"])

    def test_by_strip(self):
        strips = [StripMoves("ch 01 Kick", [Move("mute", "", "on", "off"), send("Drums")]),
                  StripMoves("auxin 01", [Move("fader", "", "-3.0", "-4.0")])]
        self.assertEqual(things_by_strip(strips), ["  ch 01 Kick   mute, in Drums",
                                                   "  auxin 01     fader"])


class MovesTest(unittest.TestCase):
    def test_four_are_told_with_their_values_and_five_without(self):
        moves = [Move("eq", "", "off", "on"), Move("mute", "", "on", "off"),
                 Move("comp", "", "off", "on"), Move("gate", "", "off", "on")]
        self.assertEqual(moves_by_strip([StripMoves("ch 01", moves)], "base"), [
            "  ch 01   eq off (base on)   mute on (base off)   comp off (base on)   gate off (base on)"])
        moves.append(Move("insert", "", "off", "on"))
        self.assertEqual(moves_by_strip([StripMoves("ch 01", moves)], "base"),
                         ["  ch 01   eq, mute, comp, gate, insert"])

    def test_levels_line_up_on_the_widest_one_shown(self):
        strips = [StripMoves("ch 01", [send("Bass", "-3.0", "-10.5"), send("Drums", "-oo", "-4.0")]),
                  StripMoves("ch 02", [send("Drums", "0.0", "+1.5")]),
                  StripMoves("ch 03", [send(f"Mix number {n}", "-100.25") for n in range(5)])]
        self.assertEqual(moves_by_strip(strips, "desk"), [
            "  ch 01   in Bass   -3.0 (desk -10.5)   in Drums   -oo (desk  -4.0)",
            "  ch 02   in Drums   0.0 (desk  +1.5)", "  ch 03   in 5 mixes"])

    def test_levels_held_against_one_level_name_it_once(self):
        self.assertEqual(moves_by_strip([StripMoves("ch 01", [send("Bass"), send("Drums", "-7.0")])],
                                        "base"),
                         ["  ch 01   in Bass -20.0   in Drums  -7.0 (base -10.0 each)"])
        switches = [Move("mute", "", "on", "off"), Move("eq", "", "on", "off")]
        self.assertEqual(moves_by_strip([StripMoves("ch 01", switches)], "base"),
                         ["  ch 01   mute on (base off)   eq on (base off)"])
        self.assertEqual(moves_by_strip([StripMoves("ch 01", [send("Bass")])], "base"),
                         ["  ch 01   in Bass -20.0 (base -10.0)"])

    def test_a_strip_breaks_past_110_columns(self):
        def lines(mix: str) -> list[str]:
            return moves_by_strip([StripMoves("ch 01", [
                send("Bass", was="-1.0"), send("Drums", was="-2.0"), send(mix, was="-3.0")])], "base")
        (whole,) = lines("M" * 19)
        self.assertEqual(len(whole), 110)
        first, second = lines("M" * 20)
        self.assertEqual(second, f"          in {'M' * 20} -20.0 (base  -3.0)")


if __name__ == "__main__":
    unittest.main()
