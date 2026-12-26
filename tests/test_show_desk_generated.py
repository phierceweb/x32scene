"""The desk commands on generated nights: a push leaves the plan's show in the desk's memory and the
mix as it was, and rows fired and slots saved in any order end where the nights' own lines say."""

import random
import re
import unittest
from collections import Counter

from tests.night_desk import NightDesk, NightDeskCase, body, unlinked
from tests.night_inputs import Night, _donors, _shape, desk, fire, off, on_steps
from x32scene import Scene

CASES = 2
ROW = re.compile(r"^(cue/\d{3}) (.*)$", re.M)


class PushTest(NightDeskCase):
    def test_the_memory_is_the_plans_show_and_the_mix_is_as_it_was(self):
        for n in range(CASES):
            seed = f"push-{n}"
            night, plan = self.a_plan(seed)
            at = self.found(night, seed)
            mix = body(at.scene())
            with self.subTest(seed=seed):
                rc, out, err = self.told(at, plan, "show-push")
                self.assertEqual((rc, err, out.splitlines()[-1]),
                                 (0, "", "the show is on the desk and every row landed"))
                self.assertEqual(body(at.scene()), mix)
                self.holds(at, plan)
                self.assertEqual(desk(at.held["scene/000"]), desk(night.house))
                for slot, row in enumerate(night.rows().values()):
                    self.assertEqual(desk(at.held[f"snippet/{slot:03d}"]), desk(row.slice.scene))

    def holds(self, at: NightDesk, plan: str) -> None:
        """What the desk says of its show is what the show file says."""
        files = self.night(plan).files()
        self.assertEqual(at.memory["show"][0], "Generated")
        rows = dict(ROW.findall(files["Generated.shw"]))
        for n in range(100):
            line = at.line(f"cue/{n:03d}").split(" ", 1)[1]
            self.assertEqual(line, rows.get(f"cue/{n:03d}", '0 "" 0 -1 -1 0 1 0 0'))
        for name, text in files.items():
            if m := re.fullmatch(r"Generated\.(\d{3})\.snp", name):
                self.assertEqual(at.line(f"snippet/{m[1]}").split(" ", 1)[1], text.split("\n", 1)[0].split(" ", 1)[1].rstrip())
        self.assertEqual(sum(row[-1] for slot, row in at.memory.items() if slot.startswith("s") and slot != "show"),
                         len(rows))


class SoundcheckTest(NightDeskCase):
    """After a push, rows fired and slots saved at random, against the same done to a dict."""

    def by_ear(self, rnd: random.Random, at: NightDesk) -> None:
        for path in rnd.sample(list(at.lines), rnd.choice((1, 8, 60))):
            ln = Scene.parse(at.lines[path] + "\n").lines[0]
            ln.set_fields(rnd.choice(_donors()[_shape(ln)]))
            on_steps(ln)
            at.lines[path] = ln.raw
        self.by_hand(at, unlinked)

    def test_any_order_of_changeovers_and_saves(self):
        seen = Counter()
        for n in range(CASES):
            seed = f"soundcheck-{n}"
            rnd = random.Random(seed)
            night, plan = self.a_plan(seed)
            at = self.found(night, seed)
            self.by_hand(at, unlinked)
            self.assertEqual(self.told(at, plan, "show-push")[0], 0)
            for step in range(4):
                key, reset = rnd.choice(list(night.bands)), rnd.random() < 0.3
                with self.subTest(seed=seed, step=step, key=key, reset=reset):
                    seen.update(self.go(at, plan, night, key, reset))
                    if rnd.random() < 0.7:
                        self.by_ear(rnd, at)
                    if key in [cue["from"] for cue in night.plan["cues"]] and rnd.random() < 0.6:
                        self.save(at, plan, night, key)
                        seen["saved"] += 1
        self.assertGreater(min(seen[k] for k in ("saved", "left", "moved", "all the band's")), 0, seen)

    def go(self, at: NightDesk, plan: str, night: Night, key: str, reset: bool) -> list[str]:
        rows, house = night.rows_of(), desk(night.house)
        want = fire(house if reset else desk(at.scene()), rows[key])
        rc, out, err = self.told(at, plan, "show-go", key, *["--reset"] * reset)
        self.assertEqual((rc, err, out.splitlines()[-1]), (0, "", f"{key} is on the desk: every row landed"))
        self.assertEqual(off(desk(at.scene()), want), set())
        stray = off(want, fire(house, rows[key]))
        writes = [desk(row.slice.scene) for row in rows[key]]
        theirs = [fire({}, rows[other]) for other in rows if other != key]
        left = {p for p in stray if any(held.get(p) == want[p] for held in theirs)}
        self.assertFalse(stray & {p for lines in writes for p in lines})
        self.assertEqual(sum(int(m) for m in re.findall(r"^left by .*, accepted: (\d+) line", out, re.M)), len(left))
        self.assertEqual("moved on the desk, in none of" in out, bool(stray - left))
        return ["left"] * bool(left) + ["moved"] * bool(stray - left) + ["all the band's"] * (not stray)

    def save(self, at: NightDesk, plan: str, night: Night, key: str) -> None:
        mix, before = body(at.scene()), {slot: body(scene) for slot, scene in at.held.items()}
        rc, out, err = self.told(at, plan, "show-save", key, "--anyway")
        self.assertEqual((err, body(at.scene())), ("", mix))
        self.assertIn("saved, not recalled", out)
        night.bands[key] = Scene.parse("\n".join([night.house.lines[0].raw, *mix, ""]))
        for slot, (cue, row) in enumerate(zip(night.plan["cues"], night.rows().values(), strict=True)):
            held = at.held[f"snippet/{slot:03d}"]
            if cue["from"] == key:
                self.assertEqual(desk(held), desk(row.slice.scene), cue["name"])
            else:
                self.assertEqual(body(held), before[f"snippet/{slot:03d}"], cue["name"])
        self.assertEqual(body(Scene.load(str(self.kept_in(plan, key)[-1]))), mix)


if __name__ == "__main__":
    unittest.main()
