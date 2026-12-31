"""The desk's steps: typed values against what a desk read back (firmware 4.06), the published steps
of a fader, a send and a pan, and what is never called a step."""

import glob
import hashlib
import os
import unittest
from decimal import ROUND_HALF_UP, Decimal

from x32scene.model import Scene
from x32scene.tables import line_fields
from x32scene.tables_steps import STEPS, field_steps, nearest_step, nearest_steps

GATE = ["ON", "GATE", "-40.0", "20.0", "5", "50.2", "101", "0"]
DYN = ["ON", "COMP", "PEAK", "LOG", "-20.0", "3.0", "1", "2.00", "10", "10.0", "101", "POST",
       "0", "100", "OFF"]
DYN_14 = DYN[:12] + DYN[13:]
EQ = ["PEQ", "100.0", "+0.00", "2.0"]
PREAMP = ["+0.0", "OFF", "ON", "24", "101"]
MIX = ["ON", "-6.0", "ON", "+0", "OFF", "-oo"]
SEND = ["ON", "-6.0", "+0", "PRE", "0"]

# (line, its fields, the field, {typed: what the desk read back})
READ_BACK = (
    ("/ch/05/gate", GATE, 2, {"-79.9": "-80.0", "-54.3": "-54.5", "-23.3": "-23.5", "-0.9": "-1.0"}),
    ("/ch/05/gate", GATE, 3, {"3.5": "4.0", "12.5": "13.0", "23.2": "23.0", "57.8": "58.0"}),
    ("/ch/05/gate", GATE, 4, {"2.34": "2", "27.73": "28", "84.49": "84", "116.48": "116"}),
    ("/ch/05/gate", GATE, 5, {"0.15": "0.16", "0.70": "0.71", "3.00": "3.17", "41.0": "39.9",
                              "140": "141", "1224": "1261"}),
    ("/ch/05/gate", GATE, 6, {"5.16": "5", "24.011": "23", "49.7": "49", "316.1": "315",
                              "3470.64": "3499"}),
    ("/ch/05/mix", MIX, 1, {"-0.1": "0.0", "0.05": "0.0", "0.1": "+0.1", "-0.15": "-0.2", "-0.2": "-0.2", "-0.99": "-1.0"}),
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


# (line, its fields, the field, {typed: the published step nearest it})
PUBLISHED = (
    ("/ch/05/mix", MIX, 1, {"-85.4": "-85.3", "-59.0": "-59.1", "-33.0": "-32.9", "-31": "-31.1", "-12.34": "-12.3",
                            "-0.52": "-0.5", "3": "+3.0", "-0.01": "0.0", "-89.9": "-oo", "-90": "-oo", "10": "+10.0"}),
    ("/ch/05/mix", MIX, 5, {"-7.9": "-8.0", "-5.2": "-5.3", "0.3": "+0.3", "+0.1": "0.0", "-58.6": "-59.0",
                            "-88.4": "-87.0", "-88.6": "-oo", "-22.2": "-22.0", "9.9": "+10.0",
                            "-41.5": "-42.0/-41.0", "-88.5": "-oo/-87.0"}),
    ("/ch/05/mix/03", SEND, 1, {"-7.9": "-8.0", "-5.2": "-5.3", "-41.4": "-41.0"}),
    ("/ch/05/mix", MIX, 3, {"+34": "+34", "33.5": "+34", "-12": "-12", "0": "+0", "-0.9": "+0", "100": "+100",
                            "33": "+32/+34", "-1": "-2/+0", "-99": "-100/-98", "+99.0": "+98/+100"}),
    ("/ch/05/mix/03", SEND, 2, {"7": "+6/+8", "-40": "-40"}),
    ("/main/st/mix", ["ON", "0.0", "+0"], 2, {"-33": "-34/-32", "-33.2": "-34"}),
)
STRIPS = ("/ch/05", "/auxin/03", "/fxrtn/02", "/bus/11", "/mtx/04", "/main/st", "/main/m")


def step(path: str, args: list[str], i: int, token: str) -> str | None:
    return "/".join(nearest_steps(path, [*args[:i], token, *args[i + 1:]], i)) or None


def one_decimal(v: Decimal) -> str:
    shown = v.quantize(Decimal("0.1"), ROUND_HALF_UP)
    return f"{shown:+}" if shown else "0.0"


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

    def test_the_published_steps(self):
        for path, args, i, pairs in PUBLISHED:
            for typed, kept in pairs.items():
                with self.subTest(path=path, field=i, typed=typed):
                    self.assertEqual(step(path, args, i, typed), kept)

    def test_every_published_level_of_a_send(self):
        """3 dB apart up to -60, then 1, 0.5 and 0.25, each printed with one decimal."""
        want, v = ["-oo"], Decimal(-90)
        for top, by in ((-60, 3), (-30, 1), (-10, "0.5"), (10, "0.25")):
            while v < top:
                v += Decimal(by)
                want.append(one_decimal(v))
        s = STEPS["mix", "level"]
        self.assertEqual([s.text(s.value(k)) for k in range(s.count)], want)

    def test_every_position_of_a_fader_as_a_desk_prints_it(self):
        """The 1024 texts read back on firmware 4.06, by their digest."""
        s = STEPS["mix", "fader"]
        texts = [s.text(s.value(k)) for k in range(s.count)]
        self.assertEqual(texts[763:772], ["-0.2", "-0.1", *["0.0"] * 5, "+0.1", "+0.1"])
        self.assertEqual(hashlib.sha256(" ".join(texts).encode()).hexdigest(),
                         "55423a367a5823ce2bbf29f59c5e0502a3ad23a15bf06cb72674c942a33d3329")

    def test_a_fader_has_1024_steps_over_the_same_travel(self):
        fader, send = STEPS["mix", "fader"], STEPS["mix", "level"]
        self.assertEqual(fader.count, 1024)
        for k in range(1024):
            low = send.value(k * 160 // 1023)
            self.assertTrue(low - 1e-9 <= fader.value(k) <= send.value(min(k * 160 // 1023 + 1, 160)) + 1e-9, k)

    def test_every_stepped_field_is_read_back_or_published(self):
        read = {("mix" if "/mix" in path else path.split("/")[3], line_fields(path, len(args))[i])
                for path, args, i, _ in (*READ_BACK, *PUBLISHED)}
        self.assertEqual(set(STEPS), read)

    def test_every_strip_keeps_a_channels_steps(self):
        for strip in STRIPS:
            with self.subTest(strip=strip):
                self.assertEqual(step(f"{strip}/eq/4", EQ, 1, "8k00"), "7k87")
                self.assertEqual(step(f"{strip}/eq/1", EQ, 3, "4.2"), "4.1")
                self.assertEqual(step(f"{strip}/mix", MIX[:2], 1, "-33.0"), "-32.9")
        for strip in STRIPS[3:]:
            args = DYN if strip.startswith("/bus") else DYN_14
            with self.subTest(strip=strip):
                self.assertEqual(step(f"{strip}/dyn", args, 9, "50.0"), "50.2")
                self.assertEqual(step(f"{strip}/dyn", args, 10, "100"), "101")
        for strip in STRIPS[:4]:
            with self.subTest(strip=strip):
                self.assertEqual(step(f"{strip}/mix/16", SEND[:2], 1, "-7.9"), "-8.0")
        self.assertEqual(step("/dca/3", ["ON", "0.0"], 1, "-33.0"), "-32.9")

    def test_a_snippets_line_for_one_field_of_a_mix(self):
        for path, token, kept in (("/ch/05/mix/fader", "-33.0", "-32.9"), ("/ch/05/mix/pan", "+33", "+32/+34"),
                                  ("/bus/02/mix/mlevel", "-7.9", "-8.0"), ("/dca/3/fader", "-33.0", "-32.9"),
                                  ("/auxin/08/mix/fader", "-33.0", "-32.9"), ("/fxrtn/08/mix/pan", "+33", "+32/+34"),
                                  ("/mtx/06/mix/fader", "-33.0", "-32.9"),
                                  ("/main/st/mix/pan", "+34", "+34"), ("/main/m/mix/fader", "-31", "-31.1"),
                                  ("/ch/05/mix/on", "1", None), ("/ch/05/mix/st", "1", None)):
            with self.subTest(path=path):
                self.assertEqual(step(path, [token], 0, token), kept)
        self.assertIsNone(step("/ch/05/mix/fader", ["-6.0", "0"], 1, "-33.0"))

    @unittest.skipUnless(os.environ.get("X32SCENE_CORPUS"),
                         "set X32SCENE_CORPUS to a scene directory to run")
    def test_every_number_of_the_corpus_is_a_step(self):
        root, seen, off = os.environ["X32SCENE_CORPUS"], set(), []
        for path in sorted(glob.glob(os.path.join(root, "**", "*.scn"), recursive=True)):
            for ln in Scene.load(path).lines:
                for i, arg in enumerate(ln.args if ln.path.startswith("/") else ()):
                    if arg != "-oo" and field_steps(ln.path, len(ln.args), i):
                        seen.add(ln.path.split("/")[1])
                        if nearest_steps(ln.path, ln.args, i) != (arg,):
                            off.append((os.path.relpath(path, root), ln.path, i, arg))
        self.assertEqual(off, [])
        self.assertEqual(seen, {"ch", "auxin", "fxrtn", "bus", "mtx", "main", "dca"})

    def test_both_ends_of_every_range_are_steps(self):
        for key, s in STEPS.items():
            with self.subTest(field=key):
                self.assertEqual((s.nearest(s.first), s.nearest(s.last)), (0, s.count - 1))

    def test_no_step_outside_the_range(self):
        for path, args, i, token in (("/ch/05/gate", GATE, 2, "-80.1"), ("/ch/05/gate", GATE, 3, "2.9"),
                                     ("/ch/05/gate", GATE, 5, "0"), ("/ch/05/dyn", DYN, 10, "4001"),
                                     ("/ch/05/eq/2", EQ, 1, "20k01"), ("/ch/05/eq/2", EQ, 3, "0.2"),
                                     ("/ch/05/eq/2", EQ, 3, "-1.0"), ("/ch/05/preamp", PREAMP, 4, "19"),
                                     ("/ch/05/mix", MIX, 1, "-90.1"), ("/ch/05/mix", MIX, 1, "10.1"),
                                     ("/ch/05/mix", MIX, 3, "101"), ("/ch/05/mix/03", SEND, 2, "-100.5")):
            with self.subTest(path=path, field=i, token=token):
                self.assertIsNone(step(path, args, i, token))

    def test_no_step_for_what_is_not_a_number(self):
        for token in ("", "ON", "nan", "inf", "1e2", "1_00", "k5", "1k5k", "100 ", "１００"):
            with self.subTest(token=token):
                self.assertIsNone(step("/ch/05/eq/2", EQ, 1, token))
        self.assertIsNone(step("/ch/05/dyn", DYN, 9, "1k00"))

    def test_no_step_for_a_field_without_an_entry(self):
        for path, args, i in (("/ch/05/mix", MIX, 0), ("/ch/05/mix/03", SEND, 4),
                              ("/ch/05/preamp", PREAMP, 0), ("/ch/05/dyn", DYN, 6),
                              ("/ch/05/dyn", DYN, 13),
                              ("/headamp/004", ["+20.0", "OFF"], 0), ("/ch/05/eq", ["1"], 0),
                              ("/ch/05/gate/filter", ["ON", "3.0", "100.0"], 2),
                              ("/fx/1/par", ["100"], 0), ("/config/routing/IN", ["1"], 0)):
            with self.subTest(path=path, field=i):
                self.assertEqual(nearest_steps(path, args, i), ())

    def test_one_step_where_there_are_two_or_none(self):
        self.assertEqual(nearest_step("/ch/05/mix", [*MIX[:3], "33", *MIX[4:]], 3), "+32")
        self.assertEqual(nearest_step("/ch/05/eq/2", ["PEQ", "200.0", "+0.00", "2.0"], 1), "202.3")
        self.assertIsNone(nearest_step("/ch/05/mix", MIX, 0))


if __name__ == "__main__":
    unittest.main()
