"""``show-edit --up``: the change on the mix of the band that is on the desk, and then in the files."""

import re
import shlex
import shutil
import unittest
from contextlib import chdir
from unittest import mock

from tests.desk_case import STAMP
from tests.live_case import SAFE, DyingDesk
from tests.night_bands import PLAN
from tests.test_live import desk_line
from tests.test_show_example import PAGE
from tests.test_show_waiting import FLOOR, KICK, WaitingCase
from x32scene.model import Scene
from x32scene.services.iem import set_iem_send
from x32scene.services.transforms import set_fader, set_mute

SNARE = ["--edit", "set-fader 6 -9"]


class UpCase(WaitingCase):
    def up(self, desk, plan, *argv, key="blue", code=0, err="", **kw) -> str:
        rc, out, said = self.run_on(desk, "show-edit", plan, *argv, "--up", key, **kw)
        self.assertEqual(rc, code, out + said)
        self.assertRegex(said, err or "^$")
        return out

    def ready_on(self, *rows, **kw):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, *(rows or (1, 3, 2)), **kw)
        return plan, desk, dict(desk.lines)

    def moved(self, was, desk) -> dict[str, str]:
        return {path: raw for path, raw in desk.lines.items() if raw.split() != was[path].split()}

    def nothing(self, desk, was) -> None:
        self.assertEqual((desk.sent, desk.writes, self.moved(was, desk), self.pulls()), ([], [], {}, []))


class OnTheMixTest(UpCase):
    def test_on_the_desk_in_the_files_and_in_no_slot(self):
        plan, desk, was = self.ready_on()
        typed = shlex.quote(plan)
        slots = {slot: scene.dump() for slot, scene in desk.held.items()}
        out = self.up(desk, plan, *FLOOR, *SNARE)
        self.assertEqual(set(self.moved(was, desk)), {"/ch/09/eq/2", "/ch/06/mix"})
        self.assertEqual({slot: scene.dump() for slot, scene in desk.held.items()}, slots)
        self.assertEqual([STAMP.sub("<now>", p.name) for p in self.pulls()],
                         ["base <now> edit.scn", "blue <now> edit.scn", "red <now> edit.scn"])
        self.assertTrue(out.startswith("""\
on the desk, with blue up:
set 9 EQ band 2
edited 6
2 lines of the desk:
  ch 06 Rack 2    fader      -9.0 (was  -4.6)
  ch 09 Floor 1   eq 2 gain +1.00 (was +4.00)
written: 2 lines, each read back

base   made on"""), out)
        self.assertTrue(out.endswith(f"""
blue's mix has the change; its slots get what they carry of it at its next show-save or show-go
  x32scene show-go {typed} red    brings red what its rows carry of it
row 1 gets it at the next show-push
the files show-setup wrote before this are out of date
to take it back: move the files written above out of {self.dir}/pulls
and run show-go {typed} blue: what its rows carry goes back to its last save, the rest when row 1 is fired
"""), out)

    def test_a_value_turned_since_the_last_save_is_edited_as_it_stands(self):
        plan, desk, _ = self.ready_on()
        self.by_hand(desk, lambda sc: set_fader(sc, 9, -8.0))
        self.up(desk, plan, "--edit", "set-mute 9 on")
        self.assertEqual(desk.lines["/ch/09/mix"].split()[1:3], ["OFF", "-8.0"])
        self.assertEqual(self.night(plan).bands["blue"].source.scene.get("/ch/09/mix").args[:2], ["OFF", "-3.0"])

    def test_values_between_the_desks_steps(self):
        plan, desk, was = self.ready_on()
        desk.snap = {"/ch/09/mix": desk_line(was, "/ch/09/mix", 3, "-32"), "/main/m/eq/4": desk_line(was, "/main/m/eq/4", 1, "990.9")}
        out = self.up(desk, plan, "--edit", "set-pan 9 -31", "--edit", "set-eq /main/m 4 --freq 1000")
        self.assertIn("\n2 lines the desk keeps on its own steps", out)
        self.assertEqual((len(desk.writes), len(self.pulls())), (2, 3))

    def test_every_band_ends_with_the_change(self):
        plan, desk, _ = self.ready_on()
        self.up(desk, plan, *FLOOR, *KICK)
        for key in ("red", "blue"):
            self.go(desk, plan, key)
            want = self.night(plan).bands[key].reference
            for path in ("/ch/09/eq/2", "/ch/09/eq/3"):
                self.assertEqual(desk.lines[path].split(), want.get(path).raw.split())
        self.assertEqual(self.run_on(desk, "show-save", plan, "blue")[0], 0)

    def test_a_save_of_the_band_right_after_it(self):
        plan, desk, _ = self.ready_on()
        self.up(desk, plan, *FLOOR)
        rc, out, _ = self.run_on(desk, "show-save", plan, "blue")
        self.assertEqual((rc, "Blue strip saved" in out), (0, True), out)
        self.assertEqual(self.slot(desk, 1, "/ch/09/eq/2")[2], "+1.00")

    def test_lines_copied_from_another_band(self):
        plan, desk, was = self.ready_on()
        self.up(desk, plan, "--from", "red", "--path", "/ch/10/eq/3")
        self.assertEqual(set(self.moved(was, desk)), {"/ch/10/eq/3"})
        self.assertEqual([p.name.split()[0] for p in self.pulls()], ["base", "blue"])

    def test_a_dry_run(self):
        plan, desk, was = self.ready_on()
        out = self.up(desk, plan, "--edit", "set-headamp 9 --gain 11", "--dry-run")
        self.nothing(desk, was)
        self.assertIn("  head amp     /headamp/008\nadd --careful to write the lines to be careful of\n\nbase   made on", out)
        self.assertTrue(out.endswith("dry run: nothing written\n"))

    def test_the_page(self):
        section = PAGE.split("### With a band up\n")[1].split("\n## ")[0]
        (line,) = re.findall(r"^    x32scene (.*)$", section, re.M)
        _, desk, was = self.ready_on()
        with chdir(self.dir):
            rc, out, err = self.run_on(desk, *[w.replace("opener", "blue") for w in shlex.split(line)])
        self.assertEqual((rc, err, set(self.moved(was, desk))), (0, "", {"/ch/03/mix"}), out)


