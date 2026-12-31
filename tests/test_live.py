"""``live``: edits made on the running desk."""

import json
import unittest
from unittest import mock

from tests.live_case import SAFE, DyingDesk, LiveCase
from tests.night_bands import FIX
from x32scene.model import Line

MUTED = "/ch/07/mix OFF -7.0 ON +0 OFF -oo"


class WhatIsWritten(LiveCase):
    def test_the_edits_lines_and_no_other(self):
        desk = self.desk()
        was = dict(desk.lines)
        rc, out, err = self.on(desk, "live", "set-fader 5 -3", "rename 5 'Big Tom'")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.moved(was, desk), {"/ch/05/mix": desk_line(was, "/ch/05/mix", 1, "-3.0"),
                                                 "/ch/05/config": desk_line(was, "/ch/05/config", 0, '"Big Tom"')})
        self.assertIn("2 lines of the desk:", out)
        self.assertIn("written: 2 lines, each read back", out)
        self.assertIn(f"x32scene undo puts it back (kept in {self.runs()[0]['folder']})", out)
        self.assertEqual(sorted(w.split()[0] for w in desk.writes), ["/ch/05/config", "/ch/05/mix"])

    def test_in_the_order_typed_each_on_what_the_last_left(self):
        desk = self.desk()
        was = dict(desk.lines)
        self.assertEqual(self.on(desk, "live", "set-fader 5 -3", "set-fader 5 -8")[0], 0)
        self.assertEqual(self.moved(was, desk), {"/ch/05/mix": desk_line(was, "/ch/05/mix", 1, "-8.0")})
        self.assertEqual(len(desk.writes), 1)

    def test_nothing_to_change(self):
        desk = self.desk("/ch/05/mix ON -3.0 ON +0 OFF -oo")
        rc, out, _ = self.on(desk, "live", "set-fader 5 -3")
        self.assertEqual((rc, desk.writes, self.runs()), (0, [], []))
        self.assertIn("the desk already holds this: nothing written", out)

    def test_a_preset(self):
        desk = self.desk()
        was = dict(desk.lines)
        rc, _, _ = self.on(desk, "live", f"apply-preset 5 {FIX}/example.chn --scope eq")
        moved = self.moved(was, desk)
        self.assertEqual(rc, 0)
        self.assertTrue(moved)
        self.assertEqual([path for path in moved if not path.startswith("/ch/05/eq")], [])

    def test_a_value_between_the_desks_steps(self):
        for edit, path, i, keeps in (("set-eq 5 2 --gain 3.1", "/ch/05/eq/2", 2, "+3.00"),
                                     ("set-pan 5 31", "/ch/05/mix", 3, "+32"),
                                     ("set-fader /main/m -33.3", "/main/m/mix", 1, "-33.2"),
                                     ("set-eq /main/m 4 --freq 1000", "/main/m/eq/4", 1, "990.9")):
            with self.subTest(edit):
                desk = self.desk()
                desk.snap = {path: desk_line(desk.lines, path, i, keeps)}
                rc, out, _ = self.on(desk, "live", edit)
                self.assertEqual(rc, 0, out)
                self.assertIn("1 line the desk keeps on its own steps", out)
                self.assertEqual(len(desk.writes), 1)

    def test_a_line_the_desk_moved_besides(self):
        other = "/ch/09/mix OFF -9.0 ON +0 OFF -oo"
        desk = self.desk(effects={"/ch/05/mix": {"/ch/09/mix": other}})
        rc, out, _ = self.on(desk, "live", "set-fader 5 -3")
        self.assertEqual((rc, desk.lines["/ch/09/mix"]), (0, other))
        self.assertIn("""\
1 line moved besides, by the desk itself or by a hand on it:
ch 09 "Floor 1"
  mix                on ON -> OFF, fader -1.0 -> -9.0, pan +44 -> +0
""", out)
        self.assertNotIn("/ch/09/mix", (self.runs()[0]["folder"] / "after.scn").read_text())

    def test_a_line_the_desk_does_not_take(self):
        desk = self.desk(snap={"/ch/05/mix": "/ch/05/mix ON -20.0 ON +0 OFF -oo"})
        rc, out, _ = self.on(desk, "live", "set-fader 5 -3", "rename 5 Tom", "--passes", "2")
        self.assertEqual(rc, 1)
        self.assertIn("written: 2 lines\n", out)
        self.assertIn("not held: 1 line, as written and as the desk answers:\n  /ch/05/mix\n", out)
        self.assertNotIn("moved besides", out)
        self.assertEqual(len([w for w in desk.writes if w.startswith("/ch/05/mix")]), 2)


