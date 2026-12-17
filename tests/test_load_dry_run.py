"""`load --dry-run`: what a load would write, from the desk's answers alone, and the same
list as the first pass of the load."""
import contextlib
import io
import json
import os
import socket
import tempfile
import unittest
from unittest import mock

from tests.load_desk import BASE, GAIN_UP, MIX_DOWN, Desk, edited
from tests.test_load_keep import BASE as KEEP_BASE
from tests.test_load_keep import BUS13, EQ, MIX13, MIX14
from x32scene.cli import main
from x32scene.model import Scene
from x32scene.services import osc as O
from x32scene.services.load import Unloadable, load_scene, plan_load
from x32scene.services.load_keep import Keep

UNLINK = "/config/buslink OFF OFF OFF OFF OFF OFF OFF OFF"


def plan(desk, text, **kw):
    return plan_load(Scene.parse(text), "127.0.0.1", port=desk.port, timeout=0.2, **kw)


class PlanLoadTest(unittest.TestCase):
    def test_names_each_line_with_the_desks_and_the_files_and_sends_no_write(self):
        with Desk() as desk:
            p = plan(desk, edited(ch_01_mix_01=MIX_DOWN, headamp_000=GAIN_UP))
        self.assertEqual([(c.path, c.before, c.after) for c in p.writes],
                         [("/ch/01/mix/01", "/ch/01/mix/01 ON  -3.0 +0 PRE 0", MIX_DOWN),
                          ("/headamp/000", "/headamp/000 +20.0 OFF", GAIN_UP)])
        self.assertEqual((desk.writes, p.unanswered, p.kept), ([], [], []))

    def test_the_paths_are_the_first_pass_of_the_load(self):
        texts = {"plain": edited(KEEP_BASE, ch_01_mix_13=MIX13, ch_01_mix_14=MIX14,
                                 ch_01_eq_1=EQ, bus_13_config=BUS13),
                 "nothing": KEEP_BASE,
                 "ghost": edited(KEEP_BASE, ch_01_eq_1=EQ, extra='/ch/33/config "Ghost" 1 YE 33')}
        keeps = {"none": None, "bus": Keep(buses=[13]), "glob": Keep(globs=["/ch/01/eq/*"]),
                 "both": Keep(buses=[14], globs=["/ch/01/eq/*"])}
        sizes = set()
        for name, text in texts.items():
            for how, keep in keeps.items():
                with self.subTest(text=name, keep=how):
                    with Desk(KEEP_BASE, lacks=["/ch/33/config"]) as desk:
                        p = plan(desk, text, keep=keep)
                        self.assertEqual(desk.writes, [])
                        r = load_scene(Scene.parse(text), "127.0.0.1", port=desk.port, timeout=0.2,
                                       sleep=lambda s: None, keep=keep)
                    paths = [c.path for c in p.writes]
                    self.assertEqual(paths, r.passes[0] if r.passes else [])
                    self.assertEqual(p.kept, r.kept)
                    sizes.add(len(paths))
        self.assertEqual(sizes, {0, 1, 2, 3, 4})

    def test_a_path_the_desk_does_not_answer_is_listed_and_named(self):
        ghost = '/ch/33/config "Ghost" 1 YE 33'
        with Desk(lacks=["/ch/33/config"]) as desk:
            p = plan(desk, edited(extra=ghost))
        self.assertEqual([(c.path, c.before, c.after) for c in p.writes],
                         [("/ch/33/config", None, ghost)])
        self.assertEqual(p.unanswered, ["/ch/33/config"])

    def test_head_amps_and_unmutes_are_told_apart_from_the_rest(self):
        base = edited(ch_01_mix="/ch/01/mix OFF   -6.0 ON +0 OFF   -oo",
                      a="/bus/02/mix ON   0.0 OFF +0 OFF   -oo", b="/main/st/mix OFF   0.0 +0",
                      c="/ch/05/mix/on OFF", d="/auxin/03/mix OFF   -oo ON +0 OFF   -oo")
        text = edited(base, ch_01_mix="/ch/01/mix ON   -6.0 ON +0 OFF   -oo",
                      ch_01_mix_01="/ch/01/mix/01 OFF  -3.0 +0 PRE 0",
                      bus_02_mix="/bus/02/mix OFF   0.0 OFF +0 OFF   -oo",
                      main_st_mix="/main/st/mix ON   0.0 +0", ch_05_mix_on="/ch/05/mix/on ON",
                      auxin_03_mix="/auxin/03/mix OFF   -9.0 ON +0 OFF   -oo",
                      headamp_000="/headamp/000 +20.0 ON")
        with Desk(base) as desk:
            p = plan(desk, text)
        self.assertEqual(p.unmutes, ["/ch/01", "/main/st", "/ch/05"])
        self.assertEqual([c.path for c in p.head_amps], ["/headamp/000"])
        self.assertEqual(len(p.writes), 7)

    def test_a_strip_of_every_kind_is_an_unmute_only_off_to_on(self):
        strips = ["/ch/32", "/auxin/08", "/fxrtn/07", "/bus/16", "/mtx/06", "/main/st", "/main/m"]
        for was, now, unmuted in (("/mix OFF -6.0", "/mix ON -6.0", True),
                                  ("/mix ON -6.0", "/mix OFF -6.0", False),
                                  ("/mix ON -6.0", "/mix ON -9.0", False),
                                  ("/mix/on OFF", "/mix/on ON", True),
                                  ("/mix/on ON", "/mix/on OFF", False)):
            desk_text, text = (BASE + "".join(f"{s}{tail}\n" for s in strips) for tail in (was, now))
            with self.subTest(was=was, now=now), Desk(desk_text) as desk:
                p = plan(desk, text)
                self.assertEqual((len(p.writes), p.unmutes), (7, strips if unmuted else []))

    def test_a_send_switched_on_is_no_unmute(self):
        with Desk(edited(ch_01_mix_01="/ch/01/mix/01 OFF  -3.0 +0 PRE 0")) as desk:
            p = plan(desk, BASE)
        self.assertEqual(([c.path for c in p.writes], p.unmutes), (["/ch/01/mix/01"], []))

    def test_refuses_what_the_load_refuses(self):
        relink = edited(KEEP_BASE, config_buslink=UNLINK)
        for text, keep, said in (("/ch/01/mix/01 ON -9.0 +0 PRE 0\n", None, "no header"),
                                 (KEEP_BASE, Keep(globs=["/ch/09/*"]), "matches no line"),
                                 (relink, Keep(buses=[13]), "bus 13/14 link")):
            with self.subTest(said=said), Desk(KEEP_BASE) as desk:
                with self.assertRaises(Unloadable) as cm:
                    plan(desk, text, keep=keep)
                self.assertIn(said, str(cm.exception))
                with self.assertRaises(Unloadable) as loading:
                    load_scene(Scene.parse(text), "127.0.0.1", port=desk.port, timeout=0.2,
                               sleep=lambda s: None, keep=keep)
                self.assertEqual(str(loading.exception), str(cm.exception))


class DryRunCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def file(self, text, name="a.scn"):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def dry_run(self, desk, path, *argv):
        out, err = io.StringIO(), io.StringIO()
        with desk, mock.patch.object(O, "X32_PORT", desk.port), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(["load", path, "--ip", "127.0.0.1", "--timeout", "0.2", "--dry-run", *argv])
        self.assertEqual(desk.writes, [])
        return rc, out.getvalue(), err.getvalue()

    def test_prints_head_amps_and_unmutes_first_then_the_lines_by_strip(self):
        desk = Desk(edited(ch_01_mix="/ch/01/mix OFF   -6.0 ON +0 OFF   -oo"))
        path = self.file(edited(ch_01_mix_01=MIX_DOWN, headamp_000="/headamp/000 +25.0 ON"))
        rc, out, err = self.dry_run(desk, path)
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.splitlines(), [
            "head amp: /headamp/000 gain +20.0 -> +25.0, phantom OFF -> ON",
            'unmutes: ch 01 "Kick"',
            "a load of a.scn would write 3 line(s):",
            'ch 01 "Kick"',
            "  mix                on OFF -> ON",
            "  send -> bus 01     level -3.0 -> -9.0",
            "headamp",
            "  headamp 000        gain +20.0 -> +25.0, phantom OFF -> ON",
            "dry run: nothing written"])

    def test_a_head_amp_the_desk_does_not_answer_shows_the_files_values(self):
        path = self.file(edited(headamp_000=GAIN_UP))
        rc, out, err = self.dry_run(Desk(mute_first_read=["/headamp/000"]), path)
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.splitlines()[0],
                         "head amp: /headamp/000 not answered -> +25.0 OFF")

    def test_a_line_the_desk_does_not_answer_shows_the_files_values(self):
        base = BASE + '/ch/02/config "Two Words" 1 YE 2\n/ch/02/mix OFF   -6.0\n/dca/1 ON   0.0\n'
        desk = Desk(edited(base, ch_02_mix="/ch/02/mix ON   -6.0"),
                    mute_first_read=["/ch/01/mix", "/ch/02/config", "/dca/1", "/headamp/000"])
        rc, out, err = self.dry_run(desk, self.file(base))
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.splitlines(), [
            "head amp: /headamp/000 not answered -> +20.0 OFF",
            "a load of a.scn would write 5 line(s):",
            'ch 01 "Kick"',
            "  mix                not answered -> ON -6.0 ON +0 OFF -oo",
            'ch 02 "Two Words"',
            '  config             not answered -> "Two Words" 1 YE 2',
            "  mix                on ON -> OFF",
            "dca 1",
            "  level              not answered -> ON 0.0",
            "headamp",
            "  headamp 000        not answered -> +20.0 OFF",
            "4 path(s) the desk did not answer, which a load would write without knowing what they "
            "hold: /ch/01/mix, /headamp/000, /ch/02/config, /dca/1",
            "dry run: nothing written"])

    def test_nothing_to_write_says_so_and_exits_0(self):
        rc, out, err = self.dry_run(Desk(), self.file(BASE))
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.splitlines(), ["the desk already holds a.scn: a load would write nothing",
                                            "dry run: nothing written"])

    def test_kept_lines_and_unanswered_paths_are_named(self):
        path = self.file(edited(KEEP_BASE, ch_01_mix_13=MIX13, extra='/ch/33/config "Ghost" 1 YE 33'))
        rc, out, _ = self.dry_run(Desk(KEEP_BASE, lacks=["/ch/33/config"],
                                       mute_first_read=["/bus/13/mix"]), path,
                                  "--keep-bus", "13")
        self.assertEqual(rc, 0)
        self.assertIn("kept as the desk holds them: bus 13/14 (6 line(s))", out)
        self.assertIn("a load of a.scn outside the kept lines would write 1 line(s):", out)
        self.assertIn("1 path(s) the desk did not answer, which a load would write without "
                      "knowing what they hold: /ch/33/config", out)
        self.assertIn("1 kept path(s) the desk did not answer: /bus/13/mix", out)
        self.assertNotIn("/ch/01/mix/13", out)

    def test_json_carries_the_same(self):
        base = edited(KEEP_BASE, headamp="/headamp/000 +20.0 OFF", mix="/ch/01/mix OFF   -6.0")
        path = self.file(edited(base, headamp_000=GAIN_UP, ch_01_mix="/ch/01/mix ON   -6.0"))
        rc, out, err = self.dry_run(Desk(base), path, "--json", "--keep", "/ch/01/eq/*")
        self.assertEqual(rc, 0, err)
        doc = json.loads(out)
        self.assertEqual({k: doc[k] for k in ("file", "dry_run", "unmutes", "unanswered", "kept")},
                         {"file": path, "dry_run": True, "unmutes": ["/ch/01"], "unanswered": [],
                          "kept": [{"what": "/ch/01/eq/*", "paths": ["/ch/01/eq/1"]}]})
        self.assertEqual([c["path"] for c in doc["writes"]], ["/headamp/000", "/ch/01/mix"])
        self.assertEqual(doc["head_amps"], [{"path": "/headamp/000", "after": GAIN_UP,
                                             "before": "/headamp/000 +20.0 OFF"}])

    def test_a_desk_that_does_not_answer_exits_2(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:
            silent.bind(("127.0.0.1", 0))
            err = io.StringIO()
            with mock.patch.object(O, "X32_PORT", silent.getsockname()[1]), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = main(["load", self.file(BASE), "--ip", "127.0.0.1", "--timeout", "0.1",
                           "--dry-run"])
        self.assertEqual(rc, 2)
        self.assertIn("nothing was written", err.getvalue())

    def test_a_file_load_refuses_is_refused(self):
        rc, out, err = self.dry_run(Desk(), self.file("/ch/01/mix/01 ON -9.0 +0 PRE 0\n"))
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("load takes a scene or a snippet", err)


if __name__ == "__main__":
    unittest.main()
