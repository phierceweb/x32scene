"""`set-user-in`: one user-in slot pointed at an input source, in the library, as a command
and as a snippet --edit.

Fixture facts the cases lean on: example.scn's IN bank is UIN1-8 UIN9-16 A1-8 UIN25-32, its
user-in slots 1-16 hold Local 1-16 and slot 30 holds Card 32.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.routing import channel_sources
from x32scene.services.routing_userpatch import set_user_in
from x32scene.services.snippets import read_header

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
PATH = "/config/userrout/in"


def with_line(raw):
    """example.scn with its user-in line replaced by ``raw``, or left out for None."""
    with open(EXAMPLE, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    i = next(i for i, ln in enumerate(lines) if ln.startswith(PATH + " "))
    lines[i:i + 1] = [] if raw is None else [raw]
    return "\n".join(lines)


def user_in_tokens():
    return Scene.load(EXAMPLE).get(PATH).args


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class SetUserInTest(unittest.TestCase):
    def test_writes_one_token_and_returns_the_words_before_and_after(self):
        cases = {"aes50-b 7": ("87", "AES50-B input 7"), "local 20": ("20", "Local input 20"),
                 "Aux In 3": ("163", "Aux In 3"), "off": ("0", "OFF"), 168: ("168", "Talkback Ext")}
        for source, (token, words) in cases.items():
            with self.subTest(source=source):
                before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
                self.assertEqual(set_user_in(sc, 12, source), ("Local input 12", words))
                changed = [(a.path, i, y) for a, b in zip(before.lines, sc.lines, strict=True)
                           for i, (x, y) in enumerate(zip(a.args, b.args, strict=True)) if x != y]
                self.assertEqual(changed, [(PATH, 11, token)])

    def test_the_first_and_the_last_slot_are_written(self):
        for slot in (1, 32):
            with self.subTest(slot=slot):
                want, sc = user_in_tokens(), Scene.load(EXAMPLE)
                want[slot - 1] = "87"
                self.assertEqual(set_user_in(sc, slot, "aes50-b 7")[1], "AES50-B input 7")
                self.assertEqual(sc.get(PATH).args, want)

    def test_a_channel_on_the_slot_reads_the_new_source(self):
        sc = Scene.load(EXAMPLE)
        set_user_in(sc, 3, "aes50-b 7")
        self.assertEqual({c.ch: c.source for c in channel_sources(sc)}[3], "AES50-B input 7")

    def test_the_source_already_there_leaves_the_line_alone(self):
        spaced = PATH + "  " + "  ".join(user_in_tokens())
        sc = Scene.parse(with_line(spaced))
        self.assertEqual(set_user_in(sc, 12, "local 12"), ("Local input 12", "Local input 12"))
        self.assertEqual(sc.get(PATH).raw, spaced)

    def refused(self, text, slot, source, error, said):
        sc = Scene.parse(text)
        with self.assertRaises(error) as cm:
            set_user_in(sc, slot, source)
        self.assertIn(said, str(cm.exception))
        self.assertEqual(sc.dump(), text)

    def test_each_refusal_leaves_the_scene_as_it_was(self):
        whole, toks = with_line(PATH + " " + " ".join(user_in_tokens())), user_in_tokens()
        for slot in (0, 33, -1, True, "5", 2.0):
            with self.subTest(slot=slot):
                self.refused(whole, slot, "local 1", ValueError, "user-in slot must be 1-32")
        for source, said in (("bus 4", "unknown input kind"), ("local 33", "local inputs run 1-32"),
                             (169, "must be 0-168"), (True, "a name or a number")):
            with self.subTest(source=source):
                self.refused(whole, 5, source, ValueError, said)
        self.refused(with_line(None), 5, "local 1", KeyError, f"no {PATH}")
        self.refused(with_line(" ".join([PATH, *toks[:8]])), 9, "local 1", IndexError,
                     f"{PATH} has 8 value(s)")

    def test_a_present_value_that_is_no_number_is_named(self):
        for slot in (5, 9):
            toks = user_in_tokens()
            toks[slot - 1] = "x"
            with self.subTest(slot=slot):
                self.refused(with_line(" ".join([PATH, *toks])), 5, "local 1", ValueError,
                             f"{PATH} slot {slot} holds 'x', not a number")


class SetUserInCliTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.out = d.name, os.path.join(d.name, "out.scn")

    def test_prints_old_and_new_and_inputs_reads_it(self):
        code, text, err = run("set-user-in", EXAMPLE, "30", "aes50-b 41", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(text.splitlines(), [
            "user-in slot 30: USB Card (DAW) 32 -> AES50-B input 41",
            '  user-in slot 30 feeds ch 30 "Click"', f"wrote {self.out}",
            "LOAD-TEST on the console before a gig."])
        code, text, _ = run("inputs", self.out)
        self.assertRegex(text, r"(?m)^.*\b30\b.*AES50-B input 41")

    def test_a_slot_nothing_reads_says_so(self):
        code, text, err = run("set-user-in", EXAMPLE, "17", "local 1", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(text.splitlines()[1], "  user-in slot 17 feeds nothing")

    def test_the_written_file_changes_one_slot(self):
        code, _, err = run("set-user-in", EXAMPLE, "30", "aes50-b 41", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        with open(EXAMPLE, encoding="utf-8") as a, open(self.out, encoding="utf-8") as b:
            old, new = a.read().split("\n"), b.read().split("\n")
        self.assertEqual(len(old), len(new))
        moved = [(x, y) for x, y in zip(old, new, strict=True) if x != y]
        self.assertEqual(len(moved), 1)
        was, now = (line.split(" ") for line in moved[0])
        self.assertEqual(was[0], PATH)
        self.assertEqual([i for i, (x, y) in enumerate(zip(was, now, strict=True)) if x != y], [30])
        self.assertEqual(now[30], "121")

    def test_refusals_write_nothing(self):
        short = os.path.join(self.dir, "short.scn")
        with open(short, "w", encoding="utf-8") as fh:
            fh.write(with_line(PATH + " 1 2 3"))
        for argv, code, said in (([EXAMPLE, "33", "local 1"], 1, "user-in slot must be 1-32"),
                                 ([EXAMPLE, "3", "bus 4"], 1, "unknown input kind"),
                                 ([short, "4", "local 1"], 1, "has 3 value(s)"),
                                 ([EXAMPLE, "three", "local 1"], 2, "invalid int value")):
            with self.subTest(argv=argv[1:]):
                got, text, err = run("set-user-in", *argv, "-o", self.out)
                self.assertEqual((got, text), (code, ""))
                self.assertIn(said, err)
                self.assertFalse(os.path.exists(self.out))
        code, _, err = run("set-user-in", EXAMPLE, "3", "local 1", "-o", EXAMPLE)
        self.assertEqual(code, 1, err)

    def test_snippet_edit_names_the_readers(self):
        snp = os.path.join(self.dir, "patch.snp")
        code, text, err = run("snippet", EXAMPLE, "-o", snp, "--edit", "set-user-in 30 'card 9'")
        self.assertEqual((code, err), (0, ""))
        self.assertIn('  user-in slot 30 feeds ch 30 "Click"', text.splitlines())

    def test_snippet_edit_carries_exactly_the_user_in_line(self):
        snp = os.path.join(self.dir, "patch.snp")
        code, text, err = run("snippet", EXAMPLE, "-o", snp, "--edit", "set-user-in 30 'card 9'")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("user-in slot 30: USB Card (DAW) 32 -> USB Card (DAW) 9", text)
        with open(snp, encoding="utf-8") as fh:
            snip = fh.read()
        self.assertEqual(read_header(snip).describe()["filters"], ["User In"])
        want = user_in_tokens()
        want[29] = "137"
        self.assertEqual([ln for ln in snip.split("\n")[1:] if ln], [" ".join([PATH, *want])])


if __name__ == "__main__":
    unittest.main()
