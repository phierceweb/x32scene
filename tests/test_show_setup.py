"""The report ``show-setup`` prints, line for line, and that a refused night leaves nothing."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tests.night_bands import BLUE_LEAVES, PLAN, base, blue, red
from tests.setup_case import REFUSED, SetupCase
from x32scene._views_night import named_sources
from x32scene.services.channelfx import set_comp, set_eq_band, set_gate
from x32scene.services.iem import set_iem_send
from x32scene.services.routing_edit import set_input
from x32scene.services.transforms import rename_strip, set_fader, set_mute


class ReportTest(SetupCase):
    def test_a_first_run(self):
        self.assertEqual("\n\n".join(self.blocks()) + "\n", REFUSED)

    def test_lines_accepted_already_are_counted_apart(self):
        got = self.blocks(accept=["/ch/05/*", "/headamp/008"])
        self.assertEqual(got[1:3], ["""\
leaves    in blue   in red
blue      -         1 line (3 accepted)
red       2 lines   -""", """\
blue leaves 1 line in red, until row 1 is fired:
written by row 3 "Blue strip"; none of red's rows carries it
  ch 09 Floor 1   fader -3.0 (base -1.0)
  a row that carries it: "filter": ["Fader, Pan"], "strips": ["ch9"]
      cut from red: 2 lines
  or add to "accept": "/ch/09/mix/fader\""""])

    def test_bands_alike_are_told_once(self):
        got = self.blocks(bands=PLAN["bands"] | {
            "green": {"scene": "red.scn", "recall": ["Red strips"]}})
        self.assertEqual(got[1], """\
leaves    in blue   in red    in green
blue      -         4 lines   4 lines
red       2 lines   -         nothing
green     2 lines   nothing   -""")
        self.assertEqual([block.split("\n")[:2] for block in got[2:4]], [
            ["blue leaves 4 lines in red and in green, until row 1 is fired:",
             'written by row 3 "Blue strip" and row 2 "Blue sends"; none of their rows carries them'],
            ["red and green leave 2 lines in blue, until row 1 is fired:",
             'written by row 4 "Red strips"; none of blue\'s rows carries them']])
        self.assertEqual(len(got), 5)

    def heads(self, got: list[str]) -> list[str]:
        return [block.split("\n")[0].removesuffix(", until row 1 is fired:") for block in got[2:-1]]

    def test_bands_a_different_row_would_carry_for_are_told_apart(self):
        patched = red()
        set_input(patched, 14, "local 9")
        got = self.blocks(scenes={"green": patched}, bands=PLAN["bands"] | {
            "green": {"scene": "green.scn", "recall": ["Red strips"]}})
        self.assertEqual(self.heads(got), ["blue leaves 4 lines in red", "blue leaves 4 lines in green",
                                           "red and green leave 2 lines in blue"])
        self.assertIn('"strips": ["ch5", "ch9"]\n', got[2])
        self.assertIn('"strips": ["ch5", "ch9", "ch14"]\n', got[3])

    def test_bands_that_leave_other_values_are_told_apart(self):
        louder = red()
        set_eq_band(louder, 10, 3, gain=5.0)
        got = self.blocks(scenes={"green": louder}, accept=BLUE_LEAVES, bands=PLAN["bands"] | {
            "green": {"scene": "green.scn", "recall": ["Green strips"]}},
            cues=[*PLAN["cues"], PLAN["cues"][2] | {"name": "Green strips", "from": "green"}])
        self.assertEqual(self.heads(got), ["red leaves 2 lines in blue", "green leaves 2 lines in blue"])
        self.assertIn("eq 3 gain +2.00 (base +3.25)", got[2])
        self.assertIn("eq 3 gain +5.00 (base +3.25)", got[3])

    def test_every_band_that_is_left_with_lines_is_named(self):
        bands = {"both": ["Blue strip", "Blue sends"], "sends": ["Blue sends"],
                 "strip": ["Blue strip"], "none": ["Red strips"]}
        got = self.blocks(cues=[cue | {"from": "both"} for cue in PLAN["cues"]], bands={
            key: {"scene": "blue.scn", "recall": recall} for key, recall in bands.items()},
            accept=["/ch/09/eq/2"])
        self.assertEqual(self.heads(got), [
            "both leaves 2 lines in sends", "both leaves 2 lines in strip",
            "both leaves 4 lines in none", "sends leaves 2 lines in strip and in none",
            "strip leaves 2 lines in sends and in none"])

    def test_a_strip_goes_by_the_name_the_other_band_gives_it(self):
        renamed = red()
        rename_strip(renamed, 5, "Conga")
        got = self.blocks(scenes={"red": renamed}, cues=[*PLAN["cues"][:2], PLAN["cues"][2] | {
            "filter": ["EQ", "Mute", "Config"], "strips": ["ch2", "ch5", "ch9-10"]}])
        self.assertIn("\n  ch 05 Conga     in Drums L -20.0", got[2])

    def test_a_strip_with_much_on_it_is_told_without_values(self):
        busy = blue()
        for bus in range(1, 13):
            set_iem_send(busy, 7, bus, level_db=-30.0 - bus)
        set_gate(busy, 9, thr=-44.0)
        set_comp(busy, 9, thr=-20.0, ratio="4")
        set_mute(busy, 9)
        got = self.blocks(scenes={"blue": busy}, cues=[
            PLAN["cues"][0] | {"filter": ["strip"], "strips": ["ch7", "ch9"]}, PLAN["cues"][1],
            PLAN["cues"][2] | {"filter": ["Config"]}])
        self.assertEqual(got[2], """\
blue leaves 18 lines in red, until row 1 is fired:
written by row 2 "Blue sends"; none of red's rows carries them
  ch 07 Rack 3    in 6 mixes
  ch 09 Floor 1   eq, fader, head amp, gate, comp, mute
  a row that carries them: "filter": ["Preamp HA", "EQ", "Gate & Comp", "Fader, Pan", "Mute",
                           "Send 1-8", "Send 9-12"],
                           "strips": ["ch7", "ch9"]
      cut from red: 52 lines
  or accept them: "accept": ["/ch/09/eq/2", "/ch/09/mix/fader", "/headamp/008", "/ch/07/mix/0[1-9]",
                  "/ch/07/mix/1[0-2]", "/ch/09/gate", "/ch/09/dyn", "/ch/09/mix/on"]""")

    def test_a_strip_too_wide_for_a_line_goes_on_under_its_first_setting(self):
        wide = blue()
        for bus, level in ((1, -11.0), (3, -12.0), (5, -13.0), (7, -14.0)):
            for side in (bus, bus + 1):
                set_iem_send(wide, 7, side, level_db=level)
        self.assertIn("""
  ch 07 Rack 3    in Guitar  -11.0 (base   -oo)   in Drums   -12.0 (base -11.8)
                  in Guitar 2 -13.0 (base   -oo)   in Bass -14.0 (base   -oo)
""", self.blocks(scenes={"blue": wide})[2])

    def test_a_line_no_row_can_carry(self):
        deaf = red()
        deaf.get("/ch/09/config").set_arg(3, "0")
        got = self.blocks(scenes={"red": deaf})
        self.assertEqual(got[2].split("\n")[4:7], [
            '  a row that carries them: "filter": ["Fader, Pan", "Send 1-8"], "strips": ["ch5", "ch9"]',
            "      cut from red: 20 lines",
            "  no channel of red's reads, so no row can carry: /headamp/008"])
        got = self.blocks(scenes={"red": deaf}, accept=["/ch/*"])
        self.assertEqual(got[2].split("\n")[2:], [
            "  ch 09 Floor 1   head amp +30.0 (base +27.0)",
            "  no channel of red's reads, so no row can carry: /headamp/008",
            '  or add to "accept": "/headamp/008"'])

    def test_one_band_leaves_nothing(self):
        rc, out, err = self.setup_night(bands={"blue": PLAN["bands"]["blue"]}, cues=PLAN["cues"][:2])
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("\n\nleaves    nothing: the night has one band\n", out)


