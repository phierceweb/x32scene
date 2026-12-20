"""`set-eq --on/--off`: a strip's whole EQ switched, in the library, as a command and as a
snippet --edit.

Fixture facts the cases lean on: example.scn's ch 05 is unlinked with its EQ ON, ch 11/12 are a
linked pair, every /config/linkcfg preference is ON, and /dca/1 has no EQ.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.channelfx import set_eq_on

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


class SetEqOnTest(unittest.TestCase):
    def test_off_writes_one_token(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_eq_on(sc, 5, False), ["/ch/05"])
        self.assertEqual(changed(before, sc), {"/ch/05/eq": ["OFF"]})

    def test_a_linked_pair_mirrors_under_eq(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_eq_on(sc, 11, False), ["/ch/11", "/ch/12"])
        self.assertEqual(changed(before, sc), {"/ch/11/eq": ["OFF"], "/ch/12/eq": ["OFF"]})

    def test_eq_preference_off_edits_one_side(self):
        sc = Scene.load(EXAMPLE)
        sc.get("/config/linkcfg").set_arg(1, "OFF")
        before = Scene.parse(sc.dump())
        self.assertEqual(set_eq_on(sc, 11, False), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/eq": ["OFF"]})

    def test_a_linkcfg_line_short_of_eq_edits_one_side(self):
        text = "\n".join("/config/linkcfg ON" if ln.startswith("/config/linkcfg ") else ln
                         for ln in Scene.load(EXAMPLE).dump().split("\n"))
        before, sc = Scene.parse(text), Scene.parse(text)
        self.assertEqual(set_eq_on(sc, 11, False), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/eq": ["OFF"]})

    def test_no_link(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_eq_on(sc, 11, False, linked=False), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/eq": ["OFF"]})

    def test_every_family(self):
        for strip in ("/auxin/03", "/fxrtn/02", "/bus/11", "/mtx/04", "/main/st", "/main/m"):
            with self.subTest(strip=strip):
                before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
                on = before.get(f"{strip}/eq").args[0] == "OFF"
                self.assertEqual(set_eq_on(sc, strip, on, linked=False), [strip])
                self.assertEqual(changed(before, sc), {f"{strip}/eq": ["ON" if on else "OFF"]})

    def test_refusals_write_nothing(self):
        text = Scene.load(EXAMPLE).dump()
        for strip, on, error, said in ((5, "ON", ValueError, "on must be True or False"),
                                       (11, 1, ValueError, "on must be True or False"),
                                       ("/dca/1", True, KeyError, "no /dca/1/eq")):
            with self.subTest(strip=strip, on=on):
                sc = Scene.parse(text)
                with self.assertRaises(error) as cm:
                    set_eq_on(sc, strip, on)
                self.assertIn(said, str(cm.exception))
                self.assertEqual(sc.dump(), text)

    def test_a_missing_partner_line_writes_neither_side(self):
        text = "\n".join(ln for ln in Scene.load(EXAMPLE).dump().split("\n")
                         if not ln.startswith("/ch/12/eq "))
        sc = Scene.parse(text)
        with self.assertRaises(KeyError):
            set_eq_on(sc, 11, False)
        self.assertEqual(sc.dump(), text)


class SetEqOnCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.out = d.name, os.path.join(d.name, "out.scn")

    def written(self):
        return changed(Scene.load(EXAMPLE), Scene.load(self.out))

    def test_on_without_band(self):
        code, text, err = run("set-eq", EXAMPLE, "5", "--off", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("set 5 EQ off", text)
        self.assertEqual(self.written(), {"/ch/05/eq": ["OFF"]})

    def test_a_band_flag_without_band_is_refused(self):
        for flag in (["--type", "PEQ"], ["--freq", "100"], ["--gain", "3"], ["--q", "2"]):
            with self.subTest(flag=flag[0]):
                code, _, err = run("set-eq", EXAMPLE, "5", *flag, "-o", self.out)
                self.assertEqual(code, 1)
                self.assertIn("BAND is required with --type, --freq, --gain or --q", err)
                self.assertFalse(os.path.exists(self.out))

    def test_a_band_with_only_on_or_off_is_refused(self):
        code, _, err = run("set-eq", EXAMPLE, "5", "2", "--on", "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("BAND takes --type, --freq, --gain or --q", err)
        self.assertFalse(os.path.exists(self.out))

    def test_band_and_on_together(self):
        code, text, err = run("set-eq", EXAMPLE, "5", "2", "--gain", "3", "--off", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("set 5 EQ band 2, EQ off", text)
        written = self.written()
        self.assertEqual(sorted(written), ["/ch/05/eq", "/ch/05/eq/2"])
        self.assertEqual(written["/ch/05/eq"], ["OFF"])

    def test_band_only_leaves_the_eq_switch(self):
        src = os.path.join(self.dir, "eq-off.scn")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(Scene.load(EXAMPLE).dump().replace("/ch/05/eq ON\n", "/ch/05/eq OFF\n")
                     .replace("/ch/11/eq ON\n", "/ch/11/eq OFF\n"))
        for argv, want in ((["5", "2", "--gain", "3"], {"/ch/05/eq/2": ["PEQ", "351.6", "+3.00", "0.9"]}),
                           (["11", "3", "--q", "2"], {"/ch/11/eq/3": ["PEQ", "2k89", "-1.75", "2.0"],
                                                      "/ch/12/eq/3": ["PEQ", "2k89", "-1.75", "2.0"]})):
            with self.subTest(argv=argv):
                code, text, err = run("set-eq", src, *argv, "-o", self.out, "--force")
                self.assertEqual((code, err), (0, ""))
                self.assertIn(f"set {argv[0]} EQ band {argv[1]}", text)
                self.assertEqual(changed(Scene.load(src), Scene.load(self.out)), want)

    def test_snippet_edit_carries_eq_on(self):
        out = os.path.join(self.dir, "eq.snp")
        code, text, err = run("snippet", EXAMPLE, "-o", out, "--edit", "set-eq 5 --off")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("set 5 EQ off", text)
        with open(out, encoding="utf-8") as fh:
            body = [ln for ln in fh.read().split("\n")[1:] if ln]
        self.assertEqual(body, ["/ch/05/eq OFF"])


if __name__ == "__main__":
    unittest.main()