def desk_line(was: dict[str, str], path: str, i: int, value: str) -> str:
    """The line of ``was`` with one value put in, its spaces single."""
    args = list(Line.parse(was[path]).args)
    args[i] = value
    return " ".join([path, *args])


class CarefulLines(LiveCase):
    LINES = (MUTED, "/dca/1 OFF -5.0", "/dca/2 ON 0.0", "/config/mute ON OFF OFF OFF OFF OFF",
             "/ch/03/grp %00000011 %000011", "/main/st/mix OFF -9.0 +0", "/main/m/mix OFF -oo",
             "/ch/08/mix ON -4.0 ON +0 OFF -oo")
    STOPS = {
        "set-mute 7 off": "opens audio ch 07",
        "set-mute /main/st off": "opens audio main st",
        "set-mute /main/m off": "opens audio main m",
        "set-mute /dca/1 off": "opens audio dca 1",
        "set-dca 3 1 off": "opens audio ch 03",
        "set-mute-group 3 1 off": "opens audio ch 03",
        "set-headamp 1 --gain 11": "head amp /headamp/",
        "set-input 1 'local 9'": "patch /ch/01/config",
        "set-output main 3 --src 'bus 7'": "patch /outputs/main/03",
        "set-routing IN 9-16=CARD9-16": "patch /config/routing/IN",
        "set-user-in 3 'card 5'": "patch /config/userrout/in",
    }
    PASSES = ("set-mute 8 on", "set-dca 3 2 off", "set-mute-group 3 2 off", "set-dca 17 1 on",
              "set-fader 7 -20", "set-fader /dca/1 -9", "rename 1 Boom", "set-scribble 1 --colour RD",
              "set-eq 7 1 --gain 2")

    def test_each_stops_without_the_flag(self):
        desk = self.desk(*self.LINES)
        was = dict(desk.lines)
        for edit, named in self.STOPS.items():
            with self.subTest(edit=edit):
                rc, out, _ = self.on(desk, "live", edit, "set-eq 7 1 --gain 2")
                self.assertEqual((rc, desk.writes, self.moved(was, desk), self.runs()), (1, [], {}, []))
                self.assertIn(named, " ".join(out.split()))
                self.assertTrue(out.endswith("add --careful to write the lines to be careful of\nnothing written\n"), out)

    def test_each_goes_with_it(self):
        desk = self.desk(*self.LINES)
        for edit in self.STOPS:
            with self.subTest(edit=edit):
                was = dict(desk.lines)
                self.assertEqual(self.on(desk, "live", edit, "--careful")[0], 0)
                self.assertTrue(self.moved(was, desk))

    def test_what_is_not_one(self):
        desk = self.desk(*self.LINES)
        for edit in self.PASSES:
            with self.subTest(edit=edit):
                rc, out, _ = self.on(desk, "live", edit)
                self.assertEqual((rc, "careful" in out, "written: " in out), (0, False, True), out)


class SafeMainLevels(LiveCase):
    def test_a_main_fader_stops_whatever_the_flag(self):
        desk = self.desk(safe="ON")
        for strip in ("/main/st", "/main/m"):
            with self.subTest(strip=strip):
                rc, out, _ = self.on(desk, "live", f"set-fader {strip} -7", "set-eq 7 1 --gain 2", "--careful")
                self.assertEqual((rc, desk.writes, self.runs()), (1, [], []))
                self.assertIn(f"Safe Main Levels is on, and the desk ignores a write to the fader of {strip}:", out)

    def test_not_when_it_is_off_or_the_fader_stays(self):
        desk = self.desk()
        self.assertEqual(self.on(desk, "live", "set-fader /main/st -7")[0], 0)
        desk.lines[SAFE] = f"{SAFE} ON"
        self.assertEqual(self.on(desk, "live", "set-mute /main/st on")[0], 0)
        self.assertEqual(len(desk.writes), 2)


