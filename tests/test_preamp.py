"""`set-preamp`: a strip's trim and polarity, in the library, as a command and as a snippet --edit.

Fixture facts the cases lean on: example.scn's `/ch/05/preamp +0.0 OFF ON 24  75`,
`/auxin/03/preamp +0.0 OFF`, ch 11/12 a linked pair, every /config/linkcfg preference ON, and
no `/preamp` line on an FX return or a bus.
"""

import contextlib
import io
import math
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.preamp import set_preamp, trim_token

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def changed(before, after):
    return {a.path: b.args for a, b in zip(before.lines, after.lines, strict=True) if a.raw != b.raw}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class TrimTokenTest(unittest.TestCase):
    def test_trim_tokens(self):
        for db, token in ((18, "+18.0"), (-18, "-18.0"), (5.5, "+5.5"), (-5.5, "-5.5"), (0, "+0.0"),
                          (-0.0, "+0.0"), (0.5, "+0.5"), (-0.5, "-0.5")):
            with self.subTest(db=db):
                self.assertEqual(trim_token(db), token)

    def test_trim_refusals(self):
        for db in (0.25, 18.5, -18.5, math.nan, math.inf, -math.inf, True, "3", None, 10**400, -10**400):
            with self.subTest(db=db):
                with self.assertRaises(ValueError) as cm:
                    trim_token(db)
                self.assertIn("trim must be a multiple of 0.5 dB from -18 to +18", str(cm.exception))


class SetPreampTest(unittest.TestCase):
    def test_invert_keeps_the_low_cut(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_preamp(sc, 5, invert=True), ["/ch/05"])
        self.assertEqual(changed(before, sc), {"/ch/05/preamp": ["+0.0", "ON", "ON", "24", "75"]})

    def test_trim_alone(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        set_preamp(sc, 5, trim=12)
        self.assertEqual(changed(before, sc), {"/ch/05/preamp": ["+12.0", "OFF", "ON", "24", "75"]})

    def test_aux_in_line(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_preamp(sc, "/auxin/03", trim=-5.5, invert=True), ["/auxin/03"])
        self.assertEqual(changed(before, sc), {"/auxin/03/preamp": ["-5.5", "ON"]})

    def test_no_preamp_line_is_refused(self):
        text = Scene.load(EXAMPLE).dump()
        for strip in ("/fxrtn/02", "/bus/01"):
            with self.subTest(strip=strip):
                sc = Scene.parse(text)
                with self.assertRaises(KeyError) as cm:
                    set_preamp(sc, strip, trim=3)
                self.assertIn(f"no {strip}/preamp", str(cm.exception))
                self.assertEqual(sc.dump(), text)

    def test_a_matrix_polarity_line_is_refused(self):
        text = Scene.load(EXAMPLE).dump().replace("/config/mtxlink OFF OFF OFF",
                                                  "/config/mtxlink ON OFF OFF")
        for strip, kw in (("/mtx/01", {"trim": 3}), ("/mtx/02", {"trim": -0.0}),
                          ("/mtx/01", {"invert": True}), ("/mtx/02", {"invert": False, "linked": False})):
            with self.subTest(strip=strip, kw=kw):
                sc = Scene.parse(text)
                with self.assertRaises(ValueError) as cm:
                    set_preamp(sc, strip, **kw)
                self.assertIn("set-preamp edits a channel or aux-in", str(cm.exception))
                self.assertEqual(sc.dump(), text)

    def test_value_refusals_write_nothing(self):
        text = Scene.load(EXAMPLE).dump()
        for kw in ({"trim": 3, "invert": "ON"}, {"trim": 3, "invert": 1}, {"trim": 0.25, "invert": True}):
            with self.subTest(kw=kw):
                sc = Scene.parse(text)
                with self.assertRaises(ValueError):
                    set_preamp(sc, 11, **kw)
                self.assertEqual(sc.dump(), text)

    def test_linked_pair_mirrors_under_hadly(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_preamp(sc, 11, trim=6, invert=True), ["/ch/11", "/ch/12"])
        self.assertEqual(changed(before, sc), {"/ch/11/preamp": ["+6.0", "ON", "ON", "12", "158"],
                                               "/ch/12/preamp": ["+6.0", "ON", "ON", "12", "158"]})

    def test_hadly_off_edits_one_side(self):
        sc = Scene.load(EXAMPLE)
        sc.get("/config/linkcfg").set_arg(0, "OFF")
        before = Scene.parse(sc.dump())
        self.assertEqual(set_preamp(sc, 11, trim=6), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/preamp": ["+6.0", "OFF", "ON", "12", "158"]})

    def test_no_link(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_preamp(sc, 11, invert=True, linked=False), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/preamp": ["+0.0", "ON", "ON", "12", "158"]})

    def test_a_short_partner_line_writes_neither_side(self):
        text = "\n".join("/ch/12/preamp +0.0" if ln.startswith("/ch/12/preamp ") else ln
                         for ln in Scene.load(EXAMPLE).dump().split("\n"))
        sc = Scene.parse(text)
        with self.assertRaises(IndexError):
            set_preamp(sc, 11, trim=6, invert=True)
        self.assertEqual(sc.dump(), text)


class SetPreampCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.out = d.name, os.path.join(d.name, "out.scn")

    def test_set_preamp(self):
        code, text, err = run("set-preamp", EXAMPLE, "5", "--trim", "-5.5", "--invert", "ON",
                              "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("edited 5", text)
        self.assertEqual(changed(Scene.load(EXAMPLE), Scene.load(self.out)),
                         {"/ch/05/preamp": ["-5.5", "ON", "ON", "24", "75"]})

    def test_a_quarter_step_is_refused(self):
        code, _, err = run("set-preamp", EXAMPLE, "5", "--trim", "0.25", "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("trim must be a multiple of 0.5 dB from -18 to +18, got 0.25", err)
        self.assertFalse(os.path.exists(self.out))

    def test_no_knob_is_refused(self):
        code, _, err = run("set-preamp", EXAMPLE, "5", "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("nothing to set: pass at least one of --trim --invert", err)
        self.assertFalse(os.path.exists(self.out))

    def test_a_matrix_is_refused(self):
        for argv in (["set-preamp", EXAMPLE, "/mtx/01", "--trim", "3", "-o", self.out],
                     ["snippet", EXAMPLE, "-o", self.out, "--edit", "set-preamp /mtx/02 --invert on"]):
            with self.subTest(argv=argv[0]):
                code, _, err = run(*argv)
                self.assertEqual(code, 1)
                self.assertIn("set-preamp edits a channel or aux-in", err)
                self.assertFalse(os.path.exists(self.out))

    def test_snippet_edit_carries_set_preamp(self):
        out = os.path.join(self.dir, "trim.snp")
        code, text, err = run("snippet", EXAMPLE, "-o", out, "--edit", "set-preamp 5 --trim 3")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("edited 5", text)
        with open(out, encoding="utf-8") as fh:
            body = [ln for ln in fh.read().split("\n")[1:] if ln]
        self.assertEqual(body, ["/ch/05/preamp +3.0 OFF ON 24 75"])


if __name__ == "__main__":
    unittest.main()
