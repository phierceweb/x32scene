"""A night of several bands on one desk, from one show plan (``docs/show-plan.md``): the scene
behind each band, the rows cut from it, what each band leaves in the others, and the show's
files. Nothing is written here."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from ..model import Scene, read_file
from ..services import changeover as C
from ..services import validate
from ..services.diff import Change
from ..services.load import refuse_unloadable
from ..services.show import Cue, build_show
from ..services.transforms import retitle_scene
from ._night_schema import BASE, ShowPlan, parse_plan

_PULL = re.compile(r"(.+) (\d{4}-\d\d-\d\d \d{6})( edit)?\.scn")
_STAMP = "%Y-%m-%d %H%M%S"


@dataclass(frozen=True)
class Source:
    """The whole-console scene behind a band, or behind row 1."""

    path: Path
    pulled: bool   # the newest of the plan's pulls, not the file the plan names
    scene: Scene


@dataclass(frozen=True)
class Band:
    source: Source
    rows: list[C.Row]          # in firing order
    reference: Scene           # the desk once row 1 and they are fired
    not_carried: list[Change]  # the reference's line, then its own scene's
    carrier: C.Carrier         # what would carry those


@dataclass(frozen=True)
class Left:
    """What one band leaves in another until row 1 is fired."""

    lines: dict[str, C.Row]      # nobody has accepted these
    accepted: dict[str, C.Row]
    carrier: C.Carrier           # what would carry ``lines``, cut from the other's scene


@dataclass(frozen=True)
class Night:
    plan: ShowPlan
    base: Source
    rows: list[C.Row]                         # in the desk's order, from row 2
    bands: dict[str, Band]
    left: dict[tuple[str, str], Left]         # (the band that leaves, the band it leaves in)
    protected: list[tuple[C.Row, list[str]]]  # the rows that carry a line the plan protects
    pairs: list[C.SplitPair]
    linker: str = "the base"                  # whose links ``pairs`` is judged on

    @property
    def blocking(self) -> list[str]:
        """What stops a build, a clause each."""
        out = []
        for band in self.bands:
            into = sum(1 for (by, _), left in self.left.items() if by == band and left.lines)
            if into:
                out.append(f"{band} leaves lines in {counted(into, 'band')} that nobody has "
                           "accepted")
        for row, both in dict.fromkeys((pair.row, pair.both) for pair in self.pairs):
            what = (f"writes the two sides of a pair {self.linker} links unequal" if both
                    else f"splits a pair {self.linker} links")
            out.append(f'row {row.number} "{row.name}" {what}')
        for row, lines in self.protected:
            out.append(f'row {row.number} "{row.name}" carries '
                       f"{counted(len(lines), 'protected line')}")
        return out

    @property
    def cues(self) -> list[Cue]:
        """The cue list: row 1 recalls scene slot 0, each later row the next snippet slot."""
        return [Cue("1", self.plan.base_name, scene=0),
                *(Cue(str(row.number), row.name, snippet=slot) for slot, row in enumerate(self.rows))]

    def files(self) -> dict[str, str]:
        """{file name: text}: the show, and each band's reference as a scene ``load`` takes."""
        show = build_show(self.plan.show, [(str(self.base.path), self.base.scene.dump())],
                          [(row.name, row.slice.scene.dump()) for row in self.rows], self.cues)
        return show | {f"{key}.state.scn": band.reference.dump()
                       for key, band in self.bands.items()}


