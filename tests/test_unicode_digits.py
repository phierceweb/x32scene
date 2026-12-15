"""A digit outside ASCII (``²``, ``٣``, ``３``) is read exactly as a letter (``x``) is wherever
CHANGELOG_SAYS and CHANGELOG_0_15 name: same exit, same messages and the same written file,
with the token swapped; a number-only argument still reads ``３`` as ``3``."""

import argparse
import contextlib
import io
import json
import os
import re
import tempfile
import unittest

from x32scene._parsers import _build_parser
from x32scene.cli import main

from tests.test_fuzz_slice import EXAMPLE, PLAN, PREFLIGHT, ROOT, STAGE, _read, damaged
from tests.test_slot_tokens import changelog_says

X = "x"
DIGITS = ("²", "٣", "３")   # isdigit() takes all three; int() takes the last two
NEXT = {"x": "y", "²": "³", "٣": "٤", "３": "４"}
CHANGELOG_SAYS = (
    "A digit outside ASCII (`²`, `٣`, `３`) is read as a letter, as `x` is, in a scene's "
    "routing token, user-control code, or output, key, oscillator or FX source, a show's cue "
    "or a preset's header slot; in a strip typed where a name or path also fits, a source, or "
    "a `CH:IN` or `FROM:TO` move typed as an argument, or a `show-build` cue; and in a plan's "
    "`source` or EQ band key. Where one stopped a command with Python's `invalid literal for "
    "int()` or a usage error naming an internal function (`invalid _strip_arg value`), or was "
    "read as `3`, the command now does what it does for `x`. Two readers are the exception "
    "and still take `٣` and `３` as `3`: an output's present source when `set-output` or a "
    "plan's `output_patch` changes the output without naming a source, which stops with "
    "Python's `invalid literal for int()` on `²` as on `x`; and an FX source such as `MIX٣` "
    "in `iem-matrix` and the monitor mixes of `report`. A number typed where only a number "
    "fits is read as before, so `iem`'s BUS, `set-fx`'s SLOT and `swap-strips`'s channels "
    "still take `３` as `3`.")

CHANGELOG_0_15 = (
    "Two more readers take a digit outside ASCII (`²`, `٣`, `３`) as a letter, as `x` is: an "
    "output's present source, read when `set-output`, `snippet --edit` with a `set-output`, "
    "or `band-setup` with an `output_patch` changes an output without naming a source, and an "
    "FX source such as `MIX٣` in `iem-matrix` and the monitor mixes of `report`. Each command "
    "now does for the three what it does for `x`. When an output changes without its source, "
    "a present source that is no number, a sign included (`-1`, `+3`), stops the edit with "
    "nothing written and `/outputs/main/01 field 1 holds 'x', not a number`, in place of "
    "Python's `invalid literal for int()`; `٣` and `３` were read as `3`, and `-1` and `+3` "
    "as numbers.")


def _run(argv: list[str], out: str | None) -> tuple:
    if out and os.path.exists(out):
        os.remove(out)
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        try:
            rc = main(argv)
        except SystemExit as stop:   # argparse's usage error
            rc = ("exit", stop.code)
    written = None
    if out and os.path.exists(out):
        with open(out, encoding="utf-8") as fh:
            written = fh.read()
    return rc, o.getvalue(), e.getvalue(), written


def _swap(result: tuple, tok: str) -> tuple:
    def back(v: str) -> str:
        for old, new in ((tok, X), (NEXT[tok], NEXT[X])):
            v = v.replace(old, new).replace(json.dumps(old)[1:-1], new)
        return v
    return tuple(back(v) if isinstance(v, str) else v for v in result)


