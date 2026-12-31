"""``show-save`` on a desk where a typed value's line has become another thing: another channel's gain,
another effect's setting, another input. It is not brought there, and the save says what it drops."""

import re
import unittest
from pathlib import Path

from tests.night_bands import PLAN
from tests.test_show_save_waiting import SaveCase
from x32scene.model import Line, Scene
from x32scene.services.alike import owners

GAIN = ["--edit", "set-headamp 9 --gain 25"]
FX = {"cues": [*PLAN["cues"], {"name": "Blue fx", "from": "blue", "filter": ["FX 1"]},
               {"name": "Blue patch", "from": "blue", "filter": ["Config", "Preamp HA", "Groups"], "strips": ["ch9-10"]}],
      "bands": PLAN["bands"] | {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue fx", "Blue patch"]}}}
NO_FX = {"cues": [cue for cue in FX["cues"] if cue["name"] != "Blue fx"],
         "bands": FX["bands"] | {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue patch"]}}}


def put(path: str, i: int, value: str):
    return lambda sc: sc.get(path).set_arg(i, value)


SWAPPED = put("/ch/09/config", 3, "10"), put("/ch/10/config", 3, "9")
ON_THE_BOX = put("/config/routing/IN", 1, "A9-16"),


class AlikeTest(SaveCase):
    def ready_for(self, *argv, hand=(), up=False, rows=(1, 3, 2, 5, 6)):
        """Blue on the desk, then a hand, then ``argv`` typed: in the files alone or with ``--up``."""
        plan = self.plan(accept=["*"], **FX)
        desk = self.ready(plan, *rows)
        self.by_hand(desk, *hand)
        if up:
            rc, out, err = self.run_on(desk, "show-edit", plan, *argv, "--up", "blue", "--careful")
            self.assertEqual((rc, err), (0, ""), out)
        elif argv:
            self.edit(plan, *argv)
        return plan, desk

    def no_files(self, but=()) -> None:
        for path in {*self.pulls()} - {*but}:
            path.unlink()

    def left_alone(self, desk, plan, *drops: str, key: str = "blue") -> None:
        """A save goes on, with and without ``--bring``, writes no line of the desk and says it ``drops`` these."""
        was, writes = dict(desk.lines), list(desk.writes)
        for flags in ([], ["--bring"]):
            with self.subTest(flags=flags):
                files = self.pulls()
                self.assertEqual(self.drops(self.save(desk, plan, *flags, key=key)), list(drops))
                self.assertEqual((desk.lines, desk.writes), (was, writes))
                self.no_files(but=files)

    def brought(self, desk, plan, *waits: str, key: str = "blue") -> None:
        """A save stops at these, each held against the desk, and ``--bring`` writes them."""
        out = self.save(desk, plan, key=key, code=1)
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("  ")], [*waits])
        out = self.save(desk, plan, "--bring", key=key)
        self.assertEqual(out.splitlines()[1:len(waits) + 1], [ln.replace(" (desk ", " (was ") for ln in waits])
        self.assertEqual(self.drops(out), [])

    def test_a_line_the_base_lacks(self):
        """The desk is not asked for it. What is typed waits as it does with it, and a save keeps its file."""
        waits = ["  ch 09 Floor 1   head amp +25.0 (desk +30.0)", "  ch 10 Floor 2   source Local input 11 (desk Local input 10)"]
        for gone in ("/config/routing", "/config/routing/IN", "/config/userrout/in", "/fx/1", "/fx/1/par"):
            with self.subTest(gone):
                self.no_files()
                plan = self.plan(accept=["*"], **NO_FX)
                base = Path(plan).with_name("base.scn")
                Scene([ln for ln in Scene.load(str(base)).lines if ln.path != gone]).save(str(base))
                desk = self.ready(plan, 1, 3, 2, 5)
                self.edit(plan, *GAIN, "--edit", "set-input 10 'local 11'", "--edit", "set-fx 1 --set Decay=2.5", "--to", "blue")
                self.assertEqual([ln for ln in self.save(desk, plan, code=1).splitlines() if ln.startswith("  ch ")], waits)
                out = self.save(desk, plan, "--bring")
                drops = "present (desk absent)" if gone == "/fx/1/par" else "Decay 2.50 (desk 1.62)"
                self.assertEqual((self.drops(out), len(self.pulls())), ([f"  fx   fx 1 params {drops}"], 2), out)

    def test_a_line_of_the_bands_file_cut_short_of_its_source(self):
        plan, desk = self.ready_for(*GAIN, "--to", "blue")
        newest = max(self.pulls())
        newest.write_text(re.sub(r"(?m)^(/auxin/01/config .*) \d+$", r"\1", newest.read_text()))
        self.assertEqual(len(Scene.load(str(newest)).get("/auxin/01/config").args), 3)
        self.brought(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +30.0)")

    def test_the_inputs_of_two_channels_swapped(self):
        plan, desk = self.ready_for(*GAIN, hand=SWAPPED)
        self.left_alone(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +16.5)")

    def test_the_channels_gain_typed_on_the_desk_as_it_is_patched(self):
        plan, desk = self.ready_for(*GAIN, hand=SWAPPED, up=True)
        self.assertEqual([desk.lines[f"/headamp/00{n}"].split()[1] for n in (8, 9)], ["+30.0", "+25.0"])
        self.left_alone(desk, plan)

    def test_a_block_of_inputs_put_on_the_stage_box(self):
        plan, desk = self.ready_for(*GAIN, hand=ON_THE_BOX)
        self.left_alone(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +45.5)")

    def test_a_channel_that_reads_no_head_amp_any_more(self):
        plan, desk = self.ready_for(*GAIN, hand=[put("/ch/09/config", 3, "41")])
        self.left_alone(desk, plan, "  headamp   008 gain +25.0 (desk +30.0)")

    def test_a_head_amp_no_channel_of_the_file_reads(self):
        typed = "--edit", "set-headamp --input 'aes50-a 40' --gain 12"
        plan, desk = self.ready_for(*typed, rows=(1,))
        self.brought(desk, plan, "  headamp   071 gain +12.0 (desk  +0.0)", key="base")
        self.no_files()
        plan, desk = self.ready_for(*typed, hand=[put("/config/routing/IN", 1, "A33-40")], rows=(1,))   # channel 16 does
        self.left_alone(desk, plan, "  headamp   071 gain +12.0 (desk  +0.0)", key="base")

    def test_an_input_the_channel_leaves_only_in_the_file(self):
        """Channel 9 cannot be given Local 3, so it goes on reading Local 9, whose gain is typed for nobody."""
        plan, desk = self.ready_for("--edit", "set-input 9 'local 3'", "--edit", "set-headamp --input 'local 9' --gain 12",
                                    hand=[put("/config/routing/IN", 0, "A1-8")], rows=(1,))
        self.left_alone(desk, plan, "  ch 09 Floor 1   source Local input 3 (desk Local input 9)",
                        "  headamp         008 gain +12.0 (desk +27.0)", key="base")

    def test_a_strip_goes_by_the_files_name_and_what_it_has_by_the_desks_patch(self):
        plan, desk = self.ready_for("--edit", "set-input 9 'local 3'", hand=[*ON_THE_BOX, put("/ch/09/config", 0, "Hand")])
        self.brought(desk, plan, "  ch 09 Floor 1   source Local input 3 (desk AES50-A input 9)")

    def test_two_channels_on_an_input_and_one_that_reads_it_no_more(self):
        """The gain is still that of the other."""
        for away, waits in (([], "  ch 09 Floor 1   head amp +25.0 (desk +30.0)"),
                            ([put("/ch/09/config", 3, "3")], "  ch 10 Floor 2   head amp +25.0 (desk +30.0)")):
            with self.subTest(waits):
                self.no_files()
                plan, desk = self.ready_for(*GAIN, "--edit", "set-input 10 'local 9'", hand=[put("/ch/10/config", 3, "9"), *away])
                self.brought(desk, plan, waits)
                self.assertEqual(desk.lines["/headamp/008"].split()[1], "+25.0")

    def test_a_source_and_its_gain_are_brought_together(self):
        """Each told of the channel ``show-edit`` told it of."""
        for typed, slot, amp in (("local 3", "3", "002"), ("aes50-a 1", "17", "032")):
            with self.subTest(typed):
                self.no_files()
                plan, desk = self.ready_for()
                rc, said, _ = self.run_cli("show-edit", plan, "--edit", f"set-input 9 '{typed}'", "--edit", "set-headamp 9 --gain 12",
                                           "--to", "blue")
                self.assertEqual(rc, 0, said)
                stops, brought = self.save(desk, plan, code=1), self.save(desk, plan, "--bring")
                says = [{tuple(sorted(re.split(" {3,}", ln.strip()))) for ln in out.replace(" (was ", " (desk ").splitlines()
                         if ln.strip().startswith("ch ") and "(desk " in ln.replace(" (was ", " (desk ")} for out in (said, stops, brought)]
                self.assertTrue(says[0], said)
                self.assertEqual(says[1:], [says[0]] * 2, stops + brought)
                self.assertEqual(self.drops(brought), [])
                self.assertEqual((desk.lines["/ch/09/config"].split()[-1], desk.lines[f"/headamp/{amp}"].split()[1]), (slot, "+12.0"))

    def test_two_inputs_crossed_in_the_files_and_in_the_desks_user_patch(self):
        """Each channel has its typed input already, and the gain typed for it waits."""
        plan, desk = self.ready_for("--edit", "set-input 9 'local 10'", "--edit", "set-input 10 'local 9'",
                                    "--edit", "set-headamp 9 --gain 20", "--edit", "set-headamp 10 --gain 5",
                                    hand=[put("/config/userrout/in", 8, "10"), put("/config/userrout/in", 9, "9")])
        self.brought(desk, plan, "  ch 09 Floor 1   head amp +20.0 (desk +16.5)", "  ch 10 Floor 2   head amp  +5.0 (desk +30.0)")
        self.assertEqual([desk.lines[f"/ch/{n}/config"].split()[-1] for n in ("09", "10")], ["9", "10"])

    def test_an_input_the_strip_has_already_by_the_slot_it_is_on(self):
        plan, desk = self.ready_for("--edit", "set-input 9 'aes50-a 1'", hand=[put("/config/userrout/in", 8, "33")])
        self.left_alone(desk, plan)

    def test_a_desk_on_play(self):
        """A strip plays the recording back; what is typed for it is its input's all the same."""
        play = put("/config/routing", 0, "PLAY"),
        plan, desk = self.ready_for(*GAIN, "--edit", "set-input 10 'local 11'", hand=play)
        self.brought(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +30.0)", "  ch 10 Floor 2   source Local input 11 (desk Local input 10)")
        self.no_files()
        plan, desk = self.ready_for(*GAIN, hand=[*play, *SWAPPED])
        self.left_alone(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +16.5)")

    def test_an_aux_in(self):
        """Its input goes by the slot as a channel's does."""
        plan = self.plan(accept=["*"], **FX)
        red = Path(plan).with_name("red.scn")
        scene = Scene.load(str(red))
        scene.get("/auxin/01/config").set_arg(3, "11")
        scene.save(str(red))
        for hand, waits in (((), True), (ON_THE_BOX, False)):
            with self.subTest(waits=waits):
                self.no_files()
                desk = self.ready(plan, 1)
                self.edit(plan, "--from", "red", "--path", "/auxin/01/config", "--to", "base")
                self.by_hand(desk, *hand)
                said = "  auxin 01   source Local input 11 (desk Aux In 1)"
                (self.brought if waits else self.left_alone)(desk, plan, said, key="base")

    def test_what_a_source_was_is_by_the_patch_before_it_was_brought(self):
        plan, desk = self.ready_for("--edit", "set-routing IN 9-16=CARD9-16", "--edit", "set-input 9 'local 3'", rows=(1,))
        self.brought(desk, plan, "  ch 09 Floor 1   source Local input 3 (desk Local input 9)",
                     "  routing         IN block 2 CARD9-16 (desk UIN9-16)", key="base")

    def test_what_is_dropped_is_named_as_the_desk_is_once_the_rest_is_brought(self):
        """Input 10 is channel 10's alone until channel 9 has it too."""
        plan, desk = self.ready_for("--edit", "set-input 9 'local 10'", "--edit", "set-headamp 9 --gain 12",
                                    hand=[put("/headamp/009", 0, "+33.0")])
        out = self.save(desk, plan, code=1)
        said = "  ch 09 Floor 1   head amp +12.0 (desk +33.0)"
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("  ")],
                         ["  ch 09 Floor 1   source Local input 10 (desk Local input 9)", said])
        self.assertEqual(self.drops(self.save(desk, plan, "--bring")), [said])

    def test_a_source_that_is_another_input_there(self):
        plan, desk = self.ready_for("--edit", "set-input 9 'local 11'", hand=ON_THE_BOX)
        self.left_alone(desk, plan, "  ch 09 Floor 1   source Local input 11 (desk AES50-A input 9)")

    def test_the_same_input_by_another_slot(self):
        plan, desk = self.ready_for("--edit", "set-input 9 'local 3'", hand=[
            put("/config/routing/IN", 2, "AN1-8"), put("/ch/09/config", 3, "19")])
        self.left_alone(desk, plan)

    def test_another_effect_in_the_slot(self):
        ambience = put("/fx/1", 0, "AMBI"), put("/fx/1/par", 1, "2.50")   # by chance the typed value, of another setting
        for edit in ("set-fx 1 --set Decay=2.5", "set-fx 1 --type HALL", "set-fx 1 --source MIX9,MIX10",
                     "set-fx 1 --type HALL --source MIX9,MIX10 --set Decay=2.5"):
            with self.subTest(edit):
                self.no_files()
                plan, desk = self.ready_for("--edit", edit, hand=ambience)
                name = "HALL (Hall Reverb)" if "HALL" in edit else "PLAT (Plate Reverb)"
                self.left_alone(desk, plan, f"  fx   fx 1 type {name} (desk AMBI (Ambiance))")

    def test_an_effect_and_its_settings_are_brought_together(self):
        plan, desk = self.ready_for("--edit", "set-fx 1 --type HALL", "--edit", "set-fx 1 --set Decay=2.5")
        self.save(desk, plan, code=1)
        self.assertEqual(self.drops(self.save(desk, plan, "--bring")), [])
        self.assertEqual(desk.lines["/fx/1"].split()[1], "HALL")
        self.assertEqual(Line.parse(desk.lines["/fx/1/par"]).args, self.newest().get("/fx/1/par").args)

    def test_one_switch_of_a_strip_at_a_time(self):
        for edit, i, hand, typed, says in (
                ("set-dca 9 2 on", 0, "%00000101", "%00000111", "DCAs 1 2 3 (desk 1 3)"),
                ("set-mute-group 9 2 on", 1, "%000101", "%000111", "mute groups 1 2 3 (desk 1 3)")):
            with self.subTest(edit):
                self.no_files()
                plan, desk = self.ready_for("--edit", edit, hand=[put("/ch/09/grp", i, hand)])
                self.brought(desk, plan, f"  ch 09 Floor 1   {says}")
                self.assertEqual(desk.lines["/ch/09/grp"].split()[1 + i], typed)
                self.no_files()
                plan, desk = self.ready_for("--edit", edit, up=True)
                self.by_hand(desk, put("/ch/09/grp", i, typed))
                self.left_alone(desk, plan)

    def test_the_base(self):
        plan, desk = self.ready_for(*GAIN, hand=SWAPPED, rows=(1,))
        self.left_alone(desk, plan, "  ch 09 Floor 1   head amp +25.0 (desk +16.5)", key="base")


class OwnersTest(unittest.TestCase):
    """Whose each head amp is: the channels of ``scene`` read slot N for channel N but where told."""

    def scene(self, **slots: int) -> Scene:
        reads = {n: slots.get(f"ch{n}", n) for n in range(1, 33)}
        return Scene.parse("\n".join(["/config/routing/IN AN1-8 AN9-16 AN17-24 AN25-32 AUX1-4",
                                      *(f'/ch/{n:02d}/config "" 1 YE {slot}' for n, slot in reads.items())]) + "\n")

    def test_each_channels_own(self):
        self.assertEqual(owners(self.scene(), self.scene(ch1=2, ch32=2)), {n - 1: n for n in range(1, 33)})

    def test_one_that_two_channels_read(self):
        both = self.scene(ch3=41, ch5=3, ch7=3)
        for desk, whose in ((both, 5), (self.scene(ch3=41, ch7=3), 7), (self.scene(ch3=41, ch5=3), 5), (self.scene(), 5)):
            self.assertEqual(owners(both, desk)[2], whose)


if __name__ == "__main__":
    unittest.main()
