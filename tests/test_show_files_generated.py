"""The files of a generated night, read as text: row 1's scene and then the slots a band's rows
name, fired in its order, make the scene written beside them for that band, and the night stops
for exactly what its rows leave, split or carry."""

import json
import random
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tests.night_inputs import a_night, desk, fire, header_of, off
from tests.test_changeover_generated import pair_problems
from x32scene import Scene
from x32scene.orchestrators._plan_files import load_plan
from x32scene.orchestrators.show_night import build_night
from x32scene.services.load import refuse_unloadable
from x32scene.services.recall import as_written
from x32scene.services.show import read_show
from x32scene.services.show_check import check_show
from x32scene.services.snippet_filter import filtered_snippet

CASES = 8
CUE = re.compile(r'^cue/(\d{3}) (\d+) "([^"]*)" 0 (-?\d+) (-?\d+) ', re.M)


def build(seed: str):
    """(the plan as typed, the night built from it off disk)."""
    night = a_night(random.Random(seed))
    with tempfile.TemporaryDirectory() as folder:
        for name, scene in (night.bands | {"house": night.house}).items():
            scene.save(f"{folder}/{name}.scn")
        path = Path(folder, "plan.json")
        path.write_text(json.dumps(night.plan), encoding="utf-8")
        return night, build_night(load_plan(path))


class GeneratedFilesTest(unittest.TestCase):
    def test_the_files_alone_make_each_band(self):
        for seed in range(CASES):
            drawn, night = build(f"files-{seed}")
            files = night.files()
            cues = {name: (int(row), int(number), int(scene), int(snippet))
                    for row, number, name, scene, snippet in CUE.findall(files["Generated.shw"])}
            slots = [cue["name"] for cue in drawn.plan["cues"]]
            with self.subTest(seed=seed):
                self.assertEqual(cues, {"House": (0, 100, 0, -1)} | {
                    name: (n + 1, (n + 2) * 100, -1, n) for n, name in enumerate(slots)})
                self.assertEqual(check_show(read_show(files["Generated.shw"]), "Generated",
                                            files.__getitem__), [])
                self.assertEqual(desk(Scene.parse(files["Generated.000.scn"])), desk(drawn.house))
                for key, band in drawn.plan["bands"].items():
                    held = desk(drawn.house)
                    for cue in band["recall"]:
                        held |= desk(Scene.parse(files[f"Generated.{cues[cue][3]:03d}.snp"]))
                    state = Scene.parse(files[f"{key}.state.scn"])
                    refuse_unloadable(state)
                    self.assertEqual(desk(state), held, key)
                self.assertEqual(len(files), 2 + len(slots) + len(drawn.bands))

    def test_a_night_stops_for_what_its_rows_leave_split_or_carry(self):
        """Each finding is worked out here from the desk's lines and the names the plan spells."""
        seen = Counter()
        for seed in range(CASES):
            drawn, night = build(f"stop-{seed}")
            rows, cues, house = drawn.rows_of(), drawn.plan["cues"], desk(drawn.house)
            ends = {key: fire(house, rows[key]) for key in rows}
            leaving = [by for by in rows
                       if any(off(fire(ends[by], rows[into]), ends[into]) for into in rows if by != into)]
            pairs = [{both for *_, both in pair_problems(drawn, cue, row)}
                     for cue, row in zip(cues, drawn.rows().values(), strict=True)]
            carry = [name for name, row in drawn.rows().items()
                     if any(set(row.lines) & set(as_written(filtered_snippet(
                         drawn.bands[row.band], header_of(entry)).scene)) for entry in drawn.plan["protect"])]
            with self.subTest(seed=seed):
                self.assertEqual([why.split()[0] for why in night.blocking if " leaves lines in " in why], leaving)
                self.assertEqual([why.split('"')[1] for why in night.blocking if " protected line" in why], carry)
                self.assertEqual(sum(" a pair the base links" in why for why in night.blocking),
                                 sum(map(len, pairs)))
                self.assertEqual(len(night.blocking), len(leaving) + len(carry) + sum(map(len, pairs)))
                if not leaving:
                    held = house
                    for key in random.Random(seed).choices(list(rows), k=5):
                        held = fire(held, rows[key])
                        self.assertEqual(held, desk(night.bands[key].reference), key)
            seen.update({"leaves": bool(leaving), "nothing left": not leaving, "carries": bool(carry),
                         "pairs": any(pairs), "clean": not night.blocking})
        self.assertGreater(min(seen.values()), 0, seen)


if __name__ == "__main__":
    unittest.main()