class SourcesTest(unittest.TestCase):
    """The folder the sources are named from."""

    def named(self, base: str, *bands: str) -> tuple[str | None, list[str]]:
        night = SimpleNamespace(
            plan=SimpleNamespace(folder=Path("/night/plan")), base=SimpleNamespace(path=Path(base)),
            bands={str(n): SimpleNamespace(source=SimpleNamespace(path=Path(band)))
                   for n, band in enumerate(bands)})
        folder, named = named_sources(night)
        return folder, [name for _, name in named]

    def test_the_plans_own_comes_first(self):
        self.assertEqual(self.named("/night/plan/pulls/a.scn", "/night/plan/pulls/b.scn"),
                         (None, ["pulls/a.scn", "pulls/b.scn"]))

    def test_else_the_nearest_they_all_share(self):
        self.assertEqual(self.named("/kept/x/a.scn", "/kept/y/b.scn", "/kept/x/c.scn"),
                         ("/kept", ["x/a.scn", "y/b.scn", "x/c.scn"]))
        self.assertEqual(self.named("/night/plan/a.scn", "/night/b.scn"),
                         ("/night", ["plan/a.scn", "b.scn"]))

    def test_whole_paths_when_they_share_none(self):
        self.assertEqual(self.named("/kept/a.scn", "/night/plan/b.scn"),
                         (None, ["/kept/a.scn", "/night/plan/b.scn"]))


