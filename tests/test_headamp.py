"""A head amp's gain and +48V. The gain is held to the desk's 0.5 dB step in the token, in both
`transforms` setters and in a band plan's `gain_db`; the `headamp` setters write either field by
channel or by input, mirrored across a linked pair.

Fixture facts the cases lean on, in example.scn: channel 5 reads `/headamp/004 +26.0 OFF`, which is
local input 5; 11/12 are linked and read 010 and 011, both `+37.0 ON`; 27/28 are linked and read 042
and 043, both `+13.0 OFF`; 29's source is OFF, and 30, 31 and 32 read card inputs; no channel reads
AES50-A input 21, `/headamp/052`; every /config/linkcfg preference is ON.
"""

import contextlib
import io
import json
import math
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.orchestrators.band_swap import apply_plan
from x32scene.services import transforms
from x32scene.services.headamp import headamp_targets, set_channel_headamp, set_input_headamp

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
STEP = "gain must be a multiple of 0.5 dB from -12 to +60"
PLAN_STEP = "channel 5: gain_db must be a multiple of 0.5 dB from -12 to +60, got 7.3"
HADLY_OFF = "/config/linkcfg OFF ON ON ON"


def changed(before, after):
    return {a.path: b.args for a, b in zip(before.lines, after.lines, strict=True) if a.raw != b.raw}


def example(*raws, drop=None):
    """The fixture with each of ``raws`` in place of the line at its path, and no ``drop`` line."""
    lines = {ln.path: ln.raw for ln in Scene.load(EXAMPLE).lines}
    lines |= {raw.split()[0]: raw for raw in raws}
    lines.pop(drop, None)
    return Scene.parse("\n".join(lines.values()) + "\n")


def edited(edit, *raws):
    """What ``edit`` returned and the lines it changed, on the fixture with ``raws`` put in."""
    before, sc = example(*raws), example(*raws)
    return edit(sc), changed(before, sc)


def by_channel(ch, **kw):
    return lambda sc: set_channel_headamp(sc, ch, **kw)


def by_input(source, **kw):
    return lambda sc: set_input_headamp(sc, source, **kw)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class HeadampGainTokenTest(unittest.TestCase):
    def test_tokens(self):
        for db, token in ((60, "+60.0"), (-12, "-12.0"), (30.5, "+30.5"), (-0.5, "-0.5"),
                          (0, "+0.0"), (-0.0, "+0.0"), (7, "+7.0")):
            with self.subTest(db=db):
                self.assertEqual(transforms.headamp_gain_token(db), token)

    def test_refusals(self):
        for db in (7.3, 0.25, 60.5, -12.5, math.nan, math.inf, -math.inf, True, "3", None,
                   10**400, -10**400):
            with self.subTest(db=db):
                with self.assertRaises(ValueError) as cm:
                    transforms.headamp_gain_token(db)
                self.assertIn(STEP, str(cm.exception))


class HeadampCase(unittest.TestCase):
    def refused(self, edit, message, error=ValueError, sc=None):
        sc = sc or example()
        text = sc.dump()
        with self.assertRaises(error) as cm:
            edit(sc)
        self.assertIn(message, str(cm.exception))
        self.assertEqual(sc.dump(), text)


class StepRuleTest(HeadampCase):
    def writes(self, edit, args):
        before, sc = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        edit(sc)
        self.assertEqual(changed(before, sc), {"/headamp/004": args})

    def test_set_headamp_index(self):
        self.refused(lambda sc: transforms.set_headamp_index(sc, 4, gain_db=7.3), STEP)
        self.writes(lambda sc: transforms.set_headamp_index(sc, 4, gain_db=-0.0), ["+0.0", "OFF"])

    def test_set_headamp(self):
        self.refused(lambda sc: transforms.set_headamp(sc, "local", 5, gain_db=7.3), STEP)
        self.writes(lambda sc: transforms.set_headamp(sc, "local", 5, gain_db=-0.0),
                    ["+0.0", "OFF"])

    def test_a_plan_gain_off_the_step(self):
        def plan(db):
            return lambda sc: apply_plan(sc, {"channels": {"5": {"gain_db": db}}})
        self.refused(plan(7.3), PLAN_STEP)
        self.writes(plan(30.5), ["+30.5", "OFF"])
        self.writes(plan(-0.0), ["+0.0", "OFF"])

    def test_band_setup_with_a_plan_gain_off_the_step(self):
        with tempfile.TemporaryDirectory() as d:
            plan, out = os.path.join(d, "plan.json"), os.path.join(d, "out.scn")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"channels": {"5": {"gain_db": 7.3}}}, fh)
            code, text, err = run("band-setup", EXAMPLE, plan, "-o", out)
            self.assertEqual((code, text), (2, ""))
            self.assertIn(f"plan failed, nothing written: {PLAN_STEP}", err)
            self.assertFalse(os.path.exists(out))


