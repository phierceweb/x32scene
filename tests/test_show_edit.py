"""``show-edit``'s three ways of saying a change: each scene ends as the single-scene commands make
it, byte for byte, in a new file of its own."""

import json
import os
import shutil
import unittest
from contextlib import chdir

from tests.night_bands import PLAN, blue
from tests.show_edit_case import ShowEditCase
from x32scene import Scene

BAND_PLAN = {"channels": {"6": {"name": "Pad", "fader": -12.0}},
             "iem_sends": [{"strip": 6, "bus": 1, "level": -14.0, "on": True}]}


class WaysTest(ShowEditCase):
    def by_hand(self, key: str, *commands: list[str]) -> bytes:
        """``key``'s scene after ``commands``, each reading what the one before it wrote."""
        at = self.dir / f"{key}.scn"
        for n, words in enumerate(commands):
            made = self.dir / f"{key} by hand {n}.scn"
            rc, _, err = self.run_cli(*[str(at) if word == "SCENE" else word for word in words], "-o", str(made))
            self.assertEqual((rc, err), (0, ""))
            at = made
        return at.read_bytes()

    def same(self, change: list[str], commands: list[list[str]], to=("base", "blue", "red"), **keys) -> str:
        """``change`` writes for each of ``to`` what ``commands`` make of its scene, and no more."""
        rc, out, files = self.edit(self.plan(**{"accept": ["*"]} | keys), *change)
        self.assertEqual((rc, sorted(files)), (0, sorted(to)), out)
        for key, path in files.items():
            self.assertEqual(path.read_bytes(), self.by_hand(key, *commands), key)
        return out

    def test_from_a_band_with_a_mix_and_paths(self):
        scene = str(self.dir / "blue.scn")
        out = self.same(["--from", "blue", "--bus", "3", "--path", "/headamp/008", "--path", "/ch/09/eq/*"],
                        [["transplant", scene, "SCENE", "--bus", "3", "--path", "/headamp/008", "--path", "/ch/09/eq/*"]],
                        to=("base", "red"))
        self.assertEqual(out.count("carried 4 line(s) from blue's scene"), 2)   # both sides of 3/4

    def test_from_the_base(self):
        scene = str(self.dir / "base.scn")
        self.same(["--from", "base", "--path", "/ch/09/eq/2"],
                  [["transplant", scene, "SCENE", "--path", "/ch/09/eq/2"]], to=("blue", "red"))

    def test_edits_in_the_order_typed(self):
        out = self.same(["--edit", "set-fader 6 -9", "--edit", "set-user-in 30 'aes50-b 41'", "--edit", "set-fader 6 -12"],
                        [["set-fader", "SCENE", "6", "-9"], ["set-user-in", "SCENE", "30", "aes50-b 41"],
                         ["set-fader", "SCENE", "6", "-12"]])
        self.assertEqual(out.count("user-in slot 30: USB Card (DAW) 32 -> AES50-B input 41\n"), 3)
        self.assertEqual(out.count("    routing        user-in slot 30 AES50-B input 41 (was USB Card (DAW) 32)\n"), 3, out)

    def test_a_head_amp(self):
        self.same(["--edit", "set-headamp 9 --gain 20 --phantom on"],
                  [["set-headamp", "SCENE", "9", "--gain", "20", "--phantom", "on"]])

    def test_a_level_of_minus_infinity_in_either_spelling(self):
        self.same(["--edit", "set-fader 6 -oo", "--edit", "set-fader 2 oo"],
                  [["set-fader", "SCENE", "6", "-oo"], ["set-fader", "SCENE", "2", "oo"]])

    def test_an_edit_goes_by_each_scenes_own_links(self):
        linked = blue()
        linked.get("/config/chlink").set_arg(3, "ON")
        rc, out, files = self.edit(self.plan({"blue": linked}, accept=["*"]), "--edit", "set-comp 7 --thr -20",
                                   "--to", "blue", "--to", "red")
        self.assertEqual(rc, 0)
        self.assertEqual({key: self.moved(key, path) for key, path in files.items()},
                         {"blue": ["/ch/07/dyn", "/ch/08/dyn"], "red": ["/ch/07/dyn"]})
        self.assertEqual(out.count("(mirrored to /ch/08)"), 1)

    def moved(self, key: str, path) -> list[str]:
        was = Scene.load(str(self.dir / f"{key}.scn"))
        return [ln.path for ln in Scene.load(str(path)).lines if ln.raw != was.get(ln.path).raw]

    def test_an_edit_that_loads_a_preset(self):
        preset = os.path.join(os.path.dirname(__file__), "fixtures", "example.chn")
        with chdir(self.dir):   # as typed: a preset is found from here, not from the plan's folder
            shutil.copy(preset, "kick.chn")
            self.same(["--edit", "apply-preset 7 kick.chn --scope eq"],
                      [["apply-preset", "SCENE", "7", "kick.chn", "--scope", "eq"]])

    def test_a_band_plan(self):
        path = self.dir / "pad.json"
        path.write_text(json.dumps(BAND_PLAN), encoding="utf-8")
        out = self.same(["--band-plan", str(path)], [["band-setup", "SCENE", str(path)]])
        self.assertEqual(out.count("applied plan: "), 3)
        self.assertNotIn("applied plan: 0", out)
        self.assertRegex(out, r"\n +applied plan: 4 line\(s\) over 4 path\(s\)\n +wrote ")

    def test_a_band_plans_warning_is_told_for_each_scene(self):
        shutil.copy(os.path.join(os.path.dirname(__file__), "fixtures", "example.chn"), self.dir / "kick.chn")
        path = self.dir / "one side.json"
        path.write_text(json.dumps({"channels": {"11": {"preset": "kick.chn", "scopes": ["eq"]}}}), encoding="utf-8")
        out = self.same(["--band-plan", str(path)], [["band-setup", "SCENE", str(path)]])
        self.assertEqual(out.count("the stereo-linked ch12 is not given the same preset"), 3)


