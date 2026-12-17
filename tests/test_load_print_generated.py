"""Generated dry runs, printed: the text and ``--json`` name every line the plan holds, in the
words ``diff`` has for the same desk and file, and every line the desk did not answer with the
file's values. The plan is built here from the lines changed, silenced and kept;
``test_load_generated`` checks the plan ``plan_load`` makes."""

import contextlib
import io
import json
import os
import random
import re
import tempfile
import unittest
from collections import Counter
from unittest import mock

from tests.setter_inputs import ALT, BASE
from x32scene.cli import main
from x32scene.model import Scene
from x32scene.services.diff import Change
from x32scene.services.load import LoadPlan

CASES = 30
_LINES = {raw.split(" ", 1)[0]: raw for raw in BASE if raw.startswith("/")}
_OTHER = {raw.split(" ", 1)[0]: raw for raw in ALT if raw.startswith("/")}
_VALUES = re.compile(r'"[^"]*"|\S+')
_MOVED = {"ON": "OFF", "OFF": "ON"}
_MAIN = re.compile(r"(.*/(?:\d\d|st|m))/mix(?:/on)?")


def _values(raw: str) -> list[str]:
    return _VALUES.findall(raw)[1:]


def _on_the_desk(rnd, path: str, raw: str) -> str:
    """The desk's line for a path the load would write: its values differ from the file's."""
    was = _values(raw)
    if len(was) > 2 and rnd.random() < 0.3:
        was = [_MOVED.get(v, "0.25") if rnd.random() < 0.8 else v for v in was[:-1]] + ["0.75"]
        return f"{path} {' '.join(was[:-1] if rnd.random() < 0.5 else was)}"
    if path.startswith("/headamp/") and rnd.random() < 0.5:
        was[0] = "+7.5" if was[0] != "+7.5" else "+9.0"
    elif _MAIN.fullmatch(path) and len(was) > 1 and rnd.random() < 0.3:
        was[1] = "-12.5" if was[1] != "-12.5" else "-30.0"
    elif len(was) > 5 and rnd.random() < 0.2:   # firmwares differ in a line's field count
        was.pop()
    elif was[0] in ("ON", "OFF"):
        was[0] = "OFF" if was[0] == "ON" else "ON"
    elif _values(_OTHER.get(path, raw)) != was:
        was = _values(_OTHER[path])
    else:
        was[-1] = "ON" if was[-1] != "ON" else "OFF"
    return f"{path} {' '.join(was)}"


def _file(rnd) -> dict[str, str]:
    """A whole scene, or a few lines of one with some strips' mix cut to its switch."""
    if rnd.random() < 0.5:
        return dict(_LINES)
    some = {p: raw for p, raw in _LINES.items() if rnd.random() < 0.1 or _MAIN.fullmatch(p)}
    return {(f"{p}/on" if cut else p): (f"{p}/on {_values(raw)[0]}" if cut else raw)
            for p, raw in some.items() for cut in [p.endswith("/mix") and rnd.random() < 0.5]}


def print_case(rnd, kind: int = 0):
    """The file, the plan, the desk's side of the same ``diff`` (a silent path left out, a kept
    one as the file has it), and the silent paths: those a load writes, and the kept ones.
    ``kind`` 1 has nothing to write, 2 only kept lines that differ, 3 a desk that loses most
    replies, 4 the same with kept lines, 5 a change on every main mix."""
    file = _file(rnd)
    amps, mains = ([p for p in file if want(p)] for want in
                   (lambda p: p.startswith("/headamp/"), _MAIN.fullmatch))
    picked = set()
    long = [p for p, raw in file.items() if len(_values(raw)) > 10]
    for pool, most in ((list(file), 12), (amps, 4), (mains, 4), (long, 4)):
        picked |= set(rnd.sample(pool, min(len(pool), rnd.randint(0, most))))
    lost, left = rnd.choice([0, 0.2, 0.9]), rnd.choice([0, 0, 0.2])
    if kind == 1:
        picked = set()
    elif kind:
        picked |= set(mains if kind == 5 else rnd.sample(list(file), 24))
        lost, left = {2: (0.2, 1), 3: (0.9, 0), 4: (0.9, 0.7), 5: (0, 0)}[kind]
    silent = {p for p in file if p in picked and rnd.random() < lost}
    kept = {p for p in file if p in picked and rnd.random() < left}
    desk = {p: _on_the_desk(rnd, p, raw) if p in picked - kept else raw for p, raw in file.items()}
    live = {p: raw for p, raw in desk.items() if p not in silent}
    plan = LoadPlan(Scene.parse("\n".join([BASE[0], *live.values(), ""])),
                    [Change(p, live.get(p), raw) for p, raw in file.items() if p in picked - kept],
                    [p for p in file if p in silent],
                    [("bus 13", sorted(kept)), ("/ch/29/*", sorted(kept)[:1])] if kept else [])
    answered = [raw for p, raw in desk.items() if p not in silent - kept]
    return ("\n".join([BASE[0], *file.values(), ""]), plan, "\n".join([BASE[0], *answered, ""]),
            silent - kept, [p for p in file if p in silent & kept])


