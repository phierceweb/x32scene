"""Generated damage to a whole show plan: a typo'd key, band or cue name or category is refused
by the name it was given, and any other damage reads as a plan or is refused in one line."""

import copy
import json
import os
import random
import re
import unittest
from collections import Counter

from tests.edit_inputs import RAW
from tests.setup_case import SetupCase
from tests.test_night_schema import PLAN
from x32scene.orchestrators._night_schema import ShowPlan, parse_plan

CASES = 60
JUNK = (None, True, 0, -1, 1.5, "", " ", "x", "\n", '"', "a" * 40, "ch1-", "strip", [], [[]], [None],
        ["x"], ["ch1", 3], {}, {"x": 1}, {"scene": 3}, {"filter": "EQ"}, {"name": "x"})


def typo(rnd, word):
    """``word`` with one character dropped, doubled, swapped, changed or added, or its case."""
    while True:
        i, letter = rnd.randrange(len(word)), rnd.choice("aeinorst")
        out = rnd.choice((word[:i] + word[i + 1:], word[:i] + word[i] + word[i:],
                          word[:i] + word[i:][:2][::-1] + word[i + 2:], word[:i] + letter + word[i + 1:],
                          word + letter, word.upper(), word.capitalize()))
        if out and out != word:
            return out


def nodes(value, at=()):
    """The place of every value in a plan, as keys and indexes from its top."""
    children = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, child in children:
        yield (*at, key)
        yield from nodes(child, (*at, key))


def parent(plan, at):
    for key in at[:-1]:
        plan = plan[key]
    return plan


def misspelled(rnd):
    """(a plan with one key misspelled, the word)."""
    plan = copy.deepcopy(PLAN)
    at = rnd.choice([at for at in nodes(plan) if isinstance(at[-1], str) and at[:-1] != ("bands",)])
    spec = parent(plan, at)
    word = typo(rnd, at[-1])
    while word in spec:
        word = typo(rnd, at[-1])
    spec[word] = spec.pop(at[-1])
    return plan, word


class GeneratedPlanTest(unittest.TestCase):
    def test_a_misspelled_key_is_refused_by_the_name_it_was_given(self):
        for seed in range(CASES):
            plan, word = misspelled(random.Random(f"key-{seed}"))
            with self.subTest(seed=seed, word=word), self.assertRaisesRegex(ValueError, re.escape(word)):
                parse_plan(plan)

    def test_a_misspelled_band_cue_or_category_is_refused(self):
        words = [at for at in nodes(PLAN) if at[-1] == "from" or at[0] == "cues" and "filter" in at[:-1]
                 or at[0] == "bands" and "recall" in at[:-1] or at[0] == "protect" and "filter" in at[:-1]]
        self.assertGreater(len(words), 10)
        for seed in range(CASES):
            rnd = random.Random(f"word-{seed}")
            plan, at = copy.deepcopy(PLAN), rnd.choice(words)
            spec = parent(plan, at)
            right = spec[at[-1]]
            while spec[at[-1]].casefold().split() == right.casefold().split():   # as a category is read
                spec[at[-1]] = typo(rnd, right)
            with self.subTest(seed=seed, word=spec[at[-1]]), \
                    self.assertRaisesRegex(ValueError, re.escape(repr(spec[at[-1]]))):
                parse_plan(plan)

    def test_any_damage_reads_as_a_plan_or_is_refused_in_one_line(self):
        seen = Counter()
        for seed in range(CASES * 20):
            rnd, plan = random.Random(f"damage-{seed}"), copy.deepcopy(PLAN)
            for _ in range(rnd.randint(1, 3)):
                at = rnd.choice(list(nodes(plan)) or [("show",)])
                spec = parent(plan, at)
                if rnd.random() < 0.3:
                    del spec[at[-1]]
                elif isinstance(spec, list) and rnd.random() < 0.3:
                    spec.append(copy.deepcopy(spec[at[-1]]))
                else:
                    spec[at[-1]] = copy.deepcopy(rnd.choice(JUNK))
            try:
                got = parse_plan(plan)
            except ValueError as e:
                said = str(e).replace("got NoneType", "got null")   # how a JSON null is told
                with self.subTest(seed=seed):
                    self.assertTrue(said.strip())
                    self.assertNotRegex(said, RAW)
                    self.assertNotIn("\n", said)
                seen["refused"] += 1
            else:
                self.assertIsInstance(got, ShowPlan)
                seen["read"] += 1
        self.assertGreater(min(seen["refused"], seen["read"]), 20, seen)


class GeneratedPlanAtTheCommandTest(SetupCase):
    def test_a_misspelled_key_writes_nothing(self):
        for seed in range(12):
            plan, word = misspelled(random.Random(f"command-{seed}"))
            path = os.path.join(self.dir, "typo.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(plan, fh)
            into = os.path.join(self.dir, "show")
            code, out, err = self.run_cli("show-setup", path, "-o", into)
            with self.subTest(seed=seed, word=word):
                self.assertEqual((code, out), (1, ""))
                self.assertIn(word, err)
                self.assertEqual(len(err.splitlines()), 1)
                self.assertFalse(os.path.lexists(into))


if __name__ == "__main__":
    unittest.main()
