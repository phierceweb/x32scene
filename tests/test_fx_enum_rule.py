"""The documented FX enum rule as a predicate over generated values: from `set-fx --set` and
`snippet --edit` (whitespace around the value trimmed) and a plan's `fx` `params`, an enum
takes only one of its tokens, anything else stops the command naming the set with nothing
written; an effect preset's `par` line, from `apply-fx` or a plan's `preset`, is loaded as it
is."""

import json
import os
import random
import shlex
import tempfile
import unittest

from x32scene import Scene
from x32scene.services import fx as FX
from x32scene.tables_fx import FX_ENUM_VALUES, FX_PARAMS

from tests.test_fx_enum_tokens import EXAMPLE, _run
from tests.test_slot_tokens import ROOT, changelog_says

KINDS = 7   # exact, padded, case-flipped, a number, another set's token, junk, not a string
PADS = ("", " ", "\t", "\xa0", " ")
PAIRS = sorted((code, name) for code, sets in FX_ENUM_VALUES.items() for name in sets)
OTHER_TOKENS = sorted({t for sets in FX_ENUM_VALUES.values() for ts in sets.values() for t in ts})
CHANGELOG_SAYS = (
    "An FX parameter with a fixed set of values takes only one of its tokens as the desk writes "
    "it, from `set-fx --set` or `snippet --edit \"set-fx …\"`, each after trimming whitespace "
    "around the value, or from a plan's `fx` `params`. Anything else, a number included (`on`, "
    "`2.0` for `2`, `12000` for `12k`), stops the command with nothing written, naming the set: "
    "`set-fx` and `snippet` exit 1, `band-setup` exits 2. An effect preset's `par` line, from "
    "`apply-fx` or a plan's `fx` `preset`, is loaded as it is.")
CLI_SAYS = (
    "a parameter with a fixed set of values, such as `ON`, `SER` or `1/2`, takes one of its "
    "tokens as the desk writes it, after trimming whitespace around the value, and anything "
    "else (`on`, `2.0` for `2`, `12000` for `12k`) exits 1 with nothing written, naming the set;")


def _value(rng: random.Random, tokens: list[str], kind: int) -> str | int | float:
    tok = rng.choice(tokens)
    return ((
        tok,
        rng.choice(PADS) + tok + rng.choice(PADS),
        tok.lower() if tok.lower() != tok else tok.upper(),
        rng.choice(("2.0", "02", "12000", "1e1", "0", "-1", "", " ")),
        rng.choice(OTHER_TOKENS),
        "".join(rng.choice("abXY01./-k ") for _ in range(rng.randint(1, 4))),
        rng.choice((2, 2.5, 12000, 0, 1)),
    ))[kind]


class FxEnumRuleTest(unittest.TestCase):
    def test_the_changelog_and_cli_page_state_the_rule(self):
        self.assertTrue(changelog_says(CHANGELOG_SAYS), CHANGELOG_SAYS)
        with open(os.path.join(ROOT, "docs", "cli.md"), encoding="utf-8") as fh:
            self.assertIn(CLI_SAYS, " ".join(fh.read().split()))

    def test_every_parameter_follows_the_rule_1_of_4(self):
        self.every_fourth(0)

    def test_every_parameter_follows_the_rule_2_of_4(self):
        self.every_fourth(1)

    def test_every_parameter_follows_the_rule_3_of_4(self):
        self.every_fourth(2)

    def test_every_parameter_follows_the_rule_4_of_4(self):
        self.every_fourth(3)

    def every_fourth(self, first: int) -> None:
        """Each enum parameter once over the four, the kind of value and the slot (1-4) cycling."""
        rng = random.Random(20261205)
        with tempfile.TemporaryDirectory() as d:
            out, plan = os.path.join(d, "o.scn"), os.path.join(d, "plan.json")
            for n, (code, name) in enumerate(PAIRS):
                tokens = FX_ENUM_VALUES[code][name]
                value, slot = _value(rng, tokens, n % KINDS), 1 + (n // KINDS) % 4
                if n % 4 != first:
                    continue
                with self.subTest(code=code, name=name, value=value, slot=slot):
                    self.check(d, out, plan, code, name, tokens, value, slot)

    def check(self, d, out, plan, code, name, tokens, value, slot) -> None:
        sc = Scene.load(EXAMPLE)
        FX.set_fx_type(sc, slot, code)
        scene = os.path.join(d, "in.scn")
        sc.save(scene)
        defaults, i = list(sc.get(f"/fx/{slot}/par").args), FX_PARAMS[code].index(name)
        said = f"{code} {name!r} = {{!r}}: one of {' '.join(tokens)}\n"
        if isinstance(value, str):
            typed = value.strip()
            for argv, target in (
                    (["set-fx", scene, str(slot), "--set", f"{name}={value}", "-o", out], out),
                    (["snippet", scene, "--edit",
                      f"set-fx {slot} --set {shlex.quote(f'{name}={value}')}", "-o", out + ".snp"],
                     out + ".snp")):
                for p in (out, out + ".snp"):
                    if os.path.exists(p):
                        os.remove(p)
                rc, err = _run(*argv)
                if typed in tokens and typed == defaults[i] and argv[0] == "snippet":
                    self.assertEqual((rc, err, os.path.exists(target)),
                                     (1, "x32scene: no changes to write\n", False))
                elif typed in tokens:
                    want = defaults[:i] + [typed] + defaults[i + 1:]
                    self.assertEqual((rc, err, Scene.load(target).get(f"/fx/{slot}/par").args),
                                     (0, "", want), argv[0])
                else:
                    self.assertEqual((rc, err, os.path.exists(target)),
                                     (1, "x32scene: " + said.format(typed), False), argv[0])
        with open(plan, "w", encoding="utf-8") as fh:
            json.dump({"fx": {str(slot): {"type": code, "params": {name: value}}}}, fh)
        if os.path.exists(out):
            os.remove(out)
        rc, err = _run("band-setup", EXAMPLE, plan, "-o", out)
        if isinstance(value, str) and value in tokens:
            self.assertEqual((rc, Scene.load(out).get(f"/fx/{slot}/par").args[i]), (0, value),
                             "plan")
        else:
            self.assertEqual((rc, err, os.path.exists(out)),
                             (2, "plan failed, nothing written: " + said.format(value), False),
                             "plan")
        self.check_preset(d, out, plan, code, i, "".join(str(value).split()) or "x", slot)

    def check_preset(self, d, out, plan, code, i, tok, slot) -> None:
        args = FX.fx_defaults(code)
        args[i] = tok
        efx = os.path.join(d, "p.efx")
        with open(EXAMPLE.replace("example.scn", "example.efx"), encoding="utf-8") as fh:
            text = fh.read()
        lines = [f"type {code}" if ln.startswith("type ") else
                 f"par {' '.join(args)}" if ln.startswith("par ") else ln for ln in text.split("\n")]
        with open(efx, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines))
        with open(plan, "w", encoding="utf-8") as fh:
            json.dump({"fx": {str(slot): {"preset": efx}}}, fh)
        for argv in (["apply-fx", EXAMPLE, str(slot), efx, "-o", out, "--force"],
                     ["band-setup", EXAMPLE, plan, "-o", out, "--force"]):
            rc, err = _run(*argv)
            sc = Scene.load(out)
            self.assertEqual((rc, sc.get(f"/fx/{slot}").args[0], sc.get(f"/fx/{slot}/par").args),
                             (0, code, args), argv[0])


if __name__ == "__main__":
    unittest.main()
