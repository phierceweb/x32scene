"""``show-save``'s first stop on generated nights: what it says the desk looks like, against a count over the
files the desk was given its lines from."""

import functools
import json
import random
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from tests.night_desk import NightDeskCase, paired
from tests.night_inputs import a_band, desk, fire
from x32scene import Scene
from x32scene.orchestrators._looks import nearer
from x32scene.orchestrators._waiting import _held_by
from x32scene.orchestrators.show_night import pull_path
from x32scene.services.recall import apply_snippet


def fired(state: Scene, rows: list) -> Scene:
    out = Scene.parse(state.dump())
    for row in rows:
        apply_snippet(out, row.slice.scene)
    return out


class UnfiredGeneratedTest(NightDeskCase):
    def test_r(self):
        self.nights("r")

    def test_w(self):
        self.nights("w")

    def nights(self, which: str) -> None:
        seen = Counter()
        for n in range(8):
            seed = f"unfired-{which}{n}"
            rnd, (_, plan) = random.Random(seed), self.a_plan(seed)
            was = now = self.night(self.of_more_rows(rnd, plan))
            if n % 2:
                now = self.changed(rnd, was, plan)
            with mock.patch("x32scene.orchestrators._waiting._held_by", functools.cache(_held_by)):
                for key, band in was.bands.items():
                    for missed in [None, *band.rows]:
                        for over in (was.base.scene, *(b.reference for k, b in was.bands.items() if k != key)):
                            self.one(rnd, was, now, key, over, missed, seen, seed)
        self.assertGreater(min(seen[k] for k in ("itself", "another", "a row", "a row, and more after it", "some waiting", "as before the change",
                                                 "told otherwise by the newest files", "told otherwise with those left out",
                                                 "a third for the second's sake")), 0, seen)

    def changed(self, rnd: random.Random, was, plan: str):
        """The night once some lines of each band's rows are changed in a file named as ``show-edit`` names one."""
        was.plan.pulls.mkdir()
        for key, band in was.bands.items():
            scene, other = Scene.load(str(band.source.path)), a_band(rnd, was.base.scene)
            rows = {f"{path}/" for row in was.rows if row.band == key for path in desk(row.slice.scene)}
            mine = [ln for ln in scene.lines[1:] if any(path.startswith(f"{ln.path}/") for path in rows)]
            tell = [ln for ln in mine if ln.args != was.base.scene.get(ln.path).args]
            for ln in (rnd.sample(mine, min(len(mine), rnd.choice((2, 20, 200)))) if rnd.random() < 0.5 else
                       rnd.sample(tell, max(0, len(tell) - rnd.randint(1, 3)))):
                ln.take(other.get(ln.path))
            paired(scene).save(str(pull_path(was.plan.pulls, key, edit=True)))
        return self.night(plan)

    def one(self, rnd, was, now, key, over, missed, seen, seed) -> None:
        pull = fired(over, [row for row in was.bands[key].rows if row is not missed])
        rows = {path: row.band for row in was.bands[key].rows for path in desk(row.slice.scene)}
        if (hand := rnd.random()) < 0.2:   # by hand, to the base's: each line of the band's that the files have as before
            for ln in pull.lines[1:]:
                of = {band for path, band in rows.items() if f"{path}/".startswith(f"{ln.path}/")}
                if of and all(n.bands[band].source.scene.get(ln.path).args == was.bands[band].source.scene.get(ln.path).args
                              for n in (was, now) for band in of):
                    ln.take(was.base.scene.get(ln.path))
            paired(pull)
        elif hand < 0.6:   # to anything
            other = a_band(rnd, was.base.scene)
            for ln in rnd.sample(pull.lines[1:], rnd.choice((2, 40, 400))):
                ln.take(other.get(ln.path))
            paired(pull)
        with self.subTest(seed=seed, key=key, missed=missed and missed.number):
            seen[self.judged(was, now, key, pull, seen)] += 1

    def of_more_rows(self, rnd: random.Random, path: str) -> str:
        """The plan with each band recalling most of its cues, whoever they are cut from."""
        plan = json.loads(Path(path).read_text())
        names = [cue["name"] for cue in plan["cues"]]
        for band in plan["bands"].values():
            band["recall"] = rnd.sample(names, max(1, len(names) - rnd.randint(0, 1)))
        band["recall"] += [name for name in names if name not in band["recall"]]
        Path(path).write_text(json.dumps(plan))
        return path

    def judged(self, was, night, key: str, pull: Scene, seen: Counter) -> str:
        """A line is off when a value of it is neither what its row had nor what the row has now; one the row did
        not carry before is held to what it has now."""
        rows, held = night.bands[key].rows, desk(pull)
        paths = set(fire({}, rows))

        def states(lines: dict) -> dict:
            """{(over what, the row not fired): the desk's lines}, and the band itself under None; ``lines`` are each row's."""
            def fires(state: dict, fired: list) -> dict:
                return functools.reduce(lambda has, row: has | lines[row.number], fired, state)
            base = lines["base"]
            over = {"base": base} | {k: fires(base, b.rows) for k, b in night.bands.items() if k != key}
            return {None: fires(base, rows)} | {(k, None): state for k, state in over.items()} | {
                (k, row.number): fires(state, [r for r in rows if r is not row]) for k, state in over.items() for row in rows}
        now = {row.number: desk(row.slice.scene) for row in night.rows}
        had = {row.number: desk(row.slice.scene) for row in was.rows}
        new = states(now | {"base": desk(night.base.scene)})
        old = states({n: {p: had[n].get(p, v) for p, v in lines.items()} for n, lines in now.items()} | {"base": desk(was.base.scene)})

        def itself(counts: dict) -> bool:
            return counts[None] <= min(n for what, n in counts.items() if what)
        off = {what: sum(any(h not in one for h, *one in zip(held[p], old[what][p], new[what][p], strict=True))
                         for p in paths) for what in old}
        waits = {p for p in paths if any(o == h != n for o, n, h in zip(old[None][p], new[None][p], held[p], strict=True))}
        newest = {what: sum(new[what][p] != held[p] for p in paths) for what in new}
        without = {what: sum(new[what][p] != held[p] for p in paths - waits) for what in new}
        seen["some waiting"] += bool(waits)
        seen["told otherwise by the newest files"] += itself(newest) != itself(off)
        seen["told otherwise with those left out"] += itself(without) != itself(off)
        seen["as before the change"] += off == {what: sum(old[what][p] != held[p] for p in paths) for what in old}
        got = nearer(night, key, pull)
        for near, others in ((got, [n for what, n in off.items() if what]),
                             (nearer(night, key, pull, unfired=False), [n for what, n in off.items() if what and not what[1]])):
            self.assertEqual(near is None, off[None] <= min(others))
            if near:
                self.assertEqual((near.lines, near.off, near.own), (len(paths), min(others), off[None]))
        if got is None:
            return "itself"
        self.assertEqual(got.off, off[got.key, got.row and got.row.number])
        self.assertEqual(got.row is None, min(n for what, n in off.items() if what and not what[1]) == got.off)   # the simpler is told first
        if got.row is None:
            return "another"
        start = fired(pull, [r for r in rows if r is not got.row])
        mended = desk(fired(start, [got.row, *got.again]))
        self.assertEqual({p: mended[p] for p in paths}, {p: v for p, v in fire({}, rows).items() if p in paths})
        self.assertEqual(got.again, sorted(got.again, key=rows.index))
        late, *after = (now[row.number] for row in rows[rows.index(got.row):])
        seen["a third for the second's sake"] += len(got.again) > sum(any(late.get(p, v) != v for p, v in lines.items()) for lines in after)
        return "a row, and more after it" if got.again else "a row"


if __name__ == "__main__":
    unittest.main()
