"""One change made in the scenes behind a night (``docs/show-plan.md``): the night built again from
them, and where each changed line lands. Writes nothing but a temporary folder of its own."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..model import Scene
from ..services import changeover as C
from ..services.diff import Change, diff
from ..services.recall import written_lines
from ..services.strip_moves import told_alike
from ._night_schema import BASE
from .show_night import Left, Night, Source, build

# a key and the scene behind it, a copy to edit, as (the scene changed, what to tell of it)
Step = Callable[[str, Source], tuple[Scene, list[str]]]


@dataclass(frozen=True)
class Lands:
    """What brings each changed line of a scene to the desk, by whether what is told of it is so on
    the desk its band's rows leave; each change is the old line, then the new."""

    rows: dict[C.Row, list[Change]] = field(default_factory=dict)     # these of the band's rows
    base: list[Change] = field(default_factory=list)                  # row 1 alone
    others: dict[C.Row, list[Change]] = field(default_factory=dict)   # no: these, cut from another band, write it
    own: list[Change] = field(default_factory=list)                   # no: a protect entry selects it
    nowhere: list[Change] = field(default_factory=list)               # no: no row of the band writes it
    carrier: C.Carrier | None = None                                  # what would carry ``nowhere``
    desk: Scene | None = None                                         # what the rows of a band leave


@dataclass(frozen=True)
class Target:
    """The scene behind a band, or row 1, that was asked to change."""

    key: str
    source: Source         # what the change was made on
    scene: Scene
    said: list[str]
    changed: bool          # a line is not as it was
    changes: list[Change]  # in the form a snippet writes them, as ``Lands`` sorts them
    lands: Lands


@dataclass(frozen=True)
class Edited:
    before: Night
    after: Night      # its changed scenes' files are gone
    targets: list[Target]
    added: Night      # ``after`` with only what the change adds that stops a build,
    unsettled: Night  # and with only what was in the way before it
    leaves: bool      # what a band leaves in another is not what it was


def keys(night: Night) -> list[str]:
    return [BASE, *night.bands]


def source(night: Night, key: str) -> Source:
    return night.base if key == BASE else night.bands[key].source


def change(before: Night, targets: Iterable[str], step: Step) -> Edited:
    """``step`` made on the scene of each of ``targets``, keys of ``before``. Raises what ``step``
    does, and ValueError when no night can be built of the scenes it leaves."""
    made = {}
    for key in targets:
        src = source(before, key)
        made[key] = step(key, replace(src, scene=Scene.load(str(src.path))))
    new = {key: scene for key, (scene, _) in made.items() if _moved(source(before, key).scene, scene)}
    after = _rebuilt(before, new)
    added, unsettled = _split(before, after)
    return Edited(before, after, [_target(before, after, key, *got, key in new) for key, got in made.items()],
                  added, unsettled, _leaving(before) != _leaving(after))


def _moved(was: Scene, now: Scene) -> bool:
    """Whether a line other than the header, which a build retitles, holds other values."""
    return any(change.path.startswith("/") for change in diff(was, now))


def _rebuilt(night: Night, scenes: dict[str, Scene]) -> Night:
    """``night`` as the next show command builds it once ``scenes`` are its keys' newest pulls."""
    at = {key: source(night, key).path for key in keys(night)}
    with tempfile.TemporaryDirectory(prefix="x32scene-") as folder:
        new = {key: Path(folder) / f"{key}.scn" for key in scenes}
        for key, scene in scenes.items():
            scene.save(str(new[key]))
        now = at | new
        plan = replace(night.plan, base=now[BASE], pulls=None, bands={
            key: replace(band, scene=now[key]) for key, band in night.plan.bands.items()})
        try:
            built = build(plan)
        except ValueError as e:
            said = str(e)
            for key, path in new.items():
                said = said.replace(str(path), str(at[key]))
            raise ValueError(f"with the change made, {said}") from e
    return replace(built, plan=night.plan)


def _target(before: Night, after: Night, key: str, scene: Scene, said: list[str], changed: bool) -> Target:
    src = source(before, key)
    was, now = written_lines(src.scene), written_lines(scene)
    changes = [Change(path, was[path].raw if path in was else None, now[path].raw if path in now else None)
               for path in dict.fromkeys([*was, *now])
               if path not in was or path not in now or was[path].args != now[path].args]
    lands = Lands(base=changes) if key == BASE else _lands(after, key, scene, changes)
    return Target(key, src, scene, said, changed, changes, lands)


def _lands(night: Night, key: str, scene: Scene, changes: list[Change]) -> Lands:
    band, plan = night.bands[key], night.plan
    held, by = written_lines(band.reference), C.writes(band.rows)
    own = set(C.protected(scene, plan.protect, [c.path for c in changes]))
    out = Lands(desk=band.reference)
    for c in changes:
        row, path = by.get(c.path), c.path
        if path in held and told_alike(c, scene, band.reference, held[path]):
            (out.base if row is None else out.rows.setdefault(row, [])).append(c)
        elif row is not None:
            out.others.setdefault(row, []).append(c)
        else:
            (out.own if path in own else out.nowhere).append(c)
    if out.nowhere:
        return replace(out, carrier=C.carrier(scene, [c.path for c in out.nowhere], plan.protect,
                                              night.base.scene))
    return out


def _leaving(night: Night) -> dict:
    return {pair: (left.lines.keys(), left.accepted.keys()) for pair, left in night.left.items()}


def _split(before: Night, after: Night) -> tuple[Night, Night]:
    """``after`` with only what is in its way and was not in ``before``'s, and with only the rest."""
    left = {pair: set(was.lines) for pair, was in before.left.items()}
    pairs = {(p.row.number, p.strip) for p in before.pairs}
    held = {(row.number, path) for row, lines in before.protected for path in lines}

    def of(new: bool) -> Night:
        kept = {}
        for (by, into), now in after.left.items():
            lines = {path: row for path, row in now.lines.items() if (path not in left[by, into]) is new}
            kept[by, into] = Left(lines, {}, C.carrier(
                after.bands[into].source.scene, lines, after.plan.protect, after.base.scene))
        lines = [(row, [path for path in paths if ((row.number, path) not in held) is new])
                 for row, paths in after.protected]
        return replace(after, left=kept, protected=[(row, paths) for row, paths in lines if paths],
                       pairs=[p for p in after.pairs if ((p.row.number, p.strip) not in pairs) is new])
    return of(True), of(False)