class PlannedTest(SetupCase):
    """The lines above the table."""

    def test_the_lines_the_plan_protects(self):
        self.assertEqual(self.line(self.blocks(protect=[
            {"filter": ["Insert"], "strips": ["ch9"]}])[0], "protect"),
            "protect   no row carries a protected line")
        got = self.blocks(protect=[{"filter": ["EQ", "Fader, Pan"], "strips": ["ch5", "ch9"]},
                                   {"filter": ["Send 1-8"], "strips": ["ch6-7"]}])
        self.assertEqual(self.line(got[0], "protect"), """\
protect   row 2 "Blue sends" carries 16 protected lines:
            ch 06 Rack 2   in Guitar, in Drums, in Guitar 2, in Bass
            ch 07 Rack 3   in Guitar, in Drums, in Guitar 2, in Bass
          row 3 "Blue strip" carries 7 protected lines:
            ch 09 Floor 1   eq, fader, pan
          row 4 "Red strips" carries 5 protected lines:
            ch 09 Floor 1   eq
          take them out of the row's "filter" or "strips", or narrow "protect\"""")
        self.assertIn("      cut from red: 24 lines, 4 of them protected, so the plan would refuse "
                      "that row", got[2])
        self.assertIn("      cut from blue: 12 lines, none protected", got[3])
        self.assertEqual(got[-1].split("\n")[2:], [
            '             row 2 "Blue sends" carries 16 protected lines',
            '             row 3 "Blue strip" carries 7 protected lines',
            '             row 4 "Red strips" carries 5 protected lines'])

    def test_a_row_that_names_one_side_of_a_pair(self):
        got = self.blocks(cues=self.cues(strips=["ch5-7", "ch11"], filter=["Send 1-8", "Mute"]))
        self.assertEqual(self.line(got[0], "pairs"), """\
pairs     row 2 "Blue sends" names ch 11 and not ch 12, which the base links: the desk may move
          ch 12 with it. Name both ("strips": ["ch5-7", "ch11-12"]) or unlink the pair.""")
        got = self.blocks(cues=self.cues(strips=["ch5-7", "ch12", "bus3"],
                                         filter=["Send 1-8", "Mute"]))
        self.assertEqual(self.line(got[0], "pairs"), """\
pairs     row 2 "Blue sends" names ch 12 and not ch 11, bus 03 and not bus 04, which the base links:
          the desk may move the other side with it. Name both ("strips": ["ch5-7", "ch11-12",
          "bus3-4"]) or unlink the pairs.""")
        self.assertEqual(got[-1].split("\n")[-1],
                         '             row 2 "Blue sends" splits a pair the base links')

    def test_a_pair_the_bands_scene_keeps_unequal(self):
        apart = blue()
        apart.get("/config/chlink").set_arg(5, "OFF")
        set_fader(apart, 11, -7.0)
        set_mute(apart, 12)
        got = self.blocks(scenes={"blue": apart},
                          cues=self.cues(strips=["ch11-12"], filter=["Mute", "Fader, Pan"]))
        self.assertEqual(self.line(got[0], "pairs"), """\
pairs     row 2 "Blue sends" names ch 11 and ch 12, which the base links and blue's scene does not,
          and their fader and mute differ: the desk may make them equal. Link the pair in blue's
          scene too, or unlink it in the base.""")
        self.assertEqual(got[-1].split("\n")[-1], '             row 2 "Blue sends" writes the two '
                         "sides of a pair the base links unequal")
        apart.get("/config/chlink").set_arg(7, "OFF")
        set_mute(apart, 15)
        got = self.blocks(scenes={"blue": apart}, cues=[
            PLAN["cues"][0] | {"strips": ["ch11-12"], "filter": ["Mute"]},
            PLAN["cues"][1] | {"strips": ["ch9", "ch15-16"], "filter": ["Mute"]}, PLAN["cues"][2]])
        self.assertEqual([ln[10:50] for ln in self.line(got[0], "pairs").split("\n") if '"' in ln],
                         ['row 2 "Blue sends" names ch 11 and ch 12',
                          'row 3 "Blue strip" names ch 15 and ch 16'])

    def test_where_each_scene_came_from(self):
        pulls = self.dir / "pulls"
        pulls.mkdir()
        base().save(str(pulls / "base 2026-01-02 030405.scn"))
        blue().save(str(pulls / "blue 2026-01-02 030406.scn"))
        got = self.blocks(pulls="pulls")
        self.assertEqual(self.line(got[0], "sources"), """\
sources   base <- pulls/base 2026-01-02 030405.scn   blue <- pulls/blue 2026-01-02 030406.scn
          red <- red.scn""")

    def test_scenes_kept_outside_the_plans_folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        kept = Path(tmp.name).resolve()
        for folder in ("a", "b"):
            (kept / folder).mkdir()
        base().save(str(kept / "base.scn"))
        blue().save(str(kept / "a" / "blue.scn"))
        red().save(str(kept / "b" / "red.scn"))
        bands = {key: band | {"scene": str(next(kept.rglob(f"{key}*.scn")))}
                 for key, band in PLAN["bands"].items()}
        got = self.blocks(base={"scene": str(kept / "base.scn"), "name": "House"}, bands=bands)
        self.assertEqual(self.line(got[0], "sources"), f"""\
sources   from {kept}
          base <- base.scn   blue <- a/blue.scn
          red <- b/red.scn""")
        bands["blue"]["scene"] = str(kept / "a" / f"blue {'y' * 53}.scn")   # 91 columns with base's
        blue().save(bands["blue"]["scene"])
        got = self.blocks(base={"scene": str(kept / "base.scn"), "name": "House"}, bands=bands)
        self.assertEqual(self.line(got[0], "sources").split("\n")[1:], [
            "          base <- base.scn", f"          blue <- a/blue {'y' * 53}.scn",
            "          red <- b/red.scn"])

    def test_rows_and_bands_wrap(self):
        names = [f"Row with a name {c}"[-16:] for c in "abcdefg"]
        cues = [PLAN["cues"][0] | {"name": n} for n in names]
        bands = {f"band-{i}-long": {"scene": "blue.scn", "recall": names} for i in range(3)}
        rc, out, err = self.setup_night(bands=bands, cues=[c | {"from": next(iter(bands))}
                                                          for c in cues])
        self.assertEqual((rc, err), (0, ""))
        self.assertLessEqual(max(map(len, self.line(out, "rows").split("\n"))), 80)
        self.assertEqual(self.line(out, "bands"), "\n".join(
            f"{'bands' if i == 0 else '':<10}{key}: rows 2, 3, 4, 5, 6, 7, 8"
            for i, key in enumerate(bands)))


if __name__ == "__main__":
    unittest.main()
