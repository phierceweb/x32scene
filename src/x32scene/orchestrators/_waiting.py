"""Lines *waiting*: ``show-edit`` changed them in a band's files, or the base's, and the desk still has
them as a file before the change does, since nothing has put it there."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

from ..model import Line, Scene
from ..services import changeover as C
from ..services.alike import alike, comparable, in_terms_of, is_source, other_effect, source_of
from ..services.diff import Change
from ..services.osc import OscError
from ..services.recall import apply_snippet, as_written, same, written_lines
from ._night_schema import BASE
from .live import Edit, Link, Written, changed, write_edit
from .show_night import Night, earlier, edited, source

Values = dict[str, list[str]]
Place = tuple[int, int | None]   # a field of a line, or one switch of it


def _held_by(path: Path) -> Values | None:
    try:
        return as_written(Scene.load(str(path)))
    except (OSError, ValueError):   # it says nothing of the desk, and nothing is built from it
        return None


def earlier_values(night: Night, key: str) -> Iterator[Values]:
    """What each earlier file of band ``key`` holds, newest first."""
    return (values for path in earlier(night, key) if (values := _held_by(path)) is not None)


def _as(path: str, held: list[str], state: Values) -> bool:
    return path in state and same(path, held, state[path])


def _before_edits(night: Night, key: str) -> Iterator[Values]:
    """What each file of ``key`` that ``show-edit`` changed since the last it did not make held, newest first."""
    for path in earlier(night, key) if edited(source(night, key).path) else []:
        if (held := _held_by(path)) is None:
            continue
        yield held
        if not edited(path):
            return


def possible(night: Night, key: str) -> bool:
    """Whether a row of ``key`` is cut from a file ``show-edit`` made."""
    return any(edited(source(night, band).path) for band in {row.band for row in night.bands[key].rows})


def after_rows(night: Night, off: dict[C.Row, list[Change]]) -> bool:
    """Whether every line of ``off``, those each row fired just now left short (as its file has it,
    then the desk's), is waiting: a row's all as one file of its band had them before a ``show-edit``."""
    def row_waits(row: C.Row, changes: list[Change]) -> bool:
        held = {c.path: Line.parse(c.after).args for c in changes}
        return any(all(_as(path, args, state) for path, args in held.items())
                   for state in _before_edits(night, row.band))
    return bool(off) and all(row_waits(row, changes) for row, changes in off.items())


def _apart(was: list[str], now: list[str]) -> Iterator[Place]:
    """Where two lines with as many fields are not alike, a field of switches one switch at a time."""
    for i, (a, b) in enumerate(zip(was, now, strict=True)) if len(was) == len(now) else []:
        if a != b and a[0] == b[0] == "%" and len(a) == len(b):
            yield from ((i, k) for k in range(len(a)) if a[k] != b[k])
        elif a != b:
            yield i, None


def _at(args: list[str], place: Place) -> str:
    i, k = place
    return args[i] if k is None else args[i][k]


def _as_if(args: list[str], place: Place, value: str) -> list[str]:
    i, k = place
    return [*args[:i], value if k is None else f"{args[i][:k]}{value}{args[i][k + 1:]}", *args[i + 1:]]


def _replaced(night: Night, key: str, lines: dict[str, Line]) -> dict[str, dict[Place, set[str]]]:
    """{line: {place: values}} that ``show-edit`` has replaced in ``key``'s files, over ``lines`` as the
    newest has them, since the last file it did not make."""
    out, newer = {}, {path: ln.args for path, ln in lines.items()}
    for older in _before_edits(night, key):
        for line, args in newer.items():
            was = older.get(line, args)
            for at in _apart(was, args):
                out.setdefault(line, {}).setdefault(at, set()).add(_at(was, at))
        newer = {line: older.get(line, args) for line, args in newer.items()}
    return out


def waiting(night: Night, key: str, lines: dict[str, Line], held: dict[str, Line], *,
            every: bool = False) -> list[Change]:
    """The ``lines`` of ``key``'s newest file that wait on a desk that holds ``held``: each as the desk has
    it, then with the waiting fields put in. With ``every``, each field ``show-edit`` changed counts,
    whatever the desk has (None: no such line)."""
    out, replaced = [], _replaced(night, key, lines)
    for path, ln in lines.items():
        if path not in replaced or path in held and len(held[path].args) != len(ln.args):
            continue
        if path not in held:
            out += [Change(path, None, ln.raw)] if every else []
            continue
        have, now = held[path].args, Line.parse(held[path].raw)
        for at, values in replaced[path].items():
            want = _at(ln.args, at)
            if not same(path, have, _as_if(have, at, want)) and (every or any(
                    same(path, have, _as_if(have, at, value)) for value in values)):
                now.set_arg(at[0], _as_if(now.args, at, want)[at[0]])
        if now.args != have:
            out.append(Change(path, held[path].raw, now.raw))
    return out


def _the_same(scene: Scene, pull: Scene, waits: list[Change]) -> list[Change]:
    """Those of ``waits`` that are on the desk, once it has them, what they are in ``scene``. Sources come
    first, as whose a gain is goes by them; one that gives the strip the input it has does not wait."""
    for sources in (True, False):
        desk, kept = comparable(with_lines(pull, waits), scene), []
        for c in waits:
            was, now = Line.parse(c.before), Line.parse(c.after)
            for i, (a, b) in enumerate(zip(was.args, now.args, strict=True)):
                if a != b and is_source(c.path, i) == sources and (
                        not alike(now, i, scene, desk) or sources and source_of(was, desk) == source_of(now, desk)):
                    now.set_arg(i, a)
            if now.args != was.args:
                kept.append(Change(c.path, c.before, now.raw))
        waits = kept
    return waits


def before_save(night: Night, key: str, pull: Scene) -> list[Change]:
    """The lines waiting for ``key``: of the whole scene for the base, else of the rows cut from ``key``.
    One that is another thing on the desk by now (``alike``) does not wait."""
    return _the_same(source(night, key).scene, pull, _before_save(night, key, pull))


def _before_save(night: Night, key: str, pull: Scene) -> list[Change]:
    if key == BASE:
        return waiting(night, key, written_lines(night.base.scene), written_lines(pull))
    last = C.writes(night.bands[key].rows)
    lines = {path: ln for row in night.rows if row.band == key
             for path, ln in written_lines(row.slice.scene).items()
             if path not in last or last[path].band == key}   # else another band's row has the say
    return waiting(night, key, lines, written_lines(pull))


def dropped(night: Night, key: str, pull: Scene) -> list[Change]:
    """What ``pull``, saved, would lose of the values ``show-edit`` put in ``key``'s files since the last
    save: each line as ``pull`` has it (``in_terms_of``), then with them. An effect that is not there
    stands for its settings."""
    if not edited(source(night, key).path):   # nothing was typed since
        return []
    scene, out = source(night, key).scene, {}
    for c in waiting(night, key, written_lines(scene), in_terms_of(scene, pull), every=True):
        if other_effect(c.path, scene, pull):
            path = c.path[:len("/fx/N")]
            c = Change(path, pull.get(path).raw, scene.get(path).raw)
        out[c.path] = c
    return list(out.values())


def with_lines(pull: Scene, lines: list[Change]) -> Scene:
    """A desk that is as ``pull``, once it has ``lines`` as the newest file has them."""
    after = Scene.parse(pull.dump())
    apply_snippet(after, Scene([Line.parse(c.after) for c in lines]))
    return after


def put(pull: Scene, lines: list[Change], link: Link,
        first_write: Callable[[list[Change]], object] | None = None) -> Written:
    """Write ``lines``, as the newest file has them, onto a desk that is as ``pull``, and read the
    whole desk again."""
    after = with_lines(pull, lines)
    return write_edit(Edit(pull, after, [], changed(pull, after), [], []), link, first_write=first_write)


def heard(done: Written) -> None:
    """Raise what ended a write early, as a read of the desk does."""
    if done.interrupted:
        raise KeyboardInterrupt
    if done.error:
        raise OscError(done.error)
