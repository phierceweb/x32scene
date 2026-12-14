"""Strict field readers: a value the console would not write is a ValueError naming the line,
the field and the token, never Python's own message."""

import contextlib
import io
import json
import os
import random
import sys
import tempfile
import unittest

from x32scene.cli import main
from x32scene.model import Line, field_float, field_int, slot_number
from x32scene.services.routing import block_start
from x32scene.services.snippets import snippet_lines
from x32scene.tables import routing_block_names, routing_vocab

from tests.test_fuzz_slice import EXAMPLE, PREFLIGHT, ROOT, _read, damaged
from tests.test_slot_tokens import changelog_says

API_SAYS = ("`model.slot_number(tok)` is the whole number a token of ASCII digits with no sign "
            "holds, and None for any other token or for one too long for Python to convert.")
BLOCK_START_SAYS = (
    "`routing.block_start` is the number the ASCII digits before a routing token's first `-` "
    "spell (`UOUT9-16` → 9, `P161-8` → 161), and None when there are none or too many for "
    "Python to convert.")


def _line(*args: str, path: str = "/outputs/main/01") -> Line:
    return Line(raw=" ".join([path, *args]), path=path, args=list(args))


class FieldIntTest(unittest.TestCase):
    def test_field_int_names_line_field_and_token(self):
        for tok in ("²", "x", "-1", "+5", "", "1.0", " 7", "１"):
            with self.subTest(tok=tok):
                with self.assertRaises(ValueError) as cm:
                    field_int(_line(tok, "POST", "OFF"), 1)
                self.assertEqual(str(cm.exception),
                                 f"/outputs/main/01 field 1 holds {tok!r}, not a number")

    def test_field_int_reads_ascii_digits(self):
        for tok, want in (("0", 0), ("14", 14), ("007", 7), ("142", 142)):
            with self.subTest(tok=tok):
                self.assertEqual(field_int(_line("ON", tok), 2), want)

    def test_signed_takes_one_leading_minus(self):
        self.assertEqual(field_int(_line("-1", path="cue/000"), 1, signed=True), -1)
        self.assertEqual(field_int(_line("12", path="cue/000"), 1, signed=True), 12)
        for tok in ("--1", "-²", "-", "+1", "- 1"):
            with self.subTest(tok=tok):
                with self.assertRaises(ValueError) as cm:
                    field_int(_line(tok, path="cue/000"), 1, signed=True)
                self.assertEqual(str(cm.exception), f"cue/000 field 1 holds {tok!r}, not a number")

    def test_more_digits_than_int_reads_is_named(self):
        tok = "9" * 5000
        with self.assertRaises(ValueError) as cm:
            field_int(_line(tok), 1)
        self.assertTrue(str(cm.exception).startswith("/outputs/main/01 field 1 holds '999"))

    def test_a_short_line_names_the_missing_field(self):
        for line, field in ((_line("ON", path="/dca/1"), 2), (_line(path="/dca/1"), 1)):
            with self.subTest(args=line.args):
                with self.assertRaises(ValueError) as cm:
                    field_int(line, field)
                self.assertEqual(str(cm.exception), f"/dca/1 has no field {field}")


class FieldFloatTest(unittest.TestCase):
    def test_field_float_reads_the_desk_number_tokens(self):
        for tok, want in (("-7.9", -7.9), ("+22.5", 22.5), ("0.0", 0.0), ("+0", 0.0),
                          ("10", 10.0), ("-12.0", -12.0)):
            with self.subTest(tok=tok):
                self.assertEqual(field_float(_line("ON", tok, path="/ch/01/mix/01"), 2), want)

    def test_field_float_refuses_nan_inf_and_x(self):
        for tok in ("x", "²", "nan", "inf", "-inf", "1e999", "1e3", "1_0", ".5", "-oo", "１",
                    "9" * 400):
            with self.subTest(tok=tok):
                with self.assertRaises(ValueError) as cm:
                    field_float(_line(tok, "OFF", path="/headamp/000"), 1)
                self.assertEqual(str(cm.exception),
                                 f"/headamp/000 field 1 holds {tok!r}, not a number")

    def test_a_short_line_names_the_missing_field(self):
        with self.assertRaises(ValueError) as cm:
            field_float(_line("ON", path="/ch/01/mix/01"), 2)
        self.assertEqual(str(cm.exception), "/ch/01/mix/01 has no field 2")


class SlotNumberDocTest(unittest.TestCase):
    def test_the_api_page_states_the_rule(self):
        with open(os.path.join(ROOT, "docs", "python-api.md"), encoding="utf-8") as fh:
            self.assertIn(API_SAYS, " ".join(fh.read().split()))

    def test_generated_tokens_follow_the_rule(self):
        limit = sys.get_int_max_str_digits() or None   # 0: no limit
        rng = random.Random(20261205)
        toks = [""] + (["9" * limit, "9" * (limit + 1)] if limit else []) + [
            "".join(rng.choice("0123456789+-._ e٣３²") for _ in range(rng.randint(1, 6)))
            for _ in range(3000)]
        for tok in toks:
            digits = tok != "" and all("0" <= c <= "9" for c in tok) and (
                limit is None or len(tok) <= limit)
            with self.subTest(tok=tok[:12]):
                self.assertEqual(slot_number(tok), int(tok) if digits else None)