def counted(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _pulled(name: str, key: str) -> datetime | None:
    """When the file ``name`` says ``key`` was pulled; None when it is no pull of it."""
    m = _PULL.fullmatch(name)
    if m is None or m[1] != key:
        return None
    try:
        return datetime.strptime(m[2], _STAMP)
    except ValueError:
        return None   # a day or an hour there is not


def _pulls(folder: Path | None, key: str) -> list[tuple[datetime, Path]]:
    """Each ``<key> <YYYY-MM-DD HHMMSS>.scn`` in ``folder``, and each with `` edit`` before the
    ``.scn``, newest first by the stamp in its name."""
    if folder is None or not folder.exists():
        return []
    return sorted(((at, path) for path in folder.iterdir()
                   if (at := _pulled(path.name, key)) is not None), reverse=True)


def _newest_pull(folder: Path | None, key: str) -> tuple[datetime, Path] | None:
    return next(iter(_pulls(folder, key)), None)


def edited(path: Path) -> bool:
    """Whether the name of a band's file says that ``show-edit`` made it."""
    m = _PULL.fullmatch(path.name)
    return m is not None and m[3] is not None


def pull_path(folder: Path, key: str, *, edit: bool = False) -> Path:
    """Where a scene of ``key`` pulled now, or made by an ``edit``, goes in ``folder``: stamped now, or
    a second after the newest there, since the newest stamp is the one a night is built from."""
    at, newest = datetime.now(), _newest_pull(folder, key)
    if newest:
        at = max(at, newest[0] + timedelta(seconds=1))
    return folder / f"{key} {at:{_STAMP}}{' edit' if edit else ''}.scn"


def source(night: Night, key: str) -> Source:
    """What is behind band ``key``, or the base."""
    return night.base if key == BASE else night.bands[key].source


def earlier(night: Night, key: str) -> list[Path]:
    """The files that were behind band ``key``, or the base, before the one that is, newest first:
    older ones of the plan's ``pulls``, then the scene the plan names."""
    files = [path for _, path in _pulls(night.plan.pulls, key)]
    now, named = source(night, key).path, night.plan.base if key == BASE else night.plan.bands[key].scene
    return [*files[files.index(now) + 1:], named] if now in files else []


def _source(plan: ShowPlan, key: str, scene: Path) -> Source:
    pull = _newest_pull(plan.pulls, key)
    path = pull[1] if pull else scene
    text = read_file(str(path))
    try:
        source = Scene.parse(text)
        if found := validate.findings(source, "scn"):
            raise ValueError(found[0].message)
        refuse_unloadable(source)
    except ValueError as e:
        raise ValueError(f"{key}'s scene {path}: {e}") from e
    return Source(path, pull is not None, source)


def _band(base: Source, source: Source, rows: list[C.Row], key: str, plan: ShowPlan) -> Band:
    state = C.reference(base.scene, rows)
    retitle_scene(state, key)
    missed = C.not_carried(source.scene, state)
    return Band(source, rows, state, missed,
                C.carrier(source.scene, [c.path for c in missed], plan.protect, base.scene))


def build_night(plan: dict) -> Night:
    """The night ``plan``, a show plan as ``load_plan`` reads it, describes. Raises ValueError
    for a plan that is not one, a scene that is not a whole console's, or a cue that cannot
    be cut from its band's scene; what a clean plan still has to settle is in
    ``Night.blocking``."""
    return build(parse_plan(plan))


def build(spec: ShowPlan) -> Night:
    """``build_night`` for a plan already read: the newest pulls are looked for again."""
    base = _source(spec, BASE, spec.base)
    retitle_scene(base.scene, spec.base_name)
    sources = {key: _source(spec, key, band.scene) for key, band in spec.bands.items()}
    rows = [C.cut(base.scene, sources[cue.source].scene, number=n, band=cue.source,
                  header=cue.header)
            for n, cue in enumerate(spec.cues, start=2)]
    by_name = {row.name: row for row in rows}
    bands = {key: _band(base, sources[key], [by_name[name] for name in band.recall], key, spec)
             for key, band in spec.bands.items()}
    left = {}
    for by, one in bands.items():
        for into, other in bands.items():
            if by != into:
                got = C.leaves(base.scene, one.rows, other.rows, accept=spec.accept)
                left[by, into] = Left(got.lines, got.accepted, C.carrier(
                    other.source.scene, got.lines, spec.protect, base.scene))
    own = {key: set(C.protected(source.scene, spec.protect, C.writes(rows)))
           for key, source in sources.items()}
    held = [(row, [path for path in row.lines if path in own[row.band]]) for row in rows]
    night = Night(spec, base, rows, bands, left,
                  [(row, lines) for row, lines in held if lines], [])
    return replace(night, pairs=_split_pairs(night, base.scene))


def _split_pairs(night: Night, links: Scene) -> list[C.SplitPair]:
    return [pair for row in night.rows
            for pair in C.split_pairs(links, night.bands[row.band].source.scene, row)]


def on_the_desk(night: Night, pull: Scene) -> Night:
    """``night`` with its pairs judged on the links of ``pull``, the desk's, not the base's."""
    return replace(night, pairs=_split_pairs(night, pull), linker="the desk")
