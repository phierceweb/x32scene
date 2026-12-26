"""A night's show in the desk's own memory (``docs/show-plan.md``). Each step is told to a
callback as it is done; nothing is printed here."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from ..model import Scene, slot_number
from ..services.desk_show import DeskShow, NotHeld, over_the_link
from ..services.diff import Change
from ..services.load import LoadResult, load_scene, refuse_unloadable
from ..services.osc import OscError
from ..services.recall import apply_snippet, differs
from ..services.show import Cue, show_safes
from ..services.snippets import field_of
from ..services.transforms import retitle_scene
from ._night_schema import BASE
from .show_night import Night, pull_path

FOUND = "_found"
_LATE = 1.0   # before a line that is off is read again
_SLOTS = 100


@dataclass(frozen=True)
class Slot:
    """A scene or snippet slot, or a row of the cue list, by its place from 0."""

    kind: str
    place: int
    name: str

    @property
    def at(self) -> str:
        return f"{self.kind}/{self.place:03d}"


@dataclass(frozen=True)
class Look:
    """What the desk's show memory holds before a push, against the show it brings."""

    show: str = ""                                    # another show's name
    over: list[Slot] = field(default_factory=list)    # another's, where this show writes
    after: list[Slot] = field(default_factory=list)   # rows in use past this show's last
    others: list[Slot] = field(default_factory=list)  # another's, where it does not
    silent: int = 0                                   # slots of those the desk did not answer for
    safes: list[str] = field(default_factory=list)

    def stops(self, *, replace: bool) -> bool:
        """Whether a push may not go on. A safe stops one whatever it may replace: row 1 could
        not be proven."""
        return bool(self.safes or not replace and (self.show or self.over or self.after))


@dataclass(frozen=True)
class Pushed:
    finished: bool    # every slot and row was written, and every row fired
    off: list[int]    # the rows that did not land
    back: bool        # the mix is as it was

    @property
    def ok(self) -> bool:
        return self.finished and not self.off and self.back


@dataclass(frozen=True)
class Kept:
    """The desk's state is in a file."""

    path: Path


@dataclass(frozen=True)
class Stored:
    """A scene was put onto the desk and slots were saved from it."""

    key: str
    written: int
    slots: list[Slot]


@dataclass(frozen=True)
class NotLoaded:
    path: Path
    scene: Scene
    result: LoadResult


@dataclass(frozen=True)
class Listed:
    show: str
    rows: int
    emptied: int


@dataclass(frozen=True)
class Fired:
    row: int
    name: str
    want: Scene
    off: list[Change]   # what it should have left, then what the desk holds


@dataclass(frozen=True)
class Stopped:
    why: str


@dataclass(frozen=True)
class PutBack:
    written: int


Step = Kept | Stored | NotLoaded | Listed | Fired | Stopped | PutBack


def _name(token: str) -> str:
    return token.strip('"')


def in_use(kind: str, args: list[str]) -> bool:
    if kind == "cue":   # name, scene, snippet, MIDI type; a number alone is a row cut short
        return [args[1], *args[3:6]] != ['""', "-1", "-1", "0"]
    return args[-1] == "1"


def _held(slots: dict[str, list[str]]) -> list[Slot]:
    """Those of ``slots`` in use."""
    out = []
    for at, args in slots.items():
        kind, _, n = at.partition("/")
        if in_use(kind, args):
            out.append(Slot(kind, slot_number(n), _name(args[1 if kind == "cue" else 0])))
    return out


def landed(desk: DeskShow, want: Scene) -> tuple[Scene, list[Change]]:
    """The desk's state, and what of ``want`` it does not hold: a line that is off is read once
    more, since a stagebox's head amp can read late."""
    got = desk.pull(want)
    if off := differs(want, got):
        desk.sleep(_LATE)
        paths = dict.fromkeys((field_of(c.path) or (c.path,))[0] for c in off)
        for ln in desk.pull(Scene.parse("".join(f"{want.get(p).raw}\n" for p in paths))).lines:
            got.get(ln.path).take(ln)
        off = differs(want, got)
    return got, off


