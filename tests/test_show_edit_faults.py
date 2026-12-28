"""``show-edit`` on generated nights with something wrong in a scene or in a word of an edit: one line
and no file, or files the next show command reads."""

import json
import random
import shlex
import unittest
from collections import Counter
from contextlib import chdir

from tests.night_changes import Aim, a_band_plan, a_copy, an_edit
from tests.night_inputs import a_night, on_a_few_strips
from tests.setup_case import SetupCase
from tests.typed_nights import FAULTS, Typed, nothing_to_settle

ODD = ("", " ", "-", "-1", "0", "99", "nan", "inf", "1e9", "x", "é", "'", "a b", "-o", "/ch/01", "[", "*",
       "ch99", "set-fader", "--gain", "-oo", "1", "2", "3", "7", "on", "off", "PRE")


def odd(rnd: random.Random, words: list[str]) -> list[str]:
    """``words`` with one of them left out, doubled, or another in its place."""
    at = rnd.randrange(len(words))
    return [*words[:at], *rnd.choice(([], [words[at]] * 2, [rnd.choice(ODD)], [rnd.choice(ODD)])), *words[at + 1:]]


class FaultyTest(SetupCase):
    def setUp(self):
        super().setUp()
        self.seen = Counter()

    def test_a_scene_with_something_wrong(self):
        for fault in FAULTS:
            rnd = random.Random(f"faulty-{fault}")
            typed = self.a_night(rnd, fault, fault=fault)
            aim, plan = Aim(rnd, typed.night), typed.folder / "changes.json"
            plan.write_text(json.dumps(a_band_plan(rnd, aim)), encoding="utf-8")
            for words in (["--from", rnd.choice(["base", *typed.plan["bands"]]), *a_copy(rnd, aim)],
                          ["--edit", shlex.join(an_edit(rnd, aim))], ["--band-plan", plan.name]):
                with self.subTest(fault=fault, words=words):
                    self.sound(typed, words)
        self.assertGreater(min(self.seen[rc] for rc in (0, 1)), 0, self.seen)

    def test_an_edit_with_a_word_wrong(self):
        rnd = random.Random("odd words")
        typed = self.a_night(rnd, "sound")
        for n in range(30):
            words = ["--edit", shlex.join(odd(rnd, an_edit(rnd, Aim(rnd, typed.night))))]
            with self.subTest(n=n, words=words):
                self.sound(typed, words)
        self.assertGreater(min(self.seen[rc] for rc in (0, 1)), 0, self.seen)

    def a_night(self, rnd: random.Random, name: str, **kw) -> Typed:
        folder = self.dir / name
        folder.mkdir()
        typed = Typed(rnd, on_a_few_strips(rnd, nothing_to_settle(rnd, a_night(rnd))), folder, pulls="pulls", **kw)
        typed.save(accept=["*"])
        return typed

    def sound(self, typed: Typed, words: list[str]) -> None:
        def held() -> dict:
            return {p: p.read_bytes() for p in typed.folder.rglob("*") if p.is_file()}
        old = held()
        with chdir(typed.folder):
            rc, out, err = self.run_cli("show-edit", typed.path.name, *words)
            new = held()
            self.assertEqual({p: new.get(p) for p in old}, old)
            self.seen[rc] += 1
            if rc:
                self.assertEqual((rc, len(new) - len(old), out, len(err.splitlines())), (1, 0, "", 1))
                self.assertTrue(err.startswith("x32scene: "), err)
            else:
                self.assertEqual(err, "")
                self.assertEqual(self.run_cli("show-setup", typed.path.name, "-o", "show", "--force")[::2], (0, ""))


if __name__ == "__main__":
    unittest.main()
