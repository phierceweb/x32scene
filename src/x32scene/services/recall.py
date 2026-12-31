"""What firing a snippet slot does to a desk: the slot's lines put into the state it held.

A slot holds a combined line as one sub-path per field, so states are compared in that form
(:func:`written_lines`), never as scene lines, and a header is never part of it.
"""

from __future__ import annotations

from ..model import Line, Scene
from ..tables_steps import nearest_steps
from .diff import Change
from .draft import Draft
from .load import holds
from .snippets import field_of, snippet_lines


def written_lines(scene: Scene) -> dict[str, Line]:
    """Every parameter line of ``scene`` in the form a snippet writes it, by path."""
    return {sub.path: sub for ln in scene.lines if ln.path.startswith("/")
            for sub in map(Line.parse, snippet_lines(ln))}


def moved(was: Scene, now: Scene) -> list[Change]:
    """The lines a snippet writes whose values are not the same in both."""
    a, b = written_lines(was), written_lines(now)
    return [Change(path, a[path].raw if path in a else None, b[path].raw if path in b else None)
            for path in dict.fromkeys([*a, *b])
            if path not in a or path not in b or a[path].args != b[path].args]


def as_written(scene: Scene) -> dict[str, list[str]]:
    """The values of :func:`written_lines`."""
    return {path: ln.args for path, ln in written_lines(scene).items()}


def _kept(path: str, args: list[str]) -> list[tuple[str, ...]]:
    return [nearest_steps(path, args, i) or (arg,) for i, arg in enumerate(args)]


def same(path: str, a: list[str], b: list[str]) -> bool:
    """Whether the desk can end with one value whichever of ``a`` and ``b`` is written to
    ``path``: they are equal, or step to the same (``tables_steps``)."""
    return a == b or len(a) == len(b) and all(
        not {*x}.isdisjoint(y) for x, y in zip(_kept(path, a), _kept(path, b), strict=True))


def _place(state: Draft, ln: Line) -> bool:
    """Put one snippet line into ``state``; True when its value moved."""
    if (line := state.get(ln.path)) is not None:
        moved = line.args != ln.args
        line.take(ln)
        return moved
    path, i = field_of(ln.path) or (ln.path, 0)
    if (line := state.get(path)) is None:
        raise ValueError(f"{ln.path}: there is no {path} line to put it in")
    if len(ln.args) != 1 or i >= len(line.args):
        raise ValueError(f"{ln.path} carries {len(ln.args)} value(s) for field {i + 1} of "
                         f"{path}, which has {len(line.args)}")
    moved = line.args[i] != ln.args[0]
    fields = line.padded_fields()
    fields[i] = ln.padded_fields()[0]
    line.set_fields(fields)
    return moved


def apply_snippet(state: Scene, snippet: Scene) -> list[str]:
    """Make ``state`` what the desk holds once a slot with ``snippet``'s lines is fired.

    Returns the snippet's paths whose value moved, in its order. Raises ValueError naming a
    line that has no place in ``state``, which is then left as it was.
    """
    draft = Draft(state)
    moved = [path for path, ln in written_lines(snippet).items() if _place(draft, ln)]
    draft.write()
    return moved


def differs(want: Scene, desk: Scene) -> list[Change]:
    """The lines of ``want``, as a snippet writes them, that ``desk`` does not hold: each
    wanted line, then the desk's. A value on the desk's nearest step is held (``load.holds``)."""
    have = written_lines(desk)
    return [Change(path, ln.raw, have[path].raw if path in have else None)
            for path, ln in written_lines(want).items() if not holds(have.get(path), ln)]


def untold(changes: list[Change], told: list[Change]) -> list[Change]:
    """``changes``, lines as a snippet writes them, without each value that ``told``, whole lines,
    has moving from and to the same."""
    if not told:
        return changes
    was, now = (Scene([Line.parse(raw) for raw in side])
                for side in zip(*((c.before, c.after) for c in told), strict=True))
    known, out = {c.path: c for c in differs(was, now)}, []
    for c in changes:
        ln = Line.parse(c.before)
        if c.path in known:
            sides = [Line.parse(raw).args for raw in (known[c.path].before, known[c.path].after, c.after)]
            for i, (a, b, value) in enumerate(zip(*sides, strict=True)):
                if (a, b) == (ln.args[i], value):
                    ln.set_arg(i, value)
        if ln.args != Line.parse(c.after).args:
            out.append(Change(c.path, ln.raw, c.after))
    return out
