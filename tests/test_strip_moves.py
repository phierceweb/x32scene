"""Changed lines in the words of the desk's surface: the setting, its value and the one it is
held against, strip by strip, with a linked bus pair as one mix."""

import os
import unittest

from x32scene import Scene
from x32scene.services.changeover import not_carried
from x32scene.services.channelfx import set_comp, set_eq_band, set_eq_on, set_gate
from x32scene.services.diff import Change
from x32scene.services.groups import set_dca, set_mute_group
from x32scene.services.headamp import set_channel_headamp
from x32scene.services.iem import set_iem_send, set_send_tap
from x32scene.services.routing_edit import set_input
from x32scene.services.routing_userpatch import set_user_in
from x32scene.services.strip_moves import mix_names, strip_moves
from x32scene.services.transforms import rename_strip, set_fader, set_mute

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def base() -> Scene:
    return Scene.load(EXAMPLE)


def told(*edits, names=()) -> dict[str, list[tuple[str, str, str]]]:
    """{strip: [(what, value, held against)]} once ``edits`` are made to the fixture."""
    was, now = base(), base()
    for scene in (was, now):
        for path, name in names:
            rename_strip(scene, path, name)
    for edit in edits:
        edit(now)
    return {s.label: [(m.what, m.value, m.was) for m in s.moves]
            for s in strip_moves(now, not_carried(now, was))}