class Push:
    """``night`` into the memory of ``desk``: ``look`` first, then ``run``. When the desk stops
    answering, OscError passes through, and so does KeyboardInterrupt, the mix left as it then is:
    ``found``, when set, is the file that puts it back."""

    def __init__(self, night: Night, desk: DeskShow, tell: Callable[[Step], None]):
        self.night, self.desk, self.tell = night, desk, tell
        self.found: Path | None = None
        self.back = True   # the mix is as it was found

    def slots(self, key: str) -> list[Slot]:
        """The slots saved from ``key``'s scene."""
        if key == BASE:
            return [Slot("scene", 0, self.night.plan.base_name)]
        return [Slot("snippet", n, row.name) for n, row in enumerate(self.night.rows)
                if row.band == key]

    def look(self, *, others: bool = False) -> Look:
        """Read what is in the way; with ``others``, the slots this show does not reach too."""
        plan, rows = self.night.plan, self.night.cues
        own = [slot for key in (BASE, *self.night.bands) for slot in self.slots(key)]
        mine = [s.at for s in own]
        got = self.desk.read(["show", *mine, *(f"cue/{n:03d}" for n in range(_SLOTS))])
        show, held = got.pop("show"), _held(got)
        named = {**{(s.kind, s.place): s.name for s in own},
                 **{("cue", n): cue.name for n, cue in enumerate(rows)}}
        rest, silent = self.desk.glance(
            at for at in (f"{kind}/{n:03d}" for kind in ("scene", "snippet") for n in range(_SLOTS))
            if at not in mine) if others else ({}, 0)
        return Look(show=_name(show[0]) if _name(show[0]) != plan.show else "",
                    over=[s for s in held if named.get((s.kind, s.place), s.name) != s.name],
                    after=[s for s in held if (s.kind, s.place) not in named],
                    others=_held(rest), silent=silent, safes=show_safes(show))

    def run(self, look: Look) -> Pushed:
        """Push the show, writing over what ``look`` found, fire every row to prove it and put
        the mix back."""
        mix = self._keep()
        self.back = False
        try:
            finished, off = self._write(look)
        except OscError:
            raise
        except Exception:
            with suppress(Exception):   # the first error is the one to tell
                self._put_back(mix)
            raise
        self._put_back(mix)
        return Pushed(finished, off, self.back)

    def _write(self, look: Look) -> tuple[bool, list[int]]:
        try:
            for key in (BASE, *self.night.bands):
                if self.slots(key):
                    self._store(key)
            self._list([slot.place for slot in look.after])
            return True, self._prove()
        except NotHeld as e:
            self.tell(Stopped(str(e)))
            return False, []

    def _put_back(self, mix: Scene) -> None:
        written = self._load(self.found, mix)
        if written is not None:
            self.back = True
            self.tell(PutBack(written))

    def _keep(self) -> Scene:
        mix = self.desk.pull(self.night.base.scene)
        retitle_scene(mix, "as found")
        refuse_unloadable(mix)
        folder = self.night.plan.pulls
        folder.mkdir(parents=True, exist_ok=True)
        path = pull_path(folder, FOUND)
        mix.save(str(path))
        self.found = path
        self.tell(Kept(path))
        return mix

    def _load(self, path: Path, scene: Scene) -> int | None:
        """Put ``scene`` onto the desk; the lines written, None when it does not hold it."""
        desk = self.desk
        with over_the_link():
            result = load_scene(scene, desk.ip, port=desk.port, timeout=desk.timeout,
                                sleep=desk.sleep)
        if result.interrupted:
            raise KeyboardInterrupt
        if result.error:
            raise OscError(result.error)
        if not result.ok:
            self.tell(NotLoaded(path, scene, result))
            return None
        return result.written

    def _store(self, key: str) -> None:
        source = self.night.base if key == BASE else self.night.bands[key].source
        written = self._load(source.path, source.scene)
        if written is None:
            raise NotHeld(f"the desk does not hold {source.path.name}")
        slots = self.slots(key)
        for slot in slots:
            if slot.kind == "scene":
                self.desk.save_scene(slot.place, source.scene)
            else:
                self.desk.save_snippet(slot.place, self.night.rows[slot.place].slice.header)
        self.tell(Stored(key, written, slots))

    def _list(self, emptied: Iterable[int]) -> None:
        cues, unused = dict(enumerate(self.night.cues)), {n: Cue("0") for n in emptied}
        self.desk.name_show(self.night.plan.show)
        self.desk.write_rows(cues | unused)
        self.tell(Listed(self.night.plan.show, len(cues), len(unused)))

    def _prove(self) -> list[int]:
        """Fire row 1, then each band's rows as they follow each other on the night; returns
        those that did not land."""
        night = self.night
        rows = [(row.number, row.name, row.slice.scene) for band in night.bands.values()
                for row in band.rows]
        state, off = Scene.parse(night.base.scene.dump()), []
        for number, name, slice_ in [(1, night.plan.base_name, None), *rows]:
            if slice_ is not None:
                apply_snippet(state, slice_)
            self.desk.fire(number)
            want, (state, missed) = state, landed(self.desk, state)
            self.tell(Fired(number, name, want, missed))
            off += [number] if missed else []
        return list(dict.fromkeys(off))
