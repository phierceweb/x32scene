"""What ``show-push`` does when something other than the desk goes wrong once the mix is kept: the
mix goes back, or the ``load`` that puts it back is named, and the error is told all the same."""

import contextlib
import io
import unittest
from unittest import mock

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, RED_LEAVES, alt
from tests.show_desk import ShowDesk
from x32scene import _views_show_desk as view
from x32scene import cli
from x32scene.orchestrators import show_desk as push
from x32scene.services.desk_show import DeskShow

CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}
BACK = "found     the mix is back as it was ("
BOOM = "x32scene: boom\n"
TOLD = {ValueError: BOOM, KeyError: BOOM, IndexError: BOOM, TypeError: ""}   # by main(); a TypeError it lets through
AT = {
    "storing the base": (DeskShow, "save_scene", KeyError),
    "storing a band": (DeskShow, "save_snippet", TypeError),
    "naming the show": (DeskShow, "name_show", ValueError),
    "writing the list": (DeskShow, "write_rows", IndexError),
    "firing a row": (DeskShow, "fire", TypeError),
    "reading the desk back": (push, "differs", KeyError),
    "working out what a row leaves": (push, "apply_snippet", ValueError),
}


def telling(kind: type, error: BaseException):
    """The view, but for ``error`` at each step of ``kind``."""
    real = view.cmd_step

    def cmd_step(step):
        if isinstance(step, kind):
            raise error
        real(step)
    return mock.patch.object(view, "cmd_step", side_effect=cmd_step)


class Refusing(ShowDesk):
    """Saves no snippet."""

    def save(self, kind, *args):
        return 0 if kind == "snippet" else super().save(kind, *args)


