"""A user-patch slot and the slot ending a channel line are numbers only as the console
writes one, ASCII digits with no sign; any other token is named with its line, or skipped
where another strip's line is only being counted."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from x32scene import Scene
from x32scene.cli import main
from x32scene.services.routing import config_slot, slot_number, userrout

ROOT = os.path.dirname(os.path.dirname(__file__))
EXAMPLE = os.path.join(ROOT, "tests", "fixtures", "example.scn")
EXAMPLE_CONFIG = os.path.join(ROOT, "config", "example-preflight.json")
NOT_NUMBERS = ("x", "²", "١", "５", "1_0", "5.0", "1e1", "+5", "-1")


def changelog_says(sentence: str) -> bool:
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        return sentence in " ".join(f.read().split())


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def example_lines() -> list[str]:
    return Scene.load(EXAMPLE).dump().split("\n")


def at(lines: list[str], path: str) -> int:
    return next(i for i, raw in enumerate(lines) if raw.split(" ", 1)[0] == path)


def with_field(path: str, slot: int, tok: str) -> str:
    """example.scn with 1-based field ``slot`` of ``path`` replaced by ``tok``."""
    lines = example_lines()
    parts = lines[at(lines, path)].split(" ")
    parts[slot] = tok
    lines[at(lines, path)] = " ".join(parts)
    return "\n".join(lines)


def with_tail(path: str, tok: str) -> str:
    """example.scn with the last field of ``path`` replaced by ``tok``."""
    lines = example_lines()
    i = at(lines, path)
    lines[i] = f"{lines[i].rsplit(' ', 1)[0]} {tok}"
    return "\n".join(lines)


class SlotNumberTest(unittest.TestCase):
    def test_ascii_digits_are_the_number(self):
        self.assertEqual([slot_number(t) for t in ("0", "7", "64", "208")], [0, 7, 64, 208])

    def test_any_other_token_is_no_number(self):
        self.assertTrue(changelog_says(
            "(`+5`, `-1`, `1_0`, `١`, `²`) is not read as a number. Library: "
            "`routing.slot_number`."))
        for tok in (*NOT_NUMBERS, "", " 5", "+", "-0", "+0", "9" * 5000):
            with self.subTest(tok=tok):
                self.assertIsNone(slot_number(tok))


class LibraryTest(unittest.TestCase):
    def test_a_user_patch_token_that_is_no_number_is_named_with_its_line_and_slot(self):
        for which, slot in (("in", 5), ("out", 48)):
            for tok in NOT_NUMBERS:
                with self.subTest(which=which, tok=tok):
                    path = f"/config/userrout/{which}"
                    sc = Scene.parse(with_field(path, slot, tok))
                    with self.assertRaises(ValueError) as cm:
                        userrout(sc, which)
                    self.assertEqual(str(cm.exception),
                                     f"{path} slot {slot} holds {tok!r}, not a number")

    def test_a_channel_line_ending_in_no_number_is_named(self):
        for tok in NOT_NUMBERS:
            with self.subTest(tok=tok):
                sc = Scene.parse(with_tail("/ch/05/config", tok))
                with self.assertRaises(ValueError) as cm:
                    config_slot(sc.get("/ch/05/config"))
                self.assertEqual(str(cm.exception),
                                 f"/ch/05/config ends in {tok!r}, not a source slot")


class CommandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(mock.patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                                       if not k.startswith("X32SCENE_")},
                                          clear=True))
        self.dir = tmp.name
        self.out = os.path.join(self.dir, "out.scn")

    def scene(self, text: str, name: str = "in.scn") -> str:
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return path

    def test_a_bad_user_in_token_is_named_by_every_command_that_resolves_a_source(self):
        scene = self.scene(with_field("/config/userrout/in", 5, "x"))
        for argv in (["inputs", scene], ["report", scene],
                     ["apply-preset", scene, "2",
                      os.path.join(os.path.dirname(EXAMPLE), "example.chn"), "-o", self.out],
                     ["set-input", scene, "5", "local 7", "-o", self.out],
                     ["move-inputs", scene, "1:30", "--to", "A", "-o", self.out]):
            with self.subTest(cmd=argv[0]):
                rc, _, err = run(*argv)
                self.assertEqual(rc, 1)
                self.assertEqual(err, "x32scene: /config/userrout/in slot 5 holds 'x', "
                                      "not a number\n")
                self.assertFalse(os.path.exists(self.out))

    def test_a_command_stopped_by_a_bad_user_patch_slot_names_it(self):
        self.assertTrue(changelog_says(
            "An error that stops a command on a user-patch slot that is no number names the "
            "line and the slot (`/config/userrout/in slot 5 holds 'x', not a number`), not "
            "Python's `invalid literal for int()`."))
        fix = os.path.dirname(EXAMPLE)
        plan = os.path.join(ROOT, "config", "example-plan.json")
        json_out, snp = self.out + ".json", self.out + ".snp"
        # form: (argv after SCENE, stops on a bad /in slot, stops on a bad /out slot)
        forms = {
            "inputs": ([], True, False), "report": ([], True, True), "ports": ([], False, True),
            "ports --console": (["--console", "X32RACK"], False, True),
            "record-map": ([], True, True), "preflight": (["--config", EXAMPLE_CONFIG], True, True),
            "regenerate": (["--regenerate", json_out, "--force"], False, False),
            "regenerate --console": (["--regenerate", json_out, "--force", "--console", "X32RACK"],
                                     False, True),
            "set-input": (["5", "local 7", "-o", self.out, "--force"], True, False),
            "move-inputs": (["1:30", "--to", "A", "-o", self.out, "--force"], True, False),
            "set-record": (["20", "local 5", "-o", self.out, "--force"], False, True),
            "apply-preset": (["2", os.path.join(fix, "example.chn"), "-o", self.out, "--force"],
                             True, False),
            "band-setup": ([plan, "-o", self.out, "--force"], True, True),
            "snippet": (["-o", snp, "--force", "--filter", "Preamp HA", "--strips", "ch"],
                        True, False),
        }
        for which, slot in (("in", 5), ("in", 20), ("out", 30), ("out", 48)):
            for tok in ("x", "²", "+5", "1_0"):
                scene = self.scene(with_field(f"/config/userrout/{which}", slot, tok))
                named = f"/config/userrout/{which} slot {slot} holds {tok!r}, not a number"
                for form, (rest, on_in, on_out) in forms.items():
                    argv = [form.split(" ")[0].replace("regenerate", "preflight"), scene, *rest]
                    if (on_in, on_out)[which == "out"]:
                        plan_step = form == "band-setup" and which == "out"
                        want = ((2, f"plan failed, nothing written: {named}\n") if plan_step
                                else (1, f"x32scene: {named}\n"))
                    else:
                        want = (0, "")
                    with self.subTest(which=which, slot=slot, tok=tok, form=form):
                        rc, _, err = run(*argv)
                        self.assertEqual((rc, err), want)

    def test_a_signed_token_is_named_like_any_other(self):
        for tok in ("+5", "-1"):
            for text, said in ((with_field("/config/userrout/in", 5, tok),
                                f"/config/userrout/in slot 5 holds {tok!r}, not a number"),
                               (with_tail("/ch/05/config", tok),
                                f"/ch/05/config ends in {tok!r}, not a source slot")):
                with self.subTest(said=said):
                    rc, _, err = run("inputs", self.scene(text))
                    self.assertEqual((rc, err), (1, f"x32scene: {said}\n"))

    def test_a_bad_user_out_token_is_named(self):
        scene = self.scene(with_field("/config/userrout/out", 48, "x"))
        for argv in (["record-map", scene], ["ports", scene],
                     ["set-record", scene, "20", "local 5", "-o", self.out]):
            with self.subTest(cmd=argv[0]):
                rc, _, err = run(*argv)
                self.assertEqual(rc, 1)
                self.assertEqual(err, "x32scene: /config/userrout/out slot 48 holds 'x', "
                                      "not a number\n")
                self.assertFalse(os.path.exists(self.out))

    def regenerated(self, text: str, name: str) -> dict:
        target = os.path.join(self.dir, name + ".json")
        rc, _, err = run("preflight", self.scene(text, name + ".scn"), "--regenerate", target,
                         "--force")
        self.assertEqual((rc, err), (0, ""))
        with open(target, encoding="utf-8") as f:
            return json.load(f)

    def test_regenerate_writes_no_source_for_a_channel_whose_slot_is_no_number(self):
        for tok in ("²", "١", "1_0"):
            with self.subTest(tok=tok):
                channels = self.regenerated(with_tail("/ch/05/config", tok), "tail")["channels"]
                self.assertNotIn("source", channels["5"])
                self.assertIn("source", channels["4"])

    def test_regenerate_writes_no_user_patch_slot_that_is_no_number(self):
        for tok in ("²", "١", "1_0"):
            with self.subTest(tok=tok):
                doc = self.regenerated(with_field("/config/userrout/out", 48, tok), "uout")
                slots = doc["routing"]["userrout"]["out"]
                self.assertNotIn("48", slots)
                self.assertIn("47", slots)

    def test_preflight_fails_a_pinned_user_patch_slot_that_is_no_number(self):
        config = os.path.join(self.dir, "routing-only.json")
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"routing": {"userrout": {"in": {"5": 5}}}}, f)
        for tok in ("x", "²", "١", "1_0", "-1"):
            with self.subTest(tok=tok):
                scene = self.scene(with_field("/config/userrout/in", 5, tok))
                rc, out, err = run("preflight", scene, "--config", config)
                self.assertEqual((rc, err), (1, ""))
                self.assertEqual(out.split("\n")[:2],
                                 ["  FAIL  userrout in    carries a non-numeric slot",
                                  f"  FAIL  userrout in    slot 5 holds {tok!r}, not a number"])

    def test_regenerate_with_a_console_names_a_bad_slot_with_no_aes50_routing(self):
        lines = [ln for ln in with_field("/config/userrout/out", 30, "x").split("\n")
                 if ln.split(" ", 1)[0] not in ("/config/routing/AES50A", "/config/routing/AES50B")]
        rc, _, err = run("preflight", self.scene("\n".join(lines)), "--regenerate",
                         self.out + ".json", "--console", "X32RACK")
        self.assertEqual((rc, err), (1, "x32scene: /config/userrout/out slot 30 holds 'x', not a "
                                        "number\n"))

    def test_preflight_names_the_slot_it_stops_on(self):
        cases = [(with_field("/config/userrout/in", 5, tok),
                  f"/config/userrout/in slot 5 holds {tok!r}, not a number") for tok in NOT_NUMBERS]
        cases += [(with_field("/config/userrout/out", 48, "+5"),
                   "/config/userrout/out slot 48 holds '+5', not a number"),
                  (with_tail("/ch/05/config", "-1"), "/ch/05/config ends in '-1', not a source slot")]
        for text, said in cases:
            with self.subTest(said=said):
                rc, out, err = run("preflight", self.scene(text), "--config", EXAMPLE_CONFIG)
                self.assertEqual((rc, out, err), (1, "", f"x32scene: {said}\n"))

    def test_move_inputs_counts_no_strip_whose_slot_is_no_number(self):
        rc, _, err = run("move-inputs", EXAMPLE, "1:30", "--to", "A", "-o", self.out)
        self.assertEqual((rc, err), (0, ""))
        clean = Scene.load(self.out).dump().split("\n")
        for path in ("/ch/05/config", "/auxin/01/config"):
            for tok in ("²", "x"):
                with self.subTest(path=path, tok=tok):
                    scene = self.scene(with_tail(path, tok))
                    out = os.path.join(self.dir, "moved.scn")
                    rc, _, err = run("move-inputs", scene, "1:30", "--to", "A", "-o", out,
                                     "--force")
                    self.assertEqual((rc, err), (0, ""))
                    moved = Scene.load(out).dump().split("\n")
                    i = at(moved, path)
                    self.assertTrue(moved[i].endswith(f" {tok}"))
                    self.assertEqual(moved[:i] + moved[i + 1:], clean[:i] + clean[i + 1:])

    def test_set_input_replaces_a_slot_that_is_no_number(self):
        rc, _, err = run("set-input", EXAMPLE, "5", "local 7", "-o", self.out)
        self.assertEqual((rc, err), (0, ""))
        clean = Scene.load(self.out).dump()
        for tok in ("²", "x"):
            with self.subTest(tok=tok):
                out = os.path.join(self.dir, "set.scn")
                rc, _, err = run("set-input", self.scene(with_tail("/ch/05/config", tok)), "5",
                                 "local 7", "-o", out, "--force")
                self.assertEqual((rc, err), (0, ""))
                self.assertEqual(Scene.load(out).dump(), clean)

    def test_move_inputs_names_a_missing_user_patch_line(self):
        lines = example_lines()
        del lines[at(lines, "/config/userrout/in")]
        rc, out, err = run("move-inputs", self.scene("\n".join(lines)), "1:30", "--to", "A",
                           "-o", self.out)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "x32scene: ch01 reads user-in slot 1, and /config/userrout/in is "
                              "missing — nothing to move\n")
        self.assertFalse(os.path.exists(self.out))

    def test_move_inputs_names_a_user_patch_line_short_of_the_slot(self):
        lines = example_lines()
        i = at(lines, "/config/userrout/in")
        lines[i] = " ".join(lines[i].split(" ")[:9])
        rc, out, err = run("move-inputs", self.scene("\n".join(lines)), "32:48", "--to", "A",
                           "--no-gain", "-o", self.out)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "x32scene: ch32 reads user-in slot 32, and /config/userrout/in "
                              "carries only 8 slot(s) — nothing to move\n")
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