class StoppedTest(UpCase):
    def test_another_band_is_on_the_desk(self):
        plan, desk, was = self.ready_on(1, 4)
        out = self.up(desk, plan, *FLOOR, code=1)
        self.nothing(desk, was)
        self.assertRegex(out, r"^nothing written: the desk looks like red \(0 of \d+ lines off\) more than blue \(\d off\)\n"
                              r"name the band that is up, or put blue on the desk with show-go .* blue;\n--anyway makes")
        self.up(desk, plan, *FLOOR, "--anyway")
        self.assertEqual(set(self.moved(was, desk)), {"/ch/09/eq/2"})

    def test_a_row_never_fired_does_not_stop_it(self):
        plan, desk, _ = self.ready_on(1, 3)
        self.up(desk, plan, *FLOOR)

    def test_a_show_that_is_not_the_plans(self):
        plan, desk, was = self.ready_on()
        desk.hold("cue/002", "Walk on")
        self.assertEqual(self.up(desk, plan, *FLOOR, code=1),
                         'nothing written: row 3 is "Walk on", not "Blue strip". Run show-push first.\n')
        self.nothing(desk, was)

    def test_a_careful_line(self):
        plan, desk, was = self.ready_on()
        out = self.up(desk, plan, "--edit", "set-headamp 9 --gain 11", code=1)
        self.nothing(desk, was)
        self.assertTrue(out.endswith("add --careful to write the lines to be careful of\nnothing written, on the desk or in a file\n"))
        self.up(desk, plan, "--edit", "set-headamp 9 --gain 11", "--careful")
        self.assertEqual(set(self.moved(was, desk)), {"/headamp/008"})

    def test_a_main_fader_under_safe_main_levels(self):
        plan, desk, was = self.ready_on()
        desk.lines[SAFE] = was[SAFE] = f"{SAFE} ON"
        self.assertIn("Safe Main Levels is on", self.up(desk, plan, "--edit", "set-fader /main/st -20", "--careful", code=1))
        self.nothing(desk, was)

    def test_a_change_that_stops_a_build_asks_the_desk_nothing(self):
        plan = self.plan(accept=["/ch/0[59]/*", "/headamp/008", "/ch/02/mix/on", "/ch/10/eq/3"])
        desk = self.ready(plan, 1, 3, 2)
        out = self.up(desk, plan, "--edit", "set-eq 10 1 --gain 9", "--to", "red", key="blue", code=1,
                      err="the change is not made in blue's scene")
        self.assertEqual(out, "")
        out = self.up(desk, plan, "--edit", "set-eq 10 1 --gain 9", "--to", "red", key="red", code=1)
        self.assertIn("the change adds what stops show-setup", out)
        self.assertEqual(desk.received, [])

    def test_refused_before_the_desk_is_asked(self):
        plan = self.plan(accept=["*"], bands={**PLAN["bands"], "twin": {"scene": "red.scn", "recall": ["Red strips"]}})
        desk = self.desk()
        (self.dir / "bp.json").write_text('{"channels": {"5": {"fader": -3}}}')
        for argv, why in (((*FLOOR, "--up", "base"), "base is none"), ((*FLOOR, "--up", "green"), "the plan has no band 'green'"),
                          ((*FLOOR, "--up", "twin"), "no cue is cut from twin"),
                          ((*FLOOR, "--to", "red", "--up", "blue"), "the change is not made in blue's scene"),
                          (("--from", "blue", "--bus", "3", "--up", "blue"), "the change is not made in blue's scene"),
                          (("--band-plan", str(self.dir / "bp.json"), "--up", "blue"), "--up does not go with --band-plan"),
                          (FLOOR, "--ip goes with --up BAND")):
            with self.subTest(why=why):
                rc, out, err = self.run_on(desk, "show-edit", plan, *argv)
                self.assertEqual((rc, out, desk.received, self.pulls()), (1, "", [], []))
                self.assertIn(why, err)
        for flag in ("--careful", "--anyway", "--passes=2", "--timeout=1"):
            with self.subTest(flag=flag):
                rc, _, err = self.run_cli("show-edit", plan, *FLOOR, flag)
                self.assertEqual((rc, f"{flag.split('=')[0]} goes with --up" in err), (1, True))
        with mock.patch.dict("os.environ", {}):
            self.assertIn("--up needs --ip", self.run_cli("show-edit", plan, *FLOOR, "--up", "blue")[2])

    def test_without_it_no_desk_is_asked_whatever_the_environment_says(self):
        plan, desk, was = self.ready_on()
        with mock.patch.dict("os.environ", {"X32SCENE_IP": "127.0.0.1"}), \
             mock.patch("x32scene.services.osc.X32_PORT", desk.port):
            self.assertEqual(self.run_cli("show-edit", plan, *FLOOR)[0], 0)
        self.assertEqual((desk.received, self.moved(was, desk)), ([], {}))


