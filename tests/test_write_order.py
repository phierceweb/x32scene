"""The order a setter writes in, over the generated calls of ``setter_inputs``, refused or not:
once one line of the scene is written, the call edits nothing but the scene's lines, in the one
run that writes them; and a setter on a ``Draft`` writes them only inside ``Draft.write``. An
early write breaks that order on a call that goes on to edit, whether or not the call is then
refused.

``DRAFTED`` (``test_setters_generated``) and ``COPIED`` build the edit away from the scene, so
the order holds a check that can refuse before every write. ``DIRECT`` is out: those setters
edit the scene's own lines and have no copy whose edits could come late, so the property says
nothing about a check between two of their writes. Each is named with the reason its writes
cannot be cut short, which is checked as far as the calls show it.
"""

import ast
import inspect
import random
import textwrap
import unittest
from collections import Counter
from unittest import mock

from tests import setter_inputs_files, setter_inputs_look  # noqa: F401 - register their setters
from tests.setter_inputs import SETTERS, Args, as_scene, scene_lines
from tests.test_line_write_guard import written_fields
from tests.test_setters_generated import DRAFTED
from x32scene import Scene
from x32scene.model import Line
from x32scene.services.draft import Draft

CASES = 100
WRITERS = ("set_arg", "set_args", "set_fields", "take", "rebuild")
ON_DRAFT = {name for names in DRAFTED.values() for name in names}
COPIED = {"transplant_": "edits a parsed copy of the scene, taken line by line at the end",
          "permute_channels": "builds a second scene, taken line by line at the end"}
ONE_LINE = "writes one line, with one call that checks before it writes"
CHECKED_FIRST = "checks every line it will write before the first"
DIRECT = {**dict.fromkeys(("retitle_scene", "rename_strip", "rename_channel", "set_pan",
                           "set_output_tap", "route_output_from_bus", "set_fx_param",
                           "set_fx_source", "set_routswitch", "set_input", "set_record",
                           "set_user_in"), ONE_LINE),
          **dict.fromkeys(("set_comp", "set_gate", "set_dca", "set_mute_group", "set_assign",
                           "set_fx_type"), CHECKED_FIRST)}


class Recorder:
    """The line edits made while it is active, in order: (path, is it one of ``scene``'s own
    lines, the number of the ``Draft.write`` it is made in or None)."""

    def __init__(self, scene):
        self.own = {id(ln) for ln in scene.lines}
        self.edits, self._writes, self._inside = [], 0, None
        self._patches = [mock.patch.object(Line, name, self._edit(getattr(Line, name)))
                         for name in WRITERS]
        self._patches.append(mock.patch.object(Draft, "write", self._write(Draft.write)))

    def _edit(self, method):
        def recorded(line, *args, **kwargs):
            self.edits.append((line.path, id(line) in self.own, self._inside))
            return method(line, *args, **kwargs)
        return recorded

    def _write(self, method):
        def recorded(draft):
            self._writes += 1
            outer, self._inside = self._inside, self._writes
            try:
                return method(draft)
            finally:
                self._inside = outer
        return recorded

    def __enter__(self):
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self._patches:
            p.stop()


def order_problems(edits, *, drafted):
    """What breaks the order in one call's ``Recorder.edits``."""
    first = next((i for i, (_, own, _) in enumerate(edits) if own), None)
    if first is None:
        return []
    path, _, write = edits[first]
    out = [f"{path} written outside Draft.write"] if drafted and write is None else []
    return out + [f"{p} edited after {path} was written" for p, own, w in edits[first + 1:]
                  if not own or w != write]


def run_order(name, seed, n):
    """(problems, counts, the most scene lines one call wrote) over ``n`` generated calls."""
    rnd, problems, seen, most = random.Random(f"order-{name}-{seed}"), [], Counter(), 0
    for _ in range(n):
        call = SETTERS[name](Args(rnd))
        lines, _ = scene_lines(rnd, call)
        scene, error = as_scene("\n".join(lines)), None
        own = [id(ln) for ln in scene.lines]
        with Recorder(scene) as rec:
            try:
                call.edit(scene)
            except Exception as e:  # noqa: BLE001 - a refusal or a wrong type, the order holds
                error = e
        said = f"{name} {call.note}: {type(error).__name__} {error}"
        problems += [f"{p}: {said}" for p in order_problems(rec.edits, drafted=name in ON_DRAFT)]
        if [id(ln) for ln in scene.lines] != own:
            problems.append(f"replaced a line of the scene: {said}")
        written = {p for p, mine, _ in rec.edits if mine}
        most = max(most, len(written))
        seen["wrote" if written else "wrote nothing"] += 1
    return problems, seen, most


class WriteOrderTest(unittest.TestCase):
    """One test per setter, added below."""

    def test_every_generated_setter_is_covered_or_named_with_a_reason(self):
        named = [*ON_DRAFT, *COPIED, *DIRECT]
        self.assertEqual(sorted(SETTERS), sorted(named))

    def test_the_recorded_methods_are_all_that_write_a_line(self):
        cls = ast.parse(textwrap.dedent(inspect.getsource(Line))).body[0]
        writing = {fn.name for fn in cls.body if isinstance(fn, ast.FunctionDef)
                   and written_fields(ast.unparse(fn))}
        self.assertEqual(writing, set(WRITERS))

    def test_an_early_write_and_a_late_edit_are_both_seen(self):
        def early(scene):
            draft = Draft(scene)
            scene.get("/a").set_arg(0, "2")
            draft.get("/b").set_arg(0, "2")
            draft.write()

        def flushed(scene):
            draft = Draft(scene)
            for path in ("/a", "/b"):
                draft.get(path).set_arg(0, "2")
                draft.write()

        def right(scene):
            draft = Draft(scene)
            for path in ("/a", "/b"):
                draft.get(path).set_arg(0, "2")
            draft.write()
        for edit, said in ((early, "/a written outside Draft.write"),
                           (flushed, "/b edited after /a was written"), (right, None)):
            scene = Scene.parse("/a 1\n/b 1\n")
            with self.subTest(edit=edit.__name__), Recorder(scene) as rec:
                edit(scene)
                self.assertEqual(order_problems(rec.edits, drafted=True)[:1], [said] if said else [])


def _one(name):
    def test(self):
        problems, seen, most = run_order(name, 1, CASES)
        self.assertEqual(problems[:5], [], f"{len(problems)} problems")
        self.assertGreater(min(seen["wrote"], seen["wrote nothing"]), 0, seen)
        if DIRECT.get(name) == ONE_LINE:
            self.assertEqual(most, 1)
    return test


for _name in SETTERS:
    setattr(WriteOrderTest, f"test_{_name}", _one(_name))


if __name__ == "__main__":
    unittest.main()
