"""A row that writes one side of a stereo channel pair the desk links, or its two sides unequal: what
the desk makes of it, and why ``show-setup`` and ``show-push`` stop for it. The fixture links ch 11-12."""

import unittest
from collections.abc import Iterator
from unittest import mock

from tests.desk_case import DeskCase
from tests.night_bands import base, blue
from tests.show_desk import ShowDesk
from x32scene import Scene
from x32scene.services import changeover
from x32scene.services.iem import set_iem_send
from x32scene.services.snippet_filter import filtered_snippet, header_from_names

SENDS = "/ch/11/mix/03", "/ch/12/mix/03"


def linked(sc: Scene, to: str) -> Scene:
    sc.get("/config/chlink").set_arg(5, to)
    return sc


def sending(sc: Scene, *levels: float) -> Scene:
    """``sc`` with ch 11 at the first of ``levels`` in bus 3 and ch 12 at the last."""
    for ch, level in ((11, levels[0]), (12, levels[-1])):
        set_iem_send(sc, ch, 3, level_db=level)
    return sc


def levels(sc: Scene) -> list[str]:
    return [sc.get(path).args[1] for path in SENDS]


class RecallTest(DeskCase):
    """What a desk did with a send's level, firmware 4.06, every link preference ON; the rest as
    ``docs/console-behavior.md`` has a line written over OSC copied."""

    def fired(self, link: str, *strips: str) -> list[str]:
        """Both sides' level, from -52 and -58 (or -52 linked), once a slot that holds ``strips``
        at -7 and -24 is fired."""
        desk = self.desk(sending(linked(base(), link), -52.0, *[-58.0] * (link == "OFF")))
        slot = filtered_snippet(sending(base(), -7.0, -24.0), header_from_names("Row", ["Send 1-8"], strips))
        desk.held["snippet/000"] = slot.scene
        desk.memory["cue/001"] = [200, "Row", 0, -1, 0, 0, 1, 0, 0]
        desk.fire(1)
        return levels(desk.scene())

    def test_one_side_is_written_to_both(self):
        self.assertEqual(self.fired("ON", "ch11"), ["-7.0", "-7.0"])
        self.assertEqual(self.fired("ON", "ch12"), ["-24.0", "-24.0"])

    def test_two_unequal_sides_end_at_the_even_ones(self):
        self.assertEqual(self.fired("ON", "ch11-12"), ["-24.0", "-24.0"])

    def test_a_pair_that_is_not_linked_moves_as_it_is_carried(self):
        self.assertEqual(self.fired("OFF", "ch11"), ["-7.0", "-58.0"])
        self.assertEqual(self.fired("OFF", "ch12"), ["-52.0", "-24.0"])
        self.assertEqual(self.fired("OFF", "ch11-12"), ["-7.0", "-24.0"])

    def test_what_stays_each_sides_own(self):
        """Its name, icon, source and pans; its colour and the rest are the pair's."""
        slot, desk = base(), self.desk(base())
        before = {ln.path: ln.args for ln in desk.scene().lines}
        slot.get("/ch/11/config").set_args(['"New"', "9", "GN", "3"])
        slot.get(SENDS[0]).set_args(["OFF", "-12.5", "-50", "PRE", "0"])
        slot.get("/ch/11/mix").set_args(["OFF", "-9.0", "ON", "-20", "OFF", "-oo"])
        slot.get("/ch/11/eq/2").set_args(["LCut", "61.3", "-5.25", "3.4"])
        header = header_from_names("Row", ["strip"], ["ch11"])
        desk.held["snippet/000"] = filtered_snippet(slot, header).scene
        desk.memory["cue/001"] = [200, "Row", 0, -1, 0, 0, 1, 0, 0]
        desk.fire(1)
        name, icon, _, source = before["/ch/12/config"]
        self.assertEqual(desk.scene().get("/ch/12/config").args, [name, icon, "GN", source])
        self.assertEqual(desk.scene().get(SENDS[1]).args, ["OFF", "-12.5", before[SENDS[1]][2], "PRE", "0"])
        self.assertEqual(desk.scene().get("/ch/12/mix").args,
                         ["OFF", "-9.0", "ON", before["/ch/12/mix"][3], "OFF", "-oo"])
        self.assertEqual(desk.scene().get("/ch/12/eq/2").args, ["LCut", "61.3", "-5.25", "3.4"])

    def test_a_line_a_load_writes_is_copied_too(self):
        desk = self.desk(base())
        pan = desk.scene().get(SENDS[0]).args[2]
        desk.store(SENDS[1], f"{SENDS[1]} OFF -33.0 +7 PRE 0")
        self.assertEqual(desk.scene().get(SENDS[0]).args, ["OFF", "-33.0", pan, "PRE", "0"])
        self.assertEqual(desk.scene().get(SENDS[1]).args, ["OFF", "-33.0", "+7", "PRE", "0"])


