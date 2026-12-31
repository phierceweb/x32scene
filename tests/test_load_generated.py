"""Generated desks and files: the dry run lists the first pass of the load, and what a load
calls held, rounded or stuck is what the desk is left with."""

import random
import re
import unittest
from collections import Counter

from tests.load_inputs import LoadCase, load_case
from x32scene.model import Line, Scene
from x32scene.services.load import Unloadable, load_scene, plan_load
from x32scene.tables_steps import nearest_steps

CASES = 10


def _on_steps(want: Line, have: Line) -> bool:
    return len(want.args) == len(have.args) and all(
        a == b or b in nearest_steps(want.path, want.args, i)
        for i, (a, b) in enumerate(zip(want.args, have.args, strict=True)))


def _plan(case: LoadCase, file: Scene):
    with case.start() as desk:
        try:
            return plan_load(file, "127.0.0.1", port=desk.port, timeout=0.3, keep=case.keep), desk
        except Unloadable as e:
            return str(e), desk


def _load(case: LoadCase, file: Scene):
    with case.start() as desk:
        try:
            return load_scene(file, "127.0.0.1", port=desk.port, timeout=0.3, passes=case.passes,
                              sleep=lambda s: None, keep=case.keep), desk
        except Unloadable as e:
            return str(e), desk


def case_problems(case: LoadCase) -> tuple[list[str], Counter]:
    file, before = Scene.parse(case.file), Scene.parse(case.desk)
    want = {ln.path: ln for ln in file.lines if ln.path.startswith("/")}
    plan, quiet = _plan(case, file)
    r, desk = _load(case, file)
    out = [f"the dry run wrote {quiet.writes}"] if quiet.writes else []
    if isinstance(plan, str) or isinstance(r, str):
        same = plan == r and not desk.writes
        return out + ([] if same else [f"refused as {plan!r} and {r!r}"]), Counter(refused=1)

    paths = [c.path for c in plan.writes]
    first = r.passes[0] if r.passes else []
    if paths != first or [c.after for c in plan.writes] != desk.writes[:len(first)]:
        out.append(f"the dry run lists {paths}, the load's first pass wrote {first}")
    muted = set(case.does["mute_first_read"])
    for c in plan.writes:
        if c.before != (None if c.path in muted else before.get(c.path).raw):
            out.append(f"{c.path}: the desk's line given as {c.before!r}")
    if plan.head_amps != [c for c in plan.writes if c.path.startswith("/headamp/")]:
        out.append(f"head amps {plan.head_amps}")
    on = [re.sub("/mix$", "", p) for p in paths if p.endswith("/mix") and p not in muted
          and before.get(p).args[0] == "OFF" and want[p].args[0] == "ON"]
    if plan.unmutes != on:
        out.append(f"unmutes {plan.unmutes}, not {on}")

    kept = {p for _, ps in r.kept for p in ps}
    rounded, stuck = {c.path: c for c in r.rounded}, {c.path: c for c in r.stuck}
    for p, ln in want.items():
        left = Line.parse(desk.lines[p])
        if p in kept or p in r.unanswered:
            expect = ""
        elif left.args == ln.args:
            expect = "held"
        else:
            expect = "rounded" if _on_steps(ln, left) else "stuck"
        said = "rounded" if p in rounded else "stuck" if p in stuck else "held" if expect else ""
        if said != expect:
            out.append(f"{p}: {said}, the file has {ln.raw!r} and the desk {left.raw!r}")
        for c in (x for x in (rounded.get(p), stuck.get(p)) if x):
            if (c.before, c.after) != (ln.raw, left.raw):
                out.append(f"{p}: reported as {c}")
    if any(p in rounded for ps in r.passes[1:] for p in ps if p not in case.does["drop_writes"]
           and "effects" not in case.does and p in case.rounds):
        out.append("a line the desk rounds was written twice")
    if r.ok != (not stuck and not r.unanswered and not r.moved):
        out.append(f"ok is {r.ok}")
    return out, Counter(listed=bool(paths), rounded=bool(rounded), stuck=bool(stuck), kept=bool(kept),
                        head_amps=bool(plan.head_amps), unmutes=bool(on), nothing=not paths)


def run_loads(seed, n: int) -> tuple[list[str], Counter]:
    problems, seen = [], Counter()
    for i in range(n):
        found, what = case_problems(load_case(random.Random(f"load-{seed}-{i}")))
        problems += [f"case {i}: {p}" for p in found]
        seen += what
    return problems, seen


class GeneratedLoadTest(unittest.TestCase):
    """One test per seed, added below."""


def _one(seed):
    def test(self):
        problems, seen = run_loads(seed, CASES)
        self.assertEqual(problems[:5], [], f"{len(problems)} problems")
        self.assertGreater(min(seen["listed"], seen["rounded"]), 0, seen)
    return test


for _seed in range(4):
    setattr(GeneratedLoadTest, f"test_the_dry_run_and_the_load_{_seed}", _one(_seed))


if __name__ == "__main__":
    unittest.main()
