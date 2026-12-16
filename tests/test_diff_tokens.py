"""``diff`` compares a line's tokens: spacing alone is no change, a token's spelling is."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from tests.test_watch import REF_TEXT, ScriptedDesk, run
from x32scene import Scene
from x32scene._views_band import band_setup_lines
from x32scene.cli import main
from x32scene.orchestrators.band_swap import verify
from x32scene.services import osc_pull
from x32scene.services.diff import Change, diff
from x32scene.services.snippets import make_snippet

SCENE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
PADDED = "/ch/01/mix ON   0.0 ON +0 OFF   -oo"


def _diff(before, after):
    return diff(Scene.parse(before + "\n"), Scene.parse(after + "\n"))


class TokenDiffTest(unittest.TestCase):
    def test_spacing_alone_is_no_change(self):
        for after in ("/ch/01/mix ON 0.0 ON +0 OFF -oo", PADDED + "  ", " " + PADDED,
                      "/ch/01/mix    ON 0.0  ON +0 OFF -oo"):
            with self.subTest(after=after):
                self.assertEqual(_diff(PADDED, after), [])
                self.assertEqual(_diff(after, PADDED), [])

    def test_a_tokens_spelling_is_a_change_carrying_both_raw_lines(self):
        for before, after in (('/ch/01/config "A" 1', "/ch/01/config A 1"),
                              ('/ch/01/config "A  B" 1', '/ch/01/config "A B" 1'),
                              ("/ch/01/mix ON   0.0", "/ch/01/mix ON 0"),
                              ("/ch/01/mix ON   0.0", "/ch/01/mix on 0.0"),
                              ("/ch/01/mix ON   0.0", "/ch/01/mix ON"),
                              ("/ch/01/mix ON   0.0", "/ch/01/mix")):
            with self.subTest(before=before, after=after):
                self.assertEqual(_diff(before, after),
                                 [Change(before.split(" ")[0], before, after)])

    def test_a_path_on_one_side_is_added_or_removed_even_with_no_values(self):
        self.assertEqual(_diff("", "/a"), [Change("/a", None, "/a")])
        self.assertEqual(_diff("/a", ""), [Change("/a", "/a", None)])

    def test_raw_assigned_past_the_model_is_still_seen(self):
        a, b = Scene.parse(PADDED + "\n"), Scene.parse(PADDED + "\n")
        b.lines[0].raw = "/ch/01/mix OFF   0.0 ON +0 OFF   -oo"
        self.assertEqual([c.path for c in diff(a, b)], ["/ch/01/mix"])


class SpacingOnlyCallerTest(unittest.TestCase):
    """Each command that prints or writes a diff, on two files one of which is respaced."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.respaced = os.path.join(self.dir, "respaced.scn")
        self.scene = sc = Scene.load(SCENE)
        self.paths = [ln.path for ln in sc.lines[1:] if ln.raw != " ".join([ln.path, *ln.args])]
        for path in self.paths:
            sc.get(path).rebuild()
        sc.save(self.respaced)

    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_diff(self):
        self.assertGreater(len(self.paths), 900)
        for flags in ((), ("--by-strip",)):
            with self.subTest(flags=flags):
                self.assertEqual(self._run("diff", SCENE, self.respaced, *flags),
                                 (0, "0 changed path(s):\n", ""))
        rc, out, _ = self._run("diff", SCENE, self.respaced, "--json")
        self.assertEqual((rc, json.loads(out)["changes"]), (0, []))

    def test_an_edit_and_its_reverse_leave_no_difference(self):
        one, two = os.path.join(self.dir, "1.scn"), os.path.join(self.dir, "2.scn")
        level = Scene.load(SCENE).get("/ch/01/mix").args[1]
        self.assertEqual(self._run("set-fader", SCENE, "1", "-33", "-o", one)[0], 0)
        self.assertEqual(self._run("set-fader", one, "1", level, "-o", two)[0], 0)
        self.assertIn("\n  /ch/01/mix\n", self._run("diff", SCENE, one)[1])
        self.assertEqual(self._run("diff", SCENE, two)[1], "0 changed path(s):\n")

    def test_live_diff(self):
        with mock.patch.object(osc_pull, "pull_scene_like", return_value=(self.scene, [])):
            argv = ["live-diff", SCENE, "--ip", "127.0.0.1"]
            self.assertEqual(self._run(*argv), (0, "0 changed path(s):\n", ""))
            rc, out, _ = self._run(*argv, "--json")
        self.assertEqual((rc, json.loads(out)), (0, {"changes": [], "unanswered": []}))

    def test_a_band_plans_changed_list_and_its_check_against_the_plan(self):
        rep = verify(Scene.load(SCENE), self.scene, {})
        self.assertEqual((rep["changed"], rep["unexpected"]), ([], []))

    def test_a_band_plans_listing_by_strip(self):
        template, plain = Scene.load(SCENE), Scene.load(SCENE)
        said = []
        for edited in (plain, self.scene):
            edited.get("/ch/01/mix").set_arg(1, "-33.0")
            rep = {"lines_changed": 1, **verify(template, edited, {})}
            said.append(band_setup_lines(template, edited, rep, "out.scn"))
        self.assertIn("over 1 path(s)", said[0][0])
        self.assertEqual(said[1], said[0])

    def test_a_built_snippet(self):
        snip = make_snippet(Scene.load(SCENE), self.scene, "Same")
        self.assertEqual((len(snip.scene.lines), snip.skipped), (1, []))

    def test_a_watchs_net_change(self):
        desk = ScriptedDesk()
        before = Scene.parse(REF_TEXT).get("/ch/01/mix").raw
        desk.push(1.0, "/ch/01/mix/fader", [0.5], "/ch/01/mix ON -4.8 ON +0 OFF -oo")
        w, events = run(desk)
        self.assertEqual([e.before for e in events], [before])
        s = w.summary()
        self.assertEqual((s.net, s.transient, s.unanswered), ([], 1, []))


if __name__ == "__main__":
    unittest.main()