class DryRun(LiveCase):
    def test_reads_and_writes_nothing(self):
        desk = self.desk(MUTED, safe="ON")
        for edits in (["set-fader 5 -3"], ["set-mute 7 off"], ["set-fader /main/st -7"]):
            with self.subTest(edits=edits):
                rc, out, _ = self.on(desk, "live", *edits, "--dry-run")
                self.assertEqual((rc, desk.writes, self.runs()), (0, [], []))
                self.assertIn("1 line of the desk:", out)
                self.assertTrue(out.endswith("dry run: nothing written\n"))


class Refused(LiveCase):
    def refused(self, edit: str, *said: str) -> None:
        with mock.patch("x32scene.orchestrators.live.read_desk", side_effect=AssertionError("asked")):
            rc, out, err = self.run_cli("live", "set-fader 5 -3", edit, "--ip", "127.0.0.1")
        self.assertEqual((rc, out, err.count("\n")), (1, "", 1), err)
        for words in said:
            self.assertIn(words, err)
        self.assertNotIn("--edit", err)

    def test_before_the_desk_is_asked(self):
        for cmd in ("set-bus-link 13 on", "move-inputs 1:2", "swap-strips 1 2", "move-strip 1 2",
                    "reorder-strips 1:2"):
            with self.subTest(cmd=cmd):
                self.refused(cmd, f"edit cannot run {cmd.split()[0]}: ", "run it on a pull with -o OUT.scn")
        for edit in ("set-fader 5 -3 -o x.scn", "set-fader 5 -3 --out x.scn", "set-fader 5 -3 --out=x.scn"):
            with self.subTest(edit=edit):
                self.refused(edit, "edit takes no -o; the desk is what it changes")
        self.refused("info x.scn", "edit must start with one of")
        self.refused("set-fader 5", "bad edit 'set-fader 5'", "level")
        self.refused("rename 5 'Tom", "bad edit", "No closing quotation")
        self.refused("", "edit must start with one of")

    def test_an_edit_the_desk_cannot_take(self):
        desk = self.desk()
        rc, out, err = self.on(desk, "live", "set-fader 5 -3", "apply-preset 5 nowhere.chn")
        self.assertEqual((rc, out, desk.writes, self.runs()), (1, "", [], []))
        self.assertIn("edit 'apply-preset 5 nowhere.chn': ", err)
        self.assertIn("nothing written", err)

    def test_off_spelled_as_the_desk_does(self):
        desk = self.desk()
        self.assertEqual(self.on(desk, "live", "set-fader 5 -oo")[0], 0)
        self.assertEqual(desk.lines["/ch/05/mix"].split()[2], "-oo")


class NoAnswer(LiveCase):
    def test_before_anything_is_written(self):
        desk = self.desk(kind=DyingDesk, after=0)
        rc, out, err = self.on(desk, "live", "set-fader 5 -3", timeout="0.02")
        self.assertEqual((rc, out, desk.writes, self.runs()), (2, "", [], []))
        self.assertIn("live failed: no reply from", err)
        self.assertIn("nothing was written", err)

    def test_a_line_that_is_never_answered(self):
        desk = self.desk()
        del desk.lines["/ch/09/eq/1"]
        rc, out, err = self.on(desk, "live", "set-fader 5 -3", timeout="0.05")
        self.assertEqual((rc, out, desk.writes), (2, "", []))
        self.assertIn("ch/09/eq/1", err)

    def test_after_a_write(self):
        desk = self.desk(kind=DyingDesk, after=1)
        rc, out, err = self.on(desk, "live", "set-fader 5 -3", "rename 6 X", timeout="0.02")
        self.assertEqual(rc, 2)
        self.assertIn("the desk may hold part of it, and x32scene undo puts it back", err)
        self.assertEqual(len(self.runs()), 1)

    def test_stopped_by_hand(self):
        desk = self.desk()

        def stop(_):
            if desk.writes:
                raise KeyboardInterrupt
        with mock.patch("x32scene.orchestrators.live.pull_scene_like") as again:
            rc, _, err = self.on(desk, "live", "set-fader 5 -3", "rename 6 X", waiting=stop)
        self.assertEqual((rc, len(desk.writes), again.called), (130, 1, False))
        self.assertIn("stopped: the desk may hold part of it, and x32scene undo puts it back", err)
        with mock.patch("x32scene.orchestrators.live.read_desk", side_effect=KeyboardInterrupt):
            rc, _, err = self.on(desk, "live", "set-fader 5 -4")
        self.assertEqual((rc, err), (130, "stopped before anything was written\n"))

    def test_a_line_silent_after_it_was_written(self):
        desk = self.desk(mute_after_write=99)
        rc, out, _ = self.on(desk, "live", "set-fader 5 -3", timeout="0.05")
        self.assertEqual(rc, 1)
        self.assertIn("not answered, so not known: /ch/05/mix", out)

    def test_a_line_beside_it_that_is_silent_after_the_write(self):
        desk = self.desk()

        def hush(_):
            if desk.writes:
                desk.muted["/ch/20/eq/1"] = 99
        rc, out, _ = self.on(desk, "live", "set-fader 5 -3", timeout="0.05", waiting=hush)
        self.assertEqual((rc, desk.lines["/ch/05/mix"].split()[2]), (1, "-3.0"), out)
        self.assertIn("not answered, so not known: /ch/20/eq/1", out)


