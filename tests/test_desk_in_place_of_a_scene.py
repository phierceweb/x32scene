"""``--desk`` on the read-outs, and ``pull`` with no reference: the running desk where a file goes."""

import contextlib
import io
import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.load_desk import ASKS, Desk
from x32scene import cli
from x32scene._parsers import _build_parser
from x32scene.model import Scene
from x32scene.services import osc as O
from x32scene.services.osc_pull import blank_scene
from x32scene.tables_lines import SCENE_PATHS

FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE = str(FIXTURES / "example.scn")
READ_OUTS = ("info", "buses", "explain", "ports", "console", "inputs", "record-map", "fx", "dca",
             "iem", "report", "iem-matrix", "preflight")
# what each takes besides its scene
WORDS = {"iem": ["5"], "iem-matrix": ["--all"], "ports": ["--bank", "all"],
         "preflight": ["--config", "config/example-preflight.json"]}


def run_cli(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = cli.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


class DeskReads(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        env = {k: v for k, v in os.environ.items() if not k.startswith("X32SCENE_")}
        patched = mock.patch.dict(os.environ, env, clear=True)
        patched.start()
        self.addCleanup(patched.stop)

    @contextlib.contextmanager
    def desk(self, **kw):
        with (Desk(Path(EXAMPLE).read_text(), **kw) as desk,
              mock.patch.object(O, "X32_PORT", desk.port)):
            yield desk

    def on_desk(self, cmd: str, *words: str) -> tuple[int, str, str]:
        return run_cli(cmd, "--desk", "--ip", "127.0.0.1", "--timeout", "0.2", *words)


class EveryReadOut(DeskReads):
    def test_the_desk_reads_as_a_pull_of_it_does(self):
        with self.desk() as desk:
            pulled = str(self.dir / "desk.scn")
            self.assertEqual(run_cli("pull", "-o", pulled, "--ip", "127.0.0.1")[0], 0)
            for cmd in READ_OUTS:
                forms = [[]] if cmd == "report" else [[], ["--json"]]
                for form in forms:
                    with self.subTest(cmd=cmd, form=form):
                        words = [*WORDS.get(cmd, []), *form]
                        from_file = run_cli(cmd, pulled, *words)
                        self.assertTrue(from_file[1])
                        self.assertEqual(self.on_desk(cmd, *words), from_file)
        self.assertEqual(desk.writes, [])

    def test_a_desk_that_answers_nothing(self):
        silent = Desk("")
        with silent, mock.patch.object(O, "X32_PORT", silent.port):
            for cmd in READ_OUTS:
                with self.subTest(cmd=cmd):
                    rc, out, err = run_cli(cmd, "--desk", "--ip", "127.0.0.1", "--timeout", "0.02",
                                           *WORDS.get(cmd, []))
                    self.assertEqual((rc, out), (2, ""))
                    self.assertTrue(err.startswith(f"x32scene: {cmd} failed: no reply from"), err)

    def test_a_line_the_desk_never_gives_stops_the_command(self):
        with self.desk(lacks=()) as desk:
            del desk.lines["/ch/07/eq/2"]
            rc, out, err = self.on_desk("inputs")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("x32scene: inputs failed: ", err)
        self.assertIn("ch/07/eq/2", err)

    def test_a_line_lost_once_is_asked_again(self):
        with self.desk(mute_first_read=["/ch/07/eq/2", "/headamp/127"]):
            rc, out, err = self.on_desk("inputs")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out, run_cli("inputs", EXAMPLE)[1])
        self.assertEqual(ASKS, 3)

    def test_the_timeout_typed(self):
        with mock.patch("x32scene._cli_desk_scene.pull_whole_scene", return_value=Scene.load(EXAMPLE)) as pull:
            for cmd in READ_OUTS:
                self.on_desk(cmd, *WORDS.get(cmd, []))
        self.assertEqual([call.kwargs["timeout"] for call in pull.call_args_list], [0.2] * len(READ_OUTS))

    def test_no_address(self):
        for cmd in READ_OUTS:
            with self.subTest(cmd=cmd):
                rc, out, err = run_cli(cmd, "--desk", *WORDS.get(cmd, []))
                self.assertEqual((rc, out), (1, ""))
                self.assertIn("no console IP", err)

    def test_a_send_that_cannot_leave_is_a_desk_that_does_not_answer(self):
        with mock.patch("x32scene._cli_desk_scene.pull_whole_scene",
                        side_effect=OSError(65, "No route to host")):
            rc, out, err = self.on_desk("fx")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("x32scene: fx failed: the link to the desk failed", err)


class Regenerate(DeskReads):
    def test_a_config_written_from_the_desk_says_so(self):
        out = self.dir / "rig.json"
        with self.desk():
            rc, said, err = self.on_desk("preflight", "--regenerate", str(out))
        self.assertEqual((rc, err), (0, ""))
        self.assertIn(f"wrote {out} from desk: ", said)
        other = self.dir / "file.json"
        self.assertEqual(run_cli("preflight", EXAMPLE, "--regenerate", str(other))[0], 0)
        self.assertEqual(json.loads(out.read_text().replace("desk on ", "example.scn on ")),
                         json.loads(other.read_text()))

    def test_nothing_is_written_over_a_file_or_from_part_of_a_desk(self):
        out = self.dir / "rig.json"
        out.write_text("mine")
        with self.desk() as desk:
            rc, _, err = self.on_desk("preflight", "--regenerate", str(out))
            self.assertEqual((rc, out.read_text()), (1, "mine"))
            self.assertIn("--force", err)
            del desk.lines["/ch/07/eq/2"]
            new = self.dir / "new.json"
            self.assertEqual(self.on_desk("preflight", "--regenerate", str(new))[0], 2)
            self.assertFalse(new.exists())


class PullWithNoReference(DeskReads):
    def test_the_whole_desk_under_the_name_of_the_file(self):
        out = self.dir / "Friday late.scn"
        with self.desk():
            rc, said, err = run_cli("pull", "-o", str(out), "--ip", "127.0.0.1")
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("pulled 2118 line(s)", said)
        got, want = Scene.parse(out.read_text()), Scene.parse(Path(EXAMPLE).read_text())
        self.assertEqual([ln.raw for ln in got.lines[1:]], [ln.raw for ln in want.lines[1:]])
        self.assertEqual(got.lines[0].args, ['"Friday late"', '""', "%000000000", "1"])
        self.assertEqual(len(got.lines[0].raw), len(want.lines[0].raw))

    def test_part_of_a_desk_is_written_and_said(self):
        out = self.dir / "now.scn"
        with self.desk() as desk:
            del desk.lines["/ch/07/eq/2"]
            rc, _, err = run_cli("pull", "-o", str(out), "--ip", "127.0.0.1", "--timeout", "0.1")
        self.assertEqual(rc, 0)
        self.assertIn("unanswered paths (1): ch/07/eq/2", err)
        self.assertEqual(len(Scene.parse(out.read_text()).lines), 2117)

    def test_a_file_is_not_written_over(self):
        out = self.dir / "now.scn"
        out.write_text("mine")
        with self.desk() as desk:
            rc, _, err = run_cli("pull", "-o", str(out), "--ip", "127.0.0.1")
        self.assertEqual((rc, out.read_text(), desk.writes), (1, "mine", []))
        self.assertIn("--force", err)


class TheLines(unittest.TestCase):
    def assert_same(self, path: Path):
        lines = Scene.parse(path.read_text(encoding="utf-8")).lines
        self.assertEqual(tuple(ln.path for ln in lines if ln.path.startswith("/")), SCENE_PATHS)

    def test_the_fixtures_hold_them_in_order(self):
        self.assertEqual(len(set(SCENE_PATHS)), 2117)
        for name in ("example.scn", "example-alt.scn"):
            with self.subTest(name=name):
                self.assert_same(FIXTURES / name)

    @unittest.skipUnless(os.environ.get("X32SCENE_CORPUS"), "X32SCENE_CORPUS not set")
    def test_every_scene_of_the_library_does(self):
        found = sorted(Path(os.environ["X32SCENE_CORPUS"]).expanduser().rglob("*.scn"))
        self.assertTrue(found)
        for path in found:
            if not path.name.startswith("._"):
                with self.subTest(scene=path.name):
                    self.assert_same(path)

    def test_a_blank_scene_round_trips(self):
        blank = blank_scene("now")
        self.assertEqual(Scene.parse(blank.dump()).dump(), blank.dump())
        with self.assertRaises(ValueError):
            blank_scene('no"w')


class TheWords(unittest.TestCase):
    """Generated command lines: with ``--desk`` in place of the file, the same words mean the same."""

    OPTIONS = {
        "ports": [["--bank", "aux"], ["--config", "c.json"], ["--stage", "s.json"], ["--console", "X32"]],
        "report": [["--config", "c.json"], ["--stage", "s.json"], ["--console", "X32"]],
        "iem-matrix": [["--buses", "1,3"], ["--all"], ["--compare", "b.scn"]],
        "preflight": [["--config", "c.json"], ["--stage", "s.json"], ["--console", "X32"],
                      ["--regenerate", "o.json"], ["--force"]],
    }

    def parse(self, argv, *, refused=False):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            if refused:
                with self.assertRaises(SystemExit) as stop:
                    cli._parse(argv)
                self.assertEqual(stop.exception.code, 2)
                return err.getvalue()
            return {name: value for name, value in vars(cli._parse(argv)).items() if name != "words"}

    def test_generated(self):
        rnd = random.Random(22)
        for n in range(150):
            cmd = rnd.choice(READ_OUTS)
            pool = [*self.OPTIONS.get(cmd, []), *([["--json"]] if cmd != "report" else [])]
            groups = rnd.sample(pool, rnd.randint(0, len(pool)))
            bus = [["5"]] if cmd == "iem" else []
            words = [*bus, *groups]
            rnd.shuffle(words)
            desk = [rnd.choice(["--desk", "--des", "--d"])]
            link = [["--ip", "192.0.2.1"], ["--timeout", "2"]]
            link = rnd.sample(link, rnd.randint(0, 2))
            with self.subTest(n=n, cmd=cmd, words=words):
                spot = rnd.randint(0, words.index(["5"]) if bus else len(words))
                flat = [w for g in [*words[:spot], ["gig.scn"], *words[spot:]] for w in g]
                of_file = self.parse([cmd, *flat])
                self.assertEqual((of_file.pop("scene"), of_file.pop("desk")), ("gig.scn", False))

                mixed = [*words, desk, *link]
                rnd.shuffle(mixed)
                of_desk = self.parse([cmd, *(w for g in mixed for w in g)])
                self.assertEqual((of_desk.pop("scene"), of_desk.pop("desk")), (None, True))
                for flag, dest, value in (("--ip", "ip", "192.0.2.1"), ("--timeout", "timeout", 2.0)):
                    if any(g[0] == flag for g in link):
                        self.assertEqual(of_desk.pop(dest), value)
                        of_file.pop(dest)
                self.assertEqual(of_desk, of_file)

                # the words of the desk without it, and a file as well as the desk
                if link:
                    self.assertIn(link[0][0], self.parse([cmd, *flat, *link[0]], refused=True))
                self.assertIn("unrecognized arguments",
                              self.parse([cmd, *(["5"] if bus else []), *desk, "gig.scn"], refused=True))

    def test_a_scene_is_still_required(self):
        for cmd in READ_OUTS:
            with self.subTest(cmd=cmd):
                self.assertIn("required: scene", self.parse([cmd], refused=True))

    def test_a_file_named_like_the_flag(self):
        self.assertEqual(self.parse(["info", "--", "--desk"])["scene"], "--desk")

    def test_no_other_command_takes_desk(self):
        subs = _build_parser(None)._subparsers._group_actions[0].choices
        self.assertEqual({name for name, s in subs.items() if "--desk" in s._option_string_actions},
                         set(READ_OUTS))


if __name__ == "__main__":
    unittest.main()
