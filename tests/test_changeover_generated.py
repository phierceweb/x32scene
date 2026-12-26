"""Generated nights: wherever the desk has been, a band's rows end at its reference on every
line they write, and whatever else is off it is a line the night says some band leaves. What
the night suggests, a row or a pattern, settles the lines it is printed for and no other."""

import random
import unittest
from collections import Counter
from fnmatch import fnmatchcase

from tests.edit_inputs import LINKS
from tests.night_inputs import a_band, a_filter, a_night, desk, fire, header_of, named, off
from tests.test_snippet_filter import masked_headamps
from x32scene.services.changeover import (accept_patterns, carrier, cut, leaves, not_carried,
                                          protected, reference, split_pairs)
from x32scene.services.snippets import classify

CASES = 15


def night_of(seed: str):
    rnd = random.Random(seed)
    return rnd, a_night(rnd)


def pair_problems(night, cue, row):
    """The linked pairs ``row`` cannot leave as it has them, from the names its cue spells."""
    strips, out = named(cue), set()
    for family, line in LINKS.items():
        for i, linked in enumerate(night.house.get(line).args):
            odd, even = (f"{family}/{n:02d}" for n in (2 * i + 1, 2 * i + 2))
            held = [{path.removeprefix(side): args for path, args in desk(row.slice.scene).items()
                     if path.startswith(f"{side}/")} for side in (odd, even)]
            if linked != "ON" or not held[0] and not held[1]:
                continue
            if (odd in strips) != (even in strips):
                out.add((odd, even, False) if odd in strips else (even, odd, False))
            elif night.bands[row.band].get(line).args[i] != "ON":
                shared = [{sub: args[:2] + args[3:] if sub[1:5] == "mix/" and sub[5:].isdigit() else args
                           for sub, args in side.items() if sub not in ("/config", "/mix/pan")}
                          for side in held]
                if shared[0] != shared[1]:
                    out.add((odd, even, True))
    return out


