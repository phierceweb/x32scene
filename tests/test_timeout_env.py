"""An ``X32SCENE_TIMEOUT`` or ``X32SCENE_SETTLE`` no live command can use: one warning line on
stderr, then the default."""

import contextlib
import io
import os
import unittest
from unittest import mock

from x32scene._parsers import _build_parser
from x32scene.services.desk_show import DeskShow


class TimeoutEnvWarningTest(unittest.TestCase):
    def test_a_bad_value_warns_in_one_line_and_falls_back(self):
        for bad, why in (("soon", "must be a number, got 'soon'"),
                         ("   ", "must be a number, got ''"),
                         ("0", "must be greater than 0 and at most 3600 seconds, got 0"),
                         ("\t\n0\r", "must be greater than 0 and at most 3600 seconds, got 0"),
                         ("inf", "must be greater than 0 and at most 3600 seconds, got inf")):
            err = io.StringIO()
            with self.subTest(value=bad), \
                 mock.patch.dict(os.environ, {"X32SCENE_TIMEOUT": bad}), \
                 contextlib.redirect_stderr(err):
                args = _build_parser(None).parse_args(["desk", "--ip", "10.0.0.1"])
                self.assertEqual(args.timeout, 0.5)
                self.assertEqual(err.getvalue(), "x32scene: warning: X32SCENE_TIMEOUT: timeout "
                                                 f"{why}; using 0.5\n")

    def test_a_usable_value_is_silent(self):
        for cmd in (["desk"], ["show-push", "plan.json"], ["show-save", "plan.json", "blue"],
                    ["show-go", "plan.json", "blue"]):
            err = io.StringIO()
            with self.subTest(cmd=cmd[0]), \
                 mock.patch.dict(os.environ, {"X32SCENE_TIMEOUT": " 1.25 "}), \
                 contextlib.redirect_stderr(err):
                args = _build_parser(None).parse_args([*cmd, "--ip", "10.0.0.1"])
                self.assertEqual((args.timeout, err.getvalue()), (1.25, ""))

    def test_a_settle_no_push_can_use(self):
        for bad, why in (("a while", "must be a number, got 'a while'"),
                         ("0", "must be greater than 0 and at most 60 seconds, got 0"),
                         ("61", "must be greater than 0 and at most 60 seconds, got 61")):
            err = io.StringIO()
            with self.subTest(value=bad), \
                 mock.patch.dict(os.environ, {"X32SCENE_SETTLE": bad}), \
                 contextlib.redirect_stderr(err):
                args = _build_parser(None).parse_args(["show-push", "plan.json"])
                self.assertEqual(args.settle, 2.0)
                self.assertEqual(err.getvalue(), "x32scene: warning: X32SCENE_SETTLE: settle "
                                                 f"{why}; using 2\n")

    def test_settle_is_the_flags_then_the_variables_then_two_seconds(self):
        for env, flag, want in (({"X32SCENE_SETTLE": "2.5"}, ["--settle", "9"], 9.0),
                                ({"X32SCENE_SETTLE": "2.5"}, [], 2.5), ({}, [], 2.0)):
            for cmd in (["show-push", "plan.json"], ["show-go", "plan.json", "blue"]):
                with self.subTest(cmd=cmd[0], env=env, flag=flag), mock.patch.dict(os.environ):
                    os.environ.pop("X32SCENE_SETTLE", None)
                    os.environ.update(env)
                    self.assertEqual(_build_parser(None).parse_args([*cmd, *flag]).settle, want)
        self.assertEqual(DeskShow("10.0.0.1").settle, 2.0)


if __name__ == "__main__":
    unittest.main()