class FileTokenTest(unittest.TestCase):
    def _same(self, fixture: str, path: str, field: int, commands, *, fmt: str = "{}") -> None:
        self._same_edits(fixture, [(path, field, fmt, False)], commands)

    def _same_edits(self, fixture: str, edits, commands) -> dict:
        """``edits`` are (path, field, fmt, second); a second edit takes the token's
        successor. Returns {token: [result per command]}."""
        ext = os.path.splitext(fixture)[1]
        with tempfile.TemporaryDirectory() as t:
            v, out = os.path.join(t, "v" + ext), os.path.join(t, "o.scn")
            results = {}
            for tok in (X, *DIGITS):
                text = _read(fixture)
                for path, field, fmt, second in edits:
                    text = damaged(text, path, field, fmt.format(NEXT[tok] if second else tok))
                with open(v, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                results[tok] = [_run(argv, out) for argv in commands(v, out, t)]
            for tok in DIGITS:
                for argv, want, got in zip(commands(v, out, t), results[X], results[tok],
                                           strict=True):
                    with self.subTest(edits=edits, cmd=argv[0], tok=tok):
                        self.assertEqual(_swap(got, tok), want)
        return results

    def test_routing_blocks(self):
        def cmds(v, out, t):
            return [["explain", v], ["ports", v, "--bank", "all"], ["report", v],
                    ["preflight", v, "--config", PREFLIGHT]]
        for key, field in (("IN", 1), ("IN", 4), ("OUT", 2), ("AES50A", 1), ("AES50B", 2),
                           ("AES50B", 6)):
            self._same("example.scn", f"/config/routing/{key}", field, cmds)

    def test_card_blocks(self):
        def cmds(v, out, t):
            return [["record-map", v], ["set-record", v, "9", "Local input 5", "-o", out, "--force"],
                    ["preflight", v, "--regenerate", os.path.join(t, "r.json"), "--force"],
                    ["band-setup", v, PLAN, "-o", out, "--force"]]
        for field in (1, 4):
            self._same("example.scn", "/config/routing/CARD", field, cmds)

    def test_output_sources(self):
        def cmds(v, out, t):
            return [["diff", EXAMPLE, v, "--by-strip"], ["diff", v, EXAMPLE, "--json"],
                    ["ports", v, "--bank", "all"], ["explain", v],
                    ["preflight", v, "--config", PREFLIGHT],
                    ["preflight", v, "--regenerate", os.path.join(t, "r.json"), "--force"],
                    ["swap-strips", v, "1", "3", "-o", out, "--force"],
                    ["set-bus-link", v, "1", "off", "-o", out, "--force"],
                    ["band-setup", v, PLAN, "-o", out, "--force"]]
        for bank in ("main", "aux", "p16"):
            self._same("example.scn", f"/outputs/{bank}/01", 1, cmds)

    def test_oscillator_and_gate_key_source(self):
        self._same("example.scn", "/config/osc", 6,
                   lambda v, out, t: [["console", v], ["console", v, "--json"], ["report", v]])
        for path, field in (("/ch/01/gate", 8), ("/ch/01/dyn", 13)):
            self._same("example.scn", path, field, lambda v, out, t: [
                ["swap-strips", v, "1", "3", "-o", out, "--force"],
                ["move-strip", v, "1", "--to", "5", "-o", out, "--force"],
                ["reorder-strips", v, "1:3", "3:1", "-o", out, "--force"]])

    def test_fx_send_source(self):
        def cmds(v, out, t):
            return [["buses", v], ["buses", v, "--json"], ["report", v], ["explain", v],
                    ["iem-matrix", v], ["iem-matrix", v, "--all"], ["iem-matrix", v, "--json"]]
        self._same("example.scn", "/fx/1/source", 1, cmds, fmt="MIX{}")
        self._same_edits("example.scn", [("/fx/1/source", 1, "MIX{}", False),
                                         ("/fx/1/source", 2, "MIX{}", True)], cmds)

    def test_an_output_changed_without_its_source(self):
        def cmds(v, out, t):
            plan = os.path.join(t, "plan.json")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"output_patch": {bank: {"1": {"pos": "PRE"}}}}, fh)
            pos = "POST" if bank == "p16" else "PRE"  # p16/01 is PRE already
            return [["set-output", v, bank, "1", "--pos", "PRE", "-o", out, "--force"],
                    *([["set-output", v, bank, "1", "--invert", "on", "-o", out, "--force"],
                       ["snippet", v, "--edit", f"set-output {bank} 1 --pos {pos}",
                        "-o", out, "--force"]]
                      if bank != "rec" else []),
                    ["band-setup", v, plan, "-o", out, "--force"]]
        for bank in ("main", "aux", "p16", "aes", "rec"):
            runs = self._same_edits("example.scn", [(f"/outputs/{bank}/01", 1, "{}", False)],
                                    cmds)
            with tempfile.TemporaryDirectory() as t:
                out = os.path.join(t, "o.scn")
                for argv, (rc, _, err, written) in zip(cmds(EXAMPLE, out, t), runs[X],
                                                       strict=True):
                    with self.subTest(bank=bank, cmd=argv[0]):
                        self.assertNotEqual(rc, 0)
                        self.assertIsNone(written)
                        self.assertIn("field 1 holds 'x', not a number", err)
                        self.assertNotIn("invalid literal", err)
                        ok = _run(argv, out)
                        self.assertEqual(ok[0], 0, ok[2])
                        self.assertIsNotNone(ok[3])

    def test_user_control_codes(self):
        def cmds(v, out, t):
            return [["console", v], ["console", v, "--json"], ["report", v]]
        for path, field, fmt in (("/config/userctrl/A/enc", 1, '"F{}1"'),
                                 ("/config/userctrl/A/enc", 2, '"X{}01"'),
                                 ("/config/userctrl/A/enc", 3, '"X2{}1"'),
                                 ("/config/userctrl/A/btn", 1, '"O{}0"'),
                                 ("/config/userctrl/A/btn", 5, '"S01{}5"')):
            self._same("example.scn", path, field, cmds, fmt=fmt)

    def test_a_stage_documented_output_source(self):
        self._same("example.scn", "/outputs/main/09", 1, lambda v, out, t: [
            ["preflight", v, "--config", PREFLIGHT, "--stage", STAGE],
            ["preflight", v, "--config", PREFLIGHT, "--stage", STAGE, "--json"]])

    def test_show_cue_fields(self):
        for field in (1, 4, 5, 6, 7):
            self._same("example.shw", "cue/000", field,
                       lambda v, out, t: [["show", v], ["show", v, "--json"]])

    def test_preset_headers(self):
        for fixture in ("example.efx", "example.rou"):
            self._same(fixture, "#4.0#", 1,
                       lambda v, out, t: [["header", v], ["header", v, "--json"]])


