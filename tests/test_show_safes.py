"""The scene safes a desk's show line reads, in the words of its Scenes screen."""

import unittest

from x32scene.services.show import show_safes


class SafesTest(unittest.TestCase):
    def test_no_safe_set_is_no_words(self):
        self.assertEqual(show_safes(['"Tour"', *["0"] * 10, '"4.06"']), [])
        self.assertEqual(show_safes(['"Tour"']), [])

    def test_each_field_is_told_in_words(self):
        for at, value, words in ((0, 1, ["channel preamp"]), (0, 0x24, ["channel EQ", "channel groups"]),
                                 (1, 0x8001, ["sends into bus 1", "sends into bus 16"]),
                                 (2, 1 << 3, ["bus comp"]), (3, 1 << 2, ["routing"]),
                                 (4, 64, ["ch 07"]), (5, 1 << 15, ["ch 32"]),
                                 (6, 1 | 1 << 8, ["auxin 01", "fxrtn 01"]), (7, 1 << 9, ["bus 10"]),
                                 (8, 0b111000001, ["mtx 01", "main LR", "main M/C", "dca 1"]),
                                 (9, 1 << 7, ["FX 8"])):
            with self.subTest(field=at):
                fields = ["0"] * 10
                fields[at] = str(value)
                self.assertEqual(show_safes(['"Tour"', *fields, '"4.06"']), words)
                fields[at] = f"%{value:016b}"
                self.assertEqual(show_safes(['"Tour"', *fields, '"4.06"']), words)

    def test_a_field_that_is_no_number_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "the show's safes read 'ON'"):
            show_safes(['"Tour"', "ON", *["0"] * 9, '"4.06"'])


if __name__ == "__main__":
    unittest.main()