class TargetsTest(ShowEditCase):
    def test_to_names_the_scenes(self):
        for to in (["red"], ["base"], ["base", "red"], ["red", "red"]):
            with self.subTest(to=to):
                flags = [word for key in to for word in ("--to", key)]
                rc, out, files = self.edit(self.plan(accept=["*"]), "--edit", "set-fader 6 -9", *flags)
                self.assertEqual((rc, sorted(files)), (0, sorted(set(to))), out)
                shutil.rmtree(self.dir / "pulls")

    def test_the_newest_pull_is_what_it_is_made_on_and_the_new_file_is_the_newest(self):
        plan = self.plan(accept=["*"])
        _, _, first = self.edit(plan, "--edit", "set-fader 6 -9", "--to", "blue")
        rc, out, second = self.edit(plan, "--edit", "set-fader 7 -9", "--to", "blue")
        self.assertEqual(rc, 0)
        self.assertIn("made on  pulls/blue <now> edit.scn\n", out)
        self.assertGreater(second["blue"], first["blue"])
        self.assertEqual(self.night(plan).bands["blue"].source.path, second["blue"])
        held = Scene.load(str(second["blue"]))
        self.assertEqual([held.get(f"/ch/{n}/mix").args[1] for n in ("06", "07")], ["-9.0", "-9.0"])

    def test_a_pull_stamped_later_than_now_is_followed(self):
        plan = self.plan(accept=["*"])
        (self.dir / "pulls").mkdir()
        blue().save(str(self.dir / "pulls" / "blue 2099-12-31 235959.scn"))
        _, _, files = self.edit(plan, "--edit", "set-fader 6 -9", "--to", "blue")
        self.assertEqual(files["blue"].name, "blue 2100-01-01 000000 edit.scn")

    def test_a_scene_that_has_it_already_gets_no_file(self):
        rc, out, files = self.edit(self.plan(), "--from", "blue", "--path", "/headamp/008", "--path", "/ch/02/mix")
        self.assertEqual((rc, sorted(files)), (0, ["base", "red"]), out)
        rc, out, files = self.edit(str(self.dir / "plan.json"), "--from", "blue", "--path", "/headamp/008",
                                   "--path", "/ch/02/mix")
        self.assertEqual((rc, files), (0, {}))
        self.assertEqual(out.count("unchanged: it had this already, so no file\n"), 2)
        self.assertTrue(out.endswith("\n\nnothing written: no scene changes\n"), out)

    def test_every_line_copied_leaves_each_scene_its_own_header(self):
        plan = self.plan(accept=["*"])
        for key in ("base", "blue", "red"):
            path = self.dir / f"{key}.scn"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace('"Example Rig"', f'"{key:<11}"', 1), encoding="utf-8")
        rc, _, files = self.edit(plan, "--from", "blue", "--path", "*")
        self.assertEqual((rc, sorted(files)), (0, ["base", "red"]))
        for key, path in files.items():
            header, body = path.read_text(encoding="utf-8").split("\n", 1)
            self.assertEqual(header, (self.dir / f"{key}.scn").read_text(encoding="utf-8").split("\n", 1)[0])
            self.assertEqual(body, (self.dir / "blue.scn").read_text(encoding="utf-8").split("\n", 1)[1])

    def test_a_dry_run_writes_nothing_and_says_the_same(self):
        plan = self.plan()
        rc, dry, files = self.edit(plan, "--edit", "set-fader 6 -9", "--dry-run")
        self.assertEqual((rc, files), (0, {}))
        self.assertFalse((self.dir / "pulls").exists())
        self.assertTrue(dry.endswith("\n\ndry run: nothing written\n"))
        _, wet, _ = self.edit(plan, "--edit", "set-fader 6 -9")
        same = dry.replace("would be pulls", "wrote    pulls").replace("base would be", "from now on base is")
        # word for word: where a line breaks depends on the length of the folder's path
        self.assertEqual(same.split("\nred ")[0].split("\nblue ")[0].split(), wet.split("\nblue ")[0].split())

    def test_a_plan_in_another_folder(self):
        self.plan(accept=["*"], pulls="kept/of the night")
        with chdir(self.dir.parent):
            rc, out, err = self.run_cli("show-edit", f"{self.dir.name}/plan.json", "--edit", "set-fader 6 -9")
        self.assertEqual((rc, err, len(list((self.dir / "kept/of the night").iterdir()))), (0, "", 3), out)
        self.assertIn(f"out of {self.dir.name}/kept/of the night\n", out)


