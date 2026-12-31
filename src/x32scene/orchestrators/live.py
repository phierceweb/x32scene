"""An edit made on the running desk: the desk read, the edit made on that copy, the lines that
differ written, and the desk read again."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from ..model import Line, Scene
from ..services import osc
from ..services.careful import Careful, careful
from ..services.desk_show import over_the_link
from ..services.diff import Change
from ..services.load import LoadResult, holds, load_scene
from ..services.osc_pull import blank_scene, pull_all, pull_scene_like, pull_whole_scene, scene_of

NAME = "desk"
SAFE_MAIN = "/-prefs/safe_masterlevels"
_MAIN_FADERS = ("/main/st/mix", "/main/m/mix")


@dataclass(frozen=True)
class Link:
    """The desk, and how it is asked."""

    ip: str
    port: int = osc.X32_PORT
    timeout: float = 0.5


@dataclass(frozen=True)
class Edit:
    """What an edit changes of the desk as it was read."""

    before: Scene
    after: Scene
    said: list[str]
    changes: list[Change]      # in the desk's order
    careful: list[Careful]
    ignored: list[str]         # main faders the desk would not move, Safe Main Levels being on


@dataclass
class Written:
    """What the desk held once ``Edit.changes`` were written. ``now`` is None when it did not
    answer again."""

    result: LoadResult
    now: Scene | None = None
    not_held: list[Change] = field(default_factory=list)     # as written, then the desk's
    rounded: list[Change] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)
    besides: list[Change] = field(default_factory=list)      # not written, and not as it was
    error: str | None = None
    interrupted: bool = False

    @property
    def ok(self) -> bool:
        return not (self.not_held or self.unanswered or self.error or self.interrupted)

    @property
    def paths(self) -> list[str]:
        """Those that went out, each once."""
        return list(dict.fromkeys(p for sent in self.result.passes for p in sent))


class Moved(ValueError):
    """A line to be written is not as it was read. Nothing was written."""


def unmoved(changes: list[Change], link: Link, first_write: Callable[[list[Change]], object] | None = None
            ) -> Callable[[list[Change]], None]:
    """``first_write`` for ``load_scene``, raising Moved instead when the desk no longer has one of
    ``changes`` as it was read, and OscError when it does not answer for one, asked twice over."""
    read, begun = {c.path: Line.parse(c.before).args for c in changes}, False

    def ask(paths: list[str]) -> list[str]:
        return pull_all(link.ip, [path.lstrip("/") for path in paths], port=link.port, timeout=link.timeout)

    def check(lines: list[Change]) -> None:
        nonlocal begun
        if silent := [c.path for c in lines if not c.before]:
            ask(silent)
            lines = [Change(c.path, held, c.after)   # all at once: a hand can have moved another meanwhile
                     for c, held in zip(lines, ask([c.path for c in lines]), strict=True)]
        moved = [c.path for c in lines if Line.parse(c.before).args != read[c.path]]
        if moved and not begun:   # later, what this wrote can have moved one
            raise Moved(f"the desk moved after it was read: {', '.join(moved)}; nothing was written: run it again")
        begun = True
        if first_write:
            first_write(lines)
    return check


def changed(before: Scene, after: Scene) -> list[Change]:
    """The lines of ``after`` whose values are not ``before``'s, in its order."""
    return [Change(ln.path, was.raw, ln.raw) for ln in after.lines
            if (was := before.get(ln.path)) is not None and was.args != ln.args
            and ln.path.startswith("/")]


@over_the_link()
def read_desk(link: Link, more: Iterable[str] = ()) -> Scene:
    """Every line of the desk, and those of ``more`` a scene does not hold, or OscError."""
    like = blank_scene(NAME)
    extra = [Line(path, path, []) for path in dict.fromkeys(more) if like.get(path) is None]
    return pull_whole_scene(Scene(like.lines + extra), link.ip, port=link.port, timeout=link.timeout)


def edit_desk(link: Link, step: Callable[[Scene], list[str]]) -> Edit:
    """``step`` made on a copy of the desk, which gives what to tell of it. Writes nothing.
    Raises OscError when the desk does not answer every line, and what ``step`` raises."""
    return edit_of(read_desk(link), step, link)


def edit_of(before: Scene, step: Callable[[Scene], list[str]], link: Link) -> Edit:
    """``edit_desk`` for a desk just read, as ``before``."""
    after = Scene.parse(before.dump())
    said = step(after)
    changes = changed(before, after)
    faders = [c.path for c in changes if c.path in _MAIN_FADERS
              and Line.parse(c.before).args[1:2] != Line.parse(c.after).args[1:2]]
    if faders:
        with over_the_link():
            (raw,) = pull_all(link.ip, [SAFE_MAIN.lstrip("/")], port=link.port, timeout=link.timeout)
        faders = faders if Line.parse(raw).args == ["ON"] else []
    return Edit(before, after, said, changes, careful(before, after), faders)


def write_edit(edit: Edit, link: Link, *, passes: int = 3,
               first_write: Callable[[list[Change]], object] | None = None) -> Written:
    """Write ``edit``'s lines until the desk holds them, then read the whole desk. Raises OscError
    when the desk does not answer before the first write, and Moved when it is not as ``edit`` read
    it; after the first write, the result says so."""
    want = {c.path: Line.parse(c.after) for c in edit.changes}
    with over_the_link():
        result = load_scene(scene_of(NAME, want.values()), link.ip, port=link.port,
                            timeout=link.timeout, passes=passes,
                            first_write=unmoved(edit.changes, link, first_write))
    if result.error and not result.passes:
        raise osc.OscError(result.error)
    out = Written(result, error=result.error, interrupted=result.interrupted)
    if result.error or result.interrupted:
        return out
    try:
        with over_the_link():
            now, silent = pull_scene_like(edit.after, link.ip, port=link.port, timeout=link.timeout)
    except osc.OscError as e:
        out.error = str(e)
        return out
    except KeyboardInterrupt:
        out.interrupted = True
        return out
    out.now, out.unanswered = now, [f"/{path}" for path in silent]
    for path, ln in want.items():
        got = now.get(path)
        if got is not None and got.args != ln.args:
            (out.rounded if holds(got, ln) else out.not_held).append(Change(path, ln.raw, got.raw))
    out.besides = [c for c in changed(edit.after, now) if c.path not in want]
    return out
