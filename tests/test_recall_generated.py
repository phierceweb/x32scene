"""Generated slices fired onto generated states: the lines the filter covers end as the source
has them, every other line stays as it stood, and a slice with no place in the state changes
nothing. A split line goes back to the scene line and field it came from."""

import random
import re
import unittest
from collections import Counter

from tests.night_inputs import a_band, a_filter, a_house, header_of
from tests.test_snippet_filter import masked_headamps
from x32scene import Scene
from x32scene.model import Line
from x32scene.services.recall import apply_snippet, as_written, differs
from x32scene.services.snippet_filter import filtered_snippet
from x32scene.services.snippets import field_of, snippet_lines

CASES = 40


def scenes_of(rnd):
    """(a state, the scene a slice is cut from): one house, or two of them, each played with."""
    house = a_house(rnd)
    return a_band(rnd, house), a_band(rnd, rnd.choice((house, a_house(rnd))))


def split(ln):
    return [Line.parse(raw) for raw in snippet_lines(ln)]


class GeneratedSliceTest(unittest.TestCase):
    def test_a_slice_moves_what_its_filter_covers_to_the_source_and_nothing_else(self):
        seen = Counter()
        for seed in range(CASES):
            rnd = random.Random(f"slice-{seed}")
            state, source = scenes_of(rnd)
            header = header_of(a_filter(rnd))
            amps = masked_headamps(source, header) if header.eventtyp & 1 else set()
            before, own, raw = as_written(state), as_written(source), {ln.path: ln.raw for ln in state.lines}
            covered = {p for p in own if (p in amps if p.startswith("/headamp/") else header.covers(p))}
            row = filtered_snippet(source, header).scene
            moved = apply_snippet(state, row)
            after = as_written(state)
            with self.subTest(seed=seed):
                self.assertEqual({p: after[p] for p in covered}, {p: own[p] for p in covered})
                self.assertEqual({p: after[p] for p in after.keys() - covered},
                                 {p: before[p] for p in before.keys() - covered})
                self.assertEqual(moved, [p for p in own if p in covered and before[p] != own[p]])
                self.assertEqual(differs(row, state), [])
                touched = {(field_of(p) or (p,))[0] for p in covered}
                self.assertEqual([ln.path for ln in state.lines
                                  if ln.raw != raw[ln.path] and ln.path not in touched], [])
                self.assertEqual(as_written(Scene.parse(state.dump())), after)
            seen["moved" if moved else "still"] += 1
        self.assertGreater(min(seen["moved"], seen["still"]), 0, seen)

    def test_a_slice_with_no_place_in_the_state_changes_nothing(self):
        seen = Counter()
        for seed in range(CASES):
            rnd = random.Random(f"refused-{seed}")
            state, source = scenes_of(rnd)
            subs = [sub for ln in source.lines[1:] for sub in split(ln)]
            fields = rnd.sample([sub for sub in subs if field_of(sub.path)], 6)
            row = [*rnd.sample([sub for sub in subs if sub not in fields], 24), *fields]
            harm = rnd.choice(("none", "no line", "short line", "two values"))
            victim = rnd.choice(fields if harm in ("short line", "two values") else row)
            path, i = field_of(victim.path) or (victim.path, 0)
            if harm == "no line":
                state.lines = [ln for ln in state.lines if ln.path != path]
            elif harm == "short line":
                line = state.get(path)
                line.set_fields(line.padded_fields()[:i])
            elif harm == "two values":
                row[row.index(victim)] = Line.parse(f"{victim.raw} {victim.args[0]}")
            state = Scene.parse(state.dump())
            was, snippet = state.dump(), Scene([Line.parse('#4.0# "row" 0 0 0 0 1'), *row], True)
            with self.subTest(seed=seed, harm=harm, path=victim.path):
                if harm == "none":
                    apply_snippet(state, snippet)
                    held = as_written(state)
                    self.assertEqual({ln.path: held[ln.path] for ln in row}, {ln.path: ln.args for ln in row})
                else:
                    with self.assertRaisesRegex(ValueError, re.escape(path)):
                        apply_snippet(state, snippet)
                    self.assertEqual(state.dump(), was)
            seen[harm] += 1
        self.assertEqual(len(seen), 4, seen)


class GeneratedFieldTest(unittest.TestCase):
    def test_a_split_line_goes_back_to_the_line_and_field_it_came_from(self):
        for seed in range(4):
            scene = a_band(random.Random(f"field-{seed}"), a_house(random.Random(f"field-{seed}")))
            for ln in scene.lines[1:]:
                subs = split(ln)
                if [sub.path for sub in subs] == [ln.path]:
                    self.assertIsNone(field_of(ln.path), ln.path)
                    self.assertEqual(subs[0].args, ln.args)
                    continue
                back = [field_of(sub.path) for sub in subs]
                with self.subTest(seed=seed, line=ln.raw):
                    self.assertEqual({path for path, _ in back}, {ln.path})
                    self.assertEqual(sorted(i for _, i in back), list(range(len(ln.args))))
                    self.assertEqual([sub.args for sub in subs], [[ln.args[i]] for _, i in back])

    def test_any_path_has_a_field_exactly_when_some_line_splits_to_it(self):
        rnd, seen = random.Random("paths"), Counter()
        scene = a_house(rnd)
        lines = [ln.path for ln in scene.lines[1:]]
        paths = [sub.path for ln in scene.lines[1:] for sub in split(ln)]
        words = sorted({part for path in paths for part in path.split("/")})
        fielded = [path for path in paths if path not in lines]
        for _ in range(4000):
            parts = rnd.choice(rnd.choice((lines, paths, fielded))).split("/")
            for _ in range(rnd.choice((0, 1, 1, 2))):
                at = rnd.randrange(1, len(parts) + 1)
                parts[at:at + rnd.randrange(2)] = [rnd.choice(words)] if rnd.random() < 0.7 else []
            path = "/".join(parts)
            whole = Line.parse(" ".join([path.rpartition("/")[0], *(f"v{i}" for i in range(8))]))
            fields = {sub.path: int(sub.args[0][1:]) for sub in split(whole) if sub.path != whole.path}
            want = (whole.path, fields[path]) if path in fields else None
            self.assertEqual(field_of(path), want, path)
            seen["a field" if want else "none"] += 1
        self.assertGreater(min(seen.values()), 500, seen)


if __name__ == "__main__":
    unittest.main()
