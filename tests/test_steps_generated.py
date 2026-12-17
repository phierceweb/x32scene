"""Every stepped field over generated typed values: the step taken is on the field's grid and
none is nearer, and what has no step is never given one."""

import math
import random
import unittest

from tests.load_inputs import typed_value
from tests.test_tables_steps import DYN, EQ, GATE, PREAMP
from x32scene.tables import line_fields
from x32scene.tables_steps import STEPS, nearest_step

CASES = 200
LINES = {"gate": ("/ch/07/gate", GATE), "dyn": ("/ch/07/dyn", DYN), "eq": ("/ch/07/eq/3", EQ),
         "preamp": ("/ch/07/preamp", PREAMP)}
BAD = ("", "x", "ON", "nan", "-inf", "1e3", "1,5", "5.", ".5", "0x10", "--1", "+", "1 0", "٣", "k")


def number(token: str) -> float:
    whole, k, part = token.partition("k")
    return float(f"{whole}.{part or 0}") * 1000 if k else float(token)


def typed(rnd: random.Random, steps, section: str, name: str) -> str:
    token = typed_value(rnd, steps)
    if (section, name) == ("eq", "freq") and float(token) >= 1000 and rnd.random() < 0.5:
        whole, part = divmod(round(float(token)), 1000)
        token = f"{whole}k{part:03d}"[:rnd.choice([-1, None])]
    return f"+{token}" if token[0] != "-" and rnd.random() < 0.1 and "k" not in token else token


def apart(steps, a: float, b: float) -> float:
    return abs(math.log(a) - math.log(b)) if steps.log else abs(a - b)


def step_problems(key: tuple[str, str], seed: int, n: int) -> list[str]:
    steps, (path, args) = STEPS[key], LINES[key[0]]
    i = line_fields(path, len(args)).index(key[1])
    grid = [steps.value(k) for k in range(steps.count)]
    by_text: dict[str, list[float]] = {}
    for v in grid:
        by_text.setdefault(steps.text(v), []).append(v)
    lo, hi = min(grid), max(grid)
    rnd, problems = random.Random(f"{key}-{seed}"), []

    def step(token: str) -> str | None:
        return nearest_step(path, [*args[:i], token, *args[i + 1:]], i)

    for _ in range(n):
        token = typed(rnd, steps, *key)
        v, got = number(token), step(token)
        if got not in by_text:
            problems.append(f"{token}: {got} is not on the grid")
        elif min(apart(steps, v, s) for s in by_text[got]) > min(apart(steps, v, s) for s in grid) + 1e-9:
            problems.append(f"{token}: a step is nearer than {got}")
        gap = 10 ** rnd.uniform(-2, 4)
        for out in (f"{lo - gap:.3f}", f"{hi + gap:.3f}", rnd.choice(BAD)):
            if step(out) is not None:
                problems.append(f"{out!r}: given the step {step(out)}")
    return problems


def unstepped_problems(seed: int, n: int) -> list[str]:
    """Numbers in the fields of these lines that have no entry."""
    rnd, problems = random.Random(f"none-{seed}"), []
    for section, (path, args) in LINES.items():
        for i, name in enumerate(line_fields(path, len(args))):
            if (section, name) in STEPS:
                continue
            for _ in range(n):
                token = f"{rnd.uniform(-100, 100):.{rnd.randint(0, 3)}f}"
                if got := nearest_step(path, [*args[:i], token, *args[i + 1:]], i):
                    problems.append(f"{section} {name} {token}: given the step {got}")
    return problems


class GeneratedStepsTest(unittest.TestCase):
    def test_the_step_taken_is_on_the_grid_and_none_is_nearer(self):
        for key in STEPS:
            with self.subTest(field=key):
                self.assertEqual(step_problems(key, 1, CASES)[:5], [])

    def test_a_field_without_an_entry_has_no_step(self):
        self.assertEqual(unstepped_problems(1, 20)[:5], [])


if __name__ == "__main__":
    unittest.main()