class ErrorCase(DeskCase):
    @staticmethod
    def run_cli(*argv):
        """``rc`` is the error itself where ``main()`` lets one through, as a traceback."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = cli.main(list(argv))
            except TypeError as e:
                rc = e
        return rc, out.getvalue(), err.getvalue()

    def push(self, desk, broken, **kw):
        self.found = desk.scene().dump()
        with broken:
            return self.run_on(desk, "show-push", self.plan(**CLEAN), **kw)

    def is_back(self, desk) -> bool:
        return desk.scene().dump() == self.found

    def told(self, rc, error: Exception) -> str:
        """What ``main()`` says of ``error``, once ``rc`` is held to it."""
        told = TOLD[type(error)]
        self.assertEqual(rc, 1 if told else error)
        return told

    def load_line(self) -> str:
        return ("the desk may hold part of the show, and the mix is not back as it was; this puts it back, "
                "before another show-push:\n"
                f"  x32scene load '{self.dir}/pulls/_found <now>.scn' --ip 127.0.0.1\n")


class PutBackTest(ErrorCase):
    def test_an_error_at_each_stage(self):
        for when, (owner, name, kind) in AT.items():
            with self.subTest(when):
                desk, error = self.desk(), kind("boom")
                rc, out, err = self.push(desk, mock.patch.object(owner, name, side_effect=error))
                self.assertTrue(desk.writes)
                self.assertTrue(self.is_back(desk))
                self.assertEqual(err, self.told(rc, error))
                self.assertTrue(out.splitlines()[-1].startswith(BACK), out[-200:])

    def test_an_error_while_a_step_is_told(self):
        """The desk is part way at each of these; a view may break at any."""
        stuck = {"/ch/03/mix": alt().get("/ch/03/mix").raw}
        for kind, error, how in ((push.Stored, ValueError, {}), (push.Listed, TypeError, {}),
                                 (push.Fired, IndexError, {}), (push.Stopped, KeyError, {"kind": Refusing}),
                                 (push.NotLoaded, TypeError, {"snap": stuck})):
            with self.subTest(kind.__name__):
                desk, error = self.desk(**how), error("boom")
                rc, out, err = self.push(desk, telling(kind, error))
                self.assertTrue(self.is_back(desk))
                self.assertEqual(err, self.told(rc, error))
                self.assertTrue(out.splitlines()[-1].startswith(BACK), out[-200:])

    def test_an_error_before_the_mix_moves_or_once_it_is_back(self):
        """Nothing is put back that is as it was, and no ``load`` is named."""
        for kind in (push.Kept, push.PutBack):
            with self.subTest(kind.__name__):
                desk = self.desk()
                rc, _, err = self.push(desk, telling(kind, ValueError("boom")))
                self.assertTrue(self.is_back(desk))
                self.assertEqual((rc, err), (1, BOOM))
                if kind is push.Kept:
                    self.assertEqual((desk.sent, desk.writes), ([], []))

    def test_an_output_that_takes_no_more(self):
        """``show-push … | head -3``, or a full disk: the desk still answers, so the mix goes back."""
        for kind in (push.Kept, push.Stored, push.Fired, push.PutBack):
            with self.subTest(kind.__name__):
                desk = self.desk()
                rc, _, err = self.push(desk, telling(kind, BrokenPipeError(32, "Broken pipe")))
                self.assertTrue(self.is_back(desk))
                self.assertEqual((rc, err), (2, "show-push failed: [Errno 32] Broken pipe; "
                                                "the mix is back as it was\n"))

    def test_an_output_closed_for_good(self):
        """Not even that the mix is back can be told there."""
        desk = self.desk()
        rc, _, err = self.push(desk, telling((push.Stored, push.PutBack), BrokenPipeError(32, "Broken pipe")))
        self.assertTrue(self.is_back(desk))
        self.assertEqual((rc, err), (2, "show-push failed: [Errno 32] Broken pipe; the mix is back as it was\n"))


class NotBackTest(ErrorCase):
    """The mix cannot be put back after the error: the ``load`` is named, then the first error."""

    def broken(self, error, gone):
        """Row 1 fired, then ``error``; ``gone`` is filled for the desk to see."""
        def differs(*_args):
            gone.append(1)
            raise error
        return mock.patch.object(push, "differs", side_effect=differs)

    def test_a_desk_that_goes_silent(self):
        for error in (ValueError("boom"), TypeError("boom")):
            with self.subTest(type(error).__name__):
                gone = []
                desk = self.desk(meddle=lambda *_, gone=gone: bool(gone))
                rc, out, err = self.push(desk, self.broken(error, gone), timeout="0.02")
                self.assertEqual(err, self.load_line() + self.told(rc, error))
                self.assertNotIn(BACK, out)

    def test_a_line_the_desk_does_not_take_back(self):
        gone, error = [], KeyError("boom")
        desk = self.desk(meddle=lambda _d, addr, args: bool(
            gone and addr == "/" and args[0].startswith("/ch/03/mix ")))
        rc, out, err = self.push(desk, self.broken(error, gone))
        self.assertEqual(err, self.load_line() + self.told(rc, error))
        self.assertIn("\n_found <now>.scn is not on the desk as it is in the file:\npass 1: ", out)
        self.assertNotIn(BACK, out)

    def test_an_error_while_that_is_told(self):
        """The show is on the desk; it is the mix that did not go back."""
        full = OSError(28, "No space left on device")
        for error, want in ((ValueError("boom"), (1, self.load_line() + BOOM)),
                            (full, (2, f"show-push failed: {full}\n{self.load_line()}"))):
            with self.subTest(type(error).__name__):
                fired = []

                def meddle(_desk, addr, args, fired=fired):
                    fired.extend(args if addr == "/-action/gocue" else [])
                    return addr == "/" and args[0].startswith("/ch/03/mix ") and 3 in fired
                rc, _, err = self.push(self.desk(meddle=meddle), telling(push.NotLoaded, error))
                self.assertEqual((rc, err), want)

    def test_ctrl_c_while_the_mix_goes_back(self):
        gone = []

        def waiting(_seconds):
            if gone:
                raise KeyboardInterrupt
        rc, _, err = self.push(self.desk(), self.broken(ValueError("boom"), gone), waiting=waiting)
        self.assertEqual((rc, err), (130, f"stopped: {self.load_line()}run show-push again to finish the show\n"))


if __name__ == "__main__":
    unittest.main()
