"""One band of a night on a desk that already holds its show (``docs/show-plan.md``). Each step is
told to a callback as it is done; nothing is printed here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path

from ..model import Line, Scene
from ..services import changeover as C
from ..services.desk_show import DeskShow
from ..services.diff import Change
from ..services.osc import OscError
from ..services.recall import apply_snippet, as_written, differs, same
from ..services.strays import Strays, strays
from ..services.transforms import retitle_scene
from . import _waiting
from ._looks import Held as Held, Nearer, Other as Other, look as look, nearer
from ._night_schema import BASE
from .live import Link, Moved, Written
from .show_desk import Fired, Kept, landed
from .show_night import Night, build, on_the_desk, pull_path, source


@dataclass(frozen=True)
class Resaved:
    """A slot now holds what the desk does; ``changed`` counts against what the files had for it."""

    row: int
    name: str
    changed: int


@dataclass(frozen=True)
class Dropped:
    """What the file about to be kept lacks of what ``show-edit`` put in ``key``'s newest one."""

    key: str
    lines: list[Change]   # the desk's, then that file's
    scene: Scene          # of that file
    desk: Scene           # as it is saved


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
class Brought:
    """Lines that were waiting, written to the desk; without ``written.ok`` no slot was saved."""

    lines: list[Change]          # the desk's, then the newest file's
    written: Written
    saved: list[C.Row] = field(default_factory=list)
    unsaved: list[C.Row] = field(default_factory=list)   # the desk holds part of these otherwise
    moved: list[Change] = field(default_factory=list)    # of what was saved, meanwhile


@dataclass(frozen=True)
class Gone:
    """A band's rows fired, and the desk read again."""

    rows: list[Fired]
    pull: Scene
    moved: list[Change]   # written by none of the rows fired, and not as they were
    strays: Strays        # what else the desk holds that is not the band's
    brought: Brought | None = None
    waiting: int = 0      # lines a ``show-save --bring`` would write, when none was brought
    stopped: str = ""     # why lines that were to be brought were not

    @property
    def off(self) -> list[int]:
        return [row.row for row in self.rows if row.off]

    @property
    def ok(self) -> bool:
        return not (self.off or self.moved or self.brought and self.brought.moved)