class TypedArgumentTest(unittest.TestCase):
    ARGS = (
        ("set-input", "1", "{t}"), ("set-input", "1", "local {t}"),
        ("set-record", "9", "Card {t}"), ("set-record", "9", "{t}"),
        ("set-output", "main", "1", "--src", "{t}"), ("set-output", "main", "1", "--src", "bus {t}"),
        ("set-fader", "/bus/{t}", "-5"), ("set-fader", "{t}", "-5"), ("rename", "{t}", "Foo"),
        ("move-inputs", "1:{t}", "--to", "A"), ("reorder-strips", "1:{t}", "{t}:1"),
        ("set-send-tap", "{t}", "1", "PRE"),
    )

    def test_a_typed_number(self):
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, "o.scn")
            for args in self.ARGS:
                runs = {tok: _run([args[0], EXAMPLE, *(a.format(t=tok) for a in args[1:]),
                                   "-o", out, "--force"], out) for tok in (X, *DIGITS)}
                for tok in DIGITS:
                    with self.subTest(args=args, tok=tok):
                        self.assertEqual(_swap(runs[tok], tok), runs[X])

    def test_a_show_build_cue(self):
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, "show")
            for cue in ("{t} Opener scene=0", "1 Opener scene={t}", "1.{t} Opener scene=0"):
                runs = {tok: _run(["show-build", "-o", out, "--name", "N", "--scene", EXAMPLE,
                                   "--cue", cue.format(t=tok), "--force"], None)
                        for tok in (X, *DIGITS)}
                for tok in DIGITS:
                    with self.subTest(cue=cue, tok=tok):
                        self.assertEqual(_swap(runs[tok], tok), runs[X])

    def test_a_plan_source(self):
        with tempfile.TemporaryDirectory() as t:
            plan, out = os.path.join(t, "plan.json"), os.path.join(t, "o.scn")
            for channel in ({"source": "local {t}"}, {"source": "{t}"},
                            {"eq": {"{t}": {"freq": 1000}}}):
                runs = {}
                for tok in (X, *DIGITS):
                    with open(plan, "w", encoding="utf-8") as fh:
                        fh.write(json.dumps({"channels": {"1": channel}}).replace("{t}", tok))
                    runs[tok] = _run(["band-setup", EXAMPLE, plan, "-o", out, "--force"], out)
                for tok in DIGITS:
                    with self.subTest(channel=channel, tok=tok):
                        self.assertEqual(_swap(runs[tok], tok), runs[X])


class NumberOnlyArgumentTest(unittest.TestCase):
    def test_the_changelog_states_the_rule(self):
        self.assertTrue(changelog_says(CHANGELOG_SAYS), CHANGELOG_SAYS)
        self.assertTrue(changelog_says(CHANGELOG_0_15), CHANGELOG_0_15)

    def test_a_number_only_argument_reads_a_wide_digit_as_its_value(self):
        """Number-only: its type takes ``3`` and refuses ``x``."""
        sub = next(a for a in _build_parser(None)._actions
                   if isinstance(a, argparse._SubParsersAction))
        refused = (argparse.ArgumentTypeError, ValueError, TypeError)
        seen = set()
        for cmd, parser in sub.choices.items():
            for act in (a for a in parser._actions if callable(a.type)):
                try:
                    three = act.type("3")
                except refused:
                    continue
                try:
                    act.type(X)
                    continue
                except refused:
                    seen.add((cmd, act.dest))
                with self.subTest(cmd=cmd, arg=act.dest):
                    self.assertEqual(act.type("３"), three)
        for named in (("iem", "bus"), ("set-fx", "slot"), ("swap-strips", "a"),
                      ("swap-strips", "b")):
            self.assertIn(named, seen)


class OneDigitReaderTest(unittest.TestCase):
    def test_no_reader_but_slot_number_trusts_isdigit(self):
        """``str.isdigit()`` is true for ``²``; only ``slot_number`` may test it."""
        src = os.path.join(ROOT, "src", "x32scene")
        found = []
        for base, _dirs, files in os.walk(src):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(base, name)
                with open(path, encoding="utf-8") as fh:
                    for n, line in enumerate(fh, 1):
                        if re.search(r"\.is(digit|decimal|numeric)\(\)", line) \
                                and "isascii() and" not in line:
                            found.append(f"{os.path.relpath(path, src)}:{n}: {line.strip()}")
        self.assertEqual(found, [], "\n".join(found))


if __name__ == "__main__":
    unittest.main()
