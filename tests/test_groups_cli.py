"""The set-dca and set-mute-group commands, and the snippet --edit that carries them.

Fixture facts: channels 1/2 are unlinked, channels 11/12 and buses 1/2 are linked, and
``/config/linkcfg`` has fdrmute ON.
"""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
LOAD_TEST = "LOAD-TEST on the console before a gig."


def _run(*argv) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class GroupCommandsTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.out = os.path.join(d.name, "out.scn")

    def _changed(self) -> list[str]:
        before, after = Scene.load(EXAMPLE), Scene.load(self.out)
        return [ln.path for ln in after.lines if ln.path and before.get(ln.path).raw != ln.raw]

    def _args(self, path):
        return Scene.load(self.out).get(path).args

    def test_set_dca_on(self):
        code, text, err = _run("set-dca", EXAMPLE, "1", "3", "on", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(text.splitlines(), [f"/ch/01 DCA 3 on; wrote {self.out}", LOAD_TEST])
        self.assertEqual(self._changed(), ["/ch/01/grp"])
        self.assertEqual(self._args("/ch/01/grp"), ["%00000101", "%000001"])

    def test_set_dca_off(self):
        code, _, err = _run("set-dca", EXAMPLE, "1", "1", "off", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self._args("/ch/01/grp"), ["%00000000", "%000001"])

    def test_set_mute_group_mirrors_a_linked_pair(self):
        code, text, err = _run("set-mute-group", EXAMPLE, "11", "2", "on", "-o", self.out)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(text.splitlines()[0],
                         f"/ch/11 mute group 2 on (mirrored to /ch/12); wrote {self.out}")
        self.assertEqual(self._changed(), ["/ch/11/grp", "/ch/12/grp"])
        self.assertEqual(self._args("/ch/11/grp")[1], "%000011")
        self.assertEqual(self._args("/ch/12/grp")[1], "%000011")

    def test_no_link_edits_one_side(self):
        code, _, _ = _run("set-mute-group", EXAMPLE, "11", "2", "on", "--no-link",
                          "-o", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self._changed(), ["/ch/11/grp"])

    def test_bus_pair(self):
        code, _, _ = _run("set-mute-group", EXAMPLE, "/bus/01", "6", "on", "-o", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(self._args("/bus/01/grp")[1], "%100000")
        self.assertEqual(self._args("/bus/02/grp")[1], "%100000")

    def test_refusals_write_nothing(self):
        for argv in (("set-dca", EXAMPLE, "1", "9", "on"),
                     ("set-dca", EXAMPLE, "1", "0", "on"),
                     ("set-mute-group", EXAMPLE, "1", "7", "on"),
                     ("set-dca", EXAMPLE, "/dca/1", "3", "on")):
            with self.subTest(argv=argv):
                code, _, err = _run(*argv, "-o", self.out)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("x32scene: "), err)
                self.assertFalse(os.path.exists(self.out))

    def test_bad_state_is_an_argparse_refusal(self):
        code, _, _ = _run("set-dca", EXAMPLE, "1", "3", "maybe", "-o", self.out)
        self.assertEqual(code, 2)
        self.assertFalse(os.path.exists(self.out))


class GroupSnippetEditTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = os.path.join(d.name, "out.snp")

    def _body(self, edit):
        code, _, err = _run("snippet", EXAMPLE, "-o", self.out, "--edit", edit)
        self.assertEqual(code, 0, err)
        return Scene.load(self.out).lines[1:]

    def test_mute_group_edit_carries_one_line(self):
        body = self._body("set-mute-group 1 2 on")
        self.assertEqual([(ln.path, ln.args) for ln in body],
                         [("/ch/01/grp", ["%00000001", "%000011"])])

    def test_dca_edit_carries_both_sides_of_a_pair(self):
        body = self._body("set-dca 11 3 on")
        self.assertEqual([ln.path for ln in body], ["/ch/11/grp", "/ch/12/grp"])


if __name__ == "__main__":
    unittest.main()
