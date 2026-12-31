"""``show-edit`` on generated nights as a person types them (``tests/typed_nights.py``): the scenes written,
what is refused, each changed line's heading, each new value that is printed, and the night ``show-setup`` builds."""

import json
import random
import re
import shlex
import unittest
from collections import Counter
from contextlib import chdir
from dataclasses import replace
from fnmatch import fnmatchcase
from pathlib import Path

from tests.night_changes import Aim, a_band_plan, a_copy, own_ways, some_edits
from tests.night_inputs import Night, a_night, desk, fire, off, on_a_few_strips
from tests.setup_case import SetupCase
from tests.test_changeover_generated import pair_problems
from tests.told_lines import SEND, SOURCE, another_effect, of_strip, reads, told
from tests.typed_nights import Typed, nothing_to_settle, selected
from x32scene import Scene
from x32scene.services.recall import as_written
from x32scene.services.transforms import retitle_scene

# what a changed line can meet on the desk
BESIDE = "a value the change did not move, and the desk has another"
STEP = "a value the desk keeps as the step beside it"
OFF = "a send switched off, at another level there"
SLOT = "the same input by another slot"
PATCH = "the very line, its slot on another input there"
HALF = "what moved of a send, and not the half it is told with"
PATCHED = "the slot, on another input there, beside a value the desk has not"
EFFECT = "an effect's settings, and another effect"
GROUP = "the group that was given, and not one the band has besides"
EVERY = ("row", "base", "other", "nowhere", "written", "built", "added", "leaves", BESIDE)
RUNS = {   # way, settled before -> of nights 0 to 119 the fewest that reach what any does, besides ``EVERY`` this
    ("copy", True): ((17, 42, 67, 86, 104), ("own", "unchanged", EFFECT, GROUP, HALF, OFF, PATCH, STEP)),
    ("copy", False): ((23, 28, 52, 71, 72, 79, 119),
                      ("unsettled", "protected", "pairs", "unchanged", EFFECT, GROUP, HALF, PATCH, STEP)),
    ("edit", True): ((6, 23, 24, 38, 54, 90, 98, 99, 101),
                     ("refused by a scene", "unchanged", GROUP, HALF, PATCH, PATCHED, SLOT, STEP)),
    ("edit", False): ((11, 29, 49, 62, 79, 85, 101, 105),
                      ("unsettled", "own", "protected", "refused by a scene", "unchanged", EFFECT, GROUP, STEP)),
    ("plan", True): ((6, 18, 51, 71, 95), ("own", "refused by a scene", "unchanged", HALF, OFF, STEP)),
    ("plan", False): ((36, 63, 67, 95, 104), ("unsettled", "refused by a scene", HALF, OFF, STEP)),
}
STAMP = r"\d{4}-\d\d-\d\d \d{6}"


