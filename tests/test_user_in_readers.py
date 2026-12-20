"""What reads a user-in slot: the strips whose input a UIN block of the selected bank maps to
it, then the AES50, card and XLR-out positions a UIN block fills from it."""

import os
import unittest

from x32scene import Scene
from x32scene.services.routing import uin_start, uout_start
from x32scene.services.routing_out import user_in_readers

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def scene_with(*raws: str) -> Scene:
    """example.scn with the line of each raw's path replaced by that raw."""
    with open(EXAMPLE, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    for raw in raws:
        path = raw.split(" ", 1)[0]
        i = next(i for i, ln in enumerate(lines) if ln.split(" ", 1)[0] == path)
        lines[i] = raw
    return Scene.parse("\n".join(lines))


IN = "/config/routing/IN UIN1-8 UIN9-16 A1-8 UIN25-32 AUX1-4"


class UinStartTest(unittest.TestCase):
    def test_a_written_token_gives_its_first_slot(self):
        self.assertEqual(uin_start("CARD", block=0, tok="UIN25-32"), 25)
        self.assertEqual(uin_start("OUT", block=1, tok="UIN29-32"), 29)

    def test_other_tokens_give_none(self):
        for key, block, tok in [("OUT", 0, "UIN29-32"), ("CARD", 0, "UIN0-7"), ("AES50B", 0, "UIN"),
                                ("CARD", 0, "UOUT1-8"), ("CARD", 9, "UIN1-8")]:
            self.assertIsNone(uin_start(key, block=block, tok=tok), (key, block, tok))

    def test_uout_start_is_unchanged(self):
        self.assertEqual(uout_start("CARD", block=1, tok="UOUT9-16"), 9)
        self.assertIsNone(uout_start("CARD", block=0, tok="UIN1-8"))
        self.assertIsNone(uout_start("CARD", block=0, tok="UOUT0-7"))


class UserInReadersTest(unittest.TestCase):
    def test_a_channel_on_a_uin_block_reads_its_slot(self):
        sc = Scene.load(EXAMPLE)
        self.assertEqual(user_in_readers(sc, 30), ['ch 30 "Click"'])
        self.assertEqual(user_in_readers(sc, 29), ["ch 29"])
        self.assertEqual(user_in_readers(sc, 1), ['ch 01 "Kick"'])

    def test_a_slot_no_block_reads_has_no_reader(self):
        self.assertEqual(user_in_readers(Scene.load(EXAMPLE), 17), [])

    def test_an_offset_uin_block(self):
        sc = scene_with(IN.replace("UIN1-8 ", "UIN9-16 ", 1))
        self.assertEqual(user_in_readers(sc, 9), ['ch 01 "Kick"', 'ch 09 "Floor 1"'])
        self.assertEqual(user_in_readers(sc, 1), [])

    def test_an_aux_slot_past_a_partial_span_reads_aux_in(self):
        sc = scene_with(IN.replace("AUX1-4", "UIN1-4"))
        self.assertEqual(user_in_readers(sc, 1), ['ch 01 "Kick"', "auxin 01"])
        self.assertEqual(user_in_readers(sc, 5), ['ch 05 "Rack 1"'])

    def test_output_banks_on_a_uin_block(self):
        sc = scene_with(
            "/config/routing/AES50A OUT1-8 OUT9-16 UIN25-32 P169-16 AUX/CR AUX/TB",
            "/config/routing/CARD UIN25-32 UOUT9-16 UOUT17-24 UOUT33-40",
            "/config/routing/OUT OUT1-4 UIN29-32 OUT9-12 OUT13-16",
        )
        self.assertEqual(
            user_in_readers(sc, 30),
            ['ch 30 "Click"', "AES50-A 22", "CARD track 6", "XLR-out routing 6"],
        )

    def test_a_token_the_console_does_not_write_feeds_nothing(self):
        sc = scene_with(
            "/config/routing/OUT UIN29-32 OUT5-8 OUT9-12 OUT13-16",
            "/config/routing/CARD UIN0-7 UOUT9-16 UOUT17-24 UOUT33-40",
            "/config/routing/AES50B UIN UOUT9-16 UOUT17-24 UOUT33-40 UOUT41-48 UOUT41-48",
        )
        self.assertEqual(user_in_readers(sc, 29), ["ch 29"])
        self.assertEqual(user_in_readers(sc, 1), ['ch 01 "Kick"'])

    def test_a_long_destination_line_reads_no_block_past_its_last(self):
        sc = scene_with(
            "/config/routing/CARD UOUT1-8 UOUT9-16 UOUT17-24 UOUT33-40 UIN25-32 UIN25-32",
            "/config/routing/OUT OUT1-4 OUT5-8 OUT9-12 OUT13-16 UIN29-32",
            "/config/routing/AES50A OUT1-8 OUT9-16 P161-8 P169-16 AUX/CR AUX/TB UIN25-32",
        )
        self.assertEqual(user_in_readers(sc, 30), ['ch 30 "Click"'])

    def test_the_play_switch_reads_the_play_bank(self):
        sc = scene_with("/config/routing PLAY")
        self.assertEqual(user_in_readers(sc, 1), [])
        self.assertEqual(user_in_readers(sc, 30), ['ch 30 "Click"'])

    def test_a_damaged_strip_config_is_left_out(self):
        for raw in ('/ch/30/config "Click" 1 WHi x', "/ch/30/config",
                    '/ch/30/config "Click" 1 WHi +30', '/ch/30/config "Click" 1 WHi \uff13\uff10'):
            self.assertEqual(user_in_readers(scene_with(raw), 30), [], raw)


if __name__ == "__main__":
    unittest.main()