def _run(*argv) -> str:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        if rc := main(list(argv)):
            raise AssertionError(f"{argv[0]} exit {rc}: {err.getvalue()}")
    return out.getvalue()


def _listed(paths: list[str]) -> str:
    return ", ".join(paths[:8]) + (" …" if len(paths) > 8 else "")


def expected_text(plan: LoadPlan, diffed: list[dict], silent: set[str], quiet: list[str]) -> list[str]:
    after = {c.path: c.after for c in plan.writes}
    said, body, label = {}, [], None
    for d in diffed:
        p = d["path"]
        moved = ", ".join(f"{f['name']} {f['before']} -> {f['after']}" for f in d["fields"])
        said[p] = ("not answered -> " + " ".join(_values(after[p])) if p in silent
                   else moved + (f"  ({d['note']})" if d["note"] else ""))
        if d["group"] != label:
            label = d["group"]
            body.append(d["label"])
        body.append(f"  {d['what']:<18} {said[p]}")
    labels = {d["path"]: d["label"] for d in diffed}
    out = [f"head amp: {p} {said[p]}" for p in after if p.startswith("/headamp/")]
    out += [f"unmutes: {labels[c.path]}" for c in plan.writes if _MAIN.fullmatch(c.path)
            and c.path not in silent and _values(c.after)[0] == "ON"
            and _values(c.before)[0] == "OFF"]
    held = "a.scn"
    if plan.kept:
        held += " outside the kept lines"
        out.append("kept as the desk holds them: "
                   + ", ".join(f"{what} ({len(ps)} line(s))" for what, ps in plan.kept))
    out += ([f"a load of {held} would write {len(after)} line(s):", *body] if after
            else [f"the desk already holds {held}: a load would write nothing"])
    if silent:
        out.append(f"{len(silent)} path(s) the desk did not answer, which a load would write without "
                   f"knowing what they hold: {_listed([p for p in after if p in silent])}")
    if quiet:
        out.append(f"{len(quiet)} kept path(s) the desk did not answer: {_listed(quiet)}")
    return [*out, "dry run: nothing written"]


def run_prints(seed, n: int) -> tuple[list[str], Counter]:
    problems, seen = [], Counter()
    with tempfile.TemporaryDirectory() as d:
        file, desk = os.path.join(d, "a.scn"), os.path.join(d, "desk.scn")
        for i in range(n):
            text, plan, held, silent, quiet = print_case(
                random.Random(f"print-{seed}-{i}"), i % 10 if i % 10 < 6 else 0)
            for path, body in ((file, text), (desk, held)):
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(body)
            diffed = json.loads(_run("diff", desk, file, "--json"))["changes"]
            if (named := sorted(d["path"] for d in diffed)) != sorted(c.path for c in plan.writes):
                problems.append(f"case {i}: diff names {named}")
            with mock.patch("x32scene.services.load.plan_load", return_value=plan):
                said = _run("load", file, "--ip", "127.0.0.1", "--dry-run").splitlines()
                doc = json.loads(_run("load", file, "--ip", "127.0.0.1", "--dry-run", "--json"))
            want = expected_text(plan, diffed, silent, quiet)
            if said != want:
                problems.append(f"case {i}: {[x for x in zip(said, want, strict=False) if x[0] != x[1]][:2]}"
                                f" of {len(said)} and {len(want)} line(s)")
            rows = [{"path": c.path, "before": c.before, "after": c.after} for c in plan.writes]
            amps = [r for r in rows if r["path"].startswith("/headamp/")]
            on = [_MAIN.fullmatch(r["path"])[1] for r in rows if _MAIN.fullmatch(r["path"])
                  and r["before"] and _values(r["before"])[0] == "OFF" and _values(r["after"])[0] == "ON"]
            whole = {"file": file, "dry_run": True, "writes": rows, "head_amps": amps, "unmutes": on,
                     "unanswered": plan.unanswered,
                     "kept": [{"what": w, "paths": ps} for w, ps in plan.kept]}
            problems += [f"case {i}: --json {k} is {doc.get(k)!r}" for k in whole if doc.get(k) != whole[k]]
            fields = [(len(d["fields"]), d["note"]) for d in diffed]
            seen.update(head_amps=len(amps) > 1, unmutes=len(on) > 1,   # += would drop a 0
                        unanswered=len(silent) > 8, kept_unanswered=len(quiet) > 8,
                        nothing=not rows and not plan.kept, only_kept=not rows and bool(plan.kept),
                        many_fields=any(n > 8 for n, _ in fields),
                        fields_and_note=any(n and note for n, note in fields))
    return problems, seen


class GeneratedPrintTest(unittest.TestCase):
    """One test per seed, added below."""


def _one(seed):
    def test(self):
        problems, seen = run_prints(seed, CASES)
        self.assertEqual(problems[:3], [], f"{len(problems)} problems")
        self.assertEqual([k for k, n in seen.items() if not n], [], seen)
    return test


for _seed in range(4):
    setattr(GeneratedPrintTest, f"test_the_dry_run_prints_the_plan_{_seed}", _one(_seed))


if __name__ == "__main__":
    unittest.main()
