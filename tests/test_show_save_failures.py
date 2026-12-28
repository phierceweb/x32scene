"""What ``show-save`` does when the desk moves under it, stops answering or does not take a save, and
which pull the night is built from afterwards."""

import functools
import re
import unittest
from datetime import datetime, timedelta
from unittest import mock

from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, blue
from tests.show_desk import ROOT, ShowDesk
from tests.test_show_save import SaveCase
from x32scene.orchestrators.show_night import pull_path
from x32scene.services import desk_show
from x32scene.services.buslink import set_bus_link
from x32scene.services.desk_show import DeskShow
from x32scene.services.headamp import set_input_headamp
from x32scene.services.iem import set_iem_send
from x32scene.services.routing_edit import set_input
from x32scene.services.transforms import set_fader

CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}
AGAIN = "the slots may be saved in part and no file was written: run show-save again\n"


class MovingTest(SaveCase):
    """A hand on the desk between the pull before the saves and the one after."""

    def moved(self, key: str, *moves, first=()):
        plan = self.plan(**CLEAN)
        saved = []

        def meddle(desk, addr, _args):
            if addr == "/save" and not saved:
                saved.append(1)
                self.by_hand(desk, *moves)
        desk = self.ready(plan, 1, 3, 2, meddle=meddle)
        self.by_hand(desk, *first)
        return desk, *self.save(desk, plan, key)

    def test_a_line_a_saved_slot_carries(self):
        desk, rc, out = self.moved("blue", lambda sc: set_fader(sc, 9, -7.0), lambda sc: set_fader(sc, 20, -7.0))
        self.assertEqual((rc, out), (1, """\
row 2     Blue sends saved, as it was
row 3     Blue strip saved, as it was

not finished: 1 line of what was saved moved meanwhile, so what the slots hold is not known:
  ch 09 Floor 1   fader -7.0 (at first -3.0)
No file was written. Leave the desk alone for a few seconds and run show-save again.
"""))
        self.assertEqual(self.pulls(), [])

    def test_a_head_amp_its_channel_was_patched_to_at_the_soundcheck(self):
        _, rc, out = self.moved("blue", lambda sc: set_input_headamp(sc, "local 12", gain_db=21.0),
                                first=[lambda sc: set_input(sc, 9, "local 12")])
        self.assertEqual((rc, self.pulls()), (1, []))
        self.assertIn("\nnot finished: 1 line of what was saved moved meanwhile", out)

    def test_a_line_no_saved_slot_carries(self):
        desk, rc, _ = self.moved("blue", lambda sc: set_fader(sc, 20, -7.0))
        self.assertEqual((rc, len(self.pulls())), (0, 1))
        self.assertIn("/ch/20/mix ", "".join(ln for ln in self.pulls()[0].read_text("utf-8").splitlines()
                                             if "-7.0" in ln))

    def test_the_base_carries_every_line(self):
        _, rc, out = self.moved("base", lambda sc: set_fader(sc, 20, -7.0))
        self.assertEqual((rc, self.pulls()), (1, []))
        self.assertIn("\nnot finished: 1 line of what was saved moved meanwhile", out)