class StripTest(unittest.TestCase):
    def test_a_strips_settings(self):
        got = told(lambda s: set_fader(s, 9, -3.0), lambda s: set_mute(s, 9),
                   lambda s: set_eq_band(s, 9, 2, gain=4.0), lambda s: set_eq_on(s, 9, False),
                   lambda s: set_gate(s, 9, thr=-31.0), lambda s: set_comp(s, 9, ratio="4"),
                   lambda s: set_channel_headamp(s, 9, gain_db=30.0, phantom=True))
        was = base()
        self.assertEqual(got, {"ch 09 Floor 1": [
            ("gate thr", "-31.0", was.get("/ch/09/gate").args[2]),
            ("comp ratio", "4.0", was.get("/ch/09/dyn").args[5]),
            ("eq", "off", "on"), ("eq 2 gain", "+4.00", "-2.75"),
            ("fader", "-3.0", "-1.0"), ("mute", "on", "off"),
            ("head amp", "+30.0", "+27.0"), ("+48V", "on", "off")]})

    def test_the_mains_and_the_links_go_by_the_desks_names(self):
        def put(path, i, value):
            return lambda s: s.get(path).set_arg(i, value)
        self.assertEqual(
            told(put("/ch/04/mix", 2, "OFF"), put("/ch/04/mix", 4, "ON"), put("/ch/04/mix", 5, "-9.0"),
                 put("/config/auxlink", 1, "ON"), put("/config/fxlink", 0, "OFF"),
                 put("/config/buslink", 0, "OFF"), put("/config/mtxlink", 2, "ON")),
            {"ch 04 Snare Bot": [("main LR", "off", "on"), ("main M/C", "on", "off"),
                                 ("M/C level", "-9.0", "-oo")],
             "config": [("aux link pair 3/4", "on", "off"), ("FX return link pair 1/2", "off", "on"),
                        ("bus link pair 1/2", "off", "on"), ("matrix link pair 5/6", "on", "off")]})

    def test_strips_come_in_the_desks_order_then_the_console_wide_lines(self):
        got = told(lambda s: s.get("/config/chlink").set_arg(3, "ON"),
                   lambda s: s.get("/config/mute").set_arg(2, "ON"),
                   lambda s: set_mute(s, "/dca/2"), lambda s: set_mute(s, "/bus/13"),
                   lambda s: set_mute(s, "/auxin/01"), lambda s: set_fader(s, "/main/st", -6.0),
                   lambda s: set_mute(s, 21), lambda s: set_mute(s, 3))
        self.assertEqual([k.split()[:2] for k in got],
                         [["ch", "03"], ["ch", "21"], ["auxin", "01"], ["bus", "13"],
                          ["main", "st"], ["dca", "2"], ["config"]])
        self.assertEqual(got["config"], [("ch link pair 7/8", "on", "off"),
                                         ("mute group 3", "on", "off")])
        self.assertEqual({k: v for k, v in got.items() if k.startswith(("dca", "bus"))},
                         {"bus 13 Plate": [("mute", "on", "off")],
                          f"dca 2 {base().get('/dca/2/config').args[0].strip(chr(34))}":
                              [("mute", "on", "off")]})

    def test_the_groups_a_strip_is_in(self):
        dcas, mutes = base().get("/ch/09/grp").args
        self.assertEqual((dcas, mutes), ("%00000001", "%000001"))
        got = told(lambda s: set_dca(s, 9, 7), lambda s: set_mute_group(s, 9, 1, False),
                   lambda s: set_mute_group(s, 9, 5))["ch 09 Floor 1"]
        self.assertEqual(got, [("DCAs", "1 7", "1"), ("mute groups", "5", "1")])
        self.assertEqual(told(lambda s: set_dca(s, 9, 1, False)),
                         {"ch 09 Floor 1": [("DCAs", "none", "1")]})

    def test_what_a_channel_listens_to(self):
        self.assertEqual(told(lambda s: set_input(s, 9, "local 3")),
                         {"ch 09 Floor 1": [("source", "Local input 3", "Local input 9")]})
        self.assertEqual(told(lambda s: rename_strip(s, 9, "Tom")),
                         {"ch 09 Tom": [("name", '"Tom"', '"Floor 1"')]})

    def test_a_user_in_slot_goes_by_its_sources(self):
        self.assertEqual(told(lambda s: set_user_in(s, 5, "off"), lambda s: set_user_in(s, 29, "aux 2"),
                              lambda s: set_user_in(s, 30, "aes50-b 41")),
                         {"routing": [("user-in slot 5", "OFF", "Local input 5"),
                                      ("user-in slot 29", "Aux In 2", "OFF"),
                                      ("user-in slot 30", "AES50-B input 41", "USB Card (DAW) 32")]})

    def test_other_numbers_and_a_slot_that_holds_none_are_told_as_they_stand(self):
        self.assertEqual(told(lambda s: s.get("/config/userrout/out").set_arg(4, "54"),
                              lambda s: s.get("/ch/09/config").set_arg(1, "12")),
                         {"ch 09 Floor 1": [("icon", "12", "8")], "routing": [("user-out slot 5", "54", "5")]})
        slots = base().get("/config/userrout/in").raw
        (moved,) = strip_moves(base(), [Change("/config/userrout/in", slots.replace(" 5 ", " AN5 ", 1), slots)])
        self.assertEqual([(m.what, m.value, m.was) for m in moved.moves], [("user-in slot 5", "Local input 5", "AN5")])

    def test_a_head_amp_no_channel_reads(self):
        self.assertEqual(told(lambda s: s.get("/headamp/050").set_arg(0, "+11.0")),
                         {"headamp": [("050 gain", "+11.0", base().get("/headamp/050").args[0])]})

    def test_an_effects_type_is_said_once(self):
        (rack,) = strip_moves(base(), [Change("/fx/3", "/fx/3 HALL", "/fx/3 PLAT")])
        self.assertEqual([(m.what, m.value, m.was) for m in rack.moves],
                         [("fx 3 type", "PLAT (Plate Reverb)", "HALL (Hall Reverb)")])

    def test_a_line_only_one_side_has(self):
        for path, what, value in (("/mtx/02/grp", "groups", "present"),
                                  ("/ch/02/config", "config", "present"),
                                  ("/ch/02/eq/3", "eq 3", "present"),
                                  ("/ch/02/mix/07", "in Bass L", "present"),
                                  ("/ch/02/mix/fader", "fader", "-3.0"),
                                  ("/ch/02/mix/on", "mute", "off")):
            raw = f"{path} {'ON' if path.endswith('/on') else '-3.0'}"
            for sides, want in (((None, raw), (value, "absent")), ((raw, None), ("absent", value))):
                with self.subTest(path=path, want=want):
                    (strip,) = strip_moves(base(), [Change(path, *sides)])
                    self.assertEqual([(m.what, m.value, m.was) for m in strip.moves],
                                     [(what, *want)])

    def test_a_line_that_only_holds_another_number_of_fields(self):
        raw = base().get("/ch/09/mix/04").raw
        (strip,) = strip_moves(base(), [Change("/ch/09/mix/04", raw, raw + " +0 PRE 0")])
        self.assertEqual([(m.what, m.value, m.was) for m in strip.moves],
                         [("in Drums fields", "5", "2")])