class InPartTest(UpCase):
    whole = True   # undo reads all of the desk

    def test_a_line_not_held_and_the_same_command_again(self):
        plan, desk, was = self.ready_on()
        desk.drop["/ch/09/eq/2"] = 3
        out = self.up(desk, plan, *FLOOR, *SNARE, code=1)
        self.assertIn("not held: 1 line", out)
        self.assertTrue(out.endswith("no file was written: run the same command again to finish\n"))
        self.assertEqual((set(self.moved(was, desk)), self.pulls()), ({"/ch/06/mix"}, []))
        self.assertIn("written: 1 line", self.up(desk, plan, *FLOOR, *SNARE))
        self.assertEqual((set(self.moved(was, desk)), len(self.pulls())), ({"/ch/06/mix", "/ch/09/eq/2"}, 3))

    def test_a_desk_that_goes_silent_or_a_ctrl_c(self):
        plan, desk, _ = self.ready_on(kind=DyingDesk, after=1)
        self.up(desk, plan, *FLOOR, *SNARE, code=2, timeout="0.05",
                err="show-edit failed: .*; the desk may hold part of the change and no file was written: run the same command again")
        self.assertEqual(self.pulls(), [])
        desk.after = 99

        def stop(_):
            if len(desk.writes) > 1:
                raise KeyboardInterrupt
        self.up(desk, plan, *KICK, *SNARE, "--edit", "set-fader 5 -20", code=130, waiting=stop,
                err="^stopped; the desk may hold part of the change and no file was written")
        self.assertEqual(self.pulls(), [])
        desk.after = 0
        self.up(desk, plan, *FLOOR, code=2, timeout="0.02", err="nothing was written")

    def test_files_that_cannot_be_written_after_the_desk_was(self):
        plan, desk, was = self.ready_on()
        with mock.patch("x32scene._cli_show_edit.write_all", side_effect=OSError(28, "No space left on device")):
            rc, _, err = self.run_on(desk, "show-edit", plan, *FLOOR, "--up", "blue")
        self.assertEqual((rc, set(self.moved(was, desk))), (1, {"/ch/09/eq/2"}))
        self.assertIn("No space left on device; nothing written but the desk, which holds the change: run the same command again for the files", err)
        self.assertIn("it holds this already", self.up(desk, plan, *FLOOR))
        self.assertEqual(len(self.pulls()), 3)

    def test_undo_stops_at_it(self):
        plan, desk, _ = self.ready_on()
        with mock.patch.dict("os.environ", {"X32SCENE_UNDO": str(self.dir / "undo")}):
            self.assertEqual(self.run_on(desk, "live", "set-fader 20 -33")[0], 0)
            self.up(desk, plan, *FLOOR)
            writes = list(desk.writes)
            rc, out, _ = self.run_on(desk, "undo")
        self.assertEqual((rc, desk.writes), (1, writes))
        self.assertRegex(" ".join(out.split()), "x32scene show-edit " + re.escape(shlex.quote(plan))
                         + " --edit 'set-eq 9 2 --gain 1' --up blue .*the kept run before it")


