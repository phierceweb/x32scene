"""``show-setup`` on generated nights as a person types them (``tests/typed_nights.py``): it stops
for what the plan has in the way and nothing else, what it offers settles the lines it is printed
for, and what it writes is that night's show. A scene file with something wrong in it ends in one
line and no file, or in a show."""

import functools
import json
import random
import re
import shlex
import unittest
from collections import Counter
from contextlib import chdir
from fnmatch import fnmatchcase

from tests.night_inputs import a_night, desk, fire, off
from tests.setup_case import SetupCase
from tests.test_changeover_generated import pair_problems
from tests.typed_nights import FAULTS, Typed, nothing_to_settle, selected
from x32scene import Scene
from x32scene.services.show import read_show

SEEDS = range(8)
STOPS = {"no file", "CRLF", "Latin-1", "empty", "a snippet", "no header"}   # the other faults leave a scene
OFFERS = ("or accept them: ", "or accept it: ", 'or add to "accept": ')


def offered(out: str) -> list[str]:
    """The patterns a report prints to accept, joined over the lines it breaks them on."""
    found = []
    for lead in OFFERS:
        for m in re.finditer(re.escape(lead), out):
            indent = " " * (m.end() - out.rfind("\n", 0, m.end()) - 1)
            words, *more = out[m.end():].split("\n")
            for line in more:
                if not line.startswith(indent) or not line.strip():
                    break
                words += f" {line.strip()}"
            found += json.loads(f"[{words}]" if lead == OFFERS[2] else words.partition(": ")[2])
    return found


class TypedCase(SetupCase):
    def typed(self, seed: str, *, settled: bool = False, **kw) -> Typed:
        rnd = random.Random(seed)
        folder = self.dir.resolve() / rnd.choice(("n", "a b", "é")) / seed
        folder.mkdir(parents=True)
        night = nothing_to_settle(rnd, a_night(rnd)) if settled else a_night(rnd)
        return Typed(rnd, night, folder, **kw)

    def setup_in(self, typed: Typed, *flags: str) -> tuple[int, str, str, dict[str, str]]:
        """The command as typed in the plan's folder; its files, by name."""
        with chdir(typed.folder):
            rc, out, err = self.run_cli("show-setup", typed.path.name, "-o", "show", *flags)
        made = typed.folder / "show"
        return rc, out, err, {p.name: p.read_text(encoding="utf-8") for p in made.iterdir()} if made.exists() else {}


class SoundNightTest(TypedCase):
    def test_what_stops_it_and_what_it_writes(self):
        seen = Counter()
        for n in SEEDS:
            typed = self.typed(f"setup-{n}", settled=n % 2 == 1)
            with self.subTest(n=n):
                rc, out, err, files = self.setup_in(typed)
                left = self.stops(typed, rc, out, err, files, seen)
                if left:
                    self.assertEqual({p for p in set().union(*left.values())
                                      if any(fnmatchcase(p, a) for a in offered(out))}, set().union(*left.values()))
                    typed.save(accept=offered(out))
                    rc, out, err, files = self.setup_in(typed)
                    self.assertNotIn(" that nobody has accepted", out)
                    seen["accepted and written"] += rc == 0
                if rc == 0:
                    seen["order"] += self.the_show(typed, files)
                    self.the_page(typed, files["night.md"])
        self.assertGreater(min(seen[k] for k in ("leaves", "protects", "pairs", "accepted and written", "order")), 0, seen)

    def stops(self, typed, rc, out, err, files, seen) -> dict[str, set[str]]:
        """Hold what the report says is in the way to the plan; the lines each band leaves."""
        night, rows = typed.night, typed.night.rows()
        fired, house = night.rows_of(), desk(night.house)
        ends = {key: fire(house, fired[key]) for key in fired}
        left = {by: set().union(*(off(fire(ends[by], fired[into]), ends[into]) for into in fired)) for by in fired}
        left = {typed.keys[by]: paths for by, paths in left.items() if paths}
        carry = [typed.cues[name] for name, row in rows.items()
                 if any(set(row.lines) & selected(entry, night.bands[row.band]) for entry in night.plan["protect"])]
        split = [{both for *_, both in pair_problems(night, cue, row)}
                 for cue, row in zip(night.plan["cues"], rows.values(), strict=True)]
        last = out.split("\nnot written: ")[1] if rc else ""
        self.assertEqual(re.findall(r"(\S+) leaves lines in ", last), list(left))
        self.assertEqual(re.findall(r'row \d+ "(.*)" carries \d+ protected', last), carry)
        self.assertEqual(last.count(" a pair the base links"), sum(map(len, split)))
        self.assertEqual((rc, err, bool(files)), (int(bool(last)), "", not last))
        seen.update({"leaves": bool(left), "protects": bool(carry), "pairs": any(split)})
        return left

    def the_show(self, typed: Typed, files: dict[str, str]) -> bool:
        """Its files, held to the plan; whether the order of some band's rows matters."""
        plan, names = typed.plan, [cue["name"] for cue in typed.plan["cues"]]
        slots = {name: f"{typed.show}.{n:03d}.snp" for n, name in enumerate(names)}
        self.assertEqual(sorted(files), sorted([f"{typed.show}.shw", f"{typed.show}.000.scn", "night.md",
                                                *slots.values(), *(f"{key}.state.scn" for key in plan["bands"])]))
        show = read_show(files[f"{typed.show}.shw"])
        self.assertEqual((show.name, [cue.name for cue in show.of("cue")]), (typed.show, [typed.base or "base", *names]))
        house = desk(Scene.parse(files[f"{typed.show}.000.scn"]))
        self.assertEqual(house, desk(typed.night.house))
        order = False
        for key, band in plan["bands"].items():
            lines = [desk(Scene.parse(files[slots[cue]])) for cue in band["recall"]]
            ends, backwards = (functools.reduce(dict.__or__, way, house) for way in (lines, lines[::-1]))
            self.assertEqual(off(desk(Scene.parse(files[f"{key}.state.scn"])), ends), set(), key)
            order |= ends != backwards
        return order

    def the_page(self, typed: Typed, page: str) -> None:
        """Its commands, read as a shell does in the folder it was made from, are on this plan and
        its bands."""
        commands = [shlex.split(line) for line in page.splitlines() if line.startswith("x32scene ")]
        self.assertTrue(commands)
        for _, name, path, *words in commands:
            self.assertTrue((typed.folder / path).is_file(), path)
            if name.startswith("show-"):
                self.assertEqual(typed.folder / path, typed.path)
                self.assertLessEqual({w for w in words if not w.startswith("-")}, {*typed.plan["bands"], "base"})
        for row in re.findall(r"^\| \d+ \|.*$", page, re.M):
            self.assertEqual(len(re.findall(r"(?<!\\)\|", row)), 7, row)


class FaultyFileTest(TypedCase):
    def test_one_line_and_no_file_or_a_show(self):
        for fault in FAULTS:
            for n in range(2):
                typed = self.typed(f"faulty-{n}-{fault}", fault=fault)
                with self.subTest(fault=fault, n=n):
                    rc, out, err, files = self.setup_in(typed)
                    if fault in STOPS or err:
                        self.assertEqual((rc, out, len(err.splitlines()), files), (1, "", 1, {}))
                        self.assertTrue(err.startswith("x32scene: "), err)
                    else:
                        self.assertEqual(bool(files), rc == 0)
                        self.assertEqual("\nnot written: " in out, rc == 1)


if __name__ == "__main__":
    unittest.main()
