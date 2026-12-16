"""Only ``model.py`` assigns a line's ``args``, ``raw`` or ``dirty``: anywhere else the token
check is skipped and the three can disagree. Edits go through ``Line``'s own methods."""

import ast
import os
import unittest

import x32scene

FIELDS = {"args", "raw", "dirty"}
ROOT = os.path.dirname(x32scene.__file__)


def written_fields(source):
    """(line number, field) of each assignment to one of ``FIELDS`` or to an item of one:
    plain, augmented, annotated, a tuple or loop target, or a ``del``."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
            continue
        while isinstance(node, ast.Subscript):
            node = node.value
        if isinstance(node, ast.Attribute) and node.attr in FIELDS:
            out.append((node.lineno, node.attr))
    return sorted(out)


class LineWriteGuardTest(unittest.TestCase):
    def test_no_module_but_the_model_assigns_a_lines_fields(self):
        found, walked = [], 0
        for folder, _, names in os.walk(ROOT):
            for name in sorted(n for n in names if n.endswith(".py")):
                path = os.path.join(folder, name)
                rel = os.path.relpath(path, ROOT)
                if rel == "model.py":
                    continue
                walked += 1
                with open(path, encoding="utf-8") as fh:
                    found += [f"{rel}:{n} assigns .{field}" for n, field in
                              written_fields(fh.read())]
        self.assertGreater(walked, 50)
        self.assertEqual(found, [])

    def test_the_walk_sees_every_form_of_assignment(self):
        for stmt, field in (("ln.args = []", "args"), ("ln.args[0] = 'x'", "args"),
                            ("ln.args[1:] = []", "args"), ("ln.args += ['x']", "args"),
                            ("ln.args[0] += 'x'", "args"), ("ln.raw: str = ''", "raw"),
                            ("a, ln.raw = 1, ''", "raw"), ("[a, *ln.args] = x", "args"),
                            ("s.lines[0].dirty = True", "dirty"), ("del ln.args[0]", "args"),
                            ("for ln.raw in x: pass", "raw"),
                            ("with x as ln.raw: pass", "raw")):
            with self.subTest(stmt=stmt):
                self.assertEqual(written_fields(stmt), [(1, field)])

    def test_the_walk_passes_reads_and_locals(self):
        self.assertEqual(written_fields(
            "args = ln.args\nraw = ln.raw\nfields[0] = ln.args[0]\nx = {ln.raw: ln.dirty}\n"
            "by[ln.args[0]] = 1\nln.set_args(ln.args)\n"), [])


if __name__ == "__main__":
    unittest.main()
