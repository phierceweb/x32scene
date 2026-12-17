"""The desk's steps: typed values against what a desk read back (firmware 4.06), and what is
never called a step."""

import unittest

from x32scene.tables_steps import STEPS, nearest_step

GATE = ["ON", "GATE", "-40.0", "20.0", "5", "50.2", "101", "0"]
DYN = ["ON", "COMP", "PEAK", "LOG", "-20.0", "3.0", "1", "2.00", "10", "10.0", "101", "POST",
       "0", "100", "OFF"]
DYN_14 = DYN[:12] + DYN[13:]
EQ = ["PEQ", "100.0", "+0.00", "2.0"]
PREAMP = ["+0.0", "OFF", "ON", "24", "101"]

# (line, its fields, the field, {typed: what the desk read back})
READ_BACK = (
    ("/ch/05/gate", GATE, 2, {"-79.9": "-80.0", "-54.3": "-54.5", "-23.3": "-23.5", "-0.9": "-1.0"}),
    ("/ch/05/gate", GATE, 3, {"3.5": "4.0", "12.5": "13.0", "23.2": "23.0", "57.8": "58.0"}),
    ("/ch/05/gate", GATE, 4, {"2.34": "2", "27.73": "28", "84.49": "84", "116.48": "116"}),
    ("/ch/05/gate", GATE, 5, {"0.15": "0.16", "0.70": "0.71", "3.00": "3.17", "41.0": "39.9",
                              "140": "141", "1224": "1261"}),
    ("/ch/05/gate", GATE, 6, {"5.16": "5", "24.011": "23", "49.7": "49", "316.1": "315",
                              "3470.64": "3499"}),
    ("/ch/05/dyn", DYN, 4, {"-54.6": "-54.5", "-37.1": "-37.0", "-17.8": "-18.0", "-3.4": "-3.5"}),
    ("/ch/05/dyn", DYN, 7, {"1.05": "1.00", "3.92": "4.00", "14.7": "14.5", "21.9": "22.0"}),
    ("/ch/05/dyn", DYN, 8, {"0.3": "0", "54.5": "55", "111.5": "112", "116.697": "117"}),
    ("/ch/05/dyn", DYN, 9, {"0.30": "0.32", "9.38": "8.93", "15.5": "15.8", "24.5": "25.1",
                            "50.0": "50.2", "314": "316", "1519": "1588"}),
    ("/ch/05/dyn", DYN, 10, {"6.17": "6", "56.65": "55", "100": "101", "1479.08": "1468",
                             "3709.55": "3741"}),
    ("/ch/05/eq/2", EQ, 1, {"20.5": "20.7", "92.7": "91.4", "601.3": "611.0", "1k11": "1k09",
                            "8k00": "7k87", "15k27": "15k17"}),
    ("/ch/05/eq/2", EQ, 2, {"-14.4": "-14.5", "-7.60": "-7.50", "+0.95": "+1.00", "+4.32": "+4.25",
                            "+14.9": "+15.0"}),
    ("/ch/05/eq/2", EQ, 3, {"2.7": "2.6", "4.2": "4.1", "7.0": "7.1", "9.8": "10"}),
    ("/ch/05/preamp", PREAMP, 4, {"50": "51", "120": "121", "243": "240", "380": "377"}),
)


def step(path: str, args: list[str], i: int, token: str) -> str | None:
    return nearest_step(path, [*args[:i], token, *args[i + 1:]], i)


