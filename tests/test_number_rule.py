"""The documented iem / preflight number rule as a predicate over generated tokens: the level of
a send that is not OFF, or a head-amp gain a config declares, is read only as ASCII digits with
an optional sign and an optional point followed by more digits; anything else stops the
command naming the line, the field and the token; regenerate leaves out a gain preflight cannot
read. Truth is parsed from the token by hand."""

import contextlib
import io
import json
import os
import random
import tempfile
import unittest

from x32scene.cli import main

from tests.test_fuzz_slice import PREFLIGHT, _read, damaged
from tests.test_slot_tokens import changelog_says

GENERATED = 150
ALPHABET = "0123456789+-.eE_xnaifo٣３²"
FIXED = ("nan", "inf", "-inf", "1e3", ".5", "5.", "+.5", "0.", "1_0", "-oo", "oo", "NaN",
         "Infinity", "-0", "+0.0", "007", "-7.9", "+22.5", "10", "+", "-", ".", "1..2", "--1",
         "+-1", "٣", "３", "²")
CHANGELOG_SAYS = (
    "`iem`, reading the level of a send that is not `OFF`, and `preflight`, reading the "
    "head-amp gain of a channel whose config declares `gain`, take only ASCII digits with an "
    "optional sign and an optional point followed by more digits (`-7.9`, `+22.5`, `10`); a "
    "send at `-oo` is left out as before. Anything else stops the command naming the line, the "
    "field and the token (`/ch/01/mix/01 field 2 holds 'inf', not a number`), where a word "
    "stopped with Python's `could not convert string to float` and `nan`, `inf`, `1e3`, `.5` "
    "or `٣` was read as a number. `preflight --regenerate` leaves out a head-amp gain "
    "`preflight` cannot read, where it wrote `٣` as `3.0`.")


def _readable(tok: str) -> bool:
    body = tok[1:] if tok[:1] in ("+", "-") else tok
    whole, point, frac = body.partition(".")

    def digits(s: str) -> bool:
        return s != "" and all("0" <= c <= "9" for c in s)

    return digits(whole) and (not point or digits(frac))


class NumberRuleTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.v = os.path.join(self._tmp.name, "v.scn")
        self.no_gain = os.path.join(self._tmp.name, "no-gain.json")
        with open(self.no_gain, "w", encoding="utf-8") as fh:
            json.dump({"channels": {"1": {"phantom": False}}}, fh)   # head amp read, no gain

    def tearDown(self):
        self._tmp.cleanup()

    def run_on(self, text: str, *argv: str) -> tuple[int, str]:
        with open(self.v, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = main([a.replace("{v}", self.v) for a in argv])
        return rc, err.getvalue()

    def check(self, tok: str, *, full: bool) -> None:
        base, readable = _read("example.scn"), _readable(tok)
        jsons = ((), ("--json",)) if full else ((),)
        path = "/ch/01/mix/01"
        for on in ("ON", "OFF", "off", "On", "x") if full else ("ON",):
            text = damaged(damaged(base, path, 2, tok), path, 1, on)
            stops = on != "OFF" and tok != "-oo" and not readable
            for extra in jsons:
                with self.subTest(cmd="iem", tok=tok, on=on, extra=extra):
                    self.assertEqual(self.run_on(text, "iem", "{v}", "1", *extra),
                                     (1, f"x32scene: {path} field 2 holds {tok!r}, not a number\n")
                                     if stops else (0, ""))
        text = damaged(base, "/headamp/000", 1, tok)
        for cfg, declared in ((PREFLIGHT, True), (self.no_gain, False)) if full else \
                ((PREFLIGHT, True),):
            for extra in jsons:
                with self.subTest(cmd="preflight", tok=tok, declared=declared, extra=extra):
                    rc, err = self.run_on(text, "preflight", "{v}", "--config", cfg, *extra)
                    if declared and not readable:
                        self.assertEqual((rc, err), (1, "x32scene: /headamp/000 field 1 holds "
                                                        f"{tok!r}, not a number\n"))
                    else:
                        self.assertEqual(err, "")
        with self.subTest(cmd="preflight --regenerate", tok=tok):
            cfg = os.path.join(self._tmp.name, "regen.json")
            self.assertEqual(self.run_on(text, "preflight", "{v}", "--regenerate", cfg, "--force"),
                             (0, ""))
            with open(cfg, encoding="utf-8") as fh:
                self.assertEqual("gain" in json.load(fh)["channels"]["1"], readable)
            self.assertEqual(self.run_on(text, "preflight", "{v}", "--config", cfg), (0, ""))

    def test_the_changelog_states_the_rule(self):
        self.assertTrue(changelog_says(CHANGELOG_SAYS), CHANGELOG_SAYS)

    def test_fixed_tokens_follow_the_rule(self):
        for tok in FIXED:
            self.check(tok, full=True)

    def test_generated_tokens_follow_the_rule_1_of_2(self):
        self.half(0)

    def test_generated_tokens_follow_the_rule_2_of_2(self):
        self.half(1)

    def half(self, first: int) -> None:
        rng = random.Random(20261205)
        tokens = ["".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 5))) for _ in range(GENERATED)]
        for tok in tokens[first::2]:
            self.check(tok, full=False)


if __name__ == "__main__":
    unittest.main()
