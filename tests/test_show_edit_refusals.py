"""What ``show-edit`` refuses: one line, exit 1, no file."""

import json
import os
import unittest
from unittest import mock

from tests.night_bands import blue
from tests.show_edit_case import ShowEditCase
from x32scene import _cli_files, _cli_show_edit

ONE_WAY = "say the change one way: --from KEY with --bus or --path, --edit, or --band-plan"
EDIT = ("--edit", "set-fader 6 -9")
NOT_WITH_FROM = "--bus and --path go with --from KEY, the band to copy from, and with no other change"


class WordsTest(ShowEditCase):
    def test_how_the_change_is_said(self):
        plan = self.plan()
        for words, why in (
                ((), ONE_WAY),
                (("--to", "red"), ONE_WAY),
                ((*EDIT, "--from", "blue"), f"{ONE_WAY}; one run each"),
                ((*EDIT, "--band-plan", "x.json"), f"{ONE_WAY}; one run each"),
                (("--from", "blue", "--band-plan", "x.json"), f"{ONE_WAY}; one run each"),
                (("--bus", "3"), NOT_WITH_FROM), (("--path", "/ch/*"), NOT_WITH_FROM),
                ((*EDIT, "--bus", "3"), NOT_WITH_FROM), (("--from", "blue", *EDIT, "--path", "/ch/*"), NOT_WITH_FROM),
                (("--from", "blue"), "nothing to copy: --from takes --bus or --path"),
                (("--from", "blue", "--from", "red", "--bus", "3"), "one --from a run: blue, red"),
                (("--band-plan", "a.json", "--band-plan", "b.json"), "one --band-plan a run: a.json, b.json")):
            with self.subTest(words=words):
                self.assertEqual(self.refused(plan, *words), why)

    def test_which_scenes(self):
        plan = self.plan()
        for words, why in (
                ((*EDIT, "--to", "green"), "the plan has no band 'green': the keys are base, blue and red"),
                ((*EDIT, "--to", "Blue"), "the plan has no band 'Blue': the keys are base, blue and red"),
                (("--from", "green", "--bus", "3"), "the plan has no band 'green': the keys are base, blue and red"),
                (("--from", "blue", "--bus", "3", "--to", "red", "--to", "blue"),
                 "--to blue is the scene the change is copied --from")):
            with self.subTest(words=words):
                self.assertEqual(self.refused(plan, *words), why)

    def test_what_is_copied(self):
        plan = self.plan()
        for words, why in (
                (("--bus", "17"), "bus must be 1-16, got 17"),
                (("--path", "/headamp/00[01]", "--path", "/ch/33/*"), "--path '/ch/33/*' matches no line of blue's scene"),
                (("--path", "#*"), "--path '#*' matches no line of blue's scene")):
            with self.subTest(words=words):
                self.assertEqual(self.refused(plan, "--from", "blue", *words), why)

    def test_an_edit(self):
        plan = self.plan()
        strips = "the plan's own strips would no longer name the ones it means; run it on a scene file with -o OUT.scn"
        for text, why in (
                ("set-bus-link 3 off", "--edit cannot run set-bus-link: it changes a link line, which no row but row 1 "
                                       "can bring to the desk; run it on a scene file with -o OUT.scn"),
                ("move-inputs 1=33", "--edit cannot run move-inputs: it moves the inputs under the channels, and the "
                                     "head amps with them; run it on a scene file with -o OUT.scn"),
                ("swap-strips 1 2", f"--edit cannot run swap-strips: {strips}"),
                ("move-strip 1 2", f"--edit cannot run move-strip: {strips}"),
                ("reorder-strips 2 1", f"--edit cannot run reorder-strips: {strips}"),
                ("set-fader 6 -9 -o x.scn", "--edit takes no -o; the scene goes into the plan's pulls"),
                ("set-fader 6 -9 --out x.scn", "--edit takes no -o; the scene goes into the plan's pulls"),
                ("set-fader 6 -9 --out=x.scn", "--edit takes no -o; the scene goes into the plan's pulls")):
            with self.subTest(text=text):
                got = self.refused(plan, "--edit", text)
                self.assertEqual(got, f"{why}: {text!r}")
                self.assertNotIn("snippet", got)
        self.assertEqual(self.refused(plan, "--edit", "rename 6 'Rack"),
                         "bad --edit \"rename 6 'Rack\": No closing quotation")
        self.assertEqual(self.refused(plan, "--edit", "set-fader 6 loud"),
                         "base's scene: --edit 'set-fader 6 loud': could not convert string to float: 'loud'")
        for text in ("", "info", "set-fader"):
            with self.subTest(text=text):
                self.assertRegex(self.refused(plan, *EDIT, "--edit", text), "^(--edit must start with|bad --edit)")

    def test_a_band_plan(self):
        for plan, why in (
                ({"title": "X"}, 'b.json: "title" would name every scene alike: take it out'),
                ({"chanels": {}}, "b.json: unknown plan key(s): chanels"),
                ({"channels": {"6": {"fader": "loud"}}}, "b.json: channel 6"),
                ({"channels": {"6": {"preset": "none.chn"}}}, "base's scene: preset none.chn: No such file")):
            with self.subTest(plan=plan):
                path = self.dir / "b.json"
                path.write_text(json.dumps(plan), encoding="utf-8")
                self.assertTrue(self.refused(self.plan(), "--band-plan", str(path)).startswith(why))
        self.assertIn("No such file", self.refused(self.plan(), "--band-plan", str(self.dir / "gone.json")))
        self.assertIn("unknown plan key(s): accept, bands, base", self.refused(self.plan(), "--band-plan", self.plan()))


