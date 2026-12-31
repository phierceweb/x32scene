"""Whether a desk holds a plan's show, and which band its mix looks like."""

from __future__ import annotations

from collections.abc import Container
from dataclasses import dataclass, field

from ..model import Line, Scene
from ..services import changeover as C
from ..services.desk_show import DeskShow, row_fields, snippet_fields
from ..services.recall import as_written, same, written_lines
from ..services.show import show_safes
from ._night_schema import BASE
from ._waiting import earlier_values, waiting
from .show_desk import Slot, in_use
from .show_night import Night, source


@dataclass(frozen=True)
class Other:
    """A slot or row of the desk's that is not the plan's."""

    slot: Slot                 # as the plan has it
    name: str | None           # the desk's, None where it holds nothing
    recalls: list[Slot] | None = None   # by a row of the plan's name, another than the plan's


@dataclass(frozen=True)
class Held:
    """What the desk's show memory says before a band is saved or fired."""

    other: Other | None   # the first of its slots and rows that is not the plan's
    safes: list[str]


@dataclass(frozen=True)
class Nearer:
    """The desk looks like something else more than like the band asked for: another band, row 1
    alone, or either with all the band's rows but ``row`` fired on it."""

    key: str
    lines: int   # that the rows of the band asked for write
    off: int     # of them, those not as they then would be
    own: int     # and those not as a file of the band asked for has them
    row: C.Row | None = None
    again: list[C.Row] = field(default_factory=list)   # to fire after ``row``, which undoes part of them


def nearer(night: Night, key: str, pull: Scene, *, unfired: bool = True) -> Nearer | None:
    """What ``pull`` looks like more than ``key``, or None; ``unfired`` also tries ``key`` with each of its
    rows never fired. What waits counts as brought."""
    if key == BASE:
        return None
    rows = night.bands[key].rows
    last, held = C.writes(rows), as_written(pull)
    apart = _apart(night, last, pull)

    def off(fired: list[C.Row]) -> int:
        by = C.writes(fired)
        return sum(path in apart[by[path].band if path in by else BASE] for path in last)

    def off_as(old: dict[str, list[str]]) -> int:
        """With ``key``'s rows fired as an earlier file has them: a slot can be older than the file."""
        return sum(not same(path, old[path], held[path]) if row.band == key and path in old
                   else path in apart[row.band] for path, row in last.items())
    over = {BASE: []} | {other: band.rows for other, band in night.bands.items() if other != key}
    like = [(off(fired), other, None) for other, fired in over.items()]
    for missed in rows if unfired else []:
        rest = [row for row in rows if row is not missed]
        like += [(off([*fired, *rest]), other, missed) for other, fired in over.items()]
    own = min([off(rows), *map(off_as, earlier_values(night, key))])
    least, other, missed = min(like, key=lambda one: one[0])
    if least >= own:
        return None
    return Nearer(other, len(last), least, own, missed, _again(rows, missed) if missed else [])


def _apart(night: Night, paths: Container[str], pull: Scene) -> dict[str, set[str]]:
    """For each band and the base, those of ``paths`` the desk has otherwise than its newest file, once
    what waits of that file is brought."""
    apart, held = {}, written_lines(pull)
    for key in (BASE, *night.bands):
        lines = {path: ln for path, ln in written_lines(source(night, key).scene).items() if path in paths}
        brought = {c.path: Line.parse(c.after) for c in waiting(night, key, lines, held)}
        apart[key] = {path for path, ln in lines.items() if not same(path, ln.args, brought.get(path, held[path]).args)}
    return apart


def _again(rows: list[C.Row], late: C.Row) -> list[C.Row]:
    """The rows after ``late`` that firing it now, or one of these again, would undo part of."""
    done = [late]
    for row in rows[rows.index(late) + 1:]:
        lines = as_written(row.slice.scene)
        if any(path in lines and not same(path, args, lines[path])
               for one in done for path, args in as_written(one.slice.scene).items()):
            done.append(row)
    return done[1:]


def look(night: Night, desk: DeskShow) -> Held:
    """Read the desk's show as far as ``night``'s goes. Of a row, its name and the slot it
    recalls are held to the plan's: its number, skip and MIDI are the engineer's to set."""
    headers = {slot: row.slice.header for slot, row in enumerate(night.rows)}
    want = [Slot("scene", 0, night.plan.base_name),
            *(Slot("snippet", n, header.name) for n, header in headers.items()),
            *(Slot("cue", n, cue.name) for n, cue in enumerate(night.cues))]
    got = desk.read(["show", *(slot.at for slot in want)])
    safes = show_safes(got["show"])
    for slot in want:
        args = got[slot.at]
        name = args[1 if slot.kind == "cue" else 0].strip('"')
        if not in_use(slot.kind, args):
            return Held(Other(slot, None), safes)
        if name != slot.name or (slot.kind == "snippet"
                                 and args[1:5] != snippet_fields(headers[slot.place])[1:5]):
            return Held(Other(slot, name), safes)
        if slot.kind == "cue" and args[3:5] != row_fields(night.cues[slot.place])[3:5]:
            recalls = [Slot(kind, int(n), "") for kind, n in zip(("scene", "snippet"), args[3:5], strict=True)
                       if n != "-1"]
            return Held(Other(slot, name, recalls), safes)
    return Held(None, safes)