class ShowEditGeneratedTest(SetupCase):
    def test_lines_copied_into_a_settled_night(self):
        self.a_run("copy", True)

    def test_lines_copied_into_an_unsettled_night(self):
        self.a_run("copy", False)

    def test_edits_of_a_settled_night(self):
        self.a_run("edit", True)

    def test_edits_of_an_unsettled_night(self):
        self.a_run("edit", False)

    def test_a_band_plan_on_a_settled_night(self):
        self.a_run("plan", True)

    def test_a_band_plan_on_an_unsettled_night(self):
        self.a_run("plan", False)

    def a_run(self, way: str, settled: bool) -> None:
        self.seen = Counter()
        nights, kinds = RUNS[way, settled]
        for n in nights:
            rnd = random.Random(f"{way}-{settled}-{n}")
            with self.subTest(way=way, settled=settled, n=n):
                self.one(rnd, way, self.a_plan(rnd, f"{way} {n}", settled=settled))
        self.assertEqual([kind for kind in (*EVERY, *kinds) if not self.seen[kind]], [], self.seen)

    def a_plan(self, rnd: random.Random, name: str, *, settled: bool) -> Typed:
        folder = self.dir.resolve() / name
        folder.mkdir()
        night = own_ways(rnd, on_a_few_strips(rnd, a_night(rnd)))
        night = nothing_to_settle(rnd, night) if settled else night
        for title, scene in (("The house", night.house), *night.bands.items()):
            retitle_scene(scene, title)
        typed = Typed(rnd, night, folder, pulls=rnd.choice(("pulls", "kept/pulls")))
        if settled:
            typed.save(accept=sorted({path for _, path in in_the_way(night, ())[0]}))
        for key in ("protect", "_why"):
            if not typed.plan[key] or rnd.random() < 0.3 and not night.plan["protect"]:
                del typed.plan[key]
        typed.save()
        return typed

    def one(self, rnd: random.Random, way: str, typed: Typed) -> None:
        names = {"base": "base", **{typed.keys[key]: key for key in typed.night.bands}}   # as typed: as made
        scenes = {name: typed.night.house if key == "base" else typed.night.bands[key] for name, key in names.items()}
        source = rnd.choice(list(names)) if way == "copy" else None
        asked = [name for name in names if name != source]
        flags = []
        if rnd.random() < 0.6:
            some = rnd.sample(asked, rnd.randint(1, len(asked)))
            asked = [name for name in asked if name in some]
            flags = [word for name in rnd.sample(asked, len(asked)) for word in ("--to", name)]
        words, alone = self.said(rnd, way, source, scenes, typed.night, typed.folder)
        made = {name: alone(scenes[name]) for name in asked}
        old = self.files(typed)
        with chdir(typed.folder):
            if rnd.random() < 0.3:
                dry = self.run_cli("show-edit", typed.path.name, *words, *flags, "--dry-run")
                self.assertEqual(self.files(typed), old)
            rc, out, err = self.run_cli("show-edit", typed.path.name, *words, *flags)
            if "dry" in locals():
                self.assertEqual((dry[0], dry[2]), (rc, err))
        new = {path: text for path, text in self.files(typed).items() if path not in old}
        self.assertEqual({path: text for path, text in self.files(typed).items() if path in old}, old)
        if None in made.values():
            self.assertEqual((rc, out, len(err.splitlines()), new), (1, "", 1, {}))
            self.seen["refused by a scene"] += 1
            return
        self.assertEqual(err, "")
        after = replace(typed.night, house=made.get("base", typed.night.house), bands={
            key: made.get(typed.keys[key], scene) for key, scene in typed.night.bands.items()})
        accept = typed.plan.get("accept", ())
        was, now = in_the_way(typed.night, accept), in_the_way(after, accept)
        self.seen["unsettled"] += any(was)
        adds = [kind for kind, a, b in zip(("leaves", "protected", "pairs"), was, now, strict=True) if b - a]
        if adds:
            self.assertEqual((rc, new), (1, {}), out)
            self.assertIn("the change adds what stops show-setup:\n", out)
            last = out[out.index("\nnot written: "):]
            self.assertEqual([kind for kind, said in (("leaves", " leaves lines in "), ("protected", " protected line"),
                                                      ("pairs", " a pair the base links")) if said in last], adds)
            self.seen.update(["added", *adds])
            return
        self.assertEqual(rc, 0, out)
        self.assertEqual("unsettled before this change, and still: " in out, any(now))
        changed = {name: scene for name, scene in made.items() if scene.dump() != scenes[name].dump()}
        self.assertEqual({re.fullmatch(rf"(\S+) {STAMP} edit\.scn", path.name)[1]: text for path, text in new.items()},
                         {name: scene.dump() for name, scene in changed.items()})
        self.assertEqual({path.parent for path in new}, {typed.folder / typed.pulls} if new else set())
        self.seen["written"] += bool(new)
        self.seen["unchanged"] += len(changed) < len(made)
        for name in asked:
            block = re.search(rf"^{re.escape(name)} +made on.*?(?=\n\n|\Z)", out, re.M | re.S)[0]
            said, lands = told(block), self.lands(typed, after, names[name], scenes[name], made[name])
            self.assertEqual({head: n for head, (n, _) in said.items()}, Counter(head for head, *_ in lands), block)
            for head, path, words in lands:
                text = of_strip(said[head][1], path)
                self.assertEqual([w for w in words if text and f" {w} " not in text], [], f"{path}\n{block}")
        self.the_next_command(typed, after, rnd, settled=not any(now))

    def said(self, rnd, way, source, scenes, night, folder):
        """The change in the words of ``show-edit``, and what its command alone makes of a scene:
        None when it refuses."""
        src, dst, out = (folder / f"alone {name}.scn" for name in ("src", "dst", "out"))

        def run(scene: Scene, *steps: list[str]) -> Scene | None:
            text = scene.dump()
            for step in steps:
                dst.write_text(text, encoding="utf-8")
                rc, _, _ = self.run_cli(*step, "-o", str(out), "--force")
                if rc:
                    return None
                text = out.read_text(encoding="utf-8")
            return Scene.parse("\n".join([scene.lines[0].raw, *text.split("\n")[1:]]))

        aim = Aim(rnd, night)
        if way == "copy":
            words = a_copy(rnd, aim)
            src.write_text(scenes[source].dump(), encoding="utf-8")
            return ["--from", source, *words], lambda sc: run(sc, ["transplant", str(src), str(dst), *words])
        if way == "edit":
            edits = some_edits(rnd, aim)
            return ([word for edit in edits for word in ("--edit", shlex.join(edit))],
                    lambda sc: run(sc, *([edit[0], str(dst), *edit[1:]] for edit in edits)))
        plan = folder / "band plan.json"
        plan.write_text(json.dumps(a_band_plan(rnd, aim)), encoding="utf-8")
        return ["--band-plan", plan.name], lambda sc: run(sc, ["band-setup", str(dst), str(plan)])

    def files(self, typed: Typed) -> dict[Path, str]:
        return {p: p.read_text(encoding="utf-8") for p in typed.folder.rglob("*")
                if p.is_file() and not p.name.startswith("alone ")}

    def lands(self, typed: Typed, night: Night, key: str, old: Scene, new: Scene) -> list[tuple]:
        """(heading, line, how its moved values are told) for each line of ``new`` that ``old`` has not. The desk
        has a line when it holds it, or one that reads the same in all that is told, and is told as it reads."""
        was, now, file, out = as_written(old), as_written(new), desk(new), []
        rows = [] if key == "base" else night.rows_of()[key]
        held = file if key == "base" else fire(desk(night.house), rows)
        own = set().union(*(selected(entry, new) for entry in night.plan["protect"]))
        for path in [path for path in now if now[path] != was[path]]:
            want, has = file[path], held[path]
            moved = [i for i, (a, b) in enumerate(zip(was[path], now[path], strict=True)) if a != b]
            kept = [n if a == b else b for n, a, b in zip(now[path], want, has, strict=True)]
            mine, theirs = ([reads(path, i, line, was[path], lines) for i in moved]
                            for line, lines in ((now[path], file), (kept, held)))
            other = another_effect(path, file, held)
            there = not other and (want == has or mine == theirs)
            by = next((row for row in reversed(rows) if path in row.lines), None)
            if by is not None:
                head = ("row" if there else "other", str(by.number), typed.cues[by.name])
            elif there:
                head = ("base", "1", typed.base or "base")
            else:
                head = ("own" if path in own else "nowhere", "", "")
            out.append((head, path, theirs if there else mine))
            self.seen[head[0]] += 1
            self.meets(path, moved, was[path], now[path], want, has, there=there, other=other, alike=mine == theirs)
        return out

    def meets(self, path: str, moved: list[int], was, now, want, has, *, there: bool, other: bool, alike: bool) -> None:
        still = all(want[i] == has[i] for i in moved)
        send, source = SEND.fullmatch(path), SOURCE.fullmatch(path)
        for kind, met in (
                (BESIDE, there and still and want != has), (PATCH, there and not alike),
                (STEP, there and any(now[i] != has[i] == want[i] for i in moved)),
                (OFF, there and not still and send), (SLOT, there and not still and source),
                (HALF, not there and still and send), (PATCHED, not there and still and source),
                (EFFECT, other and still),
                (GROUP, not there and path.endswith("/grp") and all(
                    w == h for a, w, h in zip("".join(was), "".join(want), "".join(has), strict=True) if a != w))):
            self.seen[kind] += bool(met)

    def the_next_command(self, typed: Typed, night: Night, rnd: random.Random, *, settled: bool) -> None:
        show = typed.folder / "show"
        rc, out, err = self.run_cli("show-setup", str(typed.path), "-o", str(show))
        self.assertEqual((rc, err), (0 if settled else 1, ""), out)
        if settled:
            self.seen["built"] += 1
            for key, rows in night.rows_of().items():
                got = desk(Scene.load(str(show / f"{typed.keys[key]}.state.scn")))
                self.assertEqual(off(got, fire(desk(night.house), rows)), set())


def in_the_way(night: Night, accept) -> tuple[set, set, set]:
    """What stops a build: lines a band leaves in another, protected lines a row carries, and
    sides of a linked pair a row splits."""
    rows, fired, house = night.rows(), night.rows_of(), desk(night.house)
    ends = {key: fire(house, fired[key]) for key in fired}
    left = {((by, into), path) for by in fired for into in fired if by != into
            for path in off(fire(ends[by], fired[into]), ends[into])
            if not any(fnmatchcase(path, pattern) for pattern in accept)}
    carried = {(name, path) for name, row in rows.items() for entry in night.plan["protect"]
               for path in set(row.lines) & selected(entry, night.bands[row.band])}
    split = {(cue["name"], side) for cue, row in zip(night.plan["cues"], rows.values(), strict=True)
             for side, *_ in pair_problems(night, cue, row)}
    return left, carried, split


if __name__ == "__main__":
    unittest.main()
