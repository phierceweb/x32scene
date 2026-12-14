"""A number FX parameter takes a number, plain or in the desk's k notation, formatted like
the desk's default; anything else is refused naming the parameter, with nothing written. An
enum parameter takes only one of its tokens. An integer too large for a float is refused
whatever the parameter."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services import fx as FX
from x32scene.tables_fx import FX_ENUM_PARAMS, FX_PARAMS

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
# FX1 PLAT (PreDelay 32, Decay 2.11, Damp 6k50, Level 0.0, HiCut 7k2); FX3 D/CR (Bal +60)

NOT_NUMBERS = ("banana", "2,1", "2.1s", "-3dB", "8k", "7.2k", "7K2", "7k", "k2", "-7k2",
               "7k2x", "x7k2", "７k２", "1/2", "-oo", "", "nan", "inf", "-inf", "1e999")
PAST_FLOAT = 10 ** 400


NUMBER_SHAPED_ENUMS = {
    "4TAP": ("Factor B",),
    "CMB": ("Band 1 Lock", "Band 2 Lock", "Band 3 Lock", "Band 4 Lock", "Band 5 Lock", "Ratio",
            "Xover Slope"),
    "CMB2": tuple(f"{n} {s}" for n in ("Band 1 Lock", "Band 2 Lock", "Band 3 Lock",
                                        "Band 4 Lock", "Band 5 Lock", "Ratio", "Xover Slope")
                  for s in "AB"),
    "D/CR": ("Pattern",), "D/FL": ("Pattern",), "DLY": ("Factor L", "Factor R"),
    "MODD": ("Delay",), "P1A": ("Lo Freq",), "P1A2": ("Lo Freq A", "Lo Freq B"),
    "PQ5": ("Lo Freq", "Mid Freq"),
    "PQ5S": tuple(f"{n} {s}" for n in ("Hi Freq", "Lo Freq", "Mid Freq") for s in "AB"),
    "ULC": ("Ratio",), "ULC2": ("Ratio A", "Ratio B"),
}


def _reads_as_number(tok: str) -> bool:
    try:
        float(tok)
    except ValueError:
        return re.fullmatch(r"\d+k\d+", tok) is not None
    return True


class EnumTableTest(unittest.TestCase):
    def test_a_parameter_whose_default_is_a_word_is_an_enum(self):
        for code, names in FX_PARAMS.items():
            for name, default in zip(names, FX.fx_defaults(code), strict=False):
                if not _reads_as_number(default):
                    with self.subTest(code=code, name=name):
                        self.assertIn(name, FX_ENUM_PARAMS.get(code, ()))

    def test_the_enums_whose_default_reads_as_a_number_are_the_protocols_41(self):
        found = {(code, name) for code, names in FX_ENUM_PARAMS.items() for name in names
                 if _reads_as_number(FX.fx_defaults(code)[FX_PARAMS[code].index(name)])}
        listed = {(code, name) for code, names in NUMBER_SHAPED_ENUMS.items() for name in names}
        self.assertEqual(len(listed), 41)
        self.assertEqual(found, listed)

    def test_the_protocol_lists_142_enums(self):
        self.assertEqual(sum(len(names) for names in FX_ENUM_PARAMS.values()), 142)

    def test_every_enum_is_a_parameter_of_its_type(self):
        for code, names in FX_ENUM_PARAMS.items():
            for name in names:
                with self.subTest(code=code, name=name):
                    self.assertIn(name, FX_PARAMS[code])

    def test_every_desk_default_is_written_back_as_itself(self):
        sc = Scene.load(EXAMPLE)
        for code, names in FX_PARAMS.items():
            FX.set_fx_type(sc, 1, code)
            defaults = FX.fx_defaults(code)[:len(names)]
            with self.subTest(code=code):
                written = FX.set_fx_params(sc, 1, dict(zip(names, defaults, strict=True)))
                self.assertEqual(list(written.values()), defaults)


class NumberTest(unittest.TestCase):
    def setUp(self):
        self.sc = Scene.load(EXAMPLE)

    def test_what_is_not_a_number_is_refused_naming_it(self):
        for slot, code, name in ((1, "PLAT", "PreDelay"), (1, "PLAT", "Decay"),
                                 (1, "PLAT", "Damp"), (1, "PLAT", "Level"),
                                 (1, "PLAT", "HiCut"), (3, "D/CR", "Bal")):
            for tok in NOT_NUMBERS:
                before = self.sc.dump()
                with self.subTest(name=name, tok=tok):
                    with self.assertRaises(ValueError) as cm:
                        FX.set_fx_params(self.sc, slot, {name: tok})
                    self.assertIn(f"{code} {name!r} = {tok!r}", str(cm.exception))
                    self.assertEqual(self.sc.dump(), before)

    def test_a_number_that_is_not_finite_is_refused(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "'Decay'"):
                FX.set_fx_params(self.sc, 1, {"Decay": value})

    def test_a_number_is_written_like_the_default(self):
        cases = [("HiCut", "6k5", "6k5"), ("Damp", "6k5", "6k50"), ("Damp", "8k00", "8k00"),
                 ("HiCut", "8k0", "8k0"), ("HiCut", "8000", "8k0"), ("HiCut", "20k0", "20k0"),
                 ("HiCut", "800", "800"), ("PreDelay", "1k5", "1500"), ("Decay", ".5", "0.50"),
                 ("Decay", "1e1", "10.00"), ("Level", "+3", "3.0"), ("Decay", 2.5, "2.50")]
        for name, value, want in cases:
            with self.subTest(name=name, value=value):
                self.assertEqual(FX.set_fx_params(self.sc, 1, {name: value}), {name: want})
                self.assertEqual(self.sc.get("/fx/1/par").args[FX.param_names("PLAT").index(name)],
                                 want)

    def test_the_message_gives_the_default(self):
        for name, tok, msg in (
                ("Decay", "banana", "PLAT 'Decay' = 'banana': not a number (the default is 2.11)"),
                ("PreDelay", "8k", "PLAT 'PreDelay' = '8k': not a number (the default is 32)"),
                ("HiCut", "bright",
                 "PLAT 'HiCut' = 'bright': not a number (the default is 7k2, or 7200)"),
                ("Decay", "inf", "PLAT 'Decay' = 'inf': not a finite number (the default is 2.11)")):
            with self.subTest(tok=tok), self.assertRaises(ValueError) as cm:
                FX.set_fx_params(self.sc, 1, {name: tok})
            self.assertEqual(str(cm.exception), msg)

    def test_khz_shorthand_is_refused_with_the_forms_to_type(self):
        for name, tok, forms in (("HiCut", "8k", "type 8000 or 8k0"),
                                 ("HiCut", "7.2k", "type 7200 or 7k2"),
                                 ("Damp", "8k", "type 8000 or 8k00")):
            with self.subTest(name=name, tok=tok):
                with self.assertRaises(ValueError) as cm:
                    FX.set_fx_params(self.sc, 1, {name: tok})
                self.assertEqual(str(cm.exception),
                                 f"PLAT {name!r} = {tok!r}: not a number; "
                                 f"for {tok[:-1]} kHz {forms}")

    def test_one_bad_value_writes_none_of_the_others(self):
        before = self.sc.dump()
        with self.assertRaises(ValueError):
            FX.set_fx_params(self.sc, 1, {"Decay": 2.5, "HiCut": "8k"})
        self.assertEqual(self.sc.dump(), before)

    def test_a_khz_figure_too_large_for_a_float_gets_no_forms(self):
        tok = "9" * 400 + "k"
        with self.assertRaises(ValueError) as cm:
            FX.set_fx_params(self.sc, 1, {"HiCut": tok})
        self.assertEqual(str(cm.exception),
                         f"PLAT 'HiCut' = {tok!r}: not a number (the default is 7k2, or 7200)")


class TooLargeTest(unittest.TestCase):
    def test_an_integer_too_large_for_a_float_is_refused_naming_it(self):
        for code, name in (("PLAT", "Decay"), ("DLY", "Factor L"), ("GEQ", "20")):
            sc = Scene.load(EXAMPLE)
            FX.set_fx_type(sc, 1, code)
            before = sc.dump()
            for value in (PAST_FLOAT, -PAST_FLOAT):
                with self.subTest(code=code, negative=value < 0):
                    with self.assertRaises(ValueError) as cm:
                        FX.set_fx_params(sc, 1, {name: value})
                    self.assertEqual(str(cm.exception), f"{code} {name!r} = {value}: too large")
                    self.assertEqual(sc.dump(), before)

    def test_it_writes_none_of_the_others(self):
        sc = Scene.load(EXAMPLE)
        before = sc.dump()
        with self.assertRaises(ValueError):
            FX.set_fx_params(sc, 1, {"Decay": 2.5, "HiCut": PAST_FLOAT})
        self.assertEqual(sc.dump(), before)

    def test_the_largest_integer_a_float_holds_is_still_a_number(self):
        sc = Scene.load(EXAMPLE)
        written = FX.set_fx_params(sc, 1, {"Decay": int(sys.float_info.max)})["Decay"]
        self.assertEqual(float(written), sys.float_info.max)


class EnumTest(unittest.TestCase):
    def test_an_enum_takes_its_token_as_typed(self):
        for code, name, tok in (("DLY", "Factor L", "1/2"), ("ULC", "Ratio", "ALL"),
                                ("PQ5", "Mid Freq", "2k"), ("CMB", "Ratio", "LIM"),
                                ("D/CR", "Pattern", "1/4X"), ("3TAP", "Factor A", "3/2"),
                                ("P1A", "Hi Freq", "16k"), ("MODD", "Setup", "PAR")):
            sc = Scene.load(EXAMPLE)
            FX.set_fx_type(sc, 1, code)
            with self.subTest(code=code, name=name):
                self.assertEqual(FX.set_fx_params(sc, 1, {name: tok}), {name: tok})


class EntryPointTest(unittest.TestCase):
    def _run(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = main(list(argv))
        return rc, err.getvalue()

    def test_set_fx_and_a_snippet_edit_exit_1_with_nothing_written(self):
        with tempfile.TemporaryDirectory() as d:
            for out, argv in ((os.path.join(d, "o.scn"), ["set-fx", EXAMPLE, "1", "--set",
                                                          "HiCut=8k"]),
                              (os.path.join(d, "o.snp"), ["snippet", EXAMPLE, "--edit",
                                                          "set-fx 1 --set HiCut=8k"])):
                with self.subTest(cmd=argv[0]):
                    rc, err = self._run(*argv, "-o", out)
                    self.assertEqual(rc, 1)
                    for part in ("'HiCut'", "'8k'", "8000", "8k0"):
                        self.assertIn(part, err)
                    self.assertFalse(os.path.exists(out))

    def test_set_fx_writes_the_desk_form(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o.scn")
            rc, _ = self._run("set-fx", EXAMPLE, "1", "--set", "Damp=6k5", "-o", out)
            self.assertEqual(rc, 0)
            self.assertEqual(Scene.load(out).get("/fx/1/par").args[3], "6k50")

    def test_a_plan_exits_2_with_nothing_written(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"fx": {"1": {"params": {"Decay": "banana"}}}}, fh)
            rc, err = self._run("band-setup", EXAMPLE, plan, "-o", out)
            self.assertEqual(rc, 2)
            self.assertIn("plan failed, nothing written", err)
            self.assertIn("'Decay'", err)
            self.assertFalse(os.path.exists(out))

    def test_a_plan_integer_too_large_for_a_float_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            for spec in ({"params": {"Decay": PAST_FLOAT}},
                         {"type": "DLY", "params": {"Factor L": -PAST_FLOAT}},
                         {"type": "GEQ", "params": {"20": PAST_FLOAT}}):
                with self.subTest(param=next(iter(spec["params"]))):
                    with open(plan, "w", encoding="utf-8") as fh:
                        json.dump({"fx": {"1": spec}}, fh)
                    rc, err = self._run("band-setup", EXAMPLE, plan, "-o", out)
                    self.assertEqual(rc, 2)
                    self.assertIn("plan failed, nothing written", err)
                    self.assertIn("too large", err)
                    self.assertFalse(os.path.exists(out))

    def test_a_plan_number_that_is_not_finite_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            for spec in ({"params": {"Decay": float("inf")}},
                         {"type": "DLY", "params": {"Factor L": float("nan")}}):
                with self.subTest(param=next(iter(spec["params"]))):
                    with open(plan, "w", encoding="utf-8") as fh:
                        json.dump({"fx": {"1": spec}}, fh)
                    rc, err = self._run("band-setup", EXAMPLE, plan, "-o", out)
                    self.assertEqual(rc, 2)
                    self.assertIn("must be finite", err)
                    self.assertFalse(os.path.exists(out))

    def test_a_plan_enum_outside_its_tokens_exits_2_with_nothing_written(self):
        ratios = "1.1 1.2 1.3 1.5 1.7 2 2.5 3 3.5 4 5 7 10 LIM"
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            for value in ("LIM", "banana", "2k0", "1/2"):
                with self.subTest(value=value):
                    with open(plan, "w", encoding="utf-8") as fh:
                        json.dump({"fx": {"1": {"type": "CMB", "params": {"Ratio": value}}}}, fh)
                    if os.path.exists(out):
                        os.remove(out)
                    rc, err = self._run("band-setup", EXAMPLE, plan, "-o", out)
                    if value == "LIM":
                        self.assertEqual(rc, 0)
                        self.assertEqual(Scene.load(out).get("/fx/1/par").args[10], value)
                        continue
                    self.assertEqual((rc, err), (2, "plan failed, nothing written: CMB 'Ratio' = "
                                                    f"{value!r}: one of {ratios}\n"))
                    self.assertFalse(os.path.exists(out))

    def test_a_plan_writes_an_enum_token(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"fx": {"1": {"type": "DLY", "params": {"Factor L": "1/2"}}}}, fh)
            rc, _ = self._run("band-setup", EXAMPLE, plan, "-o", out)
            self.assertEqual(rc, 0)
            self.assertEqual(Scene.load(out).get("/fx/1/par").args[3], "1/2")


if __name__ == "__main__":
    unittest.main()
