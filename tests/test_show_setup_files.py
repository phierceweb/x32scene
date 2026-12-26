"""What ``show-setup`` writes into DIR, and what it leaves alone there."""

import contextlib
import io
import itertools
import json
import os
import re
import unittest

from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, blue, red, write_plan
from tests.setup_case import HEAD, REFUSED, SetupCase
from x32scene import Scene, cli
from x32scene.model import CR_ENDINGS
from x32scene.orchestrators._plan_files import load_plan
from x32scene.orchestrators.show_night import build_night
from x32scene.services.headamp import set_channel_headamp
from x32scene.services.transforms import set_fader

FILES = ["Night.000.scn", "Night.000.snp", "Night.001.snp", "Night.002.snp", "Night.shw",
         "blue.state.scn", "night.md", "red.state.scn"]


class WrittenTest(SetupCase):
    def written(self) -> list[str]:
        return sorted(os.listdir(self.out))

    def test_the_night_once_every_line_is_accepted(self):
        rc, out, err = self.setup_night(accept=BLUE_LEAVES + RED_LEAVES)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, HEAD + f"""
leaves    in blue      in red
blue      -            4 accepted
red       2 accepted   -

wrote 8 files to {self.out}: Night.shw with its scene and 3 snippets, blue.state.scn, red.state.scn, night.md
not carried: 1 line of blue's (listed in night.md)
""")
        self.assertEqual(self.written(), FILES)


