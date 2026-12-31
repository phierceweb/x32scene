"""A row fired at a desk that goes quiet for a moment and loses what it is sent then."""

import errno
import time
import unittest
from unittest import mock

from tests.desk_case import DeskCase, DeskShowCase
from tests.night_bands import BLUE_LEAVES, RED_LEAVES, base
from tests.show_desk import ShowDesk
from x32scene.services.desk_show import DeskShow
from x32scene.services.osc import OscError, UdpTransport

FIRE = "/-action/gocue"
QUIET = 0.3


class Quiet:
    """A desk's ``meddle``: quiet for ``seconds`` from the ``nth`` fire, which it loses unless ``heard``."""

    def __init__(self, nth: int = 1, *, seconds: float = QUIET, heard: bool = False):
        self.left, self.seconds, self.heard, self.until = nth, seconds, heard, 0.0

    def __call__(self, _desk, addr: str, _args: list) -> bool:
        if addr == FIRE and self.until == 0:
            self.left -= 1
            if not self.left:
                self.until = time.monotonic() + self.seconds
                return not self.heard
        return time.monotonic() < self.until


class FireTest(DeskShowCase):
    def fired(self, meddle=None, *, current: int = 0, row: int = 3) -> tuple[ShowDesk, int]:
        """The desk once ``row`` is fired at it, and how many fires it was sent."""
        desk = ShowDesk(base().dump(), meddle=meddle)
        desk.current = current
        self.on(desk, timeout=0.1).fire(row)
        return desk, [addr for addr, _ in desk.sent].count(FIRE)

    def test_a_row_the_desk_hears_is_fired_once(self):
        for current in (0, 2):
            desk, times = self.fired(current=current)
            self.assertEqual((desk.current, times), (2, 1))

    def test_a_row_lost_while_the_desk_is_quiet_is_fired_again(self):
        for current in (0, 2):   # 2: that row was the last one fired already
            with self.subTest(current=current):
                desk, times = self.fired(Quiet(), current=current)
                self.assertEqual((desk.current, times), (2, 2))

    def test_a_row_fired_again_is_told_once(self):
        desk, sent = ShowDesk(base().dump(), meddle=Quiet()), mock.Mock()
        self.on(desk, timeout=0.1).fire(3, sent)
        self.assertEqual(([addr for addr, _ in desk.sent].count(FIRE), sent.call_count), (2, 1))

    def test_a_row_heard_just_before_the_desk_goes_quiet_is_not_fired_again(self):
        desk, times = self.fired(Quiet(heard=True))
        self.assertEqual((desk.current, times), (2, 1))

    def test_a_desk_quiet_before_the_fire_is_waited_for(self):
        until = time.monotonic() + QUIET
        desk, times = self.fired(lambda *_: time.monotonic() < until)
        self.assertEqual((desk.current, times), (2, 1))

    def test_an_answer_that_comes_late_does_not_pass_for_the_fires(self):
        """The desk loses the first fire and the question after it, and an old answer is still on its way."""
        place, fires, box = [0], [], []

        class Link:
            def __init__(self, *_):
                self.lost = 0

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def drain(self):
                box.clear()

            def send(self, addr, args):
                if addr == FIRE:
                    fires.append(args[0])
                    self.lost = 1 if len(fires) == 1 else 0
                    place[0] = args[0] if len(fires) > 1 else place[0]
                elif self.lost:
                    self.lost -= 1
                else:
                    box.extend([("node", [f"/-show/prepos/current {place[0]}\n"])] * 2)

            def recv(self, _):
                return box.pop(0) if box else None
        with mock.patch("x32scene.services.desk_show.UdpTransport", Link):
            DeskShow("127.0.0.1", timeout=0.01, sleep=lambda _: None).fire(3)
        self.assertEqual((place, fires), ([2], [2, 2]))

    def test_nothing_is_fired_at_a_desk_that_has_gone(self):
        desk = ShowDesk(base().dump(), meddle=lambda *_: True)
        with self.assertRaises(OscError):
            self.on(desk, timeout=0.05, answer=0.2).fire(3)
        self.assertEqual(desk.sent, [])

    def test_a_desk_gone_at_the_fire_is_left_to_the_read_after_it(self):
        desk = ShowDesk(base().dump(), meddle=Quiet(seconds=60))
        self.on(desk, timeout=0.05, answer=0.2).fire(3)
        self.assertEqual([addr for addr, _ in desk.sent].count(FIRE), 1)


class CommandTest(DeskCase):
    def test_show_go_lands_whichever_row_is_lost(self):
        plan = self.plan(accept=BLUE_LEAVES + RED_LEAVES)
        for nth in (1, 2):
            desk = self.ready(plan, 1, 4, meddle=Quiet(nth))
            rc, out, err = self.run_on(desk, "show-go", plan, "blue")
            with self.subTest(nth=nth, out=out):
                self.assertEqual((rc, err), (0, ""))
                self.assertIn("blue is on the desk: every row landed\n", out)
                self.assertEqual([addr for addr, _ in desk.sent].count(FIRE), 3)

    def test_show_push_lands_whichever_row_is_lost(self):
        plan = self.plan(accept=BLUE_LEAVES + RED_LEAVES)
        for nth in (1, 3):
            desk = self.desk(meddle=Quiet(nth))
            mix = dict(desk.lines)
            rc, out, err = self.run_on(desk, "show-push", plan)
            with self.subTest(nth=nth, out=out):
                self.assertEqual((rc, err), (0, ""))
                self.assertIn("the show is on the desk and every row landed\n", out)
                self.assertEqual({p: r.split() for p, r in desk.lines.items()}, {p: r.split() for p, r in mix.items()})

    def test_show_go_cut_short_says_which_rows_the_desk_was_fired(self):
        """Three messages a row: which was fired last, the fire, and which was fired last."""
        plan = self.plan(accept=BLUE_LEAVES + RED_LEAVES)
        said = ("nothing was fired", "row 3 was fired and row 2 was not: run show-go again",
                "rows 3 and 2 were fired, and whether they landed was not read")
        down = OSError(errno.EHOSTUNREACH, "No route to host")
        for error, ended, code in ((KeyboardInterrupt(), "stopped: ", 130),
                                   (down, f"show-go failed: the link to the desk failed ({down}); ", 2)):
            for nth, fired in enumerate((0, 0, 1, 1, 1, 2), 1):
                desk, left = self.ready(plan, 1, 4), [nth]
                send = UdpTransport.send

                def cut(link, addr, args=(), left=left, error=error, send=send):
                    left[0] -= addr != "/caught-up"
                    if not left[0] and addr != "/caught-up":
                        raise error
                    send(link, addr, args)
                with self.subTest(error=error, nth=nth), mock.patch.object(UdpTransport, "send", cut):
                    rc, _, err = self.run_on(desk, "show-go", plan, "blue")
                    desk.caught_up()
                    self.assertEqual([args[0] + 1 for addr, args in desk.sent if addr == FIRE], [3, 2][:fired])
                    self.assertEqual((rc, err), (code, f"{ended}{said[fired]}\n"))


if __name__ == "__main__":
    unittest.main()
