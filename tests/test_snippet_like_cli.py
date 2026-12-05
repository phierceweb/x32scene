"""snippet --like: the slice the filter in another snippet's header recalls, written from
one scene; a file that holds no filter, or a filter that selects nothing, writes no file."""

import contextlib
import io
import os
import shutil
import tempfile
import unittest

from x32scene.cli import main
from x32scene.services.snippets import SnippetHeader, read_header

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
EXAMPLE = os.path.join(FIXTURES, "example.scn")
EXAMPLE_ALT = os.path.join(FIXTURES, "example-alt.scn")
TYPED = ("--filter", "Preamp HA", "--filter", "Mute", "--strips", "ch1-12", "--strips", "main/st")


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = main(list(argv))
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue(), err.getvalue()


def read(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


class SnippetLikeCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.slot = os.path.join(self.tmp, "slot.snp")
        self.out = os.path.join(self.tmp, "Night two.snp")

    def write_slot(self, header: SnippetHeader, *body: str) -> None:
        with open(self.slot, "w", encoding="utf-8", newline="") as fh:
            fh.write("\n".join([header.line(), *body, ""]))

    def typed(self, scene: str, out: str, *extra: str) -> str:
        rc, said, err = run("snippet", scene, "-o", out, *TYPED, *extra)
        self.assertEqual((rc, err), (0, ""))
        return said

    def test_the_file_is_the_scenes_slice_under_the_named_snippets_filter(self):
        self.typed(EXAMPLE, self.slot)
        rc, said, err = run("snippet", EXAMPLE_ALT, "-o", self.out, "--like", self.slot)
        self.assertEqual((rc, err), (0, ""))
        typed = os.path.join(self.tmp, "typed.snp")
        typed_said = self.typed(EXAMPLE_ALT, typed, "--name", "Night two")
        self.assertEqual(read(self.out), read(typed))
        self.assertEqual(said, typed_said.replace(typed, self.out))
        self.assertNotEqual(read(self.out).split("\n")[1:], read(self.slot).split("\n")[1:])

    def test_the_name_is_the_outputs_or_the_one_given(self):
        self.typed(EXAMPLE, self.slot, "--name", "Slot name")
        run("snippet", EXAMPLE, "-o", self.out, "--like", self.slot)
        self.assertEqual(read_header(read(self.out)).name, "Night two")
        run("snippet", EXAMPLE, "-o", self.out, "--force", "--like", self.slot, "--name", "Guest")
        self.assertEqual(read_header(read(self.out)).name, "Guest")

    def test_the_masks_are_copied_as_read(self):
        # Config on ch 32 alone: the channel mask's top bit, written signed
        self.write_slot(SnippetHeader("t", 2, 1 << 31), '/ch/32/config "x" 1 YE 1')
        rc, said, err = run("snippet", EXAMPLE, "-o", self.out, "--like", self.slot)
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual([ln.rstrip() for ln in read(self.out).split("\n")],
                         ['#4.0# "Night two" 2 -2147483648 0 0 1',
                          '/ch/32/config "DAW R" 60 WHi 32',
                          "/ch/32/delay OFF   0.3", ""])
        self.assertEqual(said, f"wrote {self.out}: 2 lines\n  filters: Config\n  channels: ch32\n")

    def test_a_delta_snippets_filter_recalls_the_deltas_strip_lines_and_more(self):
        rc, _, err = run("snippet", EXAMPLE, EXAMPLE_ALT, "-o", self.slot)
        self.assertEqual((rc, err), (0, ""))
        rc, _, err = run("snippet", EXAMPLE_ALT, "-o", self.out, "--like", self.slot)
        self.assertEqual((rc, err), (0, ""))
        delta, slice_ = read(self.slot).split("\n")[1:], read(self.out).split("\n")[1:]
        self.assertLess(len(delta), len(slice_))
        # a head amp is carried by the channel mask, so only the other lines are certain
        self.assertLessEqual({ln for ln in delta if not ln.startswith("/headamp/")}, set(slice_))
        got, want = read_header(read(self.out)), read_header(read(self.slot))
        self.assertEqual((got.eventtyp, got.channels, got.auxbuses, got.maingrps),
                         (want.eventtyp, want.channels, want.auxbuses, want.maingrps))

    def test_a_strip_category_with_no_strip_is_written_as_it_is(self):
        # typed, Config with no strip is refused; read, it recalls nothing and Routing still does
        self.write_slot(SnippetHeader("t", 1 << 1 | 1 << 23), "/config/routing/IN/1-8 AN1-8")
        rc, said, err = run("snippet", EXAMPLE, "-o", self.out, "--like", self.slot)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("  filters: Config, Routing\n", said)
        paths = {ln.split(" ")[0].rsplit("/", 1)[0] for ln in read(self.out).splitlines()[1:]}
        self.assertEqual(paths, {f"/config/routing/{bank}"
                                 for bank in ("IN", "AES50A", "AES50B", "CARD", "OUT", "PLAY")})

    def test_a_header_only_snippet_holds_a_filter_too(self):
        self.write_slot(SnippetHeader("t", 2, 1 << 31))
        rc, said, err = run("snippet", EXAMPLE, "-o", self.out, "--like", self.slot)
        self.assertEqual(rc, 0)
        self.assertEqual(err, f"x32scene: warning: {self.slot}: body — header only — no "
                              "parameter lines\n")
        self.assertEqual(said.splitlines()[0], f"wrote {self.out}: 2 lines")

    def test_refusals_write_nothing(self):
        self.typed(EXAMPLE, self.slot)
        like = ("--like", self.slot)
        whole = "--like is the whole filter: not with --filter or --strips"
        one = "--like takes one scene, and not --edit, --bus or --only"
        preset = os.path.join(FIXTURES, "example.chn")
        cases = {
            "with --filter": ((EXAMPLE, *like, "--filter", "EQ"), whole),
            "with --strips": ((EXAMPLE, *like, "--strips", "ch1"), whole),
            "two scenes": ((EXAMPLE, EXAMPLE_ALT, *like), one),
            "with --edit": ((EXAMPLE, *like, "--edit", "set-fader 1 -3"), one),
            "with --bus": ((EXAMPLE, *like, "--bus", "9"), one),
            "with --only": ((EXAMPLE, *like, "--only", "/ch/01/*"), one),
            "a scene": ((EXAMPLE, "--like", EXAMPLE_ALT),
                        f"--like {EXAMPLE_ALT}: its first line is no snippet header"),
            "a preset": ((EXAMPLE, "--like", preset),
                         f"--like {preset}: its first line is no snippet header"),
        }
        for case, (argv, said) in cases.items():
            with self.subTest(case=case):
                rc, out, err = run("snippet", *argv, "-o", self.out)
                self.assertEqual((rc, out, err), (1, "", f"x32scene: {said}\n"))
                self.assertFalse(os.path.exists(self.out))

    def test_a_filter_that_selects_no_line_writes_nothing(self):
        self.write_slot(SnippetHeader("none", 1 << 12, 1), "/ch/01/mix/01/on ON")   # Send Matrix, ch 1
        rc, out, err = run("snippet", EXAMPLE, "-o", self.out, "--like", self.slot)
        self.assertEqual((rc, out, err),
                         (1, "", f"x32scene: the filter selects no line of {EXAMPLE}\n"))
        self.assertFalse(os.path.exists(self.out))

    def test_a_file_that_is_not_there_is_named(self):
        for slot in (self.slot, ""):
            with self.subTest(slot=slot):
                rc, out, err = run("snippet", EXAMPLE, "-o", self.out, "--like", slot)
                self.assertEqual((rc, out), (1, ""))
                self.assertIn(f"No such file or directory: '{slot}'", err)
                self.assertFalse(os.path.exists(self.out))

    def test_the_output_guard_covers_the_named_snippet(self):
        self.typed(EXAMPLE, self.slot)
        before = read(self.slot)
        rc, out, err = run("snippet", EXAMPLE, "-o", self.slot, "--force", "--like", self.slot)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, f"x32scene: -o {self.slot} would overwrite the input {self.slot}; "
                              "write a new file instead\n")
        self.assertEqual(read(self.slot), before)

    def test_the_other_modes_say_how_a_filter_is_taken(self):
        rc, _, err = run("snippet", EXAMPLE, "-o", self.out)
        self.assertEqual(rc, 1)
        self.assertIn("one scene with --bus/--only/--filter/--like (those lines as they are)", err)


if __name__ == "__main__":
    unittest.main()
