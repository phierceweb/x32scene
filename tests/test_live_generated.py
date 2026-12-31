"""Generated runs of ``live`` and ``load`` on desks varied in links, mutes, groups and faults, each held to
what the edit commands make of a file of the desk, then undone one by one."""

import json
import random
import re
import shlex
import unittest
import unittest.mock
from collections import Counter
from types import SimpleNamespace

from tests.edit_inputs import LINKS, PREF
from tests.live_case import SAFE, UndoCase
from tests.night_changes import Aim, some_edits
from tests.show_desk import ShowDesk
from x32scene.model import Line, Scene

HEADER = '#4.0# "X" "" %000000000 1'.ljust(127)
Lines = dict[str, list[str]]


def values(desk: ShowDesk) -> Lines:
    return {path: Line.parse(raw).args for path, raw in desk.lines.items() if path != SAFE}


def off(was: Lines, now: Lines) -> set[str]:
    return {path for path in was if was[path] != now[path]}


def to_be_careful_of(was: Lines, now: Lines) -> set[str]:
    """By hand, apart from the source: head amps, the patch, and what lets a muted thing be heard."""
    out = set()
    for path in off(was, now):
        a, b = was[path], now[path]
        first = path.split("/")[1]
        if first in ("headamp", "outputs") or path.startswith(("/config/routing", "/config/userrout")):
            out.add(path)
        elif re.fullmatch(r"/(ch|auxin)/\d\d/config", path) and a[3] != b[3]:
            out.add(path)
        elif (path.endswith("/mix") or re.fullmatch(r"/dca/\d", path)) and (a[0], b[0]) == ("OFF", "ON"):
            out.add(path)
        elif path.endswith("/grp"):
            dcas, groups = ([n for n, (x, y) in enumerate(zip(a[i][:0:-1], b[i][:0:-1], strict=True))
                             if (x, y) == ("1", "0")] for i in (0, 1))
            if any(was[f"/dca/{n + 1}"][0] == "OFF" for n in dcas) or any(was["/config/mute"][n] == "ON" for n in groups):
                out.add(path)
    return out


