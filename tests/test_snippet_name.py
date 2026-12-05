"""A snippet name its header cannot carry, a double quote, a line feed or a carriage return,
is refused by every command that writes a snippet, before anything is written."""

import contextlib
import io
import os
import random
import shutil
import tempfile
import unittest
from unittest import mock

from x32scene import Scene
from x32scene.cli import main
from x32scene.services import osc
from x32scene.services.snippet_filter import header_from_names
from x32scene.services.snippets import SnippetHeader, check_name, make_snippet, read_header

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
EXAMPLE = os.path.join(FIX, "example.scn")
EXAMPLE_ALT = os.path.join(FIX, "example-alt.scn")
BAD = ['a"b', '"lead', 'trail"', '""', '"', "a\nb", "a\rb", "a\r\nb", "\n", "\r", 'q"\n']
GOOD = ["plain", "two words", "it's", "tab\there", "x" * 200, " lead", "trail ", "#4.0#",
        "back\\slash", "Ünï", "0"]
MODES = {"delta": (EXAMPLE, EXAMPLE_ALT), "bus": (EXAMPLE, "--bus", "9"),
         "only": (EXAMPLE, "--only", "/ch/01/*"), "edit": (EXAMPLE, "--edit", "set-fader 5 -3"),
         "filter": (EXAMPLE, "--filter", "EQ", "--strips", "ch1")}


def said(name: str) -> str:
    return f"a snippet name cannot hold a double quote or a line break: {name!r}"


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def _refused(name: str) -> bool:
    try:
        check_name(name)
    except ValueError:
        return True
    return False


class LibraryTest(unittest.TestCase):
    def test_a_header_refuses_a_name_it_cannot_carry(self):
        for name in BAD:
            with self.subTest(name=name):
                for build in (lambda n: SnippetHeader(n, 4, 1).line(), check_name,
                              lambda n: header_from_names(n, ["EQ"], ["ch1"]).line(),
                              lambda n: make_snippet(Scene.load(EXAMPLE), Scene.load(EXAMPLE_ALT), n)):
                    with self.assertRaises(ValueError) as cm:
                        build(name)
                    self.assertEqual(str(cm.exception), said(name))

    def test_the_refused_characters_are_the_documented_three(self):
        root = os.path.dirname(os.path.dirname(__file__))
        phrase = "a double quote, a line feed or a carriage return"
        for doc, count in (("CHANGELOG.md", 1), (os.path.join("docs", "cli.md"), 3)):
            with open(os.path.join(root, doc), encoding="utf-8") as fh:
                text = " ".join(fh.read().split())
            with self.subTest(doc=doc):
                self.assertEqual(text.count(phrase), count)
                self.assertNotIn("a double quote or a line break", text)
        wrong = [cp for cp in range(0x110000)
                 if _refused(chr(cp)) != (chr(cp) in '"\n\r')]
        self.assertEqual(wrong, [])
        rng = random.Random(20261204)
        chars = '"\n\r\x0b\x0c\x1c\x85\u2028\u2029\ta é#'
        for _ in range(10000):
            name = "".join(rng.choice(chars) for _ in range(rng.randint(1, 6)))
            refused = any(c in name for c in '"\n\r')
            with self.subTest(name=name):
                if refused:
                    self.assertRaises(ValueError, check_name, name)
                else:
                    check_name(name)

    def test_any_other_name_reads_back(self):
        for name in [*GOOD, ""]:
            with self.subTest(name=name):
                check_name(name)
                line = SnippetHeader(name, 4, 1).line()
                self.assertEqual(read_header(line), SnippetHeader(name, 4, 1))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def refused(self, name: str, *argv: str) -> None:
        before = sorted(os.listdir(self.tmp))
        rc, out, err = run(*argv)
        self.assertEqual((rc, out, err), (1, "", f"x32scene: {said(name)}\n"))
        self.assertEqual(sorted(os.listdir(self.tmp)), before)

    def test_snippet_refuses_the_name_given_or_the_file_s_stem(self):
        for mode, args in MODES.items():
            for name in BAD:
                with self.subTest(mode=mode, name=name):
                    self.refused(name, "snippet", *args, "-o", os.path.join(self.tmp, "out.snp"),
                                 "--name", name)
                    self.refused(name, "snippet", *args, "-o", os.path.join(self.tmp, name + ".snp"))

    def test_a_name_given_wins_over_a_stem_that_would_be_refused(self):
        out = os.path.join(self.tmp, 'a"b.snp')
        self.assertEqual(run("snippet", EXAMPLE, EXAMPLE_ALT, "-o", out, "--name", "fine")[0], 0)
        with open(out, encoding="utf-8", newline="") as fh:
            self.assertEqual(read_header(fh.read()).name, "fine")

    def test_any_other_name_is_written_and_reads_back(self):
        for mode, args in MODES.items():
            for name in GOOD:
                with self.subTest(mode=mode, name=name):
                    for argv, out in ((("--name", name), os.path.join(self.tmp, "out.snp")),
                                      ((), os.path.join(self.tmp, name + ".snp"))):
                        self.assertEqual(run("snippet", *args, "-o", out, "--force", *argv)[0], 0)
                        with open(out, encoding="utf-8", newline="") as fh:
                            self.assertEqual(read_header(fh.read()).name, name)

    def test_band_setup_refuses_before_it_writes_the_scene(self):
        plan = os.path.join(self.tmp, "plan.json")
        with open(plan, "w", encoding="utf-8") as fh:
            fh.write('{"channels": {"1": {"fader": -3.0}}}')
        for name in BAD:
            with self.subTest(name=name):
                self.refused(name, "band-setup", EXAMPLE, plan, "-o", os.path.join(self.tmp, "out.scn"),
                             "--snippet", os.path.join(self.tmp, name + ".snp"))
        rc, _, _ = run("band-setup", EXAMPLE, plan, "-o", os.path.join(self.tmp, "out.scn"),
                       "--snippet", os.path.join(self.tmp, "two words.snp"))
        self.assertEqual(rc, 0)
        with open(os.path.join(self.tmp, "two words.snp"), encoding="utf-8", newline="") as fh:
            self.assertEqual(read_header(fh.read()).name, "two words")

    def test_watch_refuses_before_it_reaches_for_the_desk(self):
        with mock.patch.object(osc, "UdpTransport", side_effect=AssertionError("opened a socket")):
            for name in BAD:
                with self.subTest(name=name):
                    self.refused(name, "watch", EXAMPLE, "--ip", "127.0.0.1",
                                 "--snippet", os.path.join(self.tmp, name + ".snp"))


if __name__ == "__main__":
    unittest.main()
