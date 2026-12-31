"""``live`` and ``undo`` ended by the desk, the link or a Ctrl-C at the reads around their writes, and what
says so: the exit code, the last line and the keys of ``--json``."""

import errno
import json
import os
import unittest
from unittest import mock

from tests.live_case import UndoCase
from x32scene.model import Scene
from x32scene.orchestrators import live
from x32scene.services.osc import OscError

DOWN = OSError(errno.EHOSTUNREACH, "No route to host")
ENDS = ((KeyboardInterrupt(), 130, "stopped", None), (OscError("no reply"), 2, "{} failed: no reply", "no reply"),
        (DOWN, 2, f"{{}} failed: the link to the desk failed ({DOWN})", f"the link to the desk failed ({DOWN})"))
EDIT = "set-fader 5 -3"


class CutShort(UndoCase):
    def cut(self, error: BaseException, nth: int):
        """The ``nth`` whole read of the desk ended by ``error``."""
        real, left = live.pull_whole_scene, [nth]

        def pull(*args, **kw):
            left[0] -= 1
            if not left[0]:
                raise error
            return real(*args, **kw)
        return mock.patch.object(live, "pull_whole_scene", pull)

    def test_before_the_first_write(self):
        for error, code, said, _ in ENDS:
            for argv in (("live", EDIT), ("undo",)):
                desk = self.desk()
                self.edit(desk, "set-fader 6 -3")
                was, writes = dict(desk.lines), list(desk.writes)
                with self.subTest(error=error, argv=argv), self.cut(error, 1):
                    rc, out, err = self.on(desk, *argv)
                    self.assertEqual((rc, out, desk.writes, self.moved(was, desk)), (code, "", writes, {}))
                    self.assertEqual(err, "stopped before anything was written\n" if code == 130
                                     else f"{said.format(argv[0])}; nothing was written\n")

    def test_live_once_it_has_written(self):
        for error, code, said, told in ENDS:
            for form in ([], ["--json"]):
                desk = self.desk()
                was = dict(desk.lines)
                with self.subTest(error=error, form=form):
                    with mock.patch.object(live, "pull_scene_like", side_effect=error):
                        rc, out, err = self.on(desk, "live", EDIT, *form)
                    self.assertEqual((rc, set(self.moved(was, desk))), (code, {"/ch/05/mix"}))
                    self.assertEqual(err, f"{said.format('live')}; the desk may hold part of it, and x32scene undo "
                                          "puts it back\n" if code == 2 else
                                          "stopped: the desk may hold part of it, and x32scene undo puts it back\n")
                    if form:
                        doc = json.loads(out)
                        self.assertEqual((doc["ok"], doc["interrupted"], doc["error"]), (False, code == 130, told))
                    self.assertEqual(self.on(desk, "undo")[0], 0)
                    self.assertEqual(self.moved(was, desk), {})

    def test_undo_once_it_has_written(self):
        for error, code, said, _ in ENDS:
            desk = self.desk()
            self.edit(desk, EDIT)
            with self.subTest(error=error):
                with self.cut(error, 2):
                    rc, _, err = self.on(desk, "undo")
                self.assertEqual((rc, err), (code, f"{said.format('undo') if code == 2 else 'stopped'}"
                                                   f"{';' if code == 2 else ':'} the desk may hold part of it; "
                                                   "run undo again to finish\n"))
                self.assertFalse(self.runs()[0]["undone"])
                self.assertEqual(self.on(desk, "undo")[0], 0)
                self.assertTrue(self.runs()[0]["undone"])

    def test_each_line_is_kept_before_it_is_written(self):
        kept = []

        def meddle(desk, addr, args):
            if addr == "/":
                path = args[0].split()[0]
                kept.append((desk.lines[path], Scene.load(str(self.runs()[0]["folder"] / "before.scn")).get(path).raw))
        desk = self.desk(meddle=meddle)
        self.assertEqual(self.on(desk, "live", EDIT, "rename 6 X")[0], 0)
        self.assertEqual(self.on(desk, "load", self.file("a.scn", "/ch/07/mix ON -9.0 ON +0 OFF -oo"))[0], 0)
        self.assertEqual(len(kept), 3)
        self.assertEqual([on_desk for on_desk, _ in kept], [line for _, line in kept])


class Asked(UndoCase):
    def test_json_of_a_dry_run_and_of_a_fader_the_desk_ignores(self):
        desk = self.desk(safe="ON")
        for edit, flags, code, want in ((EDIT, ["--dry-run"], 0, (True, True, [])), (EDIT, [], 0, (True, False, [])),
                                        ("set-fader /main/st -7", [], 1, (False, False, ["/main/st/mix"]))):
            rc, out, _ = self.on(desk, "live", edit, *flags, "--json")
            doc = json.loads(out)
            self.assertEqual((rc, (doc["ok"], doc["dry_run"], doc["ignored"])), (code, want))

    def test_json_of_what_the_desk_made_of_a_line(self):
        rounded = "/ch/05/eq/2 PEQ 351.6 +3.00 0.9"
        for faults, edit, key, want in (
                ({"snap": {"/ch/05/eq/2": rounded}}, "set-eq 5 2 --gain 3.1", "rounded", [("/ch/05/eq/2", rounded)]),
                ({"mute_after_write": 99}, EDIT, "unanswered", ["/ch/05/mix"])):
            with self.subTest(key=key):
                doc = json.loads(self.on(self.desk(**faults), "live", edit, "--json", timeout="0.05")[1])
                got = [(c["path"], c["after"]) for c in doc[key]] if key == "rounded" else doc[key]
                self.assertEqual((got, doc["not_held"]), (want, []))

    def test_the_timeout_typed(self):
        desk = self.desk()
        for argv in (["live", EDIT], ["undo"]):
            with mock.patch.object(live, "pull_whole_scene", wraps=live.pull_whole_scene) as pull:
                self.assertEqual(self.on(desk, *argv, timeout="0.31")[0], 0)
            self.assertEqual({call.kwargs["timeout"] for call in pull.call_args_list}, {0.31}, argv)

    def test_no_address(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("X32SCENE_IP", None)
            for argv in (["live", EDIT], ["undo"]):
                rc, out, err = self.run_cli(*argv)
                self.assertEqual((rc, out), (1, ""))
                self.assertIn("no console IP", err)

    def test_a_line_the_desk_rounded_is_still_the_runs(self):
        desk = self.desk(snap={"/ch/05/eq/2": "/ch/05/eq/2 PEQ 351.6 +3.00 0.9"})
        was = dict(desk.lines)
        self.edit(desk, "set-eq 5 2 --gain 3.1")
        desk.snap = {}
        self.assertEqual(self.on(desk, "undo")[0], 0)
        self.assertEqual(self.moved(was, desk), {})


if __name__ == "__main__":
    unittest.main()