class UnsettledTest(ShowEditCase):
    def test_what_was_there_before_does_not_stop_it(self):
        plan = self.plan(settled=False)
        rc, out, files = self.edit(plan, "--edit", "set-fader 6 -9")
        self.assertEqual((rc, len(files)), (0, 3), out)
        self.assertEqual(self.run_cli("show-setup", plan, "-o", str(self.out))[0], 1)

    def test_an_edit_can_settle_it(self):
        plan = self.plan(settled=False, accept=["/ch/0[59]/*", "/headamp/008"])
        rc, out, files = self.edit(plan, "--from", "base", "--path", "/ch/02/mix", "--path", "/ch/10/eq/3", "--to", "red")
        self.assertEqual((rc, list(files)), (0, ["red"]), out)
        self.assertNotIn("unsettled", out)
        self.assertEqual(self.run_cli("show-setup", plan, "-o", str(self.out))[0], 0)

    def test_a_change_that_adds_to_it_is_refused(self):
        plan = self.plan(settled=False)
        rc, out, files = self.edit(plan, "--edit", "set-mute 9 on", "--to", "red")
        self.assertEqual((rc, files), (1, {}))
        self.assertIn('\n  or accept it: "accept": ["/ch/09/mix/on"]\n', out)
        self.assertFalse((self.dir / "pulls").exists())
        settled = self.plan(settled=False, accept=["/ch/09/mix/on"])
        self.assertEqual(self.edit(settled, "--edit", "set-mute 9 on", "--to", "red")[0], 0)

    def test_the_row_it_offers_settles_it(self):
        plan = self.plan()
        rc, out, _ = self.edit(plan, "--edit", "set-mute 9 on", "--to", "red")
        self.assertEqual(rc, 1)
        self.assertIn('  a row that carries it: "filter": ["Mute"], "strips": ["ch9"]\n', out)
        row = {"name": "Blue mute", "from": "blue", "filter": ["Mute"], "strips": ["ch9"]}
        bands = {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue mute", "Blue strip", "Blue sends"]}}
        rc, out, _ = self.edit(self.plan(cues=[*PLAN["cues"], row], bands=bands), "--edit", "set-mute 9 on", "--to", "red")
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