class FailureTest(SaveCase):
    def failed(self, plan, desk, *, timeout="0.02", **kw) -> tuple[int, str, str]:
        return self.run_on(desk, "show-save", plan, "blue", timeout=timeout, **kw)

    def test_before_anything_was_saved(self):
        plan = self.plan(**CLEAN)
        for lacks, path in ((["/ch/03/eq/2"], "ch/03/eq/2"),
                            ([f"{ROOT}cue/003"], "-show/showfile/cue/003")):
            with self.subTest(path):
                desk = self.ready(plan, 1, 3, 2, lacks=lacks)
                self.assertEqual(self.failed(plan, desk), (2, "", (
                    f"show-save failed: the desk did not answer 1 path(s), asked twice over: {path}; "
                    "nothing was saved\n")))
                self.untouched(desk)
        desk = self.ready(plan, 1, 3, 2)
        with mock.patch("x32scene.services.osc_pull.pull_lines", side_effect=KeyboardInterrupt):
            self.assertEqual(self.failed(plan, desk), (130, "", "stopped: nothing was saved\n"))
        self.untouched(desk)

    def test_an_output_that_takes_no_more_is_not_the_desks_fault(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2, safes=[0, 0, 0, 0, 64, 0, 0, 0, 0, 0])
        with mock.patch("x32scene._views_show_band.safes", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(self.failed(plan, desk),
                             (1, "", "x32scene: [Errno 28] No space left on device\n"))
        self.untouched(desk)

    def test_a_first_save_the_desk_does_not_answer(self):
        """The desk may have made it all the same."""
        plan = self.plan(**CLEAN)
        for key in ("blue", "base"):
            with self.subTest(key):
                desk = self.ready(plan, 1, 3, 2, meddle=lambda _desk, addr, _args: addr == "/save")
                with mock.patch("x32scene._cli_show_desk.DeskShow", functools.partial(DeskShow, answer=0.5)):
                    rc, out, err = self.run_on(desk, "show-save", plan, key, timeout="0.02")
                self.assertEqual((rc, out, self.pulls()), (2, "", []))
                self.assertTrue(err.endswith(f"; {AGAIN}"), err)

    def test_a_band_whose_own_scene_alone_is_like_the_desk_does_not_stop_it(self):
        def rode(sc):
            set_fader(sc, 9, -5.0)
        rose = blue()
        rode(rose)
        plan = self.plan({"rose": rose}, accept=["*"], bands=PLAN["bands"] | {
            "rose": {"scene": "rose.scn", "recall": ["Red strips"]}})
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, rode)
        self.assertEqual((self.save(desk, plan, "blue")[0], len(self.pulls())), (0, 1))

    def test_a_desk_that_stops_answering(self):
        plan = self.plan(**CLEAN)
        for when, read in (("the second slot is read back", f"{ROOT[1:]}snippet/001"),
                           ("the pull after the saves", "config/chlink")):
            with self.subTest(when):
                gone = []

                def meddle(desk, addr, args, read=read, gone=gone):
                    gone.extend([1] if args == [read] and any(a == "/save" for a, _ in desk.sent) else [])
                    return bool(gone)
                desk = self.ready(plan, 1, 3, 2, meddle=meddle)
                rc, out, err = self.failed(plan, desk)
                self.assertEqual(rc, 2)
                self.assertTrue(out.startswith("row 2     Blue sends saved, as it was\n"), out)
                self.assertRegex(err, "^show-save failed: no reply from .*; " + re.escape(AGAIN) + "$")
                self.assertEqual(self.pulls(), [])

    def test_a_base_saved_with_a_row_of_two_bands_on_the_desk(self):
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Blue sends"]}}
        plan = self.plan(accept=["*"], bands=bands)
        rc, out = self.save(self.ready(plan, 1, 2), plan, "base")
        self.assertEqual(rc, 1)
        self.assertIn("\nand what blue or red's rows write, which is now the base for every band:\n", out)

    def test_the_desk_is_given_as_long_as_the_command_says(self):
        plan = self.plan(**CLEAN)
        for command in (["show-push", plan], ["show-save", plan, "blue"], ["show-go", plan, "blue"]):
            desk = self.ready(plan, 1, 3, 2)
            with self.subTest(command[0]), \
                 mock.patch.object(desk_show, "pull_all", side_effect=desk_show.pull_all) as slots, \
                 mock.patch.object(desk_show, "pull_whole_scene", side_effect=desk_show.pull_whole_scene) as mix:
                self.assertEqual(self.run_on(desk, *command, timeout="0.75")[0], 0)
                for read in (slots, mix):
                    self.assertEqual({call.kwargs["timeout"] for call in read.call_args_list}, {0.75})

    def test_ctrl_c_between_two_slots(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)

        def waiting(_seconds):
            if any(addr == f"{ROOT}snippet/001/channels" for addr, _ in desk.received):
                raise KeyboardInterrupt
        rc, _, err = self.failed(plan, desk, waiting=waiting, timeout="0.2")
        self.assertEqual((rc, err, self.pulls()), (130, f"stopped: {AGAIN}", []))

    def test_ctrl_c_once_all_is_saved(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        with mock.patch("x32scene.orchestrators.show_band.build", side_effect=KeyboardInterrupt):
            rc, out, err = self.failed(plan, desk, timeout="0.2")
        self.assertEqual((rc, err), (130, "stopped: the slots and the file above are saved; what the bands "
                                          "leave now was not worked out\n"))
        self.assertEqual((out.count(" saved, "), len(self.pulls())), (2, 1))

    def test_a_save_the_desk_refuses(self):
        class Full(ShowDesk):
            def save(self, *_args):
                return 0
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2, kind=Full)
        self.assertEqual(self.failed(plan, desk, timeout="0.2"), (1, (
            "stopped: the desk did not save snippet slot 0; no file was written. Run show-save again.\n"), ""))
        self.assertEqual((self.night(plan).bands["blue"].source.pulled, self.pulls()), (False, []))

    def test_a_folder_the_pull_cannot_be_kept_in(self):
        plan, pulls = self.plan(**CLEAN), self.dir / "pulls"
        pulls.mkdir()
        self.addCleanup(pulls.chmod, 0o700)
        pulls.chmod(0o500)
        rc, _, err = self.failed(plan, self.ready(plan, 1, 3, 2), timeout="0.2")
        self.assertEqual(rc, 2)
        self.assertRegex(err, r"^show-save failed: .*Permission denied.*; " + re.escape(AGAIN) + "$")


