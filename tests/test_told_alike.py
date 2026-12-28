"""Whether what a report tells of a changed line is so on a desk that has not the line itself, and the
input a source is told as there (``services/strip_moves.py``)."""

import unittest

from tests.night_bands import base
from x32scene import Scene
from x32scene.model import Line
from x32scene.services.diff import Change
from x32scene.services.routing_userpatch import set_user_in
from x32scene.services.strip_moves import strip_moves, told_alike

SEND, CHANNEL, GROUPS, BAND, SETTINGS = "/ch/08/mix/03", "/ch/12/config", "/ch/09/grp", "/ch/05/eq/2", "/fx/1/par"


def changed(path: str, was: str | None, now: str | None) -> Change:
    return Change(path, *(values and f"{path} {values}" for values in (was, now)))


def patched(slot: int, source: str) -> Scene:
    scene = base()
    set_user_in(scene, slot, source)
    return scene


class AlikeTest(unittest.TestCase):
    def alike(self, path: str, was: str | None, now: str, held: str, desk: Scene | None = None) -> bool:
        return told_alike(changed(path, was, now), base(), desk or base(), Line.parse(f"{path} {held}"))

    def test_a_send_as_it_is_heard(self):
        for case, was, now, held, want in (
                ("a level, beside another pan", "ON -12.5 +30", "ON -6.0 +30", "ON -6.0 -20", True),
                ("a level, off there", "ON -12.5 +30", "ON -6.0 +30", "OFF -6.0 +30", False),
                ("on, at another level there", "OFF -12.5 +30", "ON -12.5 +30", "ON -6.0 +30", False),
                ("on, at that level", "OFF -12.5 +30", "ON -12.5 +30", "ON -12.5 -20", True),
                ("off, at another level there", "ON -12.5 +30", "OFF -12.5 +30", "OFF -6.0 +30", True),
                ("off and moved, at the old level", "ON -12.5 +30", "OFF -6.0 +30", "OFF -12.5 +30", True),
                ("moved while off", "OFF -12.5 +30", "OFF -6.0 +30", "OFF -6.0 -20", True),
                ("moved while off, not there", "OFF -12.5 +30", "OFF -6.0 +30", "OFF -12.5 +30", False),
                ("moved while off, on there", "OFF -12.5 +30", "OFF -6.0 +30", "ON -6.0 +30", False),
                ("a pan, off there", "ON -12.5 +30", "ON -12.5 -20", "OFF -6.0 -20", True),
                ("a pan and off, on there", "ON -12.5 +30", "OFF -12.5 -20", "ON -12.5 -20", False),
                ("a pan and off, at the old pan", "ON -12.5 +30", "OFF -12.5 -20", "OFF -6.0 +30", False)):
            with self.subTest(case):
                self.assertIs(self.alike(SEND, *(f"{values} PRE 0" for values in (was, now, held))), want)

    def test_a_source_by_the_input_behind_its_slot(self):
        """Slot 12 becomes 9, on a desk that has its own patch."""
        patch, other, by_12 = base(), patched(9, "aes50-a 22"), patched(12, "local 9")
        for case, now, held, desk, want in (
                ("the slot, under another name", '"OH R" 9', '"Pad" 9', patch, True),
                ("the slot, on another input there", '"OH R" 9', '"Pad" 9', other, False),
                ("the very line, on another input there", '"OH R" 9', '"OH R" 9', other, True),
                ("the input by another slot", '"OH R" 9', '"OH R" 12', by_12, True),
                ("another slot", '"OH R" 9', '"OH R" 12', patch, False),
                ("a name, the source another", '"Pad" 12', '"Pad" 9', other, True),
                ("a name and the slot, the name not there", '"Pad" 9', '"OH R" 9', patch, False)):
            with self.subTest(case):
                was, now, held = (" 11 YEi ".join(values.rsplit(" ", 1)) for values in ('"OH R" 12', now, held))
                self.assertIs(self.alike(CHANNEL, was, now, held, desk), want)

    def test_an_effects_settings_are_that_effects(self):
        was = base().get(SETTINGS).args
        now, beside, back = [was[0], "2.00", *was[2:]], ["99", "2.00", *was[2:]], ["99", *was[1:]]
        hall = base()
        hall.get("/fx/1").set_arg(0, "HALL")
        for case, held, desk, want in (
                ("the line", now, base(), True), ("the line, for another effect", now, hall, False),
                ("the setting beside another", beside, base(), True), ("that, for another effect", beside, hall, False),
                ("the old setting", back, base(), False)):
            with self.subTest(case):
                self.assertIs(self.alike(SETTINGS, " ".join(was), " ".join(now), " ".join(held), desk), want)

    def test_groups_are_told_together(self):
        for case, now, held, want in (
                ("beside another mute group", "%00000010 %000001", "%00000010 %000100", True),
                ("in one DCA more there", "%00000010 %000001", "%00000110 %000001", False)):
            with self.subTest(case):
                self.assertIs(self.alike(GROUPS, "%00000001 %000001", now, held), want)

    def test_a_value_by_the_step_the_desk_keeps(self):
        for case, now, held, want in (
                ("one step", "PEQ 351.6 +1.10 0.9", "PEQ 90.0 +1.00 0.9", True),
                ("the step beside it", "PEQ 351.6 +1.10 0.9", "PEQ 90.0 +1.25 0.9", False),
                ("one of two", "PEQ 90.0 +1.10 0.9", "PEQ 351.6 +1.00 0.9", False)):
            with self.subTest(case):
                self.assertIs(self.alike(BAND, "PEQ 351.6 -3.00 0.9", now, held), want)

    def test_an_outputs_source_beside_another_tap(self):
        for case, held, want in (("the source", "10 PRE OFF", True), ("another", "11 PRE OFF", False)):
            with self.subTest(case):
                self.assertIs(self.alike("/outputs/main/03", "4 POST OFF", "10 POST OFF", held), want)

    def test_a_line_of_another_number_of_values_is_told_whole(self):
        for case, was, now, held, want in (
                ("a new line", None, "PEQ 351.6 +1.00 0.9", "PEQ 351.6 +1.00 0.9", True),
                ("a new line, another value there", None, "PEQ 351.6 +1.00 0.9", "PEQ 90.0 +1.00 0.9", False),
                ("longer than before", "PEQ 351.6 +1.00", "PEQ 351.6 +1.00 0.9", "PEQ 351.6 +1.00 0.9", True),
                ("shorter there", "PEQ 351.6 -3.00 0.9", "PEQ 351.6 +1.00 0.9", "PEQ 351.6 +1.00", False)):
            with self.subTest(case):
                self.assertIs(self.alike(BAND, was, now, held), want)