class AfterAPutBackTest(UpCase):
    """A change taken back: the files moved out, and the band's rows fired."""

    def test_it(self):
        plan, desk, was = self.ready_on()
        self.up(desk, plan, *FLOOR)
        shutil.move(self.dir / "pulls", self.dir / "aside")
        self.go(desk, plan, "blue")
        self.assertEqual(self.moved(was, desk), {})

    def test_what_no_row_of_the_band_carries_goes_back_with_row_1(self):
        plan, desk, was = self.ready_on()
        self.up(desk, plan, *FLOOR, *SNARE)
        shutil.move(self.dir / "pulls", self.dir / "aside")
        self.go(desk, plan, "blue")
        self.assertEqual(set(self.moved(was, desk)), {"/ch/06/mix"})
        self.go(desk, plan, "blue", "--reset")
        self.assertEqual(self.moved(was, desk), {})

    def test_a_ride_and_a_mute_of_the_moment_stay_out_of_the_slots(self):
        plan, desk, _ = self.ready_on()
        self.by_hand(desk, lambda sc: set_mute(sc, 9), lambda sc: set_iem_send(sc, 5, 3, level_db=-1.0))
        self.up(desk, plan, *FLOOR)
        self.go(desk, plan, "blue")
        blue = Scene.load(str(self.dir / "blue.scn"))
        self.assertEqual(desk.lines["/ch/09/mix"].split()[2], blue.get("/ch/09/mix").args[1])
        self.assertEqual(desk.lines["/ch/05/mix/03"].split()[2], "-20.0")


if __name__ == "__main__":
    unittest.main()