class HeadampTargetsTest(unittest.TestCase):
    def test_a_pair_and_a_head_amp_no_channel_reads(self):
        for idx, targets in ((10, [10, 11]), (11, [11, 10]), (4, [4]), (52, [52])):
            with self.subTest(idx=idx):
                self.assertEqual(headamp_targets(example(), idx), targets)

    def test_every_readers_partner_ascending(self):
        sc = example('/ch/05/config "Rack 1" 6 YEi 11',
                     "/config/chlink OFF OFF ON OFF OFF ON OFF ON OFF OFF OFF OFF OFF ON OFF ON")
        self.assertEqual(headamp_targets(sc, 10), [10, 5, 11])
        self.assertEqual(headamp_targets(sc, 10, linked=False), [10])

    def test_a_partner_with_no_head_amp_or_the_same_one(self):
        for slot in (0, 11):
            with self.subTest(slot=slot):
                sc = example(f'/ch/12/config "OH R" 11 YEi {slot}')
                self.assertEqual(headamp_targets(sc, 10), [10])

    def test_linked_is_taken_by_keyword_only(self):
        with self.assertRaises(TypeError):
            headamp_targets(example(), 10, False)


class SetChannelHeadampTest(HeadampCase):
    def test_one_field_leaves_the_other(self):
        for ch, kw, path, args in ((5, {"gain_db": 30}, "/headamp/004", ["+30.0", "OFF"]),
                                   (5, {"phantom": True}, "/headamp/004", ["+26.0", "ON"]),
                                   (1, {"gain_db": 0}, "/headamp/000", ["+0.0", "OFF"])):
            with self.subTest(ch=ch, kw=kw):
                self.assertEqual(edited(by_channel(ch, **kw)), ([path], {path: args}))

    def test_a_channel_on_another_slot(self):
        self.assertEqual(
            edited(by_channel(5, gain_db=20), '/ch/05/config "Rack 1" 6 YEi 9'),
            (["/headamp/008"], {"/headamp/008": ["+20.0", "OFF"]}))

    def test_a_linked_pair_is_written_from_either_side(self):
        for ch, phantom, paths, args in (
                (11, False, ["/headamp/010", "/headamp/011"], ["+20.0", "OFF"]),
                (12, False, ["/headamp/011", "/headamp/010"], ["+20.0", "OFF"]),
                (27, True, ["/headamp/042", "/headamp/043"], ["+20.0", "ON"])):
            with self.subTest(ch=ch):
                self.assertEqual(edited(by_channel(ch, gain_db=20, phantom=phantom)),
                                 (paths, dict.fromkeys(paths, args)))

    def test_link_off_and_link_forced(self):
        one = (["/headamp/010"], {"/headamp/010": ["+20.0", "ON"]})
        both = (["/headamp/010", "/headamp/011"],
                {"/headamp/010": ["+20.0", "ON"], "/headamp/011": ["+20.0", "ON"]})
        self.assertEqual(edited(by_channel(11, gain_db=20, linked=False)), one)
        self.assertEqual(edited(by_channel(11, gain_db=20), HADLY_OFF), one)
        self.assertEqual(edited(by_channel(11, gain_db=20, linked=True), HADLY_OFF), both)

    def test_an_unequal_pair_keeps_each_sides_other_field(self):
        both = ["/headamp/010", "/headamp/011"]
        self.assertEqual(
            edited(by_channel(11, gain_db=20), "/headamp/011 +37.0 OFF"),
            (both, {"/headamp/010": ["+20.0", "ON"], "/headamp/011": ["+20.0", "OFF"]}))
        self.assertEqual(
            edited(by_channel(11, phantom=False), "/headamp/011 +30.5 ON"),
            (both, {"/headamp/010": ["+37.0", "OFF"], "/headamp/011": ["+30.5", "OFF"]}))

    def test_no_head_amp(self):
        for ch, source in ((29, "OFF"), (30, "USB Card (DAW) 32"), (31, "USB Card (DAW) 1"),
                           (32, "USB Card (DAW) 2")):
            with self.subTest(ch=ch):
                self.refused(by_channel(ch, gain_db=20),
                             f"channel {ch} has no head amp: its source is {source}")

    def test_a_missing_or_empty_channel_line(self):
        edit = by_channel(5, gain_db=20)
        self.refused(edit, "no /ch/05/config", KeyError, example(drop="/ch/05/config"))
        self.refused(edit, "/ch/05/config has 0 value(s)", IndexError, example("/ch/05/config"))

    def test_bad_arguments(self):
        for kw, message in (({"gain_db": 7.3, "phantom": True}, STEP), ({"gain_db": 61}, STEP),
                            ({"gain_db": 20, "phantom": "ON"}, "phantom must be True or False"),
                            ({"gain_db": 20, "phantom": 1}, "phantom must be True or False")):
            with self.subTest(kw=kw):
                self.refused(by_channel(5, **kw), message)
        for ch in (0, 33, True, "5"):
            with self.subTest(ch=ch):
                self.refused(by_channel(ch, gain_db=20), "channel must be 1-32")

    def test_a_short_or_missing_line_writes_neither_side(self):
        for path in ("/headamp/010", "/headamp/011"):
            with self.subTest(path=path):
                edit = by_channel(11, gain_db=20)
                self.refused(edit, f"{path} has 1 value(s)", IndexError, example(f"{path} +37.0"))
                self.refused(edit, f"no {path}", KeyError, example(drop=path))