class PrintedTest(SetupCase):
    def test_it_prints_in_windows_code_page(self):
        """cp1252, which Python prints in there once the output goes to a file or a pipe."""
        deaf, apart = red(), blue()
        deaf.get("/ch/09/config").set_arg(3, "0")
        apart.get("/config/chlink").set_arg(5, "OFF")
        set_fader(apart, 11, -7.0)
        rack = [{"filter": ["EQ", "Fader, Pan"], "strips": ["ch5", "ch9"]}]
        for what, want, keys in (
                ("protected, split, accepted in part", 1, {
                    "scenes": {"red": deaf}, "accept": ["/ch/05/*"], "protect": rack,
                    "cues": self.cues(strips=["ch5-7", "ch12", "bus3"])}),
                ("unequal, nothing accepted", 1, {
                    "scenes": {"blue": apart}, "cues": self.cues(strips=["ch11-12"], filter=["Fader, Pan"])}),
                ("one band, written", 0, {
                    "bands": {"blue": PLAN["bands"]["blue"]}, "cues": PLAN["cues"][:2],
                    "protect": [{"filter": ["Insert"], "strips": ["ch9"]}]})):
            with self.subTest(what=what):
                rc, out, err = self.setup_night(**keys)
                self.assertEqual((rc, err), (want, ""))
                out.encode("cp1252")

    def test_it_asks_for_the_folder(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            cli.main(["show-setup", write_plan(self.dir)])
        self.assertIn("arguments are required: -o/--dir", err.getvalue())

    def test_a_row_for_two_bands_is_cut_from_each_ones_own_scene(self):
        """Neither band's ch 9 reads an input, and green has its fader elsewhere."""
        deaf, green = red(), red()
        for scene, level in ((deaf, -2.0), (green, -8.0)):
            scene.get("/ch/09/config").set_arg(3, "0")
            set_fader(scene, 9, level)
        night = {"scenes": {"red": deaf, "green": green}, "accept": [*RED_LEAVES, "/headamp/*"]}
        bands = PLAN["bands"] | {"green": {"scene": "green.scn", "recall": ["Red strips"]}}
        rc, out, _ = self.setup_night(**night | {"accept": RED_LEAVES}, bands=bands)
        (told,) = [block for block in out.split("\n\n") if block.startswith("blue leaves ")]
        self.assertEqual((rc, told.split("\n")[0]), (1, "blue leaves 4 lines in red and in green, until row 1 is fired:"))
        self.assertIn("\n      cut from each band's own scene: 20 lines\n"
                      "  no channel of theirs reads, so no row can carry: /headamp/008\n"
                      '  or add to "accept": "/ch/09/mix/fader", "/headamp/008", "/ch/05/mix/0[34]"', told)
        row = json.loads("{" + re.search(r'"filter": .*"strips": \[.*?\]', told, re.S)[0] + "}")
        cues = [*PLAN["cues"], *({"name": f"{key} rack", "from": key, **row} for key in ("red", "green"))]
        for key in ("red", "green"):
            bands[key] = bands[key] | {"recall": [f"{key} rack", "Red strips"]}
        self.assertEqual(self.setup_night(**night, bands=bands, cues=cues)[0], 0)
        for key, level in (("red", "-2.0"), ("green", "-8.0")):
            state = Scene.load(str(self.out / f"{key}.state.scn"))
            self.assertEqual(state.get("/ch/09/mix").args[1], level)

    def test_bands_are_told_apart_by_what_is_said_of_the_row_to_add(self):
        """Left ch 9's trim, and its head amp or not; green reads ch 9 from ch 14's input, or none."""
        louder, green = blue(), red()
        louder.get("/ch/09/preamp").set_arg(0, "+3.0")
        other = green.get("/ch/14/config").args[3]
        others = {"red": PLAN["bands"]["red"], "green": {"scene": "green.scn", "recall": ["Red strips"]}}
        amp = [{"filter": ["Preamp HA"], "strips": ["ch14"]}]
        for (gain, source, protect, greens), order in itertools.product(
                ((30.0, other, [], "can carry: /headamp/008"), (27.0, other, amp, "of them protected"),
                 (27.0, "0", [], ": 23 lines"), (27.0, other, [], "")),
                (("red", "green"), ("green", "red"))):
            with self.subTest(gain=gain, source=source, protect=protect, order=order):
                green.get("/ch/09/config").set_arg(3, source)
                set_channel_headamp(louder, 9, gain_db=gain)
                _, out, _ = self.setup_night(
                    scenes={"blue": louder, "green": green}, accept=RED_LEAVES, protect=protect,
                    bands={"blue": PLAN["bands"]["blue"]} | {key: others[key] for key in order})
                told = [block for block in out.split("\n\n") if block.startswith("blue leaves ")]
                self.assertEqual([block.partition(" in ")[2].partition(",")[0] for block in told],
                                 list(order) if greens else [" and in ".join(order)])
                if greens:
                    self.assertEqual([greens in block for block in told], [key == "green" for key in order])


class FolderTest(SetupCase):
    CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}

    def test_files_of_an_earlier_longer_build_are_named(self):
        self.setup_night(**self.CLEAN)
        for name in ("Night.003.snp", "green.state.scn", "Nightly.000.scn", "notes.md",
                     "Night.shw.bak"):
            (self.out / name).write_text("kept", encoding="utf-8")
        rc, out, err = self.setup_night("--force", **self.CLEAN)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.rstrip("\n").split("\n")[-1],
                         f"also in {self.out}, not of this build: Night.003.snp, green.state.scn")
        self.assertEqual((self.out / "Night.003.snp").read_text(encoding="utf-8"), "kept")

    def test_a_show_named_with_signs_knows_its_own_files(self):
        self.out.mkdir()
        (self.out / "Gig (A+B).009.snp").write_text("kept", encoding="utf-8")
        _, out, _ = self.setup_night(show="Gig (A+B)", **self.CLEAN)
        self.assertEqual(out.rstrip("\n").split("\n")[-1],
                         f"also in {self.out}, not of this build: Gig (A+B).009.snp")

    def test_a_refused_build_says_the_folder_holds_an_earlier_one(self):
        self.setup_night(**self.CLEAN)
        held = {p.name: p.read_bytes() for p in self.out.iterdir()}
        rc, out, err = self.setup_night("--force")
        self.assertEqual((rc, out, err), (1, REFUSED + f"{self.out} still holds an earlier build\n", ""))
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, held)

    def test_it_writes_over_an_earlier_build_only_when_told_to(self):
        self.setup_night(**self.CLEAN)
        held = {p.name: p.read_bytes() for p in self.out.iterdir()}
        louder = blue()
        set_fader(louder, 9, -2.0)
        rc, out, err = self.setup_night(scenes={"blue": louder}, **self.CLEAN)
        self.assertEqual((rc, len(err.splitlines())), (1, 1))
        self.assertIn("--force", err)
        self.assertNotIn("wrote", out)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, held)
        self.assertEqual(self.setup_night("--force", scenes={"blue": louder}, **self.CLEAN)[0], 0)
        self.assertNotEqual((self.out / "blue.state.scn").read_bytes(), held["blue.state.scn"])

    def test_every_file_is_the_nights(self):
        self.setup_night(**self.CLEAN)
        night = build_night(load_plan(self.dir / "plan.json"))
        for name, text in night.files().items():
            self.assertEqual((self.out / name).read_bytes(), text.encode("utf-8"), name)
        self.assertEqual(self.run_cli("show", str(self.out / "Night.shw"), "--check")[0], 0)

    def test_a_refusal_prints_one_line_and_writes_nothing(self):
        cases = {"no plan": ("missing.json", {}),
                 "no scene": ("plan.json", {"base": {"scene": "missing.scn"}}),
                 "a wrong key": ("plan.json", {"cue": []})}
        for case, (name, keys) in cases.items():
            with self.subTest(case=case):
                write_plan(self.dir, **keys)
                rc, out, err = self.run_cli("show-setup", str(self.dir / name), "-o", str(self.out))
                self.assertEqual((rc, out, len(err.splitlines())), (1, "", 1))
                self.assertFalse(os.path.lexists(self.out))

    def test_a_scene_that_cannot_be_read_is_named_once(self):
        for key in ("base", "blue"):
            path = self.dir / f"{key}.scn"
            for spoiled, said in (
                    (lambda data: data.replace(b"\n", b"\r\n"), f"{key}'s scene {path}: {CR_ENDINGS}\n"),
                    (lambda data: data.replace(b'"', b'"\xe9', 1), f"{path}: not a console text file (byte ")):
                with self.subTest(key=key, said=said):
                    write_plan(self.dir)
                    path.write_bytes(spoiled(path.read_bytes()))
                    rc, out, err = self.run_cli("show-setup", str(self.dir / "plan.json"), "-o", str(self.out))
                    self.assertEqual((rc, out, err.count(str(path))), (1, "", 1))
                    self.assertTrue(err.startswith(f"x32scene: {said}"), err)


if __name__ == "__main__":
    unittest.main()