class LiveGeneratedTest(UndoCase):
    def test_runs_and_undos_a(self):
        self.nights(range(0, 5))

    def test_runs_and_undos_b(self):
        self.nights(range(5, 10))

    def test_runs_and_undos_c(self):
        self.nights(range(10, 15))

    def test_runs_and_undos_d(self):
        self.nights(range(15, 20))

    def nights(self, seeds: range) -> None:
        self.seen = Counter()
        for n in seeds:
            with self.subTest(n=n):
                self.kept = self.dir / f"undo {n}"
                with unittest.mock.patch.dict("os.environ", {"X32SCENE_UNDO": str(self.kept)}):
                    self.night(random.Random(f"live {n}"))
        self.assertEqual([kind for kind in ("written", "stopped", "by hand") if not self.seen[kind]], [], self.seen)

    def night(self, rnd: random.Random) -> None:
        desk = self.a_desk(rnd)
        done = []
        for _ in range(3):
            if rnd.random() < 0.7:
                done += self.a_live(rnd, desk)
            else:
                done += self.a_load(rnd, desk)
        for before, run in reversed(done):
            self.an_undo(rnd, desk, before, run)
        self.assertEqual(self.on(desk, "undo")[0], 1)

    def a_desk(self, rnd: random.Random) -> ShowDesk:
        def flags(n: int, p: float) -> str:
            return " ".join("ON" if rnd.random() < p else "OFF" for _ in range(n))
        lines = [f"/config/mute {flags(6, 0.4)}", f"/config/linkcfg {flags(len(PREF), 0.7)}",
                 *(f"/dca/{n} {rnd.choice(('ON', 'OFF'))} -3.0" for n in range(1, 9))]
        lines += [f"{path} {flags(n, 0.5)}" for path, n in zip(LINKS.values(), (16, 4, 4, 8, 3), strict=True)
                  if rnd.random() < 0.5]
        lines += [f"/ch/{ch:02d}/mix OFF -8.0 ON +0 OFF -oo" for ch in rnd.sample(range(1, 33), 8)]
        lost = [f"/ch/{rnd.randint(1, 32):02d}/eq/1"] if rnd.random() < 0.3 else []
        return self.desk(*lines, safe=rnd.choice(("ON", "OFF")), mute_first_read=lost)

    def on_a_file(self, desk: ShowDesk, edits: list[list[str]]) -> Lines | None:
        """What the commands make of a file of the desk; None when one refuses."""
        path, out = self.dir / "desk.scn", self.dir / "edited.scn"
        path.write_text("\n".join([HEADER, *(raw for at, raw in desk.lines.items() if at != SAFE)]) + "\n")
        for edit in edits:
            if self.run_cli(edit[0], str(path), *edit[1:], "-o", str(out), "--force")[0]:
                return None
            path.write_text(out.read_text())
        return {ln.path: ln.args for ln in Scene.load(str(path)).lines[1:]}

    def edits(self, rnd: random.Random, desk: ShowDesk) -> list[list[str]]:
        scene = Scene.parse("\n".join(raw for at, raw in desk.lines.items() if at != SAFE) + "\n")
        return some_edits(rnd, Aim(rnd, SimpleNamespace(house=scene, plan={"cues": []})))

    def a_live(self, rnd: random.Random, desk: ShowDesk) -> list[tuple[Lines, dict]]:
        edits = self.edits(rnd, desk)
        want, was, writes = self.on_a_file(desk, edits), values(desk), len(desk.writes)
        flags = ["--careful"] if rnd.random() < 0.7 else []
        rc, out, err = self.on(desk, "live", *map(shlex.join, edits), *flags, "--json")
        now = values(desk)
        if want is None:
            self.assertEqual((rc, out, err.count("\n"), now), (1, "", 1, was), err)
            self.seen["refused"] += 1
            return []
        self.assertEqual(err, "")
        doc, moves, careful = json.loads(out), off(was, want), to_be_careful_of(was, want)
        self.assertEqual({c["path"] for c in doc["changes"]}, moves)
        self.assertEqual({c["path"] for c in doc["careful"]}, careful)
        ignored = desk.lines[SAFE].endswith("ON") and any(
            was[f"/main/{m}/mix"][1] != want[f"/main/{m}/mix"][1] for m in ("st", "m"))
        if ignored or careful and not flags:
            self.assertEqual((rc, now, len(desk.writes), doc["undo"]), (1, was, writes, None))
            self.seen["stopped"] += 1
            return []
        astray = {c["path"] for c in doc["not_held"] + doc["moved_besides"]}
        self.assertEqual(off(want, now), astray)
        self.assertEqual({c["path"] for c in doc["not_held"]}, astray & moves)
        self.assertEqual(rc, 1 if astray & moves else 0)
        if not moves:
            self.assertEqual((len(desk.writes), doc["undo"]), (writes, None))
            return []
        self.seen["written"] += 1
        return [(was, self.checked_run(was, moves))]

    def a_load(self, rnd: random.Random, desk: ShowDesk) -> list[tuple[Lines, dict]]:
        want = self.on_a_file(desk, self.edits(rnd, desk))
        was = values(desk)
        rc, _, _ = self.on(desk, "load", str(self.dir / "desk.scn"))
        moved = off(was, want) if want else set()
        if want is not None:
            self.assertEqual(rc, 1 if off(want, values(desk)) else 0)
        runs = self.runs()
        if not runs or runs[0]["command"][0] != "load" or runs[0]["folder"] in self.told:
            self.assertEqual(moved, set())
            return []
        self.seen["written"] += 1
        return [(was, self.checked_run(was, moved))]

    @property
    def told(self) -> set:
        return self.__dict__.setdefault("_told", set())

    def checked_run(self, was: Lines, moves: set[str]) -> dict:
        """The newest run, which holds each line that was written as it was before."""
        run = self.runs()[0]
        self.told.add(run["folder"])
        before = {ln.path: ln.args for ln in Scene.load(str(run["folder"] / "before.scn")).lines[1:]}
        self.assertLessEqual(moves, set(before))
        self.assertEqual({p: was[p] for p in before}, before)
        return run | {"paths": set(before)}

    def an_undo(self, rnd: random.Random, desk: ShowDesk, before: Lines, run: dict) -> None:
        after = {ln.path: ln.args for ln in Scene.load(str(run["folder"] / "after.scn")).lines[1:]}
        if rnd.random() < 0.3:
            path = rnd.choice(sorted(p for p in run["paths"] if len(before[p]) > 1))
            desk.lines[path] = " ".join([path, *before[path][:-1], "7"])
            self.seen["by hand"] += 1
        was, writes = values(desk), len(desk.writes)
        astray = {p for p in run["paths"] if was[p] not in (before[p], after[p])}
        rc, out, _ = self.on(desk, "undo")
        self.assertIn(f"undo of {run['when']}", out)
        if astray:
            self.assertEqual((rc, len(desk.writes)), (1, writes), out)
            self.assertEqual({p for p in astray if f"\n  {p}\n" in out}, astray)
            rc, out, _ = self.on(desk, "undo", "--anyway")
        now = values(desk)
        held = {p for p in run["paths"] if now[p] == before[p]}
        self.assertEqual(rc, 0 if held == run["paths"] else 1, out)
        besides = {p for p in off(was, now) if p not in run["paths"]}
        self.assertEqual("moved besides" in out, bool(besides), out)
        if rc:   # a pair whose sides were not alike: the desk links them whatever is written
            self.assertTrue(all(p.startswith("/ch/") for p in run["paths"] - held))
            self.seen["not held"] += 1
            path = run["folder"] / "run.json"
            path.write_text(json.dumps(json.loads(path.read_text()) | {"undone": True}))


if __name__ == "__main__":
    unittest.main()
