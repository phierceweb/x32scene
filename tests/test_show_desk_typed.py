"""The desk commands on generated nights as a person types them (``tests/typed_nights.py``): the
house links pairs, the plan protects lines and the desk holds another show. Between changeovers
and saves, lines and links are moved on the desk by hand; what each command says is held to what
the desk then holds."""

import copy
import dataclasses
import random
import re
import unittest
from collections import Counter

from tests.edit_inputs import LINKS
from tests.night_desk import NightDesk, NightDeskCase, body, paired
from tests.night_inputs import Night, _donors, _shape, a_night, desk, fire, off, on_a_few_strips, on_steps
from tests.test_changeover_generated import pair_problems
from tests.typed_nights import Typed, a_name, nothing_to_settle, selected
from x32scene import Scene
from x32scene.model import Line

EMPTY_ROW = '0 "" 0 -1 -1 0 1 0 0'


class TypedDeskTest(NightDeskCase):
    def test_a_row_a_linked_pair_undoes(self):
        self.a_night_that_reaches(498, "another show", "another snippet", "another row", "a row past the last",
                                  "landed", "a row undone", "moved from a band's value")

    def test_what_bands_left(self):
        self.a_night_that_reaches(540, "another show", "another snippet", "another row", "a row past the last",
                                  "landed", "left", "moved from a band's value")

    def test_protected_lines_and_a_base_saved_with_a_bands_lines(self):
        self.a_night_that_reaches(335, "another scene", "landed", "landed after row 1", "protected", "moved",
                                  "a band saved", "the base saved", "with a band's lines")

    def a_night_that_reaches(self, n: int, *kinds: str) -> None:
        """A push, then five times something moved by hand and a changeover or a save."""
        rnd = random.Random(f"typed-{n}")
        typed = Typed(rnd, nothing_to_settle(rnd, on_a_few_strips(random.Random(f"strips {n}"), a_night(rnd))), self.dir.resolve(), pulls="pulls")
        typed.save(accept=["*"])
        at = self.found(typed.night, f"typed-{n}")
        seen = Counter(self.push(rnd, at, typed))
        for step in range(5):
            key = rnd.choice(list(typed.night.bands))
            self.hand(rnd, at)
            with self.subTest(step=step, key=key):
                if rnd.random() < 0.6:
                    seen.update(self.go(at, typed, key, rnd.random() < 0.3))
                else:
                    seen.update(self.save(at, typed, rnd.choice((key, key, None))))
        self.assertEqual([kind for kind in kinds if not seen[kind]], [], seen)

    def hand(self, rnd: random.Random, at: NightDesk) -> None:
        """Lines moved on the desk, and now and then a pair of its strips linked or unlinked."""
        for path in rnd.sample([p for p in at.lines if p not in LINKS.values()], rnd.choice((1, 8, 60))):
            line = Line.parse(at.lines[path])
            line.set_fields(rnd.choice(_donors()[_shape(line)]))
            on_steps(line)
            at.store(path, line.raw)
        if rnd.random() < 0.4:
            links, i = LINKS["/ch"], rnd.randrange(16)
            self.by_hand(at, lambda mix: mix.get(links).set_arg(i, "OFF" if mix.get(links).args[i] == "ON" else "ON"),
                         paired)

    def push(self, rnd: random.Random, at: NightDesk, typed: Typed) -> list[str]:
        """Over whatever show the desk has; what of it was in the way."""
        names = [typed.base or "base", *(cue["name"] for cue in typed.plan["cues"])]
        slots = {"scene/000": names[0]} | {f"snippet/{n:03d}": name for n, name in enumerate(names[1:])}
        rows = {f"cue/{n:03d}": name for n, name in enumerate(names)}
        at.memory["show"][0] = rnd.choice(("", typed.show, a_name(rnd, (typed.show,))))
        way = [("show", "", at.memory["show"][0])] * (at.memory["show"][0] not in ("", typed.show))
        for kind, fields in (("scene", ["", 0]), ("snippet", [1, 2, 0, 0]), ("cue", [0, -1, 7])):
            for n in rnd.sample((0, 1, 2, 3, 55, 99), rnd.choice((0, 3))):
                slot = f"{kind}/{n:03d}"
                name = rnd.choice((a_name(rnd), a_name(rnd), (slots | rows).get(slot, "mine")))
                at.hold(slot, name, *fields)
                at.held[slot] = Scene.parse("")
                if (slots | rows).get(slot, name) != name or kind == "cue" and slot not in rows:
                    way.append((kind, str(n), name) if kind != "cue" else ("row", str(n + 1), name))
        mix, memory, held = body(at.scene()), copy.deepcopy(at.memory), dict(at.held)
        rc, out, err = self.told(at, str(typed.path), "show-push")
        if way:
            self.assertEqual((rc, err, at.sent, at.writes, at.memory), (1, "", [], [], memory))
            stop, *told = out.split("\nWhat a slot holds ")[0].split("\n")
            self.assertEqual(stop, "not pushed: the desk holds something else where this show goes")
            told = [(line.split()[0].rstrip("s"), *one) for line in told for one in re.findall(r'(\d*) ?"([^"]*)"', line)]
            self.assertCountEqual(told, way)
            rc, out, err = self.told(at, str(typed.path), "show-push", "--replace")
        self.assertEqual((rc, err, out.splitlines()[-1]), (0, "", "the show is on the desk and every row landed"))
        self.assertEqual(body(at.scene()), mix)
        show = dict(re.findall(r"^(cue/\d{3}) (.*)$", self.night(str(typed.path)).files()[f"{typed.show}.shw"], re.M))
        for slot in memory:
            if slot.startswith("cue/"):
                self.assertEqual(at.line(slot).split(" ", 1)[1], show.get(slot, EMPTY_ROW), slot)
            elif slot != "show" and slot not in slots:
                self.assertEqual((at.memory[slot], at.held.get(slot)), (memory[slot], held.get(slot)), slot)
        return ["a row past the last" if kind == "row" and int(n) > len(rows) else f"another {kind}"
                for kind, n, _ in way]

    def split_on(self, links: Scene, night: Night) -> int:
        """The linked pairs of ``links`` that rows of the night cannot leave as they have them."""
        live = dataclasses.replace(night, house=links)
        return sum(len({both for *_, both in pair_problems(live, cue, row)})
                   for cue, row in zip(night.plan["cues"], night.rows().values(), strict=True))

    def to_move(self, typed: Typed, held: dict, key: str, reset: bool) -> list[str]:
        """What each row that is about to be fired will move on a desk that holds ``held``."""
        night, rows, said = typed.night, typed.night.rows(), []
        own, places = selected(night.plan["protect"][0], night.house), [*rows]
        fired = [(1, typed.base or "base", desk(night.house))] * reset + [
            (places.index(cue) + 2, typed.cues[cue], fire({}, [rows[cue]])) for cue in night.plan["bands"][key]["recall"]]
        for number, name, lines in fired:
            moves = {path for path, value in lines.items() if held.get(path) != value}
            mine = "" if not moves & own else ", the engineer's own" if moves <= own else (
                f", {len(moves & own)} of them the engineer's own")
            count = f"{len(moves)} line{'s' * (len(moves) > 1)}" if moves else "nothing"
            said.append(f"{f'row {number}':<10}{name}: {count} to move{mine}")
            held = held | lines
        return said

    def go(self, at: NightDesk, typed: Typed, key: str, reset: bool) -> list[str]:
        night, name = typed.night, typed.keys[key]
        rows, house, was = night.rows_of(), desk(night.house), at.scene()
        want = fire(house if reset else desk(was), rows[key])
        rc, out, err = self.told(at, str(typed.path), "show-go", name, *["--reset"] * reset)
        now, (ahead, after) = desk(at.scene()), out.split("\nfiring ")
        undone = off(now, want)
        self.assertEqual((rc, err), (int(bool(undone)), ""), out)
        self.assertEqual([line for line in ahead.splitlines() if line.startswith("row ")],
                         self.to_move(typed, desk(was), key, reset))
        if not reset:   # row 1 brings the base's links, and a pair is judged on the links before it
            self.assertEqual(ahead.count(" a pair the desk links"), self.split_on(was, night))
        if undone:
            links = (night.house if reset else was).get(LINKS["/ch"]).args
            self.assertTrue(all(links[(int(path[4:6]) - 1) // 2] == "ON" for path in undone if path.startswith("/ch/")))
            self.assertEqual({path[:4] for path in undone}, {"/ch/"})
            carried = undone & (set(want) if reset else set(fire({}, rows[key])))
            self.assertEqual(sum(map(int, re.findall(r"^row \d+ .*: (\d+) lines? off", after, re.M))), len(carried))
            self.assertEqual("\nmoved meanwhile" in after, undone != carried)
            return ["a row undone" if carried else "only its pair moved"]
        self.assertEqual(out.splitlines()[-1], f"{name} is on the desk: every row landed")
        stray = off(want, fire(house, rows[key]))
        own = stray & selected(night.plan["protect"][0], at.scene())
        writes = [fire({}, r) for r in rows.values()]
        left = {p for p in stray - own if any(lines.get(p) == want[p] for lines in writes)}
        told = [sum(map(int, re.findall(rf"^{what}: (\d+) line", after, re.M)))
                for what in (r"left by .*, accepted", "the engineer's own")]
        self.assertEqual((told, "\nmoved on the desk, in none of " in after),
                         ([len(left), len(own)], bool(stray - own - left)))
        return [kind for kind, has in (("landed", not reset), ("landed after row 1", reset), ("left", left),
                                       ("protected", own), ("moved", stray - own - left),
                                       ("moved from a band's value", (stray - own - left) & set().union(*writes))) if has]

    def save(self, at: NightDesk, typed: Typed, key: str | None) -> list[str]:
        """The slots of a band, or of the base for None."""
        night, name = typed.night, typed.keys[key] if key else "base"
        seen = ["a band saved" if key else "the base saved"]
        if key and key not in [cue["from"] for cue in night.plan["cues"]]:
            return []
        mix, slots = at.scene(), {slot: body(scene) for slot, scene in at.held.items()}
        was = {cue: desk(row.slice.scene) for cue, row in night.rows().items()}
        rows, before, pulls = night.rows_of(), desk(night.house), set(self.kept_in(str(typed.path), name))
        rc, out, err = self.told(at, str(typed.path), "show-save", name, "--anyway")
        self.assertEqual((err, body(at.scene())), ("", body(mix)))
        self.assertIn("\nsaved, not recalled: ", out)
        [pull] = set(self.kept_in(str(typed.path), name)) - pulls
        self.assertEqual(body(Scene.load(str(pull))), body(mix))
        kept = Scene.parse("\n".join([night.house.lines[0].raw, *body(mix), ""]))
        if key:
            night.bands[key] = kept
            settle = self.split_on(mix, night) or any(set(row.lines) & selected(night.plan["protect"][0], night.bands[row.band])
                                                      for row in night.rows().values())
        else:
            brought = {p: v for p, v in desk(kept).items() if before.get(p) != v}
            theirs = any(fire({}, r).get(p) == v for r in rows.values() for p, v in brought.items())
            seen += ["with a band's lines"] * (theirs and not self.split_on(mix, night))
            settle = self.split_on(mix, night) or theirs
            typed.night = dataclasses.replace(night, house=kept)
            self.assertEqual(body(at.held["scene/000"]), body(mix))
        self.assertEqual(rc, int(bool(settle)), out)
        now = {(n, typed.cues[cue["name"]]): (desk(row.slice.scene), was[cue["name"]]) for n, (cue, row) in
               enumerate(zip(night.plan["cues"], night.rows().values(), strict=True), start=2) if cue["from"] == key}
        said = {row: sum(old.get(path) != value for path, value in lines.items())
                for row, (lines, old) in (now or {(1, typed.base or "base"): (before, desk(mix))}).items()}
        self.assertEqual([line for line in out.splitlines() if re.match(r"row \d+ .* saved, ", line)],
                         [f"{f'row {n}':<10}{cue} saved, " + (f"{moved} line{'s' * (moved > 1)} changed" if moved else "as it was")
                          for (n, cue), moved in said.items()])
        for slot, (cue, row) in enumerate(zip(night.plan["cues"], night.rows().values(), strict=True)):
            held = at.held[f"snippet/{slot:03d}"]
            if cue["from"] == key:
                self.assertEqual(desk(held), desk(row.slice.scene), cue["name"])
            else:
                self.assertEqual(body(held), slots[f"snippet/{slot:03d}"], cue["name"])
        return seen


if __name__ == "__main__":
    unittest.main()
