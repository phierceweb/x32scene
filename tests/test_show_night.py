"""The night a show plan describes: which file each band is read from, the rows cut from it,
the checks that stop a build, and the files of the show."""

import os
import re
import tempfile
import unittest
from pathlib import Path

from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, base, blue, red, write_plan
from x32scene import Scene
from x32scene.orchestrators._plan_files import load_plan
from x32scene.orchestrators.show_night import build_night, edited
from x32scene.services.changeover import reference
from x32scene.services.load import refuse_unloadable
from x32scene.services.recall import as_written
from x32scene.services.routing_edit import set_input
from x32scene.services.show import read_show
from x32scene.services.show_check import check_show
from x32scene.services.snippet_filter import filtered_snippet, header_from_names
from x32scene.services.transforms import set_fader, set_mute


class NightCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)

    def night(self, **keys):
        return build_night(load_plan(write_plan(self.dir, **keys)))

    def pull(self, name: str, level: float) -> str:
        """A pull named ``name``, told from the others by channel 1's fader."""
        scene = base()
        set_fader(scene, 1, level)
        path = os.path.join(self.dir, "pulls", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        scene.save(path)
        return path


class SourceTest(NightCase):
    def test_the_newest_pull_of_a_key_is_its_source(self):
        newest = self.pull("blue 2026-03-02 090001.scn", -11.0)
        for stamp in ("2026-03-02 090000", "2026-03-01 235959", "2025-12-31 120000"):
            self.pull(f"blue {stamp}.scn", -12.0)
        house = self.pull("base 2026-02-01 000001.scn", -14.0)
        night = self.night(pulls="pulls")
        source = night.bands["blue"].source
        self.assertEqual((str(source.path), source.pulled), (newest, True))
        self.assertEqual(source.scene.get("/ch/01/mix").args[1], "-11.0")
        self.assertEqual((str(night.base.path), night.base.pulled), (house, True))
        self.assertEqual(night.base.scene.get("/ch/01/mix").args[1], "-14.0")
        self.assertEqual((str(night.bands["red"].source.path), night.bands["red"].source.pulled),
                         (os.path.join(self.dir, "red.scn"), False))

    def test_a_file_show_edit_made_is_told_by_the_end_of_its_name(self):
        for name, made in (("edit 2026-12-30 010203.scn", False), ("edit 2026-12-30 010203 edit.scn", True),
                           ("credits edit.scn", False)):
            self.assertEqual(edited(Path(name)), made, name)

    def test_a_file_that_is_not_named_as_a_pull_of_the_key_is_passed_over(self):
        for name in ("blue 2026-03-02 0900.scn", "_found 2026-03-02 090000.scn",
                     "blue-2 2026-03-02 090000.scn", "Blue 2026-03-02 090000.scn",
                     "my blue 2026-03-02 090000.scn", "blue 2026-03-02 090000.scn.bak",
                     "blue 2026-03-02 090000 - loud.scn", "blue  2026-03-02 090000.scn"):
            self.pull(name, -11.0)
        source = self.night(pulls="pulls").bands["blue"].source
        self.assertEqual((str(source.path), source.pulled),
                         (os.path.join(self.dir, "blue.scn"), False))

    def test_no_pull_yet_reads_the_plans_scene(self):
        for keys in ({}, {"pulls": "pulls"}):
            with self.subTest(keys=keys):
                night = self.night(**keys)
                self.assertEqual([os.path.basename(s.path) for s in
                                  (night.base, *(b.source for b in night.bands.values()))],
                                 ["base.scn", "blue.scn", "red.scn"])

    def test_pulls_that_names_a_file_is_refused(self):
        with self.assertRaisesRegex(NotADirectoryError, "blue.scn"):
            self.night(pulls="blue.scn")

    def test_with_a_pull_the_plans_own_scene_is_not_read(self):
        self.pull("blue 2026-03-02 090000.scn", -11.0)
        bands = PLAN["bands"] | {"blue": PLAN["bands"]["blue"] | {"scene": "gone.scn"}}
        self.assertTrue(self.night(pulls="pulls", bands=bands).bands["blue"].source.pulled)
        with self.assertRaisesRegex(FileNotFoundError, "gone.scn"):
            self.night(bands=bands)

    def test_a_pull_that_cannot_be_read_is_the_file_named(self):
        for key in ("base", "blue"):
            with self.subTest(key=key):
                path = Path(self.pull(f"{key} 2026-03-02 090001.scn", -11.0))
                path.write_text(path.read_text(encoding="utf-8")[:-3], encoding="utf-8")
                with self.assertRaisesRegex(ValueError, f"^{key}'s scene {re.escape(str(path))}: .*cut short"):
                    self.night(pulls="pulls")
                path.unlink()

    def test_a_scene_that_is_not_a_whole_desk_is_refused_by_key_and_file(self):
        whole = blue().dump()
        lines = whole.splitlines(keepends=True)
        safe = lines[0].replace("%000000000", "%000000100")
        self.assertNotEqual(safe, lines[0])
        snippet = filtered_snippet(blue(), header_from_names("Cut", ["EQ"], ["ch9"])).scene.dump()
        for name, text, said in (("a snippet", snippet, "whole-console"),
                                 ("cut short", "".join(lines[:900]), "whole-console"),
                                 ("cut mid-line", whole[:-3], "cut short"),
                                 ("safe", safe + "".join(lines[1:]), "safe"),
                                 ("empty", "", "empty")):
            for key in ("base", "blue"):
                with self.subTest(name, key=key):
                    plan = load_plan(write_plan(self.dir))
                    path = os.path.join(self.dir, f"{key}.scn")
                    with open(path, "w", encoding="utf-8", newline="") as fh:
                        fh.write(text)
                    with self.assertRaisesRegex(ValueError, f"^{key}'s scene .*{key}.scn: .*{said}"):
                        build_night(plan)


class RowsTest(NightCase):
    def test_rows_are_numbered_in_cue_order_and_fired_in_recall_order(self):
        night = self.night()
        self.assertEqual([(r.number, r.name, r.band) for r in night.rows],
                         [(2, "Blue sends", "blue"), (3, "Blue strip", "blue"),
                          (4, "Red strips", "red")])
        self.assertEqual({k: [r.number for r in b.rows] for k, b in night.bands.items()},
                         {"blue": [3, 2], "red": [4]})

    def test_a_band_may_recall_a_row_cut_from_another(self):
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Blue sends"]}}
        night = self.night(bands=bands)
        self.assertEqual([(r.number, r.band) for r in night.bands["red"].rows],
                         [(4, "red"), (2, "blue")])
        self.assertEqual(night.bands["red"].reference.get("/ch/05/mix/03").args[1], "-20.0")

    def test_a_bands_reference_is_the_base_with_its_rows_fired(self):
        night = self.night()
        for key, band in night.bands.items():
            with self.subTest(band=key):
                self.assertEqual(as_written(band.reference),
                                 as_written(reference(base(), band.rows)))

    def test_what_a_bands_own_scene_has_and_no_row_carries(self):
        band = self.night().bands["blue"]
        self.assertEqual([c.path for c in band.not_carried], ["/ch/06/mix/12"])
        self.assertEqual(band.carrier.header, header_from_names("", ["Send 9-12"], ["ch6"]))


class BlockingTest(NightCase):
    def test_what_each_band_leaves_in_each_other(self):
        night = self.night()
        self.assertEqual({k: sorted(left.lines) for k, left in night.left.items()},
                         {("blue", "red"): BLUE_LEAVES, ("red", "blue"): RED_LEAVES})
        self.assertEqual(night.blocking, ["blue leaves lines in 1 band that nobody has accepted",
                                          "red leaves lines in 1 band that nobody has accepted"])

    def test_the_filter_that_carries_them_is_worked_out_for_the_band_left_with_them(self):
        patched = red()
        set_input(patched, 14, "local 9")
        got = self.night(scenes={"red": patched}).left["blue", "red"].carrier
        self.assertEqual(got.header, header_from_names(
            "", ["Send 1-8", "Fader, Pan", "Preamp HA"], ["ch5", "ch9", "ch14"]))
        self.assertEqual(got.beyond, [])

    def test_a_row_to_add_names_both_sides_of_a_pair_the_base_links(self):
        """Whatever the scene it is cut from links: here one side's pan is moved, or left."""
        panned, apart = blue(), red()
        panned.get("/ch/11/mix").set_arg(3, "-40")
        for scene in (panned, apart):
            scene.get("/config/chlink").set_arg(5, "OFF")
        alone = self.night(scenes={"blue": panned}).bands["blue"]
        self.assertEqual([c.path for c in alone.not_carried], ["/config/chlink", "/ch/06/mix/12", "/ch/11/mix/pan"])
        self.assertEqual(alone.carrier.header,
                         header_from_names("", ["Send 9-12", "Fader, Pan"], ["ch6", "ch11", "ch12"]))
        cues = [{"name": "Pans", "from": "blue", "filter": ["Fader, Pan"], "strips": ["ch11-12"]}, PLAN["cues"][2]]
        left = self.night(scenes={"blue": panned, "red": apart}, cues=cues, bands=PLAN["bands"] | {
            "blue": {"scene": "blue.scn", "recall": ["Pans"]}}).left["blue", "red"]
        self.assertEqual(list(left.lines), ["/ch/11/mix/pan"])
        self.assertEqual(left.carrier.header, header_from_names("", ["Fader, Pan"], ["ch11", "ch12"]))

    def test_accepted_lines_do_not_stop_a_build(self):
        night = self.night(accept=[*BLUE_LEAVES[1:], *RED_LEAVES])
        self.assertEqual(night.blocking, ["blue leaves lines in 1 band that nobody has accepted"])
        self.assertEqual(list(night.left["blue", "red"].lines), BLUE_LEAVES[:1])
        night = self.night(accept=[*BLUE_LEAVES, *RED_LEAVES])
        self.assertEqual(night.blocking, [])
        self.assertEqual(sorted(night.left["blue", "red"].accepted), BLUE_LEAVES)

    def test_a_row_that_splits_a_pair_stops_it_whatever_is_accepted(self):
        cues = [*PLAN["cues"], {"name": "Half", "from": "red", "filter": ["Mute"], "strips": ["ch12"]}]
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Half"]}}
        unlinked = red()
        unlinked.get("/config/chlink").set_arg(5, "OFF")
        night = self.night(cues=cues, bands=bands, accept=["*"], scenes={"red": unlinked})
        self.assertEqual([(p.row.number, p.strip, p.other) for p in night.pairs],
                         [(5, "/ch/12", "/ch/11")])
        self.assertEqual(night.blocking, ['row 5 "Half" splits a pair the base links'])

    def test_a_row_that_writes_a_pair_unequal_stops_it(self):
        cues = [*PLAN["cues"], {"name": "Both", "from": "red", "filter": ["Mute"],
                                "strips": ["ch11-12", "ch15-16"]}]
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Both"]}}
        apart = red()
        for pair, strip in ((5, 12), (7, 15)):
            apart.get("/config/chlink").set_arg(pair, "OFF")
            set_mute(apart, strip)
        both = 'row 5 "Both" writes the two sides of a pair the base links unequal'
        night = self.night(cues=cues, bands=bands, accept=["*"], scenes={"red": apart})
        self.assertEqual([(p.strip, p.both) for p in night.pairs], [("/ch/11", True), ("/ch/15", True)])
        self.assertEqual(night.blocking, [both])
        cues[-1]["strips"] = ["ch11-12", "ch16"]
        night = self.night(cues=cues, bands=bands, accept=["*"], scenes={"red": apart})
        self.assertEqual(night.blocking, [both, 'row 5 "Both" splits a pair the base links'])

    def test_a_row_that_carries_a_protected_line_stops_it(self):
        night = self.night(accept=["*"], protect=[{"filter": ["Mute"], "strips": ["ch9", "ch3"]},
                                                  {"filter": ["Send 1-8"], "strips": ["ch6-7"]}])
        sends, _, strips = night.rows
        self.assertEqual(night.protected, [
            (sends, [f"/ch/{c:02d}/mix/{n:02d}" for c in (6, 7) for n in range(1, 9)]),
            (strips, ["/ch/09/mix/on"])])
        self.assertEqual(night.blocking, ['row 2 "Blue sends" carries 16 protected lines',
                                          'row 4 "Red strips" carries 1 protected line'])


class FilesTest(NightCase):
    def test_the_show_and_a_state_for_each_band(self):
        files = self.night().files()
        self.assertEqual(sorted(files), ["Night.000.scn", "Night.000.snp", "Night.001.snp",
                                         "Night.002.snp", "Night.shw", "blue.state.scn",
                                         "red.state.scn"])
        show = read_show(files["Night.shw"])
        self.assertEqual(show.name, "Night")
        self.assertEqual([(c.index, c.decoded["number"], c.name, c.decoded["scene"],
                           c.decoded["snippet"], c.decoded["skip"]) for c in show.of("cue")],
                         [(0, "1.0.0", "House", 0, None, False),
                          (1, "2.0.0", "Blue sends", None, 0, False),
                          (2, "3.0.0", "Blue strip", None, 1, False),
                          (3, "4.0.0", "Red strips", None, 2, False)])

    def test_the_index_and_its_companions_agree(self):
        files = self.night().files()
        self.assertEqual(check_show(read_show(files["Night.shw"]), "Night", files.__getitem__), [])

    def test_row_1_is_the_base_scene_under_its_own_name(self):
        text = self.night().files()["Night.000.scn"]
        self.assertTrue(text.startswith('#4.0# "House" '))
        self.assertEqual(text.split("\n", 1)[1], base().dump().split("\n", 1)[1])

    def test_a_snippet_is_its_cues_filter_over_its_bands_scene(self):
        files = self.night().files()
        want = filtered_snippet(blue(), header_from_names("Blue sends", ["Send 1-8"], ["ch5-7"]))
        self.assertEqual(files["Night.000.snp"], want.scene.dump())
        want = filtered_snippet(red(), header_from_names("Red strips", ["EQ", "Mute"], ["ch2", "ch9-10"]))
        self.assertEqual(files["Night.002.snp"], want.scene.dump())

    def test_a_state_is_a_scene_load_takes_named_for_its_band(self):
        night = self.night()
        for key, band in night.bands.items():
            with self.subTest(band=key):
                state = Scene.parse(night.files()[f"{key}.state.scn"])
                refuse_unloadable(state)
                self.assertEqual(state.name, key)
                self.assertEqual(as_written(state), as_written(band.reference))


if __name__ == "__main__":
    unittest.main()
