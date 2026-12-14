"""A user-patch slot that is no number: a FAIL naming the line, the checks
docs/preflight-config.md names for its side cannot be checked, every other check runs."""

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest

from x32scene.cli import main
from x32scene.model import Scene
from x32scene.services.preflight import preflight
from x32scene.services.preflight_config import Finding
from x32scene.services.routing import unreadable_slot

from tests.test_fuzz_slice import PREFLIGHT, _read, damaged
from tests.test_slot_tokens import NOT_NUMBERS

with open(PREFLIGHT, encoding="utf-8") as _fh:
    _EXAMPLE = json.load(_fh)

# ch 05 reads its source through UIN1-8 (user-in slot 5); ch 17 reads A1-8 directly
CONFIG = {"channels": {"5": _EXAMPLE["channels"]["5"], "17": _EXAMPLE["channels"]["17"]},
          "record": _EXAMPLE["record"], "monitor": _EXAMPLE["monitor"],
          "outputs": _EXAMPLE["outputs"],
          "routing": {"mode": "REC", "blocks": _EXAMPLE["routing"]["blocks"]}}


def _with_misses(which: str) -> dict:
    """CONFIG with a mismatch in every check that does not read ``which`` side's patch."""
    cfg = copy.deepcopy(CONFIG)
    cfg["channels"]["17"]["name"] = "Not Bass"
    cfg["outputs"]["main"]["1"]["src"] = 9
    cfg["routing"]["userrout"] = {which: {"6": 99}}
    if which == "in":
        cfg["channels"]["5"]["name"] = "Not Rack"
    return cfg


def _scene(which: str, slot: int) -> Scene:
    return Scene.parse(damaged(_read("example.scn"), f"/config/userrout/{which}", slot, "²"))


def _line(which: str, slot: int) -> str:
    return f"/config/userrout/{which} slot {slot} holds '²', not a number"


