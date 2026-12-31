"""A read asks for up to 32 lines at a time, and what is left without an answer one at a time."""

import time
import unittest
from itertools import pairwise

from tests.window_console import PilingConsole, line
from x32scene.services.osc import OscError
from x32scene.services.osc_pull import PROBE, WINDOW, pull_all, pull_lines

PATHS = [f"ch/{ch:02d}/mix/{bus:02d}" for ch in range(1, 9) for bus in range(1, 17)]


def pull(desk: PilingConsole, paths=PATHS, **kw):
    return pull_lines("127.0.0.1", paths, port=desk.port, **{"timeout": 0.5} | kw)


class WindowTest(unittest.TestCase):
    def test_no_more_than_the_window_is_out_and_the_lines_keep_their_order(self):
        with PilingConsole() as desk:
            lines, missing = pull(desk)
        self.assertEqual((lines, missing), ([line(p) for p in PATHS], []))
        self.assertEqual((desk.asked, max(desk.piles)), (PATHS, WINDOW))
        self.assertEqual(WINDOW, 32)

    def test_a_lost_answer_is_asked_for_again_alone(self):
        lost = [PATHS[0], PATHS[40], PATHS[-1]]
        with PilingConsole(lose=dict.fromkeys(lost, 1)) as desk:
            lines, missing = pull(desk)
        self.assertEqual((lines, missing), ([line(p) for p in PATHS], []))
        self.assertEqual(desk.asked, PATHS + lost)
        self.assertEqual(desk.piles[-3:], [1, 1, 1])

    def test_a_window_lost_whole_is_all_that_is_asked_for_alone(self):
        for at in (0, WINDOW, len(PATHS) - WINDOW):
            lost = PATHS[at:at + WINDOW]
            with self.subTest(at=at), PilingConsole(lose=dict.fromkeys(lost, 1)) as desk:
                lines, missing = pull(desk)
                self.assertEqual((lines, missing), ([line(p) for p in PATHS], []))
                self.assertEqual(desk.asked, PATHS + lost)
                self.assertGreater(min(desk.piles[:-WINDOW]), 1)

    def test_two_windows_lost_in_a_row_leave_the_rest_to_be_asked_one_at_a_time(self):
        with PilingConsole(lose=dict.fromkeys(PATHS[:2 * WINDOW], 1)) as desk:
            lines, missing = pull(desk)
        self.assertEqual((lines, missing), ([line(p) for p in PATHS], []))
        self.assertEqual(desk.asked, PATHS[:2 * WINDOW] + PATHS)
        self.assertEqual(set(desk.piles[2:]), {1})

    def test_a_desk_quiet_for_a_moment_costs_one_wait_each_time(self):
        for quiet in ([(1, 0.1)], [(70, 0.1)], [(1, 0.1), (90, 0.1)]):
            with self.subTest(quiet=quiet), PilingConsole(quiet=quiet) as desk:
                lines, missing = pull(desk)
                self.assertEqual((lines, missing), ([line(p) for p in PATHS], []))
                self.assertEqual(desk.asked[:len(PATHS)], PATHS)
                self.assertLessEqual(len(set(desk.asked[len(PATHS):])), WINDOW * len(quiet))

    def test_a_window_of_paths_the_desk_lacks_does_not_slow_the_rest(self):
        with PilingConsole(absent=PATHS[3:3 + WINDOW]) as desk:
            lines, missing = pull(desk, timeout=0.1, retries=0, give_up=4)
        self.assertEqual((len(lines), missing), (len(PATHS) - WINDOW, PATHS[3:3 + WINDOW]))
        self.assertEqual(desk.asked[:len(PATHS)], PATHS)

    def test_a_path_named_twice_is_asked_once(self):
        with PilingConsole() as desk:
            lines, missing = pull(desk, PATHS[:3] * 2)
        self.assertEqual((lines, missing), ([line(p) for p in PATHS[:3] * 2], []))
        self.assertEqual(desk.asked, PATHS[:3])

    def test_paths_the_desk_lacks_past_a_give_up_are_read_on(self):
        with PilingConsole(absent=PATHS[3:20]) as desk:
            lines, missing = pull(desk, timeout=0.2, retries=0, give_up=4, fail_fast=3)
        self.assertEqual((len(lines), missing), (len(PATHS) - 17, PATHS[3:20]))
        self.assertNotIn(PROBE, desk.asked)   # a path that has answered tells as much

    def test_a_desk_that_lacks_all_but_the_paths_it_is_timed_on(self):
        timed, lacked = PATHS[:WINDOW], PATHS[WINDOW:WINDOW + 6]
        with PilingConsole(absent=lacked) as desk:
            lines, missing = pull(desk, timed + lacked, retries=0, give_up=4, round_trips=[])
        self.assertEqual((lines, missing), ([line(p) for p in timed], lacked))
        self.assertNotIn(PROBE, desk.asked)

    def test_an_answer_nobody_asked_for_is_not_the_last_path_that_answered(self):
        for stray in (7, "\n", "/zz/99/none ON 1\n"):
            with self.subTest(stray=stray), PilingConsole(absent=[*PATHS[-9:], "zz/99/none"],
                                                             stray=(len(PATHS) - 9, stray)) as desk:
                lines, missing = pull(desk, timeout=0.15, retries=0, give_up=4)
                self.assertEqual((lines, missing), ([line(p) for p in PATHS[:-9]], PATHS[-9:]))

    def test_a_desk_that_stops_part_way_is_given_up_on(self):
        with PilingConsole(stop_after=50) as desk, self.assertRaises(OscError) as cm:
            pull(desk, timeout=0.2, retries=0, give_up=4)
        self.assertIn("to 4 queries in a row", str(cm.exception))
        self.assertLessEqual(len(desk.asked), 50 + 2 * WINDOW + 4 + 1)

    def test_a_desk_that_is_off_is_told_after_two_waits_more(self):
        started = time.monotonic()
        with PilingConsole(stop_after=0) as desk, self.assertRaises(OscError) as cm:
            pull(desk, timeout=0.2, fail_fast=3, give_up=8)
        self.assertLess(time.monotonic() - started, 0.2 * (2 + 3 * 2 + 2) + 1.5)
        self.assertEqual(str(cm.exception), f"no reply from 127.0.0.1:{desk.port} after 3 queries — "
                                            "desk off or unreachable?")
        self.assertEqual(desk.asked, PATHS[:2 * WINDOW] + [p for p in PATHS[:3] for _ in "ab"] + [PROBE])

    def test_pull_all_asks_a_third_time_for_what_stays_silent(self):
        with PilingConsole(lose={PATHS[5]: 5}) as desk:
            lines = pull_all("127.0.0.1", PATHS, port=desk.port, timeout=0.25)
        self.assertEqual(lines, [line(p) for p in PATHS])
        with PilingConsole(absent=PATHS[5:6]) as desk, self.assertRaises(OscError) as cm:
            pull_all("127.0.0.1", PATHS, port=desk.port, timeout=0.25)
        self.assertIn(f"did not answer 1 path(s), asked twice over: {PATHS[5]}", str(cm.exception))


