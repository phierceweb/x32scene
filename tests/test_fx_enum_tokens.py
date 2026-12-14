"""An FX parameter with a fixed set of values takes a token from that set, as the desk
writes it, and nothing else: not a number, not another spelling."""

import contextlib
import glob
import io
import json
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services import fx as FX
from x32scene.tables_fx import FX_ENUM_PARAMS, FX_ENUM_VALUES, FX_PARAMS

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
EXAMPLE = os.path.join(FIX, "example.scn")
P1A_HI = "3k 4k 5k 8k 10k 12k 16k"
CMB_RATIO = "1.1 1.2 1.3 1.5 1.7 2 2.5 3 3.5 4 5 7 10 LIM"

# FX_ENUM_PARAMS as 0.13.0 shipped it: the names, in /fx/N/par order
ENUM_NAMES = {
    "3TAP": "Factor A|Factor B|Cross Feed|Mono|Dry",
    "4TAP": "Factor A|Factor B|Factor C|Cross Feed|Mono|Dry",
    "AMP": "Cabinet",
    "AMP2": "Cabinet A|Cabinet B",
    "CMB": "Active|Band Solo|Autorelease|SBC On|Xover Slope|Ratio|Band 1 Lock|Band 2 Lock|Band 3 Lock|Band 4 Lock|Band 5 Lock|Meter Mode",
    "CMB2": "Active A|Band Solo A|Autorelease A|SBC On A|Xover Slope A|Ratio A|Band 1 Lock A|Band 2 Lock A|Band 3 Lock A|Band 4 Lock A|Band 5 Lock A|Meter Mode A|Active B|Band Solo B|Autorelease B|SBC On B|Xover Slope B|Ratio B|Band 1 Lock B|Band 2 Lock B|Band 3 Lock B|Band 4 Lock B|Band 5 Lock B|Meter Mode B",
    "D/CR": "Pattern",
    "D/FL": "Pattern",
    "D/RV": "Pattern",
    "DES": "Voice|Mode",
    "DES2": "Voice A|Voice B",
    "DIMC": "Active|Mode|Dry|Mode 1|Mode 2|Mode 3|Mode 4",
    "DLY": "Mode|Factor L|Factor R",
    "EDI": "Active|Stereo Input|Stereo Output",
    "ENH": "Solo",
    "ENH2": "Solo A|Solo B",
    "EXC": "Solo",
    "EXC2": "Solo A|Solo B",
    "FAC": "Active",
    "FAC1M": "Active",
    "FAC2": "Active A|Active B",
    "FILT": "Mode|Wave|4 Pole|Side Chain",
    "LEC": "Active|Mode",
    "LEC2": "Active A|Mode A|Active B|Mode B",
    "LIM": "Stereo Link|Auto Gain",
    "MODD": "Delay|Setup|Type",
    "P1A": "Active|Lo Freq|Hi Freq|Att Freq|Transformer",
    "P1A2": "Active A|Lo Freq A|Hi Freq A|Att Freq A|Transformer A|Active B|Lo Freq B|Hi Freq B|Att Freq B|Transformer B",
    "PQ5": "Active|Lo Freq|Mid Freq|Hi Freq|Transformer",
    "PQ5S": "Active A|Lo Freq A|Mid Freq A|Hi Freq A|Transformer A|Active B|Lo Freq B|Mid Freq B|Hi Freq B|Transformer B",
    "ROTA": "Stop|Slow",
    "SON": "Active A|Active B",
    "SUB": "Active A|Range A|Active B|Range B",
    "ULC": "Active|Ratio",
    "ULC2": "Active A|Ratio A|Active B|Ratio B",
    "VREV": "Vintage|Position",
    "VRM": "Freeze",
}


def _run(*argv: str) -> tuple[int, str]:
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        rc = main(list(argv))
    return rc, err.getvalue()


def _slot_tokens(text: str):
    """(code, name, token) for every enum parameter of every typed FX slot in a scene."""
    sc = Scene.parse(text)
    for slot in range(1, 9):
        tline, par = sc.get(f"/fx/{slot}"), sc.get(f"/fx/{slot}/par")
        if tline is None or par is None or not tline.args:
            continue
        code = tline.args[0]
        for name in FX_ENUM_VALUES.get(code, {}):
            i = FX_PARAMS[code].index(name)
            if i < len(par.args):
                yield code, name, par.args[i]


def _scene_with(code: str, d: str) -> str:
    sc = Scene.load(EXAMPLE)
    FX.set_fx_type(sc, 1, code)
    path = os.path.join(d, f"{code}.scn")
    sc.save(path)
    return path


