"""How a number FX parameter's value is written (decimals, sign, zero, k notation), checked
over every such parameter and generated values against the rules docs/format.md states,
each worked out from the value and the default alone."""

import os
import random
import unittest

from x32scene import Scene
from x32scene.services import fx as FX
from x32scene.tables_fx import FX_ENUM_PARAMS, FX_PARAMS

ROOT = os.path.dirname(os.path.dirname(__file__))
EXAMPLE = os.path.join(ROOT, "tests", "fixtures", "example.scn")
SENTENCE = ("under a default in `k` notation (`7k2` is 7200) a value from 1000 up keeps the "
            "default's digits after the `k`, while one below 1000 is a plain number, whole under "
            "a one-digit default such as `7k2` and with one decimal under a two-digit one such "
            "as `6k50`.")
DECIMALS = ("A number parameter keeps the format of the desk's default for its slot: the same "
            "decimals; under a signed default such as `-15`, a sign (`+5`), with zero written as "
            "desk files write it there, `+0`, or `0.0` with decimals; no minus on a value that "
            "rounds to zero; and under a default in `k` notation")
EDGES = (-1000.0, -0.4, -0.0, 0.0, 0.4, 0.5, 1.0, 99.95, 999.0, 999.4, 999.5, 999.95, 999.96,
         1000.0, 1000.4, 1004.9, 1005.0, 1049.0, 1050.0, 9999.4, 9999.5, 9999.95, 10000.0,
         19995.0, 20000.0, 22000.0)


def k_parameters() -> list[tuple[str, str, int]]:
    """(type, parameter, digits after the k) for every number parameter with a k default."""
    out = []
    for code, names in FX_PARAMS.items():
        defaults = FX.fx_defaults(code)
        for i, name in enumerate(names):
            if name not in FX_ENUM_PARAMS.get(code, ()) and "k" in defaults[i]:
                out.append((code, name, len(defaults[i].split("k")[1])))
    return out


def scene_with(code: str) -> tuple[Scene, int]:
    sc = Scene.load(EXAMPLE)
    for slot in (1, 5):
        try:
            FX.set_fx_type(sc, slot, code)
            return sc, slot
        except ValueError:
            continue
    raise AssertionError(f"no slot takes {code}")


def zero_token(default: str) -> str:
    """Zero as desk-written files write it under ``default``: ``+0`` under a whole signed one,
    else unsigned with the default's decimals (one under a two-digit ``k`` default)."""
    if "k" in default:
        return "0" if len(default.split("k")[1]) == 1 else "0.0"
    places = len(default.split(".")[1]) if "." in default else 0
    if default[:1] in "+-" and not places:
        return "+0"
    return f"0.{'0' * places}" if places else "0"


class KFormatTest(unittest.TestCase):
    def test_the_rule_is_documented(self):
        with open(os.path.join(ROOT, "docs", "format.md"), encoding="utf-8") as fh:
            self.assertTrue(SENTENCE in " ".join(fh.read().split()), SENTENCE)

    def test_every_k_parameter_over_generated_values(self):
        params = k_parameters()
        self.assertGreater(len(params), 40)
        rng = random.Random(20261204)
        values = list(EDGES) + [round(rng.uniform(-2000, 22000), rng.choice((0, 1, 2, 3)))
                                for _ in range(274)]
        cases = 0
        for code, name, digits in params:
            sc, slot = scene_with(code)
            for value in values:
                tok = FX.set_fx_params(sc, slot, {name: value})[name]
                cases += 1
                if value >= 1000:
                    shape, read = rf"\d+k\d{{{digits}}}", float(tok.replace("k", ".")) * 1000
                    step = 10 ** (3 - digits)
                else:
                    shape = r"-?\d+" if digits == 1 else r"-?\d+\.\d"
                    read, step = float(tok), 1 if digits == 1 else 0.1
                with self.subTest(code=code, name=name, value=value, tok=tok):
                    self.assertRegex(tok, rf"^{shape}$")
                    self.assertLessEqual(abs(read - value), step / 2 + 1e-9)
        self.assertGreaterEqual(cases, 10000)


class DecimalsTest(unittest.TestCase):
    def test_the_rule_is_documented(self):
        with open(os.path.join(ROOT, "docs", "format.md"), encoding="utf-8") as fh:
            self.assertTrue(DECIMALS in " ".join(fh.read().split()), DECIMALS)

    def test_every_plain_number_parameter_keeps_its_defaults_decimals(self):
        rng = random.Random(20261205)
        values = [0.0, -0.0, 0.04, -0.04, 0.5, -0.5, 1.0, -1.0, 999.995, 1000.0, 123456.789]
        values += [round(rng.uniform(-500, 500), rng.choice((0, 1, 2, 3, 4))) for _ in range(19)]
        cases = 0
        for code, names in FX_PARAMS.items():
            sc, slot = scene_with(code)
            defaults = FX.fx_defaults(code)
            for i, name in enumerate(names):
                default = defaults[i]
                if name in FX_ENUM_PARAMS.get(code, ()) or "k" in default:
                    continue
                places = len(default.split(".")[1]) if "." in default else 0
                shape = rf"^[+-]?\d+\.\d{{{places}}}$" if places else r"^[+-]?\d+$"
                for value in values:
                    tok = FX.set_fx_params(sc, slot, {name: value})[name]
                    cases += 1
                    with self.subTest(code=code, name=name, value=value, tok=tok):
                        self.assertRegex(tok, shape)
                        self.assertLessEqual(abs(float(tok) - value), 0.5 * 10 ** -places + 1e-9)
        self.assertGreaterEqual(cases, 10000)


class SignTest(unittest.TestCase):
    """Zero as desk-written files spell it under a signed default: `+0` whole, `0.0` with
    decimals; never a minus on zero; a sign on every other value under a signed default."""

    def test_the_fix_is_in_the_changelog(self):
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as fh:
            said = ("An FX number parameter's value that rounds to zero is written as desk files "
                    "write zero: `0.0` under a signed default with decimals, where it was "
                    "`+0.0`, and with no minus under a `k` default, where it was `-0` or `-0.0`.")
            self.assertTrue(said in " ".join(fh.read().split()), said)

    def test_every_number_parameter_signs_as_the_desk_does(self):
        rng = random.Random(20261206)
        values = [0.0, -0.0, 0.04, -0.04, 0.4, -0.4, 0.004, -0.004, 0.5, -0.5, 5.0, -5.0]
        values += [round(rng.uniform(-50, 50), rng.choice((0, 1, 2, 3))) for _ in range(28)]
        cases = 0
        for code, names in FX_PARAMS.items():
            sc, slot = scene_with(code)
            defaults = FX.fx_defaults(code)
            for i, name in enumerate(names):
                default = defaults[i]
                if name in FX_ENUM_PARAMS.get(code, ()):
                    continue
                signed = default[:1] in "+-" and default != "-0"
                for value in values:
                    tok = FX.set_fx_params(sc, slot, {name: value})[name]
                    cases += 1
                    with self.subTest(code=code, name=name, value=value, tok=tok):
                        if float(tok.replace("k", ".")) == 0:
                            self.assertEqual(tok, zero_token(default))
                        elif signed:
                            self.assertIn(tok[:1], "+-")
                        else:
                            self.assertNotEqual(tok[:1], "+")
        self.assertGreaterEqual(cases, 10000)


if __name__ == "__main__":
    unittest.main()