class MixTest(unittest.TestCase):
    """The fixture's buses 1-12 are linked pairs named "... L" and "... R", 13-16 single."""

    def sends(self, *edits, names=()):
        (moves,) = told(*edits, names=names).values()
        return moves

    def test_a_linked_pair_is_one_mix(self):
        self.assertEqual(self.sends(lambda s: set_iem_send(s, 5, 3, level_db=-20.0),
                                    lambda s: set_iem_send(s, 5, 4, level_db=-20.0)),
                         [("in Drums", "-20.0", "-9.8")])

    def test_a_pair_whose_sides_moved_apart_is_two(self):
        self.assertEqual(self.sends(lambda s: set_iem_send(s, 5, 3, level_db=-20.0)),
                         [("in Drums L", "-20.0", "-9.8")])
        self.assertEqual(self.sends(lambda s: set_iem_send(s, 5, 3, level_db=-20.0),
                                    lambda s: set_iem_send(s, 5, 4, level_db=-21.0)),
                         [("in Drums L", "-20.0", "-9.8"), ("in Drums R", "-21.0", "-9.8")])

    def test_two_single_buses_that_moved_alike_are_two(self):
        was, now = base(), base()
        for bus in (13, 14):
            set_iem_send(was, 5, bus, level_db=-12.0)
            set_iem_send(now, 5, bus, level_db=-20.0)
        (strip,) = strip_moves(now, not_carried(now, was))
        self.assertEqual([(m.what, m.value, m.was) for m in strip.moves],
                         [("in Plate", "-20.0", "-12.0"), ("in Room", "-20.0", "-12.0")])

    def test_what_a_pair_holds_once_goes_by_the_mix_when_its_sides_moved_apart(self):
        self.assertEqual(self.sends(lambda s: set_send_tap(s, 5, 3, "POST"),
                                    lambda s: set_iem_send(s, 5, 3, level_db=-20.0),
                                    lambda s: set_iem_send(s, 5, 4, level_db=-21.0)),
                         [("in Drums L", "-20.0", "-9.8"), ("in Drums tap", "POST", "PRE"),
                          ("in Drums R", "-21.0", "-9.8")])

    def test_a_send_names_its_mix_whichever_side_moved(self):
        now = base()
        set_iem_send(now, 5, 4, level_db=-21.0)
        set_iem_send(now, 5, 13, level_db=-21.0)
        set_fader(now, 5, -21.0)
        (strip,) = strip_moves(now, not_carried(now, base()))
        self.assertEqual([(m.thing, m.mix) for m in strip.moves],
                         [("fader", ""), ("in Drums R", "Drums"), ("in Plate", "Plate")])

    def test_a_send_is_told_as_it_is_heard(self):
        def send(*, on, level):
            return [lambda s, n=n: set_iem_send(s, 5, n, on=on, level_db=level) for n in (3, 4)]
        self.assertEqual(self.sends(*send(on=False, level=-20.0)), [("in Drums", "off", "-9.8")])
        self.assertEqual(self.sends(*send(on=False, level=None)), [("in Drums", "off", "-9.8")])
        off = Scene.parse(base().dump())
        for n in (3, 4):
            set_iem_send(off, 5, n, on=False)
        now = Scene.parse(off.dump())
        for n in (3, 4):
            set_iem_send(now, 5, n, level_db=-20.0)
        for scene, want in ((base(), ("-9.8", "off")), (now, ("off -20.0", "off -9.8"))):
            (strip,) = strip_moves(scene, not_carried(scene, off))
            self.assertEqual([(m.what, m.value, m.was) for m in strip.moves], [("in Drums", *want)])

    def test_what_only_the_odd_side_of_a_pair_holds(self):
        self.assertEqual(self.sends(lambda s: set_iem_send(s, 5, 3, on=False),
                                    lambda s: set_iem_send(s, 5, 4, on=False),
                                    lambda s: set_send_tap(s, 5, 3, "POST")),
                         [("in Drums", "off", "-9.8"), ("in Drums tap", "POST", "PRE")])
        self.assertEqual(self.sends(lambda s: set_send_tap(s, 5, 3, "POST")),
                         [("in Drums tap", "POST", "PRE")])

    def test_a_single_bus_by_its_name_or_number(self):
        level = base().get("/ch/05/mix/13").args[1]
        edit = [lambda s: set_iem_send(s, 5, 13, level_db=-33.0)]
        self.assertEqual(self.sends(*edit), [("in Plate", "-33.0", level)])
        self.assertEqual(self.sends(*edit, names=[("/bus/13", "")]), [("in bus 13", "-33.0", level)])

    def test_a_pair_by_what_its_two_names_say(self):
        edits = [lambda s: set_iem_send(s, 5, 3, level_db=-20.0),
                 lambda s: set_iem_send(s, 5, 4, level_db=-20.0)]
        for left, right, want in (("Kit", "Kit", "Kit"), ("Kit", "Perc", "Kit/Perc"),
                                  ("", "", "bus 3/4"), ("Kit", "", "Kit/bus 4"),
                                  ("Kit L", "Kit R", "Kit"), ("L", "R", "L/R")):
            with self.subTest(left=left, right=right):
                got = self.sends(*edits, names=[("/bus/03", left), ("/bus/04", right)])
                self.assertEqual(got, [(f"in {want}", "-20.0", "-9.8")])

    def test_the_mixes_a_run_of_buses_makes(self):
        self.assertEqual(mix_names(base(), range(1, 9)), ["Guitar", "Drums", "Guitar 2", "Bass"])
        self.assertEqual(mix_names(base(), range(9, 17)),
                         ["Vox", "Mix 6", "Plate", "Room", "Slapback", "Chamber"])
        self.assertEqual(mix_names(base(), [4, 13]), ["Drums", "Plate"])

    def test_a_pairs_own_strips_are_one_mix(self):
        """Both of a linked bus pair's strips go by the mix; what one side has apart, by its own."""
        level = base().get("/bus/03/mix").args[1]
        both = [lambda s, n=n: s.get(f"/bus/{n:02d}/mix").set_arg(1, "-6.0") for n in (3, 4)]
        self.assertEqual(told(*both), {"bus 03-04 Drums": [("fader", "-6.0", level)]})
        self.assertEqual(told(both[1]), {"bus 04 Drums R": [("fader", "-6.0", level)]})
        got = told(*both, lambda s: rename_strip(s, "/bus/04", "Perc"),
                   lambda s: set_mute(s, "/bus/13"), lambda s: set_mute(s, 21))
        self.assertEqual(list(got.items()), [
            ("ch 21 Gtr 2 DI", [("mute", "on", "off")]),
            ("bus 03-04 Drums L/Perc", [("fader", "-6.0", level)]),
            ("bus 04 Perc", [("name", '"Perc"', '"Drums R"')]),
            ("bus 13 Plate", [("mute", "on", "off")])])

    def test_a_pairs_own_strips_with_no_name(self):
        both = [lambda s, n=n: set_mute(s, f"/bus/{n:02d}") for n in (3, 4)]
        self.assertEqual(told(*both, names=[("/bus/03", ""), ("/bus/04", "")]),
                         {"bus 03-04": [("mute", "on", "off")]})

    def test_a_linked_channel_pair_is_two_strips(self):
        got = told(lambda s: set_mute(s, 11), lambda s: set_mute(s, 12))
        self.assertEqual([strip.split()[1] for strip in got], ["11", "12"])

    def test_a_bus_sends_to_a_matrix(self):
        (strip,) = strip_moves(base(), [Change("/bus/13/mix/02", "/bus/13/mix/02 ON -oo",
                                               "/bus/13/mix/02 ON -5.0")])
        self.assertEqual([(m.what, m.value, m.was) for m in strip.moves],
                         [("in matrix 2", "-5.0", "-oo")])


if __name__ == "__main__":
    unittest.main()
