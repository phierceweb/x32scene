"""The newest kept run put back: each line it wrote, as the desk held it before."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import takewhile
from pathlib import Path

from ..model import Line, Scene
from ..services import osc
from ..services.careful import Careful, careful
from ..services.desk_show import over_the_link
from ..services.diff import Change
from ..services.load import LoadResult, holds, load_scene
from ..services.osc_pull import scene_of
from ..services.recall import apply_snippet
from ..services.snippets import field_of
from ..services.undo_runs import Run, runs
from .live import NAME, Link, changed, read_desk, unmoved


@dataclass(frozen=True)
class Newest:
    run: Run | None        # the newest that kept its lines
    after: list[Run]       # newer ones that did not, newest first
    left: int              # runs with lines before ``run``, up to one that kept none


def newest(root: Path, ip: str) -> Newest:
    kept = runs(root, ip)
    at = next((n for n, run in enumerate(kept) if run.lines), len(kept))
    return Newest(kept[at] if at < len(kept) else None, kept[:at],
                  sum(1 for _ in takewhile(lambda run: run.lines, kept[at + 1:])))


@dataclass(frozen=True)
class Touched:
    """A line the desk holds neither as the run wrote it nor as it was before."""

    path: str
    kept: str
    written: str
    now: str


@dataclass(frozen=True)
class PutBack:
    """What undoing ``run`` would do to the desk as it is."""

    run: Run
    before: Scene          # the run's lines, as they were
    desk: Scene
    result: Scene          # the desk with them back
    writes: list[Change]   # the desk's line, then the kept one
    touched: list[Touched]
    careful: list[Careful]


@dataclass
class Undone:
    result: LoadResult
    not_held: list[Change] = field(default_factory=list)   # the kept line, then the desk's
    besides: list[Change] = field(default_factory=list)
    error: str | None = None
    interrupted: bool = False

    @property
    def ok(self) -> bool:
        return not (self.not_held or self.error or self.interrupted)


def look(run: Run, link: Link) -> PutBack:
    """Read the desk against ``run``. Writes nothing; raises OscError when a line is not answered."""
    before, after = run.scenes()
    desk = read_desk(link, (ln.path for ln in after.lines if ln.path.startswith("/")))
    writes, touched = [], []
    for ln in before.lines:
        if not ln.path.startswith("/") or holds(now := desk.get(ln.path), ln):
            continue
        writes.append(Change(ln.path, now.raw, ln.raw))
        if not holds(now, wrote := after.get(ln.path)):
            touched.append(Touched(ln.path, ln.raw, wrote.raw, now.raw))
    whole = Scene.parse("".join(f"{ln.raw}\n" for ln in desk.lines
                                if not (ln.path.startswith("/") and field_of(ln.path))))
    back = Scene.parse(whole.dump())
    apply_snippet(back, Scene([Line.parse(c.after) for c in writes]))
    return PutBack(run, before, whole, back, writes, touched, careful(whole, back))


def put_back(plan: PutBack, link: Link) -> Undone:
    """Write the lines and read the desk again; the run is marked undone once the desk holds every
    one. Raises as ``live.write_edit`` does."""
    result = LoadResult()
    if plan.writes:
        with over_the_link():
            result = load_scene(scene_of(NAME, (Line.parse(c.after) for c in plan.writes)), link.ip,
                                port=link.port, timeout=link.timeout, first_write=unmoved(plan.writes, link))
    if result.error and not result.passes:
        raise osc.OscError(result.error)
    out = Undone(result, error=result.error, interrupted=result.interrupted)
    if result.error or result.interrupted:
        return out
    lines = [ln for ln in plan.before.lines if ln.path.startswith("/")]
    try:
        now = read_desk(link, (ln.path for ln in lines))
    except osc.OscError as e:
        out.error = str(e)
        return out
    except KeyboardInterrupt:
        out.interrupted = True
        return out
    out.not_held = [Change(ln.path, ln.raw, got.raw) for ln in lines
                    if not holds(got := now.get(ln.path), ln)]
    wrote = {(field_of(ln.path) or (ln.path,))[0] for ln in lines}
    out.besides = [c for c in changed(plan.result, now) if c.path not in wrote]
    if not out.not_held:
        plan.run.mark_undone()
    return out