class SourceTest(unittest.TestCase):
    """A channel's source under the desk a report is given."""

    def said(self, scene: Scene, desk: Scene | None, now: str = '"OH R" 11 YEi 9') -> list[tuple[str, str]]:
        got = strip_moves(scene, [changed(CHANNEL, '"OH R" 11 YEi 12', now)], desk)
        return [(move.value, move.was) for strip in got for move in strip.moves]

    def test_a_line_the_desk_holds_is_told_by_the_desks_patch(self):
        own, desk = patched(9, "aes50-a 22"), base()
        desk.get(CHANNEL).set_arg(3, "9")
        self.assertEqual(self.said(own, desk), [("Local input 9", "Local input 12")])
        self.assertEqual(self.said(own, None), [("AES50-A input 22", "Local input 12")])

    def test_what_it_was_is_told_by_the_scenes(self):
        own, desk = patched(12, "aes50-b 3"), patched(12, "aux 2")
        desk.get(CHANNEL).set_arg(3, "9")
        self.assertEqual(self.said(own, desk), [("Local input 9", "AES50-B input 3")])

    def test_the_input_by_another_slot_is_told_by_the_scenes(self):
        own, desk = patched(9, "aes50-a 22"), patched(12, "aes50-a 22")
        self.assertEqual(self.said(own, desk), [("AES50-A input 22", "Local input 12")])

    def test_a_line_taken_out(self):
        got = strip_moves(base(), [changed(CHANNEL, '"OH R" 11 YEi 12', None)], base())
        self.assertEqual([(move.value, move.was) for strip in got for move in strip.moves], [("absent", "present")])


if __name__ == "__main__":
    unittest.main()