class _BadSlot:
    WHICH: str
    SLOT: int
    BLOCKED: tuple[str, ...]   # areas whose check reads through this side of the patch

    def test_the_bad_slot_is_one_fail_naming_the_line(self):
        found = [f for f in preflight(_scene(self.WHICH, self.SLOT), CONFIG)
                 if f.area == f"userrout {self.WHICH}"]
        self.assertEqual(found, [Finding("FAIL", f"userrout {self.WHICH}",
                                         _line(self.WHICH, self.SLOT),
                                         f"/config/userrout/{self.WHICH}")])

    def test_checks_through_the_patch_fail_naming_the_line(self):
        findings = preflight(_scene(self.WHICH, self.SLOT), CONFIG)
        for area in self.BLOCKED:
            with self.subTest(area=area):
                self.assertEqual([f for f in findings if f.area == area],
                                 [Finding("FAIL", area,
                                          f"cannot be checked: {_line(self.WHICH, self.SLOT)}",
                                          f"/config/userrout/{self.WHICH}")])

    def test_every_other_check_still_reports(self):
        cfg = _with_misses(self.WHICH)
        clean = preflight(Scene.parse(_read("example.scn")), cfg)
        planted = {"ch 17", "out main 01", f"userrout {self.WHICH}"} | (
            {"ch 05"} if self.WHICH == "in" else set())
        self.assertEqual({f.area for f in clean}, planted)
        bad = preflight(_scene(self.WHICH, self.SLOT), cfg)
        line = f"/config/userrout/{self.WHICH}"
        added = [Finding("FAIL", f"userrout {self.WHICH}", _line(self.WHICH, self.SLOT), line)]
        added += [Finding("FAIL", a, f"cannot be checked: {_line(self.WHICH, self.SLOT)}", line)
                  for a in self.BLOCKED]
        self.assertCountEqual(bad, clean + added)

    def test_the_command_prints_the_report_and_exits_1(self):
        with tempfile.TemporaryDirectory() as t:
            v, cfg = os.path.join(t, "v.scn"), os.path.join(t, "c.json")
            with open(v, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(_scene(self.WHICH, self.SLOT).dump())
            with open(cfg, "w", encoding="utf-8") as fh:
                json.dump(CONFIG, fh)
            for extra in ((), ("--json",)):
                o, e = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
                    rc = main(["preflight", v, "--config", cfg, *extra])
                with self.subTest(extra=extra):
                    self.assertEqual((rc, e.getvalue()), (1, ""))
                    said = ([f["message"] for f in json.loads(o.getvalue())["findings"]]
                            if extra else o.getvalue())
                    self.assertIn(_line(self.WHICH, self.SLOT), said)


class AnyTokenTest(unittest.TestCase):
    def test_every_token_that_is_no_number_is_one_named_fail(self):
        cases = [("in", 5, tok) for tok in NOT_NUMBERS] + [("out", 48, "+5")]
        for which, slot, tok in cases:
            path = f"/config/userrout/{which}"
            with self.subTest(which=which, tok=tok):
                findings = preflight(Scene.parse(damaged(_read("example.scn"), path, slot, tok)),
                                     _EXAMPLE)
                self.assertIn(Finding("FAIL", f"userrout {which}",
                                      f"{path} slot {slot} holds {tok!r}, not a number", path),
                              findings)


class UnreadableSlotTest(unittest.TestCase):
    def test_the_first_bad_slot_is_named(self):
        text = damaged(damaged(_read("example.scn"), "/config/userrout/out", 9, "x"),
                       "/config/userrout/out", 4, "²")
        self.assertEqual(unreadable_slot(Scene.parse(text), "out"), _line("out", 4))

    def test_a_readable_or_absent_line_is_none(self):
        sc = Scene.parse(_read("example.scn"))
        self.assertEqual([unreadable_slot(sc, w) for w in ("in", "out")], [None, None])
        sc = Scene.parse("\n".join(ln for ln in _read("example.scn").split("\n")
                                    if not ln.startswith("/config/userrout/in ")))
        self.assertIsNone(sc.get("/config/userrout/in"))
        self.assertIsNone(unreadable_slot(sc, "in"))


class WrongLengthTest(unittest.TestCase):
    def test_a_line_of_the_wrong_length_names_its_bad_slot_too(self):
        for which, count, slot in (("in", 31, 5), ("in", 33, 5), ("in", 33, 33),
                                   ("out", 47, 3), ("out", 49, 49)):
            path, area = f"/config/userrout/{which}", f"userrout {which}"
            n = len(Scene.parse(_read("example.scn")).get(path).args)
            text = damaged(_read("example.scn"), path, count + 1, None) if count < n else \
                damaged(_read("example.scn"), path, n + 1, "1")
            with self.subTest(which=which, count=count, slot=slot):
                found = [f for f in preflight(Scene.parse(damaged(text, path, slot, "x")), {})
                         if f.area == area]
                self.assertEqual(found, [
                    Finding("FAIL", area, f"carries {count} slot(s), not {n}", path),
                    Finding("FAIL", area, f"{path} slot {slot} holds 'x', not a number", path)])


class UserInTest(_BadSlot, unittest.TestCase):
    WHICH, SLOT, BLOCKED = "in", 5, ("ch 05",)

    def test_a_head_amp_check_alone_cannot_be_checked(self):
        for key in ("gain", "phantom"):
            cfg = {"channels": {"5": {key: _EXAMPLE["channels"]["5"][key]}}}
            with self.subTest(key=key):
                self.assertEqual([f for f in preflight(_scene("in", 5), cfg) if f.area == "ch 05"],
                                 [Finding("FAIL", "ch 05", f"cannot be checked: {_line('in', 5)}",
                                          "/config/userrout/in")])


class UserOutTest(_BadSlot, unittest.TestCase):
    WHICH, SLOT, BLOCKED = "out", 3, ("record", "monitor")


if __name__ == "__main__":
    unittest.main()
