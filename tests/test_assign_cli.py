"""set-assign --lr: the LR assign field of a six-field /mix line, mirrored under fdrmute.

Fixture facts: channels 11/12 and buses 1/2 and FX returns 1/2 are linked, ``/config/linkcfg``
has fdrmute ON; ``/mtx/01/mix`` and ``/main/m/mix`` carry two fields, ``/main/st/mix`` three.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.services import transforms as T

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def _run(*argv) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class SetAssignTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = os.path.join(d.name, "out.scn")

    def _ok(self, *argv) -> Scene:
        if os.path.exists(self.out):
            os.remove(self.out)
        code, _, err = _run("set-assign", EXAMPLE, *argv, "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        return Scene.load(self.out)

    def _changed(self) -> list[str]:
        before, after = Scene.load(EXAMPLE), Scene.load(self.out)
        return [ln.path for ln in after.lines if ln.path and before.get(ln.path).raw != ln.raw]

    def test_channel_lr_off(self):
        sc = self._ok("1", "--lr", "off")
        self.assertEqual(sc.get("/ch/01/mix").args, ["ON", "-4.8", "OFF", "+0", "OFF", "-oo"])
        self.assertEqual(self._changed(), ["/ch/01/mix"])

    def test_linked_channels_mirror_and_keep_their_pans(self):
        sc = self._ok("11", "--lr", "off")
        self.assertEqual(sc.get("/ch/11/mix").args[2:4], ["OFF", "-74"])
        self.assertEqual(sc.get("/ch/12/mix").args[2:4], ["OFF", "+74"])
        self._ok("11", "--lr", "off", "--no-link")
        self.assertEqual(self._changed(), ["/ch/11/mix"])

    def test_bus_pair_on(self):
        sc = self._ok("/bus/01", "--lr", "on")
        self.assertEqual(sc.get("/bus/01/mix").args[2], "ON")
        self.assertEqual(sc.get("/bus/02/mix").args[2], "ON")

    def test_aux_in_and_fx_return(self):
        sc = self._ok("/auxin/01", "--lr", "off")
        self.assertEqual(sc.get("/auxin/01/mix").args[2], "OFF")
        self.assertEqual(self._changed(), ["/auxin/01/mix"])
        sc = self._ok("/fxrtn/01", "--lr", "off")
        self.assertEqual(self._changed(), ["/fxrtn/01/mix", "/fxrtn/02/mix"])

    def test_strips_without_an_lr_assign_are_refused(self):
        for strip in ("/mtx/01", "/main/st", "/main/m", "/dca/1"):
            with self.subTest(strip=strip):
                code, _, err = _run("set-assign", EXAMPLE, strip, "--lr", "off",
                                    "-o", self.out)
                self.assertEqual(code, 1, err)
                self.assertIn(f"{strip} has no LR assign", err)
                self.assertFalse(os.path.exists(self.out))

    def test_no_flag_is_refused(self):
        code, _, err = _run("set-assign", EXAMPLE, "1", "-o", self.out)
        self.assertEqual(code, 1)
        self.assertIn("nothing to set: pass at least one of --lr", err)
        self.assertFalse(os.path.exists(self.out))

    def test_a_short_partner_writes_neither_side(self):
        text = Scene.load(EXAMPLE).dump()
        old = Scene.load(EXAMPLE).get("/ch/12/mix").raw
        sc = Scene.parse(text.replace(old + "\n", "/ch/12/mix ON -oo\n"))
        before = list(sc.get("/ch/11/mix").args)
        with self.assertRaisesRegex(ValueError, "/ch/12 has no LR assign"):
            T.set_assign(sc, 11, lr=False)
        self.assertEqual(sc.get("/ch/11/mix").args, before)

    def test_snippet_edit_carries_the_mix_line(self):
        out = os.path.join(os.path.dirname(self.out), "out.snp")
        code, _, err = _run("snippet", EXAMPLE, "-o", out, "--edit", "set-assign 1 --lr off")
        self.assertEqual(code, 0, err)
        self.assertEqual([(ln.path, ln.args) for ln in Scene.load(out).lines[1:]],
                         [("/ch/01/mix/st", ["OFF"])])   # a snippet splits /mix per field


if __name__ == "__main__":
    unittest.main()
