"""Every public setter over generated calls on whole and damaged scenes: a call completes and
changes only lines of the kind it edits, or raises and leaves the scene as it was. A setter on
a ``Draft`` runs again with one that writes straight through, which must half-write."""

import functools
import random
import re
import unittest
from collections import Counter
from unittest import mock

from tests import (  # noqa: F401 - register their setters
    setter_inputs_files, setter_inputs_headamp, setter_inputs_look,
)
from tests.setter_inputs import SETTERS, Args, scene_lines
from x32scene import Scene
from x32scene.model import Line
from x32scene.services import (
    buslink, channelfx, fx, headamp, iem, preamp, presets, routing_edit, stagebox, transforms,
)

CASES = 100
DRAFTED = {
    buslink: ("set_bus_link",), channelfx: ("set_eq_band", "set_eq_on", "set_lowcut"),
    fx: ("set_fx_params", "apply_fx"), headamp: ("set_channel_headamp", "set_input_headamp"),
    iem: ("set_iem_send", "set_send_tap", "copy_iem_mix"),
    preamp: ("set_preamp",), presets: ("apply_preset",), routing_edit: ("set_routing", "set_output", "apply_routing"),
    stagebox: ("move_to_stagebox", "move_input_to_stagebox", "move_inputs_to_stagebox"),
    transforms: ("set_headamp_index", "set_headamp", "set_fader", "set_mute", "port_output_routing",
                 "set_scribble"),
}
REFUSALS = (ValueError, KeyError, IndexError, RuntimeError)   # the last is permute_channels's own


class WriteThrough:
    """A ``Draft`` that hands out the scene's own lines, so every edit lands at once."""

    def __init__(self, scene):
        self._scene = scene

    def get(self, path):
        return self._scene.get(path)

    def write(self):
        return []


@functools.lru_cache(maxsize=20000)
def _reads_as(raw):
    return tuple(Line.parse(raw).args)


def inconsistent(scene):
    return [ln.path for ln in scene.lines if tuple(ln.args) != _reads_as(ln.raw)]


def run_setter(name, seed, n):
    """(problems, outcomes) over ``n`` generated calls of one setter."""
    rnd, problems, seen = random.Random(f"{name}-{seed}"), [], Counter()
    for _ in range(n):
        args = Args(rnd)
        call = SETTERS[name](args)
        call.valid, call.typed = call.valid and args.valid, call.typed and args.typed
        lines, harmed = scene_lines(rnd, call)
        text = "\n".join(lines)
        scene, error = Scene.parse(text), None
        try:
            call.edit(scene)
        except Exception as e:  # noqa: BLE001 - whatever is raised, the scene must be whole
            error = e
        after = scene.dump().split("\n")
        said = f"{name} {call.note}: {type(error).__name__} {error}"
        problems += [f"args and raw disagree on {p}: {said}" for p in inconsistent(scene)]
        if error is None:
            moved = [old for old, new in zip(lines, after, strict=True) if old != new]
            seen["changed" if moved else "same"] += 1
            problems += [f"changed {raw!r}: {said}" for raw in moved
                         if not re.fullmatch(call.writes, raw.split()[0])]
            continue
        seen["refused"] += 1
        if scene.dump() != text or [ln.path for ln in scene.lines if ln.dirty]:
            problems.append(f"half written: {said}")
        if call.typed and not isinstance(error, REFUSALS):
            problems.append(f"not a refusal: {said}")
        if call.valid and call.sure and not harmed:
            problems.append(f"refused a good call: {said}")
    return problems, seen


class GeneratedSettersTest(unittest.TestCase):
    """One test per setter, added below."""


def _one(name):
    def test(self):
        problems, seen = run_setter(name, 1, CASES)
        self.assertEqual(problems[:5], [], f"{len(problems)} problems")
        self.assertGreater(min(seen["changed"], seen["refused"]), 0, seen)
        for module in (m for m, names in DRAFTED.items() if name in names):
            with mock.patch.object(module, "Draft", WriteThrough):
                problems, _ = run_setter(name, 1, CASES)
            self.assertTrue([p for p in problems if p.startswith("half written")])
    return test


for _name in SETTERS:
    setattr(GeneratedSettersTest, f"test_{_name}", _one(_name))


if __name__ == "__main__":
    unittest.main()
