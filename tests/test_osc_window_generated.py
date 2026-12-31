"""Generated desks: whatever is lost, late or absent, and whenever the desk goes quiet, a read holds what the desk does, and names
the rest."""

import random
import unittest

from tests.window_console import PilingConsole, line
from x32scene.services.osc import OscError
from x32scene.services.osc_pull import WINDOW, pull_lines

CASES = 12
ASKS = 3   # in the window, then alone with one retry


def _case(rnd: random.Random) -> tuple[list[str], dict]:
    paths = [f"bus/{n:03d}/mix" for n in rnd.sample(range(400), rnd.choice((1, 2, 31, 32, 33, 64, 90)))]
    some = rnd.sample(paths, min(len(paths), rnd.choice((0, 0, 1, 3, 9))))
    return paths, {"absent": rnd.sample(some, len(some) // 3),
                   "lose": {p: rnd.randint(1, ASKS) for p in some}, "seed": rnd.random()}


def _quiet_case(rnd: random.Random) -> tuple[list[str], dict]:
    """A desk that goes quiet once, for less than a wait, and beside that loses a path once at the most."""
    paths, does = _case(rnd)
    paths += [f"mtx/{n:03d}/mix" for n in range(rnd.choice((0, 40, 90)))]
    at = rnd.randrange(len(paths))
    return paths, {"absent": rnd.choice((does["absent"], paths[at:at + rnd.choice((2, 6))])),
                   "lose": dict.fromkeys(does["lose"], 1), "seed": does["seed"],
                   "quiet": [(rnd.randint(1, len(paths) + 5), rnd.choice((0.01, 0.06)))]}


def _problems(rnd: random.Random, case=_case) -> list[str]:
    paths, does = case(rnd)
    trips = [] if case is _case and rnd.random() < 0.4 else None
    alone = paths[:WINDOW] if trips is not None else []
    asked = {}
    with PilingConsole(**does) as desk:
        try:
            lines, missing = pull_lines("127.0.0.1", paths, port=desk.port, timeout=0.15,
                                        asked=asked, round_trips=trips, fail_fast=3, give_up=8)
        except OscError as e:
            return [f"gave up on a desk that answers: {e}"]
    silent = [p for p in paths if p in does["absent"]
              or does["lose"].get(p, 0) >= (ASKS - 1 if p in alone else ASKS)]   # no window for those
    want = [line(p) for p in paths if p not in silent]
    out = []
    if lines != want or missing != [p for p in paths if p in silent]:
        out.append(f"read {len(lines)} of {len(want)}, missing {missing}, silent {silent}")
    if list(asked) != ["/" + p for p in paths]:
        out.append("the stamps are not one a path, in order")
    if max(desk.piles) > WINDOW:
        out.append(f"{max(desk.piles)} questions out at once")
    if trips is not None and len(trips) != sum(p not in silent for p in alone):
        out.append(f"{len(trips)} round trips")
    return out


class GeneratedWindowTest(unittest.TestCase):
    def test_a_read_holds_what_the_desk_does(self):
        for seed in range(CASES):
            with self.subTest(seed=seed):
                self.assertEqual(_problems(random.Random(f"window-{seed}")), [])

    def test_a_read_that_meets_a_quiet_moment_does_too(self):
        for seed in range(CASES):
            with self.subTest(seed=seed):
                self.assertEqual(_problems(random.Random(f"quiet-{seed}"), _quiet_case), [])


if __name__ == "__main__":
    unittest.main()
