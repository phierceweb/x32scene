"""One band of a night on a desk that already holds its show (``docs/show-plan.md``). Each step is
told to a callback as it is done; nothing is printed here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..model import Scene
from ..services import changeover as C
from ..services.desk_show import DeskShow, row_fields, snippet_fields
from ..services.diff import Change
from ..services.osc import OscError
from ..services.recall import apply_snippet, as_written, differs, same
from ..services.show import show_safes
from ..services.strays import Strays, strays
from ..services.transforms import retitle_scene
from ._night_schema import BASE
from .show_desk import Fired, Kept, Slot, in_use, landed
from .show_night import Night, build, on_the_desk, pull_path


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
    """The desk looks like another band, or like row 1 alone, more than like the one asked for."""

    key: str
    lines: int   # that the rows of the band asked for write
    off: int     # of them, those not as ``key`` has them
    own: int     # and those not as the band asked for has them


@dataclass(frozen=True)
class Resaved:
    """A slot now holds what the desk does; ``changed`` counts against what the files had for it."""

    row: int
    name: str
    changed: int


@dataclass(frozen=True)
class Taken:
    """A save, done."""

    night: Night      # built again with the pull
    pull: Scene
    strays: Strays    # what the desk holds and the band's changeover does not bring
    leaves: bool      # what some band leaves in another is not what it was


@dataclass(frozen=True)
class Ahead:
    """A row about to be fired."""

    row: int
    name: str
    lines: int   # it will move
    own: int     # of them, those a protect entry selects


@dataclass(frozen=True)
class Gone:
    """A band's rows fired, and the desk read again."""

    rows: list[Fired]
    pull: Scene
    moved: list[Change]   # written by none of the rows fired, and not as they were
    strays: Strays        # what else the desk holds that is not the band's

    @property
    def off(self) -> list[int]:
        return [row.row for row in self.rows if row.off]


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


class Save:
    """What the desk holds into the slots cut from ``key``, a band of ``night`` or its base, and
    into that key's newest pull. OscError passes through when the desk stops answering, NotHeld
    when it does not take a save, and KeyboardInterrupt."""

    def __init__(self, night: Night, key: str, desk: DeskShow, tell: Callable[[object], None]):
        self.night, self.key, self.desk, self.tell = night, key, desk, tell
        self.pull: Scene | None = None
        self.begun = False   # a slot may have been written to
        self.kept: Path | None = None

    def read(self) -> None:
        self.pull = self.desk.pull(self.night.base.scene)

    def nearer(self) -> Nearer | None:
        """The band the desk looks like more than ``key``, if there is one."""
        if self.key == BASE:
            return None
        paths = list(C.writes(self.night.bands[self.key].rows))
        held = as_written(self.pull)

        def off(want: Scene) -> int:
            has = as_written(want)
            return sum(not same(path, has[path], held[path]) for path in paths)
        own = off(self.night.bands[self.key].reference)
        others = {BASE: off(self.night.base.scene)} | {
            key: off(band.reference) for key, band in self.night.bands.items()}
        key = min(others, key=others.__getitem__)
        return Nearer(key, len(paths), others[key], own) if others[key] < own else None

    def run(self) -> Taken | list[Change]:
        """Save the slots and pull the desk again. When a line of theirs moved meanwhile, what
        they hold is not known: those lines are returned and no file is written."""
        night, before = self.night, self.pull
        rows = {slot: row for slot, row in enumerate(night.rows) if row.band == self.key}
        now = {slot: C.cut(night.base.scene, before, number=row.number, band=row.band,
                           header=row.slice.header) for slot, row in rows.items()}
        self.begun = True
        if self.key == BASE:
            self.desk.save_scene(0, night.base.scene)
            self.tell(Resaved(1, night.plan.base_name, len(differs(night.base.scene, before))))
        for slot, row in rows.items():
            self.desk.save_snippet(slot, row.slice.header)
            self.tell(Resaved(row.number, row.name,
                              len(_moved(now[slot].slice.scene, row.slice.scene))))
        pull, saved = self.desk.pull(night.base.scene), C.writes(now.values())
        if moved := [c for c in differs(before, pull) if self.key == BASE or c.path in saved]:
            return moved
        retitle_scene(pull, night.plan.base_name if self.key == BASE else self.key)
        folder = night.plan.pulls
        folder.mkdir(parents=True, exist_ok=True)
        path = pull_path(folder, self.key)
        pull.save(str(path))
        self.kept = path
        self.tell(Kept(path))
        return self._taken(on_the_desk(build(night.plan), pull), pull)

    def _taken(self, night: Night, pull: Scene) -> Taken:
        was = self.night
        if self.key == BASE:
            rest = strays(was.base.scene, pull, [], _by_band(was), [])
        else:
            band = night.bands[self.key]
            rest = strays(band.reference, pull, band.rows, _by_band(night), night.plan.protect)
        return Taken(night, pull, rest, _left(was) != _left(night))


class Go:
    """The rows of ``key`` fired on the desk, row 1 before them with ``reset``: ``read``, then
    ``fire``, then ``check``. OscError passes through when the desk stops answering, and
    KeyboardInterrupt; ``fired`` says how far it came."""

    def __init__(self, night: Night, key: str, desk: DeskShow, *, reset: bool):
        self.night, self.key, self.desk = night, key, desk
        first = [(1, night.plan.base_name, night.base.scene)] if reset else []
        self.rows = first + [(row.number, row.name, row.slice.scene) for row in night.bands[key].rows]
        self.fired: list[int] = []
        self.want: Scene | None = None   # the desk, once they have landed

    def read(self) -> list[Ahead]:
        """Pull the desk, and tell what each row will move, in the order they are fired."""
        base = self.night.base.scene
        state = self.desk.pull(base)
        self.night, out = on_the_desk(self.night, state), []
        for number, name, lines in self.rows:
            moves = _moved(lines, state)
            own = C.protected(base, self.night.plan.protect, moves)
            out.append(Ahead(number, name, len(moves), len(own)))
            if number == 1:
                state = Scene.parse(base.dump())
            else:
                apply_snippet(state, lines)
        self.want = state
        return out

    def fire(self) -> None:
        for number, *_ in self.rows:
            self.fired.append(number)
            try:
                self.desk.fire(number)
            except OscError:   # it never left
                self.fired.pop()
                raise

    def check(self) -> Gone:
        """Read the desk back: the lines each row should have left and did not, those that moved
        and are none of theirs, and what is on the desk besides the band."""
        band, night = self.night.bands[self.key], self.night
        pull, changes = landed(self.desk, self.want)
        last = {path: row.number for path, row in C.writes(band.rows).items()}
        off, moved = {number: [] for number, *_ in self.rows}, []
        for change in changes:
            off.get(last.get(change.path, 1), moved).append(change)
        return Gone([Fired(number, name, self.want, off[number]) for number, name, _ in self.rows],
                    pull, moved,
                    strays(band.reference, pull, band.rows, _by_band(night), night.plan.protect,
                           told={c.path for c in changes}))


def _moved(lines: Scene, held: Scene) -> list[str]:
    """The paths of ``lines`` that move a desk ``held`` was written to."""
    have = as_written(held)
    return [path for path, args in as_written(lines).items()
            if not same(path, args, have.get(path, []))]


def _by_band(night: Night) -> dict[str, list[C.Row]]:
    return {key: band.rows for key, band in night.bands.items()}


def _left(night: Night) -> dict[tuple[str, str], tuple[set[str], set[str]]]:
    return {pair: (set(left.lines), set(left.accepted)) for pair, left in night.left.items()}