class PushTest(DeskCase):
    """Both kinds of row a build stops for, on a desk that copies a write across the pair."""

    def push(self, strips: str, band: Scene, house: Scene | None = None) -> tuple[int, str, ShowDesk]:
        """``show-push`` of a night of one band, its one row the sends of ``strips``."""
        plan = self.plan({"base": house or base(), "blue": band}, accept=["*"],
                         bands={"blue": {"scene": "blue.scn", "recall": ["Pair"]}},
                         cues=[{"name": "Pair", "from": "blue", "filter": ["Send 1-8"], "strips": [strips]}])
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-push", plan)
        self.assertEqual(err, "")
        return rc, out, desk

    def split(self) -> Iterator[tuple[str, Scene, str, str]]:
        """(strips, the band's scene, what the desk then holds other than the row has it, the stop)."""
        yield ("ch11", sending(blue(), -14.0), "ch 12 OH R   in Drums L -14.0 (the show   -oo)",
               "splits a pair the base links")
        yield ("ch11-12", sending(linked(blue(), "OFF"), -14.0, -21.0),
               "ch 11 OH L   in Drums L -21.0 (the show -14.0)",
               "writes the two sides of a pair the base links unequal")

    def test_without_the_stop_the_row_does_not_land(self):
        for strips, band, off, _ in self.split():
            with self.subTest(strips=strips), mock.patch.object(changeover, "split_pairs", return_value=[]):
                rc, out, _ = self.push(strips, band)
                self.assertEqual(rc, 1)
                self.assertIn(f"row 2     Pair: 1 line off\n            {off}\n", out)
                self.assertEqual(out.splitlines()[-1], "the show is on the desk; row 2 did not land")

    def test_the_stop_keeps_it_off_the_desk(self):
        for strips, band, _, why in self.split():
            with self.subTest(strips=strips):
                rc, out, desk = self.push(strips, band)
                self.assertEqual((rc, out.splitlines()[-1]), (1, f'not pushed: row 2 "Pair" {why}'))
                self.untouched(desk)

    def test_each_way_to_clear_it_lands(self):
        """As ``docs/show-plan.md`` lists them."""
        for cure, strips, band, house in (
                ("both sides in strips", "ch11-12", sending(blue(), -14.0), base()),
                ("one side, unlinked in the base", "ch11", sending(blue(), -14.0), linked(base(), "OFF")),
                ("linked in the band's scene", "ch11-12", sending(linked(blue(), "ON"), -21.0), base()),
                ("unequal, unlinked in the base", "ch11-12", sending(linked(blue(), "OFF"), -14.0, -21.0),
                 linked(base(), "OFF"))):
            with self.subTest(cure=cure):
                rc, out, _ = self.push(strips, band, house)
                self.assertEqual((rc, out.splitlines()[-1]), (0, "the show is on the desk and every row landed"))


if __name__ == "__main__":
    unittest.main()