class Save:
    """What the desk holds into the slots cut from ``key``, a band of ``night`` or its base, and
    into that key's newest pull. OscError passes through when the desk stops answering, NotHeld
    when it does not take a save, and KeyboardInterrupt."""

    def __init__(self, night: Night, key: str, desk: DeskShow, tell: Callable[[object], None]):
        self.night, self.key, self.desk, self.tell = night, key, desk, tell
        self.pull: Scene | None = None
        self.begun = False   # a slot may have been written to
        self.kept: Path | None = None
        self.wrote: list[str] = []   # lines brought to the desk

    def read(self) -> None:
        self.pull = self.desk.pull(self.night.base.scene)

    def nearer(self) -> Nearer | None:
        """What the desk looks like more than ``key`` with its rows fired, if there is one."""
        return nearer(self.night, self.key, self.pull)

    def waiting(self) -> list[Change]:
        """The lines of ``key``'s newest file the desk does not have, each as the desk has it first."""
        return _waiting.before_save(self.night, self.key, self.pull)

    def dropped(self, brought: list[Change]) -> Dropped:
        """What a save drops of ``key``'s newest file even once ``brought`` is on the desk."""
        return self._dropped(_waiting.with_lines(self.pull, brought))

    def _dropped(self, desk: Scene) -> Dropped:
        return Dropped(self.key, _waiting.dropped(self.night, self.key, desk), source(self.night, self.key).scene, desk)

    def bring(self, lines: list[Change], first_write: Callable[[list[Change]], object]) -> Written:
        """Write ``lines`` to the desk and read it again, for ``run`` to save."""
        done = _waiting.put(self.pull, lines, _link(self.desk), first_write)
        self.wrote = done.paths
        _waiting.heard(done)
        self.pull = done.now
        return done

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
        if (lost := self._dropped(pull)).lines:
            self.tell(lost)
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
    """The rows of ``key`` fired on the desk, row 1 before them with ``reset``: ``read``, ``fire``,
    ``check``, then ``bring``. OscError and KeyboardInterrupt pass through; ``fired``, ``wrote`` and
    ``saved`` say how far it came."""

    def __init__(self, night: Night, key: str, desk: DeskShow, *, reset: bool):
        self.night, self.key, self.desk = night, key, desk
        first = [(1, night.plan.base_name, night.base.scene)] if reset else []
        self.rows = first + [(row.number, row.name, row.slice.scene) for row in night.bands[key].rows]
        self.fired: list[int] = []
        self.wrote: list[str] = []   # lines brought to the desk
        self.saved: list[int] = []   # rows saved again with them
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
            self.desk.fire(number, partial(self.fired.append, number))

    def check(self) -> Gone:
        """Read the desk back: the lines each row should have left and did not, those that moved
        and are none of theirs, and what is on the desk besides the band."""
        return self._told(*landed(self.desk, self.want))

    def _told(self, pull: Scene, changes: list[Change]) -> Gone:
        band, night = self.night.bands[self.key], self.night
        last = {path: row.number for path, row in C.writes(band.rows).items()}
        off, moved = {number: [] for number, *_ in self.rows}, []
        for change in changes:
            off.get(last.get(change.path, 1), moved).append(change)
        return Gone([Fired(number, name, self.want, off[number]) for number, name, _ in self.rows],
                    pull, moved,
                    strays(band.reference, pull, band.rows, _by_band(night), night.plan.protect,
                           told={c.path for c in changes}))

    def may_bring(self) -> bool:
        """Whether a slot can be older than the file its row is cut from."""
        return _waiting.possible(self.night, self.key)

    def bring(self, done: Gone) -> Gone:
        """When all that the band's rows left short is waiting, write it, save again each row that
        carries a line of it and read the desk once more. A row the desk holds only in part is not saved."""
        rows = self.night.bands[self.key].rows
        by = {row.number: row for row in rows}
        off = {by[row.row]: row.off for row in done.rows if row.off and row.row in by}
        waits = replace(done, waiting=len(_waiting.before_save(self.night, self.key, done.pull)) if off else 0)
        if not _waiting.after_rows(self.night, off):
            return waits
        lines = [Change(c.path, c.after, c.before) for changes in off.values() for c in changes]
        try:
            written = _waiting.put(done.pull, lines, _link(self.desk))
        except Moved as e:
            return replace(done, stopped=str(e))
        except OscError as e:
            return replace(done, stopped=f"{e}; nothing was written")
        self.wrote = written.paths
        _waiting.heard(written)
        if not written.ok:
            return replace(done, brought=Brought(lines, written))
        now, saved, unsaved = written.now, [], []
        for row in rows:
            if not _carries(row, lines):
                continue
            if not self._holds(row, now):
                unsaved.append(row)
                continue
            self.desk.save_snippet(self.night.rows.index(row), row.slice.header)
            self.saved.append(row.number)
            saved.append(row)
        pull, paths = self.desk.pull(now), C.writes(saved)
        moved = [c for c in differs(now, pull) if c.path in paths]
        return replace(self._told(pull, differs(self.want, pull)),
                       brought=Brought(lines, written, saved, unsaved, moved))

    def _holds(self, row: C.Row, desk: Scene) -> bool:
        """Whether a save of ``row``'s slot from ``desk`` would take what its file has."""
        cut = C.cut(self.night.base.scene, desk, number=row.number, band=row.band, header=row.slice.header)
        has, want = as_written(cut.slice.scene), as_written(row.slice.scene)
        return has.keys() == want.keys() and all(same(path, args, want[path]) for path, args in has.items())


def _link(desk: DeskShow) -> Link:
    return Link(desk.ip, desk.port, desk.timeout)


def _carries(row: C.Row, lines: list[Change]) -> bool:
    """Whether ``row`` writes one of ``lines`` with the value it now has."""
    has = as_written(row.slice.scene)
    return any(c.path in has and same(c.path, has[c.path], Line.parse(c.after).args) for c in lines)


def _moved(lines: Scene, held: Scene) -> list[str]:
    """The paths of ``lines`` that move a desk ``held`` was written to."""
    have = as_written(held)
    return [path for path, args in as_written(lines).items()
            if not same(path, args, have.get(path, []))]


def _by_band(night: Night) -> dict[str, list[C.Row]]:
    return {key: band.rows for key, band in night.bands.items()}


def _left(night: Night) -> dict[tuple[str, str], tuple[set[str], set[str]]]:
    return {pair: (set(left.lines), set(left.accepted)) for pair, left in night.left.items()}