class NightTest(ShowEditCase):
    def test_a_plan_with_no_pulls(self):
        plan = self.plan()
        keys = json.loads((self.dir / "plan.json").read_text(encoding="utf-8"))
        del keys["pulls"]
        (self.dir / "plan.json").write_text(json.dumps(keys), encoding="utf-8")
        self.assertEqual(self.refused(plan, *EDIT),
                         'plan.json: the plan needs "pulls", the folder the changed scenes are written to')

    def test_a_plan_or_a_scene_no_show_command_takes(self):
        self.assertIn("cuez", self.refused(self.plan(cuez=[]), *EDIT))
        plan = self.plan()
        (self.dir / "red.scn").write_text("", encoding="utf-8")
        self.assertTrue(self.refused(plan, *EDIT, "--to", "blue").startswith("red's scene red.scn: "))

    def test_a_scene_that_refuses_the_change_is_named_and_none_is_written(self):
        cut = blue()
        cut.lines = [ln for ln in cut.lines if ln.path != "/ch/12/eq/4"]
        plan = self.plan({"blue": type(cut)(cut.lines)})
        self.assertEqual(self.refused(plan, "--from", "red", "--path", "/ch/12/eq/*"),
                         "blue's scene: /ch/12/eq/4: not in destination scene")
        said = self.refused(plan, *EDIT, "--edit", "set-eq 12 4 --gain 2")
        self.assertRegex(said, "^blue's scene: --edit 'set-eq 12 4 --gain 2': .*/ch/12/eq/4")


class WritingTest(ShowEditCase):
    def test_a_folder_that_cannot_be_made(self):
        plan = self.plan(pulls="base.scn/pulls")
        self.assertEqual(self.refused(plan, *EDIT), "base.scn/pulls: Not a directory; nothing written")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs a folder its owner cannot write to")
    def test_a_folder_that_takes_no_file(self):
        (self.dir / "shut").mkdir()
        (self.dir / "shut").chmod(0o500)
        self.addCleanup((self.dir / "shut").chmod, 0o700)
        for pulls in ("shut", "shut/pulls"):
            with self.subTest(pulls=pulls):
                self.assertEqual(self.refused(self.plan(pulls=pulls), *EDIT),
                                 f"{pulls}: Permission denied; nothing written")

    def test_a_file_that_cannot_be_written_takes_the_others_with_it(self):
        real, calls = _cli_files.atomic_write_bytes, []

        def second_fails(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise OSError(28, "No space left on device")
            real(path, data)
        for pulls in ("pulls", "a/b/pulls"):
            calls.clear()
            with self.subTest(pulls=pulls), mock.patch.object(_cli_files, "atomic_write_bytes", second_fails):
                self.assertRegex(self.refused(self.plan(pulls=pulls), *EDIT),
                                 r"^1 file\(s\) could not be written in .*, nothing written: blue ")
                self.assertFalse((self.dir / pulls.split("/")[0]).exists())

    def test_ctrl_c_while_it_writes(self):
        plan = self.plan()
        with mock.patch.object(_cli_show_edit, "write_all", side_effect=KeyboardInterrupt), \
             self.assertRaises(KeyboardInterrupt):
            self.run_cli("show-edit", plan, *EDIT)
        self.assertFalse((self.dir / "pulls").exists())


if __name__ == "__main__":
    unittest.main()