class TokenSetTest(unittest.TestCase):
    def test_enum_params_unchanged(self):
        self.assertEqual(FX_ENUM_PARAMS, {c: tuple(n.split("|")) for c, n in ENUM_NAMES.items()})

    def test_meter_mode_is_in_the_desk_order(self):
        """Read back by index from an X32RACK, firmware 4.06; the protocol lists GR SBC PEAK."""
        for code, name in (("CMB", "Meter Mode"), ("CMB2", "Meter Mode A"),
                           ("CMB2", "Meter Mode B")):
            with self.subTest(code=code, name=name):
                self.assertEqual(FX_ENUM_VALUES[code][name], ("GR", "PEAK", "SBC"))

    def test_every_default_enum_token_is_in_its_set(self):
        for code, sets in FX_ENUM_VALUES.items():
            defaults = FX.fx_defaults(code)
            for name, tokens in sets.items():
                with self.subTest(code=code, name=name):
                    self.assertIn(defaults[FX_PARAMS[code].index(name)], tokens)

    def test_every_fixture_enum_token_is_in_its_set(self):
        seen = 0
        for path in glob.glob(os.path.join(FIX, "*.scn")):
            with open(path, encoding="utf-8") as fh:
                for code, name, tok in _slot_tokens(fh.read()):
                    seen += 1
                    with self.subTest(file=os.path.basename(path), code=code, name=name):
                        self.assertIn(tok, FX_ENUM_VALUES[code][name])
        self.assertGreater(seen, 0)

    @unittest.skipUnless(os.environ.get("X32SCENE_CORPUS"),
                         "set X32SCENE_CORPUS to a scene directory to run")
    def test_corpus_enum_tokens_are_in_their_sets(self):
        root = os.environ["X32SCENE_CORPUS"]
        paths = sorted(glob.glob(os.path.join(root, "**", "*.scn"), recursive=True))
        self.assertTrue(paths, f"no .scn file under {root}")
        for path in paths:
            with open(path, encoding="utf-8", newline="") as fh:
                for code, name, tok in _slot_tokens(fh.read()):
                    with self.subTest(file=os.path.relpath(path, root), code=code, name=name):
                        self.assertIn(tok, FX_ENUM_VALUES[code][name])


class RefusalTest(unittest.TestCase):
    def test_set_fx_refuses_a_number_for_an_enum(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "o.scn")
            self.assertEqual(_run("set-fx", _scene_with("P1A", d), "1", "--set", "Hi Freq=12000",
                                  "-o", out),
                             (1, f"x32scene: P1A 'Hi Freq' = '12000': one of {P1A_HI}\n"))
            self.assertFalse(os.path.exists(out))

    def test_a_snippet_edit_refuses_and_writes_a_token_as_typed(self):
        with tempfile.TemporaryDirectory() as d:
            scene, out = _scene_with("CMB", d), os.path.join(d, "o.snp")
            self.assertEqual(_run("snippet", scene, "--edit", "set-fx 1 --set Ratio=2.0", "-o", out),
                             (1, f"x32scene: CMB 'Ratio' = '2.0': one of {CMB_RATIO}\n"))
            self.assertFalse(os.path.exists(out))
            self.assertEqual(_run("snippet", scene, "--edit", "set-fx 1 --set Ratio=2.5", "-o", out),
                             (0, ""))
            self.assertEqual(Scene.load(out).get("/fx/1/par").args[10], "2.5")

    def test_a_plan_refuses_with_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "o.scn")
            for value, said in (("12000", "'12000'"), (12000, "12000")):
                with self.subTest(value=value):
                    with open(plan, "w", encoding="utf-8") as fh:
                        json.dump({"fx": {"1": {"type": "P1A", "params": {"Hi Freq": value}}}}, fh)
                    self.assertEqual(_run("band-setup", EXAMPLE, plan, "-o", out),
                                     (2, "plan failed, nothing written: P1A 'Hi Freq' = "
                                         f"{said}: one of {P1A_HI}\n"))
                    self.assertFalse(os.path.exists(out))

    def test_wrong_spellings_refused(self):
        for code, name, value, tokens in (("CMB", "Active", "on", "OFF ON"),
                                          ("CMB", "Ratio", "2.0", CMB_RATIO),
                                          ("P1A", "Hi Freq", "12k0", P1A_HI),
                                          ("P1A", "Lo Freq", 20, "20 30 60 100"),
                                          ("CMB", "Ratio", True, CMB_RATIO)):
            sc = Scene.load(EXAMPLE)
            FX.set_fx_type(sc, 1, code)
            before = sc.dump()
            said = f"{code} {name!r} = {value!r}: one of {tokens}"
            with self.subTest(code=code, name=name, value=value):
                with self.assertRaises(ValueError) as cm:
                    FX.set_fx_params(sc, 1, {name: value})
                self.assertEqual(str(cm.exception), said)
                if isinstance(value, str):
                    with self.assertRaises(ValueError) as cm:
                        FX.set_fx_param(sc, 1, name, value)
                    self.assertEqual(str(cm.exception), said)
                self.assertEqual(sc.dump(), before)

    def test_every_token_of_every_set_writes_as_typed(self):
        for code, sets in FX_ENUM_VALUES.items():
            for name, tokens in sets.items():
                for tok in tokens:
                    sc = Scene.load(EXAMPLE)
                    FX.set_fx_type(sc, 1 if code not in FX.FX_SIDE_RACK_TYPES else 5, code)
                    slot = 1 if code not in FX.FX_SIDE_RACK_TYPES else 5
                    with self.subTest(code=code, name=name, tok=tok):
                        self.assertEqual(FX.set_fx_params(sc, slot, {name: tok}), {name: tok})
                        par = sc.get(f"/fx/{slot}/par").args
                        self.assertEqual(par[FX_PARAMS[code].index(name)], tok)


if __name__ == "__main__":
    unittest.main()
