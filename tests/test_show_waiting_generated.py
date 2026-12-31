"""Generated nights changed by ``show-edit``, brought up, moved by hand and saved: the desk, its slots, what a
save stops at and what it drops, against a model in dicts."""

import functools
import random
import re
import shlex
import unittest
from collections import Counter
from dataclasses import replace

from tests.live_case import SAFE
from tests.night_changes import Aim, some_edits
from tests.night_desk import NightDesk, unlinked
from tests.night_files import NightFilesCase, said_of
from tests.night_inputs import Night, _donors, _shape, between_steps, desk, fire, on_steps
from tests.night_things import SOURCE, Held, a_thing, is_so, made_another, places, put, value
from x32scene import Scene
from x32scene.model import Line
from x32scene.orchestrators._waiting import before_save, dropped, with_lines
from x32scene.services.snippet_filter import filtered_snippet

HEADER = '#4.0# "X" "" %000000000 1'.ljust(127)


class WaitingGeneratedTest(NightFilesCase):
    file: Held   # each value as the newest file of the band that is up had it when the desk was given it
    had: Held    # the desk then
    unsure: set[str]   # the lines of the band's files that the desk was not given
    either: set[str]   # those a file of the band has between two steps of the desk, which keeps it as either
    fresh: bool        # nothing has moved the desk since the band's rows were fired

    def test_a(self):
        self.nights("a", "on the desk", "an input it has by another slot", "another headamp")

    def test_c(self):
        self.nights("c", "on the desk", "another headamp", "apart headamp")

    def test_h(self):
        self.nights("h", "on the desk", "another headamp", "as it was given, and some waits")

    def test_k(self):
        self.nights("k", "one switch of several", "another headamp", "apart headamp")

    def test_m(self):
        self.nights("m", "on the desk", "not saved again", "another headamp", "apart ch", "apart fx")

    def test_o(self):
        self.nights("o", "on the desk", "not saved again", "another headamp", "apart ch")

    def test_no_hand_on_the_desk(self):
        self.nights("H", "on the desk", "as it was given, and some waits", hands=False)

    def nights(self, which: str, *reached: str, hands: bool = True) -> None:
        self.seen, self.hands = Counter(), hands
        for n in range(3):
            seed = f"waiting-{which}{n}"
            rnd = random.Random(seed)
            night, plan = self.a_plan(seed)
            at = self.found(night, seed)
            self.by_hand(at, unlinked)
            at.lines[SAFE] = f"{SAFE} OFF"
            self.assertEqual(self.told(at, plan, "show-push")[0], 0)
            self.typed = {key: {} for key in ("base", *night.bands)}
            up = rnd.choice(list(night.bands))
            self.go(at, plan, up)
            own = [key for key in night.bands if any(cue["from"] == key for cue in night.plan["cues"])]
            for step, what in enumerate(("edit", "go", "change its rows", "save", "edit", "recall", "change its rows", "save")):
                with self.subTest(seed=seed, step=step, what=what, up=up):
                    if what == "edit":
                        with self.logged(plan):
                            self.edit(rnd, at, night, plan, up)
                    elif what == "go":
                        up = rnd.choice(own if rnd.random() < 0.7 else list(night.bands))
                        self.go(at, plan, up)
                    elif what == "recall":
                        self.recalled(at, plan, up)
                    elif up in own and what == "save":
                        self.save(rnd, at, plan, up)
                    elif up in own:
                        for _ in range(5):
                            if len(self.waiting(at, plan, up)) < 2:
                                with self.logged(plan):
                                    self.edit(rnd, at, night, plan, up, files=True)
            self.save_base(at, plan)
        for kind in (*reached, "in the files", "brought", "nothing to bring", "stopped at them", "dropped either way", "dropped of no row",
                     "dropped of the base", "dropped of its rows", "another ch", "another fx",   # another: what was typed there is another thing on the desk
                     *(["a hand beside it"] if hands else [])):
            self.assertGreater(self.seen[kind], 0, self.seen)

    def alike(self, has: Held, want: Held) -> None:
        self.assertEqual({p: (has.get(p), want.get(p)) for p in has.keys() | want.keys() if has.get(p) != want.get(p)}, {})

    def slots(self, at: NightDesk) -> dict[str, Held]:
        return {slot: desk(scene) for slot, scene in at.held.items() if slot.startswith("snippet")}

    def edit(self, rnd: random.Random, at: NightDesk, night: Night, plan: str, up: str, *, files: bool = False) -> None:
        cues = [cue for cue in night.plan["cues"] if cue["from"] == up or not files]
        aim = Aim(rnd, replace(night, plan=night.plan | {"cues": cues}))
        edits = a_thing(rnd, aim) if files and rnd.random() < 0.6 else some_edits(rnd, aim)
        argv = [word for edit in edits for word in ("--edit", shlex.join(edit))]
        was, slots, kept = self.holds(at), self.slots(at), self.files(plan)
        if files or rnd.random() < 0.5 or not any(cue["from"] == up for cue in night.plan["cues"]):
            rc, _, _ = self.run_cli("show-edit", plan, *argv)
            self.alike(self.holds(at), was)
            self.seen["in the files"] += rc == 0
            return
        before = self.newest(plan, up)
        want = self.on_a_file(at, edits)
        rc, out, err = self.told(at, plan, "show-edit", *argv, "--up", up, "--careful", "--anyway")
        if want is None or rc:
            self.assertEqual((rc, self.files(plan)), (1, kept), out + err)
            self.alike(self.holds(at), was)
            return
        self.alike(self.holds(at), want)
        self.assertEqual(self.slots(at), slots)
        self.seen["on the desk"] += want != was
        self.fresh = False
        for path, now in self.newest(plan, up).items():
            given = [n != b for n, b in zip(now, before[path], strict=True)]
            for held, new in ((self.file, now), (self.had, want[path])):
                held[path] = tuple(n if g else h for g, n, h in zip(given, new, held[path], strict=True))

    def on_a_file(self, at: NightDesk, edits: list[list[str]]) -> Held | None:
        """What the edit commands make of a file of the desk; None when one refuses."""
        path, out = self.dir / "desk.scn", self.dir / "edited.scn"
        path.write_text("\n".join([HEADER, *(raw for p, raw in at.lines.items() if p != SAFE)]) + "\n")
        for edit in edits:
            if self.run_cli(edit[0], str(path), *edit[1:], "-o", str(out), "--force")[0]:
                return None
            path.write_text(out.read_text())
        return desk(Scene([ln for ln in Scene.load(str(path)).lines if ln.path.startswith("/")]))

    def go(self, at: NightDesk, plan: str, key: str) -> None:
        night = self.night(plan)
        rows, band = dict(enumerate(night.rows)), night.bands[key].rows
        numbers = [row.number - 2 for row in band]
        was, slots = self.holds(at), self.slots(at)
        fired = was
        for n in numbers:
            fired = fired | slots[f"snippet/{n:03d}"]
        want = fire(was, band)
        off = {path for path in want if fired[path] != want[path]}
        rc, out, err = self.told(at, plan, "show-go", key)
        self.assertEqual(err, "")
        carried = set().union(*(desk(row.slice.scene) for row in band))
        left = {path: fired[path] for path in off - carried}   # of a slot alone: a head amp, once a source moved in the files
        if rc and "\nbrought " not in out:   # a line that is as no earlier file has it, or one of a slot alone
            self.assertTrue(any(re.match("/headamp|/ch/../(config|preamp)", path) for path in off), off)
            self.assertEqual((self.holds(at), self.slots(at)), (fired, slots))
            self.seen["not all waiting"] += 1
            self.given(at, plan, key, slots=True)
            return
        self.assertEqual((rc, " they do not write moved" in out), (int(bool(left)), bool(left)), out)
        self.alike(self.holds(at), want | left)
        self.assertEqual("\nbrought " in out, bool(off), out)
        saved = {int(n) - 2 for n in re.findall(r"^row (\d+) .* saved again$", out, re.M)}
        header = night.base.scene.lines[0].raw
        now = Scene.parse("\n".join([header, *(raw for p, raw in at.lines.items() if p != SAFE)]) + "\n")
        self.assertEqual(saved, {n for n in numbers if off & set(desk(rows[n].slice.scene))
                                 and desk(filtered_snippet(now, rows[n].slice.header).scene) == desk(rows[n].slice.scene)})
        for n, row in rows.items():
            self.alike(self.slots(at)[f"snippet/{n:03d}"],
                       desk(row.slice.scene) if n in saved else slots[f"snippet/{n:03d}"])
        self.seen["brought" if off else "nothing to bring"] += 1
        self.seen["left by a slot"] += bool(left)
        self.seen["not saved again"] += len({n for n in numbers if off & set(desk(rows[n].slice.scene))} - saved)
        self.given(at, plan, key)

    def recalled(self, at: NightDesk, plan: str, key: str) -> None:
        """``key``'s rows fired by a hand at the desk, each slot as it is."""
        for row in self.night(plan).bands[key].rows:
            at.fire(row.number - 1)
        self.given(at, plan, key, slots=True)

    def given(self, at: NightDesk, plan: str, key: str, *, slots: bool = False) -> None:
        """The desk was given what the rows ``key`` recalls carry of its newest file; with ``slots``, of
        the files their slots were saved from."""
        night, had = self.night(plan), self.holds(at)
        rows = {n: row for n, row in enumerate(night.rows) if row in night.bands[key].rows}
        self.file, self.had, self.fresh = self.newest(plan, key), had, True
        self.unsure = {path for row in night.rows if row.band == key and row not in rows.values()
                       for path in desk(row.slice.scene)}
        if slots:
            for n, row in rows.items():   # one that a slot lacks: a head amp, once a source moved in the files
                carries = desk(row.slice.scene).keys()
                self.unsure |= carries - self.slots(at)[f"snippet/{n:03d}"].keys()
                self.file |= {path: had[path] for path in carries}

    def save(self, rnd: random.Random, at: NightDesk, plan: str, key: str) -> None:
        self.hand(rnd, at, plan, key)
        waits, was, slots, files = self.waiting(at, plan, key), self.holds(at), self.slots(at), self.files(plan)
        night, pull = self.night(plan), self.pull(at)
        named = before_save(night, key, pull)
        names = self.agreed(named, waits, self.unsure | self.either)
        lost, rest = (self.agreed(dropped(night, key, on), self.lost(plan, key, held), self.either).keys()
                      for on, held in ((pull, was), (with_lines(pull, named), was | names)))   # rest: once what waits is brought
        rows = {path for row in self.night(plan).rows if row.band == key for path in desk(row.slice.scene)}
        new, then = self.newest(plan, key), was | names
        for path, typed in self.typed[key].items():
            given = functools.reduce(lambda args, place: put(args, place, value(new[path], place)), typed, then[path])
            self.seen[f"another {path.split('/')[1]}"] += not all(is_so(new, then | {path: given}, path, place) for place in typed)
            self.seen["one switch of several"] += path in names and names[path] != new[path] and path.endswith("/grp")
            by = (SOURCE, None)
            self.seen["an input it has by another slot"] += path.endswith("/config") and by in typed and (
                was[path][SOURCE] != new[path][SOURCE] and is_so(new, was, path, by))
        self.seen["as it was given, and some waits"] += self.fresh and bool(names)
        for path, _ in self.apart:   # as it was given, and what was typed there is another thing now
            self.seen[f"apart {path.split('/')[1]}"] += 1
        rc, out, err = self.told(at, plan, "show-save", key)
        self.assertEqual(err, "")
        if "not saved: the desk looks like" in out:
            self.assertFalse(self.fresh)
            self.seen["not the band"] += 1
            return
        self.assertEqual(said_of(out, "not saved:"), len(names), out)
        if names:
            self.assertEqual(said_of(out, "either way the save drops"), len(rest), out)
            self.seen["stopped at them"] += 1
            self.seen["dropped either way"] += bool(rest)
            self.seen["a hand beside it"] += any(was[p] != self.had[p] for p in names)
            self.assertEqual((rc, self.holds(at), self.slots(at), self.files(plan)), (1, was, slots, files))
            flag = rnd.choice(("--bring", "--bring", "--anyway"))
            rc, out, err = self.told(at, plan, "show-save", key, flag)
            self.assertEqual(err, "")
            names, rest = ({}, lost) if flag == "--anyway" else (names, rest)
        self.assertIn("saved, not recalled", out)
        self.assertEqual(said_of(out, "this save drops"), len(rest), out)
        self.seen["dropped of its rows"] += len(rest & rows)
        self.seen["dropped of no row"] += len(rest - rows)
        self.typed[key] = {}
        self.alike(self.holds(at), was | names)
        for n, row in enumerate(self.night(plan).rows):
            if row.band == key:   # cut from the pull just kept, which is the desk
                self.alike(self.slots(at)[f"snippet/{n:03d}"], desk(row.slice.scene))
                self.assertLessEqual(desk(row.slice.scene).items(), self.holds(at).items())
        self.given(at, plan, key)
        self.unsure = set()

    def hand(self, rnd: random.Random, at: NightDesk, plan: str, key: str) -> None:
        """Lines moved on the desk, no value to what a file of ``key`` has: put back, it reads as waiting."""
        scenes = [Scene.load(str(path)) for path in (*self.kept_in(plan, key), self.night(plan).plan.bands[key].scene)]
        files, waits = [desk(scene) for scene in scenes], self.waiting(at, plan, key)
        self.either = set().union(*map(between_steps, scenes))
        if not self.hands:
            return

        def turn(path: str, to: list[str]) -> bool:
            ln = Line.parse(at.lines[path])
            ln.set_fields(to)
            on_steps(ln)
            if ln.raw == at.lines[path] or any(value(file[p], place) == value(now, place) for p, now in desk(Scene([ln])).items()
                                               for place in places(self.had[p], now) for file in files):
                return False
            at.lines[path], self.fresh = ln.raw, False
            return True
        for path in rnd.sample([p for p in at.lines if p != SAFE], rnd.choice((0, 2, 30))):
            turn(path, rnd.choice(_donors()[_shape(Line.parse(at.lines[path]))]))
        beside = [p for p in at.lines if any(f"{path}/".startswith(f"{p}/") for path in waits)]
        for path in beside if rnd.random() < 0.8 else ():   # one value of a line that has one waiting
            ln = Line.parse(at.lines[path])
            fields, i, ways = ln.padded_fields(), rnd.randrange(len(ln.args)), _donors()[_shape(ln)]
            any(turn(path, [*fields[:i], to[i], *fields[i + 1:]]) for to in rnd.sample(ways, min(8, len(ways))))
        for path in sorted(self.typed[key]) if rnd.random() < 0.8 else ():
            if rnd.random() < 0.7 and (way := made_another(rnd, self.newest(plan, key), at.lines, self.holds(at), path)):
                turn(*way)
        self.by_hand(at, unlinked)

    def waiting(self, at: NightDesk, plan: str, key: str) -> Held:
        """{line: the desk's values with those that wait put in}, over ``key``'s rows: a value waits when a file has
        changed it since the desk was given it, no hand has moved it, and writing it makes so what was not."""
        night, held, file = self.night(plan), self.holds(at), self.newest(plan, key)
        says = {path: row.band for row in night.bands[key].rows for path in desk(row.slice.scene)}
        new = {path: value for row in night.rows if row.band == key
               for path, value in desk(row.slice.scene).items() if says.get(path, key) == key}
        left = [(path, at) for path, args in new.items() if args != held[path] for at in places(self.file[path], args)
                if value(held[path], at) == value(self.had[path], at) != value(args, at)]
        on, before = held, None
        while left != before:
            before, left = left, []
            for path, at in before:
                then = on | {path: put(on[path], at, value(new[path], at))}
                if not is_so(file, on, path, at) and is_so(file, then, path, at):
                    on = then
                else:
                    left.append((path, at))
        self.apart = left
        return {path: args for path, args in on.items() if args != held[path]}


if __name__ == "__main__":
    unittest.main()
