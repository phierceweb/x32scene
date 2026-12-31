"""Every stepped field over generated typed values: the step taken is on the field's grid and
none is nearer, and what has no step is never given one."""

import math
import random
import unittest

from tests.load_inputs import typed_value
from tests.test_tables_steps import DYN, EQ, GATE, MIX, PREAMP, SEND
from x32scene.tables import line_fields
from x32scene.tables_steps import STEPS, Levels, field_steps, nearest_steps

CASES = 200
LINES = (("/ch/07/gate", GATE), ("/ch/07/dyn", DYN), ("/bus/07/dyn", DYN), ("/ch/07/eq/3", EQ), ("/mtx/03/eq/6", EQ),
         ("/ch/07/preamp", PREAMP), ("/ch/07/mix", MIX), ("/ch/07/mix/03", SEND), ("/auxin/07/mix/04", SEND[:2]),
         ("/main/st/mix", MIX[:3]), ("/dca/3", MIX[:2]))
TRAVEL = ((-90, 0), (-60, 1 / 16), (-30, 1 / 4), (-10, 1 / 2), (10, 1))   # dB, how far along a fader or a send
BAD = ("", "x", "ON", "nan", "-inf", "1e3", "1,5", "5.", ".5", "0x10", "--1", "+", "1 0", "٣", "k")


def number(token: str) -> float:
    if token == "-oo":
        return -90.0
    whole, k, part = token.partition("k")
    return float(f"{whole}.{part or 0}") * 1000 if k else float(token)


def along(db: float) -> float:
    for (lo, at), (hi, to) in zip(TRAVEL, TRAVEL[1:], strict=False):
        if db <= hi:
            return at + (to - at) * (db - lo) / (hi - lo)
    raise ValueError(db)


def typed(rnd: random.Random, steps, name: str) -> str:
    token = typed_value(rnd, steps)
    if name == "freq" and float(token) >= 1000 and rnd.random() < 0.5:
        whole, part = divmod(round(float(token)), 1000)
        token = f"{whole}k{part:03d}"[:rnd.choice([-1, None])]
    return f"+{token}" if token[0] != "-" and rnd.random() < 0.1 and "k" not in token else token


def apart(steps, a: float, b: float) -> float:
    if isinstance(steps, Levels):
        return abs(along(a) - along(b))
    return abs(math.log(a) - math.log(b)) if steps.log else abs(a - b)


def step_problems(path: str, args: list[str], i: int, seed: int, n: int) -> list[str]:
    steps = field_steps(path, len(args), i)
    grid = [steps.value(k) for k in range(steps.count)]
    lo, hi = min(grid), max(grid)
    rnd, problems = random.Random(f"{path}-{i}-{seed}"), []

    def step(token: str) -> tuple[str, ...]:
        return nearest_steps(path, [*args[:i], token, *args[i + 1:]], i)

    for _ in range(n):
        token = typed(rnd, steps, line_fields(path, len(args))[i])
        v, got = number(token), step(token)
        away = [apart(steps, v, s) for s in grid]
        near = {steps.text(s) for s, d in zip(grid, away, strict=True) if d <= min(away) + 1e-9}
        if not got or not near.issuperset(got) or len(got) != (len(near) if steps.either else 1):
            problems.append(f"{token}: {got} for the steps {near}")
        gap = 10 ** rnd.uniform(-2, 4)
        for out in (f"{lo - gap:.3f}", f"{hi + gap:.3f}", rnd.choice(BAD)):
            if step(out):
                problems.append(f"{out!r}: given the step {step(out)}")
    return problems


def unstepped_problems(seed: int, n: int) -> list[str]:
    """Numbers in the fields of these lines that have no entry."""
    rnd, problems, stepped = random.Random(f"none-{seed}"), [], {name for _, name in STEPS}
    for path, args in LINES:
        for i, name in enumerate(line_fields(path, len(args))):
            if name in stepped:
                continue
            for _ in range(n):
                token = f"{rnd.uniform(-100, 100):.{rnd.randint(0, 3)}f}"
                if got := nearest_steps(path, [*args[:i], token, *args[i + 1:]], i):
                    problems.append(f"{path} {name} {token}: given the step {got}")
    return problems


class GeneratedStepsTest(unittest.TestCase):
    def test_the_step_taken_is_on_the_grid_and_none_is_nearer(self):
        for path, args in LINES:
            for i in range(len(args)):
                if field_steps(path, len(args), i):
                    with self.subTest(line=path, field=i):
                        self.assertEqual(step_problems(path, args, i, 1, CASES)[:5], [])

    def test_a_field_without_an_entry_has_no_step(self):
        self.assertEqual(unstepped_problems(1, 20)[:5], [])


if __name__ == "__main__":
    unittest.main()
