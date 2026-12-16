"""The band plan's comp keys on, knee, det and hold, and gate keys on and hold.

Fixture facts: ``/ch/01/dyn`` and ``/ch/01/gate`` as below; channels 11/12 are linked, and a
plan never mirrors.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest

from x32scene.cli import main
from x32scene.model import Scene
from x32scene.orchestrators.band_swap import apply_plan

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


class PlanDynKeysTest(unittest.TestCase):
    def setUp(self):
        self.sc = Scene.load(EXAMPLE)

    def _dirty(self):
        return [ln.path for ln in self.sc.lines if ln.dirty]

    def test_comp_keys(self):
        apply_plan(self.sc, {"channels": {"1": {"comp": {
            "on": False, "knee": 5, "det": "PEAK", "hold": 31.7}}}})
        self.assertEqual(self.sc.get("/ch/01/dyn").args,
                         "OFF COMP PEAK LOG -22.0 2.5 5 5.50 12 31.7 89 POST 0 100 OFF".split())
        self.assertEqual(self._dirty(), ["/ch/01/dyn"])

    def test_gate_keys(self):
        apply_plan(self.sc, {"channels": {"1": {"gate": {"on": False, "hold": 250}}}})
        self.assertEqual(self.sc.get("/ch/01/gate").args,
                         "OFF EXP2 -52.5 44.5 0 250 101 0".split())

    def test_a_linked_channel_is_edited_alone(self):
        apply_plan(self.sc, {"channels": {"11": {"comp": {"on": True}}}})
        self.assertEqual(self.sc.get("/ch/11/dyn").args[0], "ON")
        self.assertEqual(self.sc.get("/ch/12/dyn").args[0], "OFF")


class PlanDynKeyRefusalTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def _refused(self, section, key, value) -> str:
        plan = os.path.join(self.dir, "p.json")
        out = os.path.join(self.dir, "out.scn")
        with open(plan, "w") as fh:
            json.dump({"channels": {"1": {section: {key: value}}}}, fh)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = main(["band-setup", EXAMPLE, plan, "-o", out])
        self.assertEqual(rc, 2, err.getvalue())
        self.assertFalse(os.path.exists(out))
        return err.getvalue()

    def test_bad_values_are_refused_naming_channel_and_key(self):
        cases = [("comp", "on", "false"), ("comp", "on", 1),
                 ("comp", "knee", 2.5), ("comp", "knee", True), ("comp", "knee", "2"),
                 ("comp", "det", 1), ("comp", "det", "FAST"),
                 ("gate", "on", 0), ("gate", "hold", "1")]
        for section, key, value in cases:
            with self.subTest(section=section, key=key, value=value):
                err = self._refused(section, key, value)
                self.assertIn("nothing written", err)
                self.assertIn(f"channel 1: {section}: {key}", err)

    def _out_of_range(self, section, key, *cases):
        for value, said in cases:
            with self.subTest(value=value):
                self.assertEqual(self._refused(section, key, value),
                                 f"plan failed, nothing written: channel 1: {section}: {said}\n")

    def test_comp_thr_out_of_range(self):
        self._out_of_range("comp", "thr", (-60.5, "thr -60.5 out of range [-60, 0]"),
                           (1, "thr 1 out of range [-60, 0]"))

    def test_comp_ratio_not_one_of_the_consoles(self):
        for value in ("6", 4):
            with self.subTest(value=value):
                self.assertIn(f"channel 1: comp: ratio {value!r} not in ['1.1', ",
                              self._refused("comp", "ratio", value))

    def test_comp_knee_out_of_range(self):
        self._out_of_range("comp", "knee", (-1, "knee must be a whole number 0-5, got -1"),
                           (6, "knee must be a whole number 0-5, got 6"))

    def test_comp_makeup_out_of_range(self):
        self._out_of_range("comp", "makeup", (-1, "makeup -1 out of range [0, 24]"),
                           (24.5, "makeup 24.5 out of range [0, 24]"))

    def test_comp_attack_out_of_range(self):
        self._out_of_range("comp", "attack", (-1, "attack -1 out of range [0, 120]"),
                           (121, "attack 121 out of range [0, 120]"))

    def test_comp_hold_out_of_range(self):
        self._out_of_range("comp", "hold", (0.01, "hold 0.01 out of range [0.02, 2000]"),
                           (2001, "hold 2001 out of range [0.02, 2000]"))

    def test_comp_release_out_of_range(self):
        self._out_of_range("comp", "release", (4, "release 4 out of range [5, 4000]"),
                           (4001, "release 4001 out of range [5, 4000]"))

    def test_gate_thr_out_of_range(self):
        self._out_of_range("gate", "thr", (-81, "thr -81 out of range [-80, 0]"),
                           (1, "thr 1 out of range [-80, 0]"))

    def test_gate_range_out_of_range(self):
        self._out_of_range("gate", "range", (2, "range 2 out of range [3, 60]"),
                           (61, "range 61 out of range [3, 60]"))

    def test_gate_attack_out_of_range(self):
        self._out_of_range("gate", "attack", (-1, "attack -1 out of range [0, 120]"),
                           (121, "attack 121 out of range [0, 120]"))

    def test_gate_hold_out_of_range(self):
        self._out_of_range("gate", "hold", (0.01, "hold 0.01 out of range [0.02, 2000]"),
                           (2001, "hold 2001 out of range [0.02, 2000]"))

    def test_gate_release_out_of_range(self):
        self._out_of_range("gate", "release", (4, "release 4 out of range [5, 4000]"),
                           (4001, "release 4001 out of range [5, 4000]"))

    def test_whole_number_knee_written_as_a_float_is_refused(self):
        err = self._refused("comp", "knee", 2.0)
        self.assertIn("channel 1: comp: knee", err)

    def test_unknown_key_is_still_refused(self):
        err = self._refused("comp", "mode", "EXP")
        self.assertIn("channel 1: comp: unknown key(s): mode", err)


if __name__ == "__main__":
    unittest.main()
