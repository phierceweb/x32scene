"""What stops ``show-go``, before a row is fired and after."""

import re
import unittest
from unittest import mock

from tests.night_bands import PLAN, alt
from tests.test_show_go import CLEAN, GO, GoCase
from x32scene.services.buslink import set_bus_link
from x32scene.services.osc import UdpTransport


class StoppedTest(GoCase):
    def test_a_show_that_is_not_the_plans_is_not_fired(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 4)
        desk.hold("cue/002", "Walk on")
        self.assertEqual(self.go(desk, plan, "blue"),
                         (1, 'not fired: row 3 is "Walk on", not "Blue strip". Run show-push first.\n'))
        self.assertEqual(desk.sent, [])

    def test_refused_before_the_desk_is_asked(self):
        plan = self.plan(**CLEAN)
        for key, why in (("base", "base is row 1: show-go PLAN BAND --reset fires it before a band's rows"),
                         ("green", "the plan has no band 'green': name blue or red")):
            with self.subTest(key):
                desk = self.desk(alt())
                rc, out, err = self.run_on(desk, "show-go", plan, key)
                self.assertEqual((rc, out, desk.received), (1, "", []))
                self.assertIn(why, err)

    def test_a_desk_that_does_not_answer(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 4, lacks=["/ch/03/eq/2"])
        rc, out, err = self.run_on(desk, "show-go", plan, "blue", timeout="0.02")
        self.assertEqual((rc, out, err), (2, "", "show-go failed: the desk did not answer 1 path(s), asked twice "
                                                 "over: ch/03/eq/2; nothing was fired\n"))
        self.assertEqual(desk.sent, [])
        gone = []

        def meddle(_desk, addr, _args):
            gone.extend([1] if addr == "/-action/gocue" else [])
            return addr == "/node" and bool(gone)
        desk = self.ready(plan, 1, 4, meddle=meddle)
        rc, out, err = self.run_on(desk, "show-go", plan, "blue", timeout="0.02")
        self.assertEqual((rc, out.splitlines()[-1]), (2, GO.splitlines()[2]))
        self.assertRegex(err, "^show-go failed: no reply from .*; " + re.escape(
            "rows 3 and 2 were fired, and whether they landed was not read\n") + "$")

    def test_a_link_that_goes_down_between_two_rows(self):
        """A row whose recall never left was not fired."""
        plan = self.plan(**CLEAN)
        desk, send = self.ready(plan, 1, 4), UdpTransport.send

        def down(link, addr, args=()):
            if addr == "/-action/gocue" and args == [1]:
                raise OSError(51, "Network is unreachable")
            return send(link, addr, args)
        with mock.patch.object(UdpTransport, "send", down):
            rc, _, err = self.run_on(desk, "show-go", plan, "blue")
        self.assertEqual((rc, err), (2, (
            "show-go failed: the link to the desk failed ([Errno 51] Network is unreachable); "
            "row 3 was fired and row 2 was not: run show-go again\n")))

    def test_ctrl_c(self):
        plan = self.plan(**CLEAN)
        desk = self.ready(plan, 1, 4)

        def waiting(_seconds):
            raise KeyboardInterrupt
        rc, _, err = self.run_on(desk, "show-go", plan, "blue", waiting=waiting)
        self.assertEqual((rc, err), (130, "stopped: row 3 was fired and row 2 was not: run show-go again\n"))
        self.assertEqual(self.fired(desk), [3])
        desk = self.ready(plan, 1, 4)
        with mock.patch("x32scene.services.osc_pull.pull_lines", side_effect=KeyboardInterrupt):
            self.assertEqual(self.run_on(desk, "show-go", plan, "blue"), (130, "", "stopped: nothing was fired\n"))

    def test_a_pair_the_desk_links_and_a_row_splits(self):
        self.whole = True   # a bus link is a line of every channel
        cues = [*PLAN["cues"], {"name": "Blue plate", "from": "blue", "filter": ["Fader, Pan"], "strips": ["bus13"]}]
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue plate"]}, "red": PLAN["bands"]["red"],
                 "rest": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends"]}}
        plan = self.plan(accept=["*"], cues=cues, bands=bands)
        desk = self.ready(plan, 1)
        self.by_hand(desk, lambda sc: set_bus_link(sc, 13, True))
        _, out = self.go(desk, plan, "blue")
        self.assertEqual(out.splitlines()[0], 'still to settle: row 5 "Blue plate" splits a pair the desk links')


if __name__ == "__main__":
    unittest.main()