class NewestTest(SaveCase):
    def test_a_save_is_newer_than_a_scene_stamped_later_by_hand(self):
        plan, folder = self.plan(**CLEAN), self.dir / "pulls"
        folder.mkdir()
        ahead = f"{datetime.now() + timedelta(days=40):%Y-%m-%d %H%M%S}"
        blue().save(str(folder / f"blue {ahead}.scn"))
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: set_fader(sc, 9, -7.0))
        self.assertEqual(self.save(desk, plan, "blue")[0], 0)
        self.assertEqual(self.night(plan).bands["blue"].source.scene.get("/ch/09/mix").args[1], "-7.0")

    def test_a_stamp_that_is_no_time_is_no_pull(self):
        folder = self.dir / "pulls"
        folder.mkdir()
        for stamp in ("2026-13-01 101010", "2026-02-30 101010", "2026-01-01 256161"):
            blue().save(str(folder / f"blue {stamp}.scn"))
        self.assertFalse(self.night(self.plan(**CLEAN)).bands["blue"].source.pulled)
        self.assertRegex(pull_path(folder, "blue").name, r"^blue 20\d\d-(0\d|1[0-2])-[0-3]\d [0-2]\d{5}\.scn$")


class PairsTest(SaveCase):
    def test_a_pair_is_judged_on_the_desks_links(self):
        """The base has them single: the engineer linked them at the soundcheck, and the desk copies
        what a row recalls for one side onto the other."""
        self.whole = True   # a bus link is a line of every channel
        cues = [*PLAN["cues"], {"name": "Blue plate", "from": "blue", "filter": ["Fader, Pan"], "strips": ["bus13"]}]
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Blue plate"]},
                 "red": PLAN["bands"]["red"]}
        plan = self.plan(accept=["*"], cues=cues, bands=bands)
        self.assertEqual(self.night(plan).pairs, [])
        desk = self.ready(plan, 1, 3, 2, 5)
        self.by_hand(desk, lambda sc: set_bus_link(sc, 13, True))
        rc, out = self.save(desk, plan, "blue")
        self.assertEqual(rc, 1)
        self.assertIn('pairs     row 5 "Blue plate" names bus 13 and not bus 14, which the desk links', out)
        self.assertIn('still to settle: row 5 "Blue plate" splits a pair the desk links\n', out)

    def test_a_row_it_suggests_names_both_of_a_pair_the_desk_links(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: sc.get("/config/chlink").set_arg(9, "ON"),
                     lambda sc: sc.get("/ch/20/mix").set_arg(1, "-7.0"))
        out = self.save(desk, plan, "blue")[1]
        self.assertIn('"strips": ["ch19-20"]', out)


class SuggestedTest(SaveCase):
    def test_it_counts_the_engineers_own_among_what_the_row_would_carry(self):
        plan = self.plan(**CLEAN, protect=[{"filter": ["Fader, Pan"], "strips": ["ch22"]}])
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: set_iem_send(sc, 22, 5, level_db=-11.5), lambda sc: set_fader(sc, 30, -4.0))
        self.assertIn("""
  a row that carries them: "filter": ["Fader, Pan", "Send 1-8"], "strips": ["ch22", "ch30"]
      cut from blue: 20 lines, 2 of them protected""", self.save(desk, plan, "blue")[1])

    def test_a_line_alone_is_it(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, lambda sc: set_fader(sc, 30, -4.0))
        out = self.save(desk, plan, "blue")[1]
        self.assertIn("\nnot saved: 1 line none of blue's rows carries\n", out)
        self.assertIn('\n  a row that carries it: "filter": ["Fader, Pan"], "strips": ["ch30"]\n', out)


if __name__ == "__main__":
    unittest.main()
