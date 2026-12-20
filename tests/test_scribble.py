"""`set-scribble`: a strip's colour and icon, in the library, as a command and as a snippet --edit.

Fixture facts the cases lean on: example.scn's `/ch/05/config "Rack 1" 6 YEi 5`, ch 11/12 a
linked pair, `/dca/1/config "Drums" 8 WH`.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.transforms import colour_token, set_scribble
from x32scene.tables import SCRIBBLE_COLOURS

# every colour token a console (firmware 4.06) read back as written on a channel's config line,
# the source slot after it intact; a token it rejected would drop that slot
DESK_COLOURS = "OFF RD GN YE BL MG CY WH OFFi RDi GNi YEi BLi MGi CYi WHi"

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


def prefs_off():
    sc = Scene.load(EXAMPLE)
    sc.get("/config/linkcfg").set_arg(0, "OFF")
    for i in range(1, 4):
        sc.get("/config/linkcfg").set_arg(i, "OFF")
    return Scene.parse(sc.dump())


class SetScribbleTest(unittest.TestCase):
    def test_colour_keeps_name_icon_and_source(self):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        self.assertEqual(set_scribble(sc, 5, colour="red"), ["/ch/05"])
        self.assertEqual(changed(before, sc), {"/ch/05/config": ['"Rack 1"', "6", "RD", "5"]})

    def test_the_colours_are_the_desks(self):
        self.assertEqual(" ".join(SCRIBBLE_COLOURS), DESK_COLOURS)

    def test_names_and_case(self):
        for text, token in (("yellow", "YE"), ("YE", "YE"), ("ye", "YE"), ("yei", "YEi"),
                            ("Off", "OFF"), ("WHI", "WHi"), ("Magenta", "MG"), ("mgi", "MGi"),
                            ("OFFI", "OFFi")):
            with self.subTest(text=text):
                self.assertEqual(colour_token(text), token)

    def test_unknown_colours_are_refused(self):
        text = Scene.load(EXAMPLE).dump()
        for colour in ("pink", "", 'Y"E', 3, "MGii", " RD", "magentai"):
            with self.subTest(colour=colour):
                sc = Scene.parse(text)
                with self.assertRaises(ValueError) as cm:
                    set_scribble(sc, 5, colour=colour, icon=12)
                self.assertIn("RDi", str(cm.exception))
                self.assertEqual(sc.dump(), text)

    def test_icon_range(self):
        for icon in (1, 74):
            with self.subTest(icon=icon):
                sc = Scene.load(EXAMPLE)
                set_scribble(sc, 5, icon=icon)
                self.assertEqual(sc.get("/ch/05/config").args[1], str(icon))
        text = Scene.load(EXAMPLE).dump()
        for icon in (0, 75, True, "3", 2.0):
            with self.subTest(icon=icon):
                sc = Scene.parse(text)
                with self.assertRaises(ValueError) as cm:
                    set_scribble(sc, 5, colour="red", icon=icon)
                self.assertIn("icon must be a whole number 1-74", str(cm.exception))
                self.assertEqual(sc.dump(), text)

    def test_colour_mirrors_whatever_the_preferences(self):
        before = prefs_off()
        sc = Scene.parse(before.dump())
        self.assertEqual(set_scribble(sc, 11, colour="red"), ["/ch/11", "/ch/12"])
        self.assertEqual(changed(before, sc), {"/ch/11/config": ['"OH L"', "11", "RD", "11"],
                                               "/ch/12/config": ['"OH R"', "11", "RD", "12"]})
        sc = Scene.parse(before.dump())
        self.assertEqual(set_scribble(sc, 11, colour="red", linked=False), ["/ch/11"])
        self.assertEqual(changed(before, sc), {"/ch/11/config": ['"OH L"', "11", "RD", "11"]})
        for linked in (None, True, False):
            with self.subTest(linked=linked):
                sc = Scene.parse(before.dump())
                self.assertEqual(set_scribble(sc, 11, icon=30, linked=linked), ["/ch/11"])
                self.assertEqual(changed(before, sc), {"/ch/11/config": ['"OH L"', "30", "YEi", "11"]})
        sc = Scene.parse(before.dump())
        self.assertEqual(set_scribble(sc, 11, colour="red", icon=30), ["/ch/11", "/ch/12"])
        self.assertEqual(changed(before, sc), {"/ch/11/config": ['"OH L"', "30", "RD", "11"],
                                               "/ch/12/config": ['"OH R"', "11", "RD", "12"]})

    def test_every_family(self):
        for strip in ("/auxin/03", "/fxrtn/02", "/bus/13", "/mtx/01", "/main/st", "/main/m",
                      "/dca/1"):
            with self.subTest(strip=strip):
                before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
                want = list(before.get(f"{strip}/config").args)
                want[1:3] = ["12", "RD"]
                self.assertEqual(set_scribble(sc, strip, colour="red", icon=12, linked=False),
                                 [strip])
                self.assertEqual(changed(before, sc), {f"{strip}/config": want})
        self.assertEqual(want, ['"Drums"', "12", "RD"])

    def test_a_missing_or_short_line_writes_nothing(self):
        lines = Scene.load(EXAMPLE).dump().split("\n")
        for raw, error in ((None, KeyError), ('/ch/12/config "OH R"', IndexError)):
            with self.subTest(raw=raw):
                i = next(i for i, ln in enumerate(lines) if ln.startswith("/ch/12/config "))
                text = "\n".join(lines[:i] + ([] if raw is None else [raw]) + lines[i + 1:])
                sc = Scene.parse(text)
                with self.assertRaises(error):
                    set_scribble(sc, 11, colour="red", icon=3)
                self.assertEqual(sc.dump(), text)


class SetScribbleCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.out = d.name, os.path.join(d.name, "out.scn")

    def test_set_scribble(self):
        code, text, err = run("set-scribble", EXAMPLE, "5", "--colour", "red", "--icon", "12",
                              "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("set 5 colour RD, icon 12", text)
        self.assertEqual(changed(Scene.load(EXAMPLE), Scene.load(self.out)),
                         {"/ch/05/config": ['"Rack 1"', "12", "RD", "5"]})

    def test_a_mirrored_colour_is_named(self):
        code, text, _ = run("set-scribble", EXAMPLE, "11", "--colour", "cyan", "-o", self.out)
        self.assertEqual(code, 0)
        self.assertIn("set 11 colour CY (mirrored to /ch/12)", text)

    def test_no_knob_is_refused(self):
        code, _, err = run("set-scribble", EXAMPLE, "5", "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("nothing to set: pass at least one of --colour --icon", err)
        self.assertFalse(os.path.exists(self.out))

    def test_snippet_edit_carries_set_scribble(self):
        out = os.path.join(self.dir, "look.snp")
        code, text, err = run("snippet", EXAMPLE, "-o", out,
                              "--edit", "set-scribble 5 --colour red --icon 12")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("set 5 colour RD, icon 12", text)
        with open(out, encoding="utf-8") as fh:
            body = [ln for ln in fh.read().split("\n")[1:] if ln]
        self.assertEqual(body, ['/ch/05/config "Rack 1" 12 RD 5'])


if __name__ == "__main__":
    unittest.main()