class GeneratedChangeoverTest(unittest.TestCase):
    def test_rows_end_at_the_reference_and_the_rest_is_what_some_band_leaves(self):
        seen = Counter()
        for seed in range(CASES):
            rnd, night = night_of(f"walk-{seed}")
            rows, house = night.rows_of(), desk(night.house)
            wants = {key: desk(reference(night.house, rows[key])) for key in rows}
            left = {(by, into): leaves(night.house, rows[by], rows[into]).lines
                    for by in rows for into in rows if by != into}
            with self.subTest(seed=seed):
                for key, want in wants.items():
                    writes = {path for row in rows[key] for path in row.lines}
                    self.assertEqual(want, fire(house, rows[key]))
                    self.assertFalse(off(want, house) - writes)
                    anywhere = fire(desk(a_band(rnd, night.house)), rows[key])
                    self.assertFalse(off(anywhere, want) & writes)
                for (by, into), lines in left.items():
                    held = fire(fire(house, rows[by]), rows[into])
                    self.assertEqual({path: held[path] for path in off(held, wants[into])},
                                     {path: desk(row.slice.scene)[path] for path, row in lines.items()},
                                     (by, into))
                    seen["nothing" if not lines else "something"] += 1
                walk = rnd.choices(list(rows), k=6)
                held = house
                for key in walk:
                    held = fire(held, rows[key])
                    for path in off(held, wants[key]):
                        by = [x for x in rows if x != key and path in left[x, key]
                              and desk(left[x, key][path].slice.scene)[path] == held[path]]
                        self.assertTrue(by, f"{path} is off after {walk}")
                        seen["off after a walk"] += 1
        self.assertGreater(min(seen[k] for k in ("nothing", "something", "off after a walk")), 5, seen)

    def test_a_suggested_row_carries_what_was_left_and_names_whole_pairs(self):
        seen = Counter()
        for seed in range(CASES):
            _, night = night_of(f"carrier-{seed}")
            rows = night.rows_of()
            for by in rows:
                for into in rows:
                    lines = leaves(night.house, rows[by], rows[into]).lines
                    if by == into or not lines:
                        continue
                    source = night.bands[into]
                    got = carrier(source, lines, [], night.house)
                    after = lines
                    if got.lines:
                        row = cut(night.house, source, number=9, band=into, header=got.header)
                        after = leaves(night.house, rows[by], [*rows[into], row]).lines
                        self.assertFalse([p for p in split_pairs(night.house, source, row) if not p.both])
                    with self.subTest(seed=seed, by=by, into=into):
                        self.assertEqual(set(after), set(got.beyond))
                        every = header_of({"filter": ["Preamp HA"], "strips": ["ch"]})
                        self.assertFalse(set(got.beyond) & masked_headamps(source, every))
                        self.assertTrue(all(path.startswith("/headamp/") for path in got.beyond))
                    seen["some beyond" if got.beyond else "carried"] += 1
        self.assertGreater(min(seen["carried"], seen["some beyond"]), 0, seen)

    def test_not_carried_is_where_a_bands_own_scene_and_its_reference_differ(self):
        seen = Counter()
        for seed in range(CASES):
            _, night = night_of(f"missed-{seed}")
            for key, rows in night.rows_of().items():
                source, state = night.bands[key], reference(night.house, rows)
                missed = [c.path for c in not_carried(source, state)]
                got = carrier(source, missed, [], night.house)
                with self.subTest(seed=seed, band=key):
                    self.assertEqual(set(missed), off(desk(source), desk(state)))
                    self.assertEqual(len(missed), len(set(missed)))
                    if got.lines:
                        rows = [*rows, cut(night.house, source, number=9, band=key, header=got.header)]
                    after = not_carried(source, reference(night.house, rows))
                    self.assertEqual([c.path for c in after], got.beyond)
                    self.assertTrue(all(classify(p) is None or p.startswith("/headamp/")
                                        for p in got.beyond), got.beyond)
                seen["whole" if not missed else "missed"] += 1
        self.assertGreater(min(seen["whole"], seen["missed"]), 0, seen)

    def test_accept_patterns_set_their_lines_aside_and_match_no_other(self):
        for seed in range(CASES):
            rnd, night = night_of(f"accept-{seed}")
            every, rows = list(desk(night.house)), night.rows_of()
            some = {*rnd.sample(every, 40), *rnd.sample([p for p in every if "/ch/2" in p], 60)}
            patterns = accept_patterns(some)
            with self.subTest(seed=seed):
                self.assertEqual({p for p in every if any(fnmatchcase(p, q) for q in patterns)}, some)
            for by in rows:
                for into in rows:
                    if by != into and (lines := list(leaves(night.house, rows[by], rows[into]).lines)):
                        some = rnd.sample(lines, rnd.randint(0, len(lines)))
                        got = leaves(night.house, rows[by], rows[into], accept=accept_patterns(some))
                        with self.subTest(seed=seed, by=by, into=into):
                            self.assertEqual(set(got.accepted), set(some))
                            self.assertEqual(set(got.lines), set(lines) - set(some))

    def test_a_split_pair_is_one_side_named_or_two_written_apart(self):
        seen = Counter()
        for seed in range(CASES):
            _, night = night_of(f"pairs-{seed}")
            for cue, row in zip(night.plan["cues"], night.rows().values(), strict=True):
                got = split_pairs(night.house, night.bands[row.band], row)
                with self.subTest(seed=seed, cue=cue["name"]):
                    self.assertEqual({(p.strip, p.other, p.both) for p in got}, pair_problems(night, cue, row))
                    self.assertEqual(len(got), len({p.strip for p in got}))
                seen.update("apart" if p.both else "split" for p in got)
        self.assertGreater(min(seen["apart"], seen["split"]), 5, seen)

    def test_a_protected_line_is_one_its_entry_selects_from_the_bands_scene(self):
        for seed in range(CASES):
            rnd, night = night_of(f"protect-{seed}")
            source, entries = night.bands["red"], [header_of(a_filter(rnd)) for _ in range(2)]
            amps = [masked_headamps(source, h) if h.eventtyp & 1 else set() for h in entries]
            every = list(desk(source))
            want = [p for p in every if any(p in own if p.startswith("/headamp/") else h.covers(p)
                                            for h, own in zip(entries, amps, strict=True))]
            with self.subTest(seed=seed):
                self.assertEqual(protected(source, entries, every), want)


if __name__ == "__main__":
    unittest.main()