class NearestStepTest(unittest.TestCase):
    def test_the_desks_read_back(self):
        for path, args, i, pairs in READ_BACK:
            for typed, kept in pairs.items():
                with self.subTest(path=path, field=i, typed=typed):
                    self.assertEqual(step(path, args, i, typed), kept)

    def test_every_channel_and_eq_band_keeps_the_same_steps(self):
        for path, args, i, pairs in READ_BACK:
            typed, kept = next(iter(pairs.items()))
            for ch in range(1, 33):
                at = path.replace("/ch/05", f"/ch/{ch:02d}")
                for on in [f"{at[:-1]}{band}" for band in (1, 2, 3, 4)] if "/eq/" in at else [at]:
                    with self.subTest(path=on, field=i):
                        self.assertEqual(step(on, args, i, typed), kept)

    def test_an_eq_gain_of_ten_or_more_is_cut_to_one_decimal(self):
        kept = {9.75: "9.75", 15.0: "15.0"}
        for whole in range(10, 15):
            kept |= {whole: f"{whole}.0", whole + 0.25: f"{whole}.2",
                     whole + 0.5: f"{whole}.5", whole + 0.75: f"{whole}.7"}
        for gain, printed in kept.items():
            for off in (-0.05, 0, 0.05 if gain < 15 else 0):
                for sign in "+-":
                    with self.subTest(typed=f"{sign}{gain + off:.2f}"):
                        self.assertEqual(step("/ch/05/eq/2", EQ, 2, f"{sign}{gain + off:.2f}"),
                                         sign + printed)

    def test_every_stepped_field_has_a_read_back(self):
        from x32scene.tables import line_fields
        read = {(path.split("/")[3], line_fields(path, len(args))[i])
                for path, args, i, _ in READ_BACK}
        self.assertEqual(set(STEPS), read)

    def test_a_strip_that_is_no_channel_has_no_step(self):
        for path in ("/auxin/03/eq/4", "/fxrtn/02/eq/1", "/bus/11/eq/6", "/mtx/04/eq/5",
                     "/main/st/eq/6", "/main/m/eq/1"):
            with self.subTest(path=path):
                self.assertIsNone(step(path, EQ, 1, "8k00"))
        self.assertIsNone(step("/bus/03/dyn", DYN, 9, "50.0"))
        self.assertIsNone(step("/main/st/dyn", DYN_14, 9, "50.0"))

    def test_both_ends_of_every_range_are_steps(self):
        for key, s in STEPS.items():
            with self.subTest(field=key):
                self.assertEqual((s.nearest(s.first), s.nearest(s.last)), (0, s.count - 1))

    def test_no_step_outside_the_range(self):
        for path, args, i, token in (("/ch/05/gate", GATE, 2, "-80.1"), ("/ch/05/gate", GATE, 3, "2.9"),
                                     ("/ch/05/gate", GATE, 5, "0"), ("/ch/05/dyn", DYN, 10, "4001"),
                                     ("/ch/05/eq/2", EQ, 1, "20k01"), ("/ch/05/eq/2", EQ, 3, "0.2"),
                                     ("/ch/05/eq/2", EQ, 3, "-1.0"), ("/ch/05/preamp", PREAMP, 4, "19")):
            with self.subTest(path=path, field=i, token=token):
                self.assertIsNone(step(path, args, i, token))

    def test_no_step_for_what_is_not_a_number(self):
        for token in ("", "ON", "nan", "inf", "1e2", "1_00", "k5", "1k5k", "100 ", "１００"):
            with self.subTest(token=token):
                self.assertIsNone(step("/ch/05/eq/2", EQ, 1, token))
        self.assertIsNone(step("/ch/05/dyn", DYN, 9, "1k00"))

    def test_no_step_for_a_field_without_an_entry(self):
        for path, args, i in (("/ch/05/mix", ["ON", "-6.0", "ON", "+0", "OFF", "-oo"], 1),
                              ("/ch/05/preamp", PREAMP, 0), ("/ch/05/dyn", DYN, 6),
                              ("/ch/05/dyn", DYN, 13),
                              ("/headamp/004", ["+20.0", "OFF"], 0), ("/ch/05/eq", ["1"], 0),
                              ("/ch/05/gate/filter", ["ON", "3.0", "100.0"], 2),
                              ("/fx/1/par", ["100"], 0), ("/config/routing/IN", ["1"], 0)):
            with self.subTest(path=path, field=i):
                self.assertIsNone(nearest_step(path, args, i))


if __name__ == "__main__":
    unittest.main()
