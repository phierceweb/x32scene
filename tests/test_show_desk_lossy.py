"""The desk commands over a link that loses messages: each finishes, or says that it did not and
leaves, or names, what puts things right."""

import math
import random
import unittest
from collections import Counter

from tests.desk_case import STAMP
from tests.night_desk import NightDesk, NightDeskCase, body, unlinked
from tests.night_inputs import Night, desk, fire
from x32scene import Scene

QUICK = "0.02"
BUSY = 2 * float(QUICK)   # a slow machine's fake desk takes longer over a save than a read is given
PUT_BACK = "the mix is not back as it was; this puts it back, before another show-push:\n"


def link(rnd: random.Random, night: Night, *kinds: str, reads: int) -> tuple[str, dict]:
    """(a name for it, what makes a link lose one message in 500 each way, or go dead, for a
    moment or for good, at a message of one of ``kinds``, which it hears ``reads`` of to read)."""
    kind = rnd.choice(("any", "/node", *kinds))
    if kind == "any":
        return "loses some", {"loses": 0.002}
    rows = len(night.plan["cues"]) + 1
    at = rnd.randint(1, {"/node": reads, "/": 200, "/-show/": 9 * rows}.get(kind, rows))
    left, seen = rnd.choice((1, 2, 12, math.inf)), 0

    def dead(_desk, addr: str, _args: list) -> bool:
        nonlocal left, seen
        seen += addr.startswith(kind) if kind == "/-show/" else addr == kind
        if seen < at or left <= 0:
            return False
        left -= 1
        return True
    return f"{kind} {at}, {left} lost", {"meddle": dead}


class LossyCase(NightDeskCase):
    seen: Counter

    def setUp(self):
        super().setUp()
        self.seen = Counter()

    def mix_is(self, at: NightDesk, mix: list[str], plan: str, told: str) -> None:
        """The mix is as it was found, or the command named puts it back."""
        if PUT_BACK in told:
            (found,) = self.kept_in(plan, "_found")
            self.assertEqual(body(Scene.load(str(found))), mix)
            self.assertIn(f"{PUT_BACK}  x32scene load {STAMP.sub('<now>', repr(str(found)))} --ip 127.0.0.1\n", told)
            self.assertEqual(self.run_on(at, "load", str(found), timeout="0.5")[0], 0)
            self.seen["put back by load"] += 1
        self.assertEqual(body(at.scene()), mix)


class LossyPushTest(LossyCase):
    def pushed(self, seed: str) -> None:
        rnd = random.Random(seed)
        night, plan = self.a_plan(seed)
        what, lossy = link(rnd, night, "/", "/save", "/-action/gocue", "/-show/", reads=20_000)
        at = self.found(night, seed, busy=BUSY, **lossy)
        mix = body(at.scene())
        rc, out, err = self.told(at, plan, "show-push", timeout=QUICK)
        at.mend()
        with self.subTest(seed=seed, link=what, rc=rc, out=out, err=err):
            self.assertEqual(rc == 2, bool(err))
            if err.endswith("; nothing was written\n"):
                self.assertEqual(at.sent, [])
            else:
                self.mix_is(at, mix, plan, out + err)
            if rc:
                self.assertEqual(self.told(at, plan, "show-push")[0], 0)
                self.assertEqual(body(at.scene()), mix)
            self.assertEqual(at.memory["show"][0], "Generated")
            for slot, row in enumerate(night.rows().values()):
                self.assertEqual(desk(at.held[f"snippet/{slot:03d}"]), desk(row.slice.scene))
        self.seen[f"exit {rc}"] += 1

    def test_a_push_finishes_or_its_mix_can_be_put_back(self):
        for n in (0, 2, 3, 8):   # two ways to stop, and two to finish
            self.pushed(f"push-{n}")
        self.assertGreater(min(self.seen["exit 0"], self.seen["exit 1"] + self.seen["exit 2"],
                               self.seen["put back by load"]), 0, self.seen)


class LossyBandTest(LossyCase):
    def test_a_changeover_lands_or_can_be_fired_again(self):
        for n in (1, 2, 4, 5, 6):
            seed = f"go-{n}"
            rnd = random.Random(seed)
            night, plan = self.a_plan(seed)
            what, lossy = link(rnd, night, "/-action/gocue", reads=4300)
            at, key = self.ready(plan, kind=NightDesk, seed=seed, **lossy), rnd.choice(list(night.bands))
            self.by_hand(at, unlinked)
            want = fire(desk(at.scene()), night.rows_of()[key])
            rc, out, err = self.told(at, plan, "show-go", key, timeout=QUICK)
            at.mend()
            with self.subTest(seed=seed, link=what, rc=rc, out=out, err=err):
                self.assertEqual(rc == 2, bool(err))
                if rc:
                    self.assertEqual(self.told(at, plan, "show-go", key)[0], 0)
                self.assertEqual(desk(at.scene()), want)
            self.seen[f"exit {rc}"] += 1
        self.assertGreater(min(self.seen["exit 0"], self.seen["exit 1"] + self.seen["exit 2"]), 0, self.seen)

    def test_a_save_is_whole_or_can_be_run_again(self):
        for n in (2, 5, 6, 11):
            seed = f"save-{n}"
            rnd = random.Random(seed)
            night, plan = self.a_plan(seed)
            what, lossy = link(rnd, night, "/save", "/-show/", reads=4300)
            at = self.ready(plan, kind=NightDesk, seed=seed, busy=BUSY, **lossy)
            key = rnd.choice(night.plan["cues"])["from"]
            mix = body(at.scene())
            rc, out, err = self.told(at, plan, "show-save", key, "--anyway", timeout=QUICK)
            at.mend()
            with self.subTest(seed=seed, link=what, rc=rc, out=out, err=err):
                self.assertEqual(rc == 2, bool(err))
                whole = "\nkept " in out   # and exit 1 for what is still to settle
                self.assertEqual((len(self.kept_in(plan, key)), whole or rc > 0), (whole, True))
                if not whole:
                    self.assertIn("\nkept ", self.told(at, plan, "show-save", key, "--anyway")[1])
                (kept,) = self.kept_in(plan, key)
                self.assertEqual(body(Scene.load(str(kept))), mix)
                self.assertEqual(body(at.scene()), mix)
                night.bands[key] = Scene.load(str(kept))
                for slot, (cue, row) in enumerate(zip(night.plan["cues"], night.rows().values(), strict=True)):
                    if cue["from"] == key:
                        self.assertEqual(desk(at.held[f"snippet/{slot:03d}"]), desk(row.slice.scene))
            self.seen["whole" if whole else "in part"] += 1
        self.assertGreater(min(self.seen["whole"], self.seen["in part"]), 0, self.seen)


if __name__ == "__main__":
    unittest.main()