class TimedTest(unittest.TestCase):
    def test_round_trips_are_of_the_first_paths_asked_one_at_a_time(self):
        trips = []
        with PilingConsole() as desk:
            lines, _ = pull(desk, round_trips=trips)
        self.assertEqual(lines, [line(p) for p in PATHS])
        self.assertEqual((desk.asked, desk.piles[:WINDOW]), (PATHS, [1] * WINDOW))
        self.assertEqual(max(desk.piles[WINDOW:]), WINDOW)
        self.assertEqual(len(trips), WINDOW)
        self.assertTrue(all(trip is not None for trip in trips))

    def test_an_answer_lost_in_the_window_is_no_round_trip(self):
        trips = []
        with PilingConsole(lose={PATHS[2]: 1, PATHS[60]: 1}) as desk:
            pull(desk, round_trips=trips)
        self.assertEqual((len(trips), trips.index(None), trips.count(None)), (WINDOW, 2, 1))

    def test_each_path_is_stamped_with_its_first_send(self):
        asked, before = {}, time.monotonic()
        with PilingConsole(lose={PATHS[0]: 1}) as desk:
            pull(desk, asked=asked)
        self.assertEqual(list(asked), ["/" + p for p in PATHS])
        self.assertLess(asked["/" + PATHS[0]] - before, 0.4)   # not when it was asked again

    def test_between_runs_while_a_window_waits(self):
        calls = [time.monotonic()]
        with PilingConsole(absent=PATHS[:1]) as desk:
            pull(desk, PATHS[:40], timeout=1.2, retries=0, between=lambda: calls.append(time.monotonic()))
        calls.append(time.monotonic())
        self.assertGreater(calls[-1] - calls[0], 2.0)
        self.assertLess(max(b - a for a, b in pairwise(calls)), 1.1)


if __name__ == "__main__":
    unittest.main()
