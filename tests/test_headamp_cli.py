"""`set-headamp`: a head amp's gain and +48V by channel or by input, as a command and as a snippet
--edit.

Fixture facts the cases lean on, in example.scn: channel 5 reads `/headamp/004 +26.0 OFF`, which is
local input 5; 11/12 are linked and read 010 and 011, both `+37.0 ON`; 29's source is OFF; no channel
reads AES50-A input 21, `/headamp/052`; every /config/linkcfg preference is ON.
"""

import os
import shutil
import tempfile
import unittest

from tests.test_headamp import EXAMPLE, HADLY_OFF, STEP, changed, example, run
from x32scene import Scene

PRESET = os.path.join(os.path.dirname(EXAMPLE), "example.chn")
SNIPPET = os.path.join(os.path.dirname(EXAMPLE), "example.snp")
TEN, ELEVEN = {"/headamp/010": ["+20.0", "ON"]}, {"/headamp/011": ["+20.0", "ON"]}


class SetHeadampCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.out = d.name, os.path.join(d.name, "out.scn")

    def scene(self, *raws, drop=None):
        path = os.path.join(self.dir, "in.scn")
        example(*raws, drop=drop).save(path)
        return path

    def edits(self, argv, said, lines, scene=EXAMPLE):
        code, text, err = run("set-headamp", scene, *argv, "-o", self.out, "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(text, f"set {said}; wrote {self.out}\n"
                               "LOAD-TEST on the console before a gig.\n")
        self.assertEqual(changed(Scene.load(scene), Scene.load(self.out)), lines)

    def refused(self, argv, message, scene=EXAMPLE):
        code, text, err = run("set-headamp", scene, *argv, "-o", self.out)
        self.assertEqual((code, text), (1, ""))
        self.assertIn(message, err)
        self.assertFalse(os.path.exists(self.out))

    def test_by_channel(self):
        self.edits(["5", "--gain", "30", "--phantom", "ON"],
                   "/headamp/004 (Local input 5): gain +30.0, phantom ON",
                   {"/headamp/004": ["+30.0", "ON"]})

    def test_by_input(self):
        scene = self.scene("/headamp/052 +9.5 OFF")
        for source in ("aes50-a 21", "AES50-A input 21", "53"):
            with self.subTest(source=source):
                self.edits(["--input", source, "--phantom", "on"],
                           "/headamp/052 (AES50-A input 21): phantom ON",
                           {"/headamp/052": ["+9.5", "ON"]}, scene)

    def test_a_linked_pair(self):
        for argv, said, lines in (
                (["11", "--gain", "20"],
                 "/headamp/010 (Local input 11): gain +20.0 (mirrored to /headamp/011)", TEN | ELEVEN),
                (["--input", "local 12", "--phantom", "Off"],
                 "/headamp/011 (Local input 12): phantom OFF (mirrored to /headamp/010)",
                 {"/headamp/010": ["+37.0", "OFF"], "/headamp/011": ["+37.0", "OFF"]})):
            with self.subTest(argv=argv):
                self.edits(argv, said, lines)

    def test_one_side_alone(self):
        said = "/headamp/010 (Local input 11): gain +20.0"
        for argv in (["11"], ["--input", "local 11"]):
            with self.subTest(argv=argv):
                self.edits([*argv, "--gain", "20", "--no-link"], said, TEN)
                self.edits([*argv, "--gain", "20"], said, TEN, self.scene(HADLY_OFF))

    def test_every_head_amp_mirrored_to_is_named(self):
        shared = self.scene('/ch/05/config "Rack 1" 6 YEi 11',
                            "/config/chlink OFF OFF ON OFF OFF ON OFF ON OFF OFF OFF OFF OFF ON OFF ON")
        self.edits(["11", "--gain", "20"],
                   "/headamp/010 (Local input 11): gain +20.0 (mirrored to /headamp/005, /headamp/011)",
                   TEN | ELEVEN | {"/headamp/005": ["+20.0", "OFF"]}, shared)

    def test_a_negative_zero(self):
        self.edits(["5", "--gain", "-0"], "/headamp/004 (Local input 5): gain +0.0",
                   {"/headamp/004": ["+0.0", "OFF"]})

    def test_refusals(self):
        both = "name a channel or --input SOURCE, not both"
        for argv, message in (
                (["5", "--gain", "7.3"], f"{STEP}, got 7.3"), (["5", "--gain", "nan"], STEP),
                (["5", "--gain", "inf"], STEP), (["--input", "local 5", "--gain", "61"], STEP),
                (["5"], "nothing to set: pass at least one of --gain --phantom"),
                (["--gain", "30"], "name a channel 1-32 or --input SOURCE"),
                (["5", "--input", "local 5", "--gain", "30"], both),
                (["0", "--input", "local 5", "--gain", "30"], both),
                (["5", "--input", "", "--gain", "30"], both),
                (["33", "--gain", "30"], "channel must be 1-32, got 33"),
                (["--input", "aesc 1", "--gain", "30"], "unknown input kind 'aesc'"),
                (["29", "--gain", "30"], "channel 29 has no head amp: its source is OFF"),
                (["--input", "card 7", "--gain", "30"],
                 "USB Card (DAW) 7 has no head amp: only a local or AES50 input has one")):
            with self.subTest(argv=argv):
                self.refused(argv, message)

    def test_a_short_or_missing_line_on_either_side(self):
        for path in ("/headamp/010", "/headamp/011"):
            with self.subTest(path=path):
                self.refused(["11", "--gain", "20"], f"{path} has 1 value(s)", self.scene(f"{path} +37.0"))
                self.refused(["11", "--gain", "20"], f"no {path}", self.scene(drop=path))

    def test_a_file_that_is_not_a_scene(self):
        odd = os.path.join(self.dir, "gig.bak")
        shutil.copy(EXAMPLE, odd)
        for path in (PRESET, SNIPPET, odd):
            with self.subTest(path=path):
                self.refused(["--input", "local 1", "--gain", "30"],
                             f"set-headamp edits a scene (.scn) only, not {path}", path)
        code, _, err = run("--kind", "scn", "set-headamp", odd, "5", "--gain", "30", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(changed(Scene.load(odd), Scene.load(self.out)), {"/headamp/004": ["+30.0", "OFF"]})

    def test_snippet_edit(self):
        out = os.path.join(self.dir, "gain.snp")
        for edit, said, body in (
                ("set-headamp 5 --gain 30", "set /headamp/004 (Local input 5): gain +30.0",
                 ["/headamp/004 +30.0 OFF"]),
                ("set-headamp --input 'local 11' --gain 20",
                 "set /headamp/010 (Local input 11): gain +20.0 (mirrored to /headamp/011)",
                 ["/headamp/010 +20.0 ON", "/headamp/011 +20.0 ON"])):
            with self.subTest(edit=edit):
                code, text, err = run("snippet", EXAMPLE, "-o", out, "--force", "--edit", edit)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(text.splitlines()[0], said)
                with open(out, encoding="utf-8") as fh:
                    self.assertEqual([ln for ln in fh.read().split("\n")[1:] if ln], body)

    def test_snippet_edit_refusals(self):
        out = os.path.join(self.dir, "gain.snp")
        for path, edit, message in (
                (EXAMPLE, "set-headamp 29 --gain 30", "channel 29 has no head amp: its source is OFF"),
                (EXAMPLE, "set-headamp --gain 30", "name a channel 1-32 or --input SOURCE"),
                (PRESET, "set-headamp --input 'local 1' --gain 30",
                 f"set-headamp edits a scene (.scn) only, not {PRESET}")):
            with self.subTest(edit=edit):
                code, text, err = run("snippet", path, "-o", out, "--edit", edit)
                self.assertEqual((code, text), (1, ""))
                self.assertIn(message, err)
                self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
