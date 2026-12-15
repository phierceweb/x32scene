"""set-comp's --on/--off, --knee, --det and --hold, and set-gate's --on/--off and --hold.

Fixture facts: ``/ch/01/dyn`` has 15 fields and ``/mtx/01/dyn`` 14 (no keysrc); channels
11/12 are linked with the dyn link preference ON.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.channelfx import set_comp, set_gate

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
CH1_DYN = "ON COMP RMS LOG -22.0 2.5 3 5.50 12 0.05 89 POST 0 100 OFF".split()
CH1_GATE = "ON EXP2 -52.5 44.5 0 142 101 0".split()


def _run(*argv) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def _with(fields: list[str], index: int, token: str) -> list[str]:
    out = list(fields)
    out[index] = token
    return out


class DynFlagsTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = os.path.join(d.name, "out.scn")

    def _ok(self, *argv) -> Scene:
        if os.path.exists(self.out):
            os.remove(self.out)
        code, _, err = _run(*argv, "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        return Scene.load(self.out)

    def _changed(self) -> list[str]:
        before, after = Scene.load(EXAMPLE), Scene.load(self.out)
        return [ln.path for ln in after.lines if ln.path and before.get(ln.path).raw != ln.raw]

    def _refused(self, code_wanted, *argv) -> str:
        if os.path.exists(self.out):
            os.remove(self.out)
        code, _, err = _run(*argv, "-o", self.out)
        self.assertEqual(code, code_wanted, err)
        self.assertFalse(os.path.exists(self.out))
        return err

    def test_comp_off(self):
        sc = self._ok("set-comp", EXAMPLE, "1", "--off")
        self.assertEqual(sc.get("/ch/01/dyn").args, _with(CH1_DYN, 0, "OFF"))
        self.assertEqual(self._changed(), ["/ch/01/dyn"])

    def test_comp_knee_det_hold_each_move_one_field(self):
        cases = [(("--knee", "5"), 6, "5"), (("--det", "peak"), 2, "PEAK"),
                 (("--hold", "31.7"), 9, "31.7"), (("--hold", "9.996"), 9, "10.0"),
                 (("--hold", "0.02"), 9, "0.02"), (("--hold", "2000"), 9, "2000")]
        for flags, index, token in cases:
            with self.subTest(flags=flags):
                sc = self._ok("set-comp", EXAMPLE, "1", *flags)
                self.assertEqual(sc.get("/ch/01/dyn").args, _with(CH1_DYN, index, token))

    def test_matrix_dyn_keeps_fourteen_fields(self):
        sc = self._ok("set-comp", EXAMPLE, "/mtx/01", "--knee", "2", "--hold", "126")
        self.assertEqual(sc.get("/mtx/01/dyn").args,
                         "OFF COMP RMS LOG 0.0 3.0 2 0.00 10 126 151 POST 100 OFF".split())

    def test_comp_on_mirrors_a_linked_pair(self):
        sc = self._ok("set-comp", EXAMPLE, "11", "--on")
        self.assertEqual(sc.get("/ch/11/dyn").args[0], "ON")
        self.assertEqual(sc.get("/ch/12/dyn").args[0], "ON")
        sc = self._ok("set-comp", EXAMPLE, "11", "--on", "--no-link")
        self.assertEqual(sc.get("/ch/11/dyn").args[0], "ON")
        self.assertEqual(sc.get("/ch/12/dyn").args[0], "OFF")

    def test_gate_off_and_hold(self):
        sc = self._ok("set-gate", EXAMPLE, "1", "--off")
        self.assertEqual(sc.get("/ch/01/gate").args, _with(CH1_GATE, 0, "OFF"))
        sc = self._ok("set-gate", EXAMPLE, "1", "--hold", "250")
        self.assertEqual(sc.get("/ch/01/gate").args, _with(CH1_GATE, 5, "250"))

    def test_gate_on_mirrors_a_linked_pair(self):
        sc = self._ok("set-gate", EXAMPLE, "11", "--on")
        self.assertEqual(sc.get("/ch/11/gate").args[0], "ON")
        self.assertEqual(sc.get("/ch/12/gate").args[0], "ON")

    def test_argparse_refusals(self):
        for argv in (("set-comp", EXAMPLE, "1", "--on", "--off"),
                     ("set-gate", EXAMPLE, "1", "--on", "--off"),
                     ("set-comp", EXAMPLE, "1", "--det", "FAST"),
                     ("set-comp", EXAMPLE, "1", "--knee", "2.5")):
            with self.subTest(argv=argv):
                self._refused(2, *argv)

    def test_value_refusals_write_nothing(self):
        for argv in (("set-comp", EXAMPLE, "1", "--knee", "6"),
                     ("set-comp", EXAMPLE, "1", "--hold", "0.01"),
                     ("set-gate", EXAMPLE, "/bus/01", "--off")):
            with self.subTest(argv=argv):
                err = self._refused(1, *argv)
                self.assertTrue(err.startswith("x32scene: "), err)

    def test_bare_set_comp_names_every_flag(self):
        err = self._refused(1, "set-comp", EXAMPLE, "1")
        self.assertTrue(err.rstrip().endswith(
            "--thr --ratio --makeup --attack --release --on --off --knee --det --hold"), err)

    def test_snippet_edit_carries_the_dyn_line(self):
        out = os.path.join(os.path.dirname(self.out), "out.snp")
        code, _, err = _run("snippet", EXAMPLE, "-o", out, "--edit", "set-comp 1 --off")
        self.assertEqual(code, 0, err)
        self.assertEqual([ln.path for ln in Scene.load(out).lines[1:]], ["/ch/01/dyn"])


class KneeLibraryTest(unittest.TestCase):
    def test_knee_must_be_a_whole_number(self):
        for knee in (2.0, True):
            with self.subTest(knee=knee):
                sc = Scene.load(EXAMPLE)
                with self.assertRaisesRegex(ValueError, "knee must be a whole number 0-5"):
                    set_comp(sc, 1, knee=knee)
                self.assertEqual(sc.get("/ch/01/dyn").args, CH1_DYN)

    def test_a_refusal_writes_no_field_before_it(self):
        sc = Scene.load(EXAMPLE)
        with self.assertRaises(ValueError):
            set_comp(sc, 1, on=False, knee=6)
        self.assertEqual(sc.get("/ch/01/dyn").args, CH1_DYN)
        with self.assertRaises(ValueError):
            set_gate(sc, 1, on=False, hold=0.01)
        self.assertEqual(sc.get("/ch/01/gate").args, CH1_GATE)

    def test_a_short_partner_line_writes_neither_side(self):
        for line, setter in (("gate", set_gate), ("dyn", set_comp)):
            with self.subTest(line=line):
                sc = Scene.load(EXAMPLE)
                text = sc.dump().replace(sc.get(f"/ch/12/{line}").raw, f"/ch/12/{line} ON EXP2")
                sc = Scene.parse(text)
                before = list(sc.get(f"/ch/11/{line}").args)
                with self.assertRaises(IndexError):
                    setter(sc, 11, hold=250)
                self.assertEqual(sc.get(f"/ch/11/{line}").args, before)


if __name__ == "__main__":
    unittest.main()