class BlockStartDocTest(unittest.TestCase):
    def test_the_changelog_states_the_rule(self):
        self.assertTrue(changelog_says(BLOCK_START_SAYS), BLOCK_START_SAYS)

    def test_routing_tokens_and_generated_ones_follow_the_rule(self):
        limit = sys.get_int_max_str_digits() or None
        vocab = sorted({t for key in ("IN", "PLAY", "AES50A", "AES50B", "CARD", "OUT")
                        for b in routing_block_names(key) for t in routing_vocab(key, b)})
        rng = random.Random(20261206)
        toks = vocab + ["", "-", "P16", "AUX/CR"] + (
            ["A" + "9" * limit + "-8", "A" + "9" * (limit + 1) + "-8"] if limit else []) + [
            "".join(rng.choice("AUINOTPCRD/0123456789-٣３²x") for _ in range(rng.randint(1, 10)))
            for _ in range(3000)]
        for tok in toks:
            digits = "".join(c for c in tok.split("-")[0] if "0" <= c <= "9")
            want = None if digits == "" or (limit and len(digits) > limit) else int(digits)
            with self.subTest(tok=tok[:12]):
                self.assertEqual(block_start(tok), want)


def _cli(fixture: str, path: str, field: int, token: str | None, *argv: str) -> tuple:
    """Exit, stderr and whether the -o output exists, for ``argv`` over a damaged fixture
    (``{v}`` in argv is that file, ``{out}`` the output path)."""
    with tempfile.TemporaryDirectory() as t:
        v = os.path.join(t, "v" + os.path.splitext(fixture)[1])
        out = os.path.join(t, "o.scn")
        with open(v, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(damaged(_read(fixture), path, field, token))
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = main([a.format(v=v, out=out) for a in argv])
        return rc, err.getvalue(), os.path.exists(out)


class NamedReadTest(unittest.TestCase):
    def test_iem_names_an_unreadable_send_level(self):
        for path in ("/ch/01/mix/01", "/auxin/01/mix/01"):
            for tok in ("x", "²", "nan"):
                with self.subTest(path=path, tok=tok):
                    self.assertEqual(_cli("example.scn", path, 2, tok, "iem", "{v}", "1"),
                                     (1, f"x32scene: {path} field 2 holds {tok!r}, not a number\n",
                                      False))

    def test_preflight_names_an_unreadable_head_amp_gain(self):
        for tok in ("x", "²", "inf"):
            with self.subTest(tok=tok):
                self.assertEqual(
                    _cli("example.scn", "/headamp/000", 1, tok, "preflight", "{v}", "--config",
                         PREFLIGHT),
                    (1, f"x32scene: /headamp/000 field 1 holds {tok!r}, not a number\n", False))

    def test_band_setup_names_an_unreadable_group_mask(self):
        with tempfile.TemporaryDirectory() as t:
            plan = os.path.join(t, "plan.json")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"dca": {"3": [1]}}, fh)
            for tok in ("x", "-1", "²", "%0102", "%01"):
                with self.subTest(tok=tok):
                    self.assertEqual(
                        _cli("example.scn", "/ch/01/grp", 1, tok, "band-setup", "{v}", plan,
                             "-o", "{out}"),
                        (2, "plan failed, nothing written: /ch/01/grp field 1 holds "
                            f"{tok!r}, not a group mask\n", False))

    def test_apply_fx_names_a_type_line_with_no_value(self):
        self.assertEqual(
            _cli("example.efx", "type", 1, None, "apply-fx", EXAMPLE, "1", "{v}", "-o", "{out}"),
            (1, "x32scene: not an effect preset: its `type` line names no type\n", False))

    def test_a_short_dca_line_splits_into_the_fields_it_has(self):
        for raw, want in (("/dca/1 ON   0.0", ["/dca/1/fader   0.0", "/dca/1/on ON"]),
                          ("/dca/1 ON", ["/dca/1/on ON"]), ("/dca/1", [])):
            with self.subTest(raw=raw):
                self.assertEqual(snippet_lines(Line.parse(raw)), want)

    def test_a_snippet_carries_what_a_short_dca_line_holds(self):
        text = damaged(damaged(_read("example.scn"), "/dca/1", 2, None), "/dca/1", 1, "OFF")
        with tempfile.TemporaryDirectory() as t:
            v, out = os.path.join(t, "v.scn"), os.path.join(t, "o.snp")
            with open(v, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
            with contextlib.redirect_stdout(io.StringIO()):
                rc = main(["snippet", EXAMPLE, v, "-o", out])
            with open(out, encoding="utf-8") as fh:
                body = fh.read().splitlines()[1:]
        self.assertEqual((rc, body), (0, ["/dca/1/on OFF"]))


if __name__ == "__main__":
    unittest.main()