class Json(LiveCase):
    def doc(self, desk, *argv) -> tuple[int, dict]:
        rc, out, _ = self.on(desk, "live", *argv, "--json")
        return rc, json.loads(out)

    def test_what_was_done(self):
        desk = self.desk(MUTED, effects={"/ch/05/mix": {"/ch/09/mix": "/ch/09/mix OFF -9.0 ON +0 OFF -oo"}})
        was = dict(desk.lines)
        rc, doc = self.doc(desk, "set-fader 5 -3", "rename 5 Tom")
        self.assertEqual((rc, doc["ok"], doc["dry_run"]), (0, True, False))
        self.assertEqual([e["edit"] for e in doc["edits"]], ["set-fader 5 -3", "rename 5 Tom"])
        self.assertEqual({c["path"]: c["before"] for c in doc["written"]},
                         {path: was[path] for path in ("/ch/05/config", "/ch/05/mix")})
        self.assertEqual({c["path"]: c["after"] for c in doc["written"]},
                         {path: desk.lines[path] for path in ("/ch/05/config", "/ch/05/mix")})
        self.assertEqual(doc["moved_besides"],
                         [{"path": "/ch/09/mix", "before": was["/ch/09/mix"], "after": desk.lines["/ch/09/mix"]}])
        self.assertEqual(doc["undo"], str(self.runs()[0]["folder"]))

    def test_what_stopped_it(self):
        desk = self.desk(MUTED)
        rc, doc = self.doc(desk, "set-mute 7 off")
        self.assertEqual((rc, doc["ok"], doc["written"], doc["undo"]), (1, False, [], None))
        self.assertEqual(doc["careful"], [{"kind": "opens", "path": "/ch/07/mix", "strip": "/ch/07"}])
        self.assertEqual([c["path"] for c in doc["changes"]], ["/ch/07/mix"])

    def test_what_is_not_held(self):
        desk = self.desk(snap={"/ch/05/mix": "/ch/05/mix ON -20.0 ON +0 OFF -oo"})
        rc, doc = self.doc(desk, "set-fader 5 -3")
        self.assertEqual((rc, doc["ok"], [c["path"] for c in doc["not_held"]]), (1, False, ["/ch/05/mix"]))
        self.assertEqual([Line.parse(doc["not_held"][0][k]).args[1] for k in ("before", "after")], ["-3.0", "-20.0"])


class NotKept(LiveCase):
    def test_a_folder_that_cannot_be_written_does_not_stop_it(self):
        self.kept.write_text("a file")
        desk = self.desk()
        rc, out, err = self.on(desk, "live", "set-fader 5 -3")
        self.assertEqual((rc, len(desk.writes)), (0, 1))
        self.assertTrue(err.startswith("not kept for undo: "), err)
        self.assertNotIn("undo", out)
        self.assertEqual(self.kept.read_text(), "a file")


if __name__ == "__main__":
    unittest.main()