class SetInputHeadampTest(HeadampCase):
    def test_an_input_no_channel_reads(self):
        for source in ("aes50-a 21", "AES50-A input 21", 53):
            with self.subTest(source=source):
                self.assertEqual(edited(by_input(source, phantom=True), "/headamp/052 +9.5 OFF"),
                                 (["/headamp/052"], {"/headamp/052": ["+9.5", "ON"]}))

    def test_the_first_and_last_head_amp(self):
        for source, path in ((1, "/headamp/000"), ("aes50-b 48", "/headamp/127")):
            with self.subTest(source=source):
                self.assertEqual(edited(by_input(source, gain_db=5.5)),
                                 ([path], {path: ["+5.5", "OFF"]}))

    def test_an_input_a_linked_channel_reads(self):
        ten, eleven = {"/headamp/010": ["+20.0", "ON"]}, {"/headamp/011": ["+20.0", "ON"]}
        self.assertEqual(edited(by_input("local 11", gain_db=20)),
                         (["/headamp/010", "/headamp/011"], ten | eleven))
        self.assertEqual(edited(by_input("local 11", gain_db=20, linked=False)),
                         (["/headamp/010"], ten))

    def test_no_head_amp(self):
        for source, name in (("card 7", "USB Card (DAW) 7"), ("off", "OFF"), ("aux 2", "Aux In 2"),
                             (129, "USB Card (DAW) 1")):
            with self.subTest(source=source):
                self.refused(by_input(source, phantom=True),
                             f"{name} has no head amp: only a local or AES50 input has one")

    def test_bad_arguments(self):
        for source, kw, message in (("local 33", {"gain_db": 20}, "local inputs run 1-32, got 33"),
                                    ("local 11", {"gain_db": 7.3, "phantom": True}, STEP),
                                    ("local 11", {"gain_db": 20, "phantom": "ON"},
                                     "phantom must be True or False")):
            with self.subTest(source=source, kw=kw):
                self.refused(by_input(source, **kw), message)

    def test_a_short_or_missing_line_writes_neither_side(self):
        for path in ("/headamp/010", "/headamp/011"):
            with self.subTest(path=path):
                edit = by_input("local 11", gain_db=20)
                self.refused(edit, f"{path} has 1 value(s)", IndexError, example(f"{path} +37.0"))
                self.refused(edit, f"no {path}", KeyError, example(drop=path))


if __name__ == "__main__":
    unittest.main()
