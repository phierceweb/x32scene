"""What ``show-edit`` prints: each scene it changed, with what brings the lines to the desk.
Presentation only."""

from __future__ import annotations

import shlex
from pathlib import Path

from ._views_moves import fill, moves_by_strip
from ._views_night import _protect, blocking, carrying, leaves, pairs
from ._views_show_up import then
from .model import Scene
from .orchestrators._night_schema import BASE
from .orchestrators.show_change import Edited, Lands, Target
from .orchestrators.show_night import Night, counted
from .services.diff import Change
from .services.strip_moves import strip_moves

_LEAD = 9   # "made on", "wrote", and what follows them


def _told(scene: Scene, title: str, changes: list[Change], desk: Scene | None = None) -> list[str]:
    return [f"  {title}", *(f"  {line}" for line in moves_by_strip(strip_moves(scene, changes, desk), "was"))]


def _nowhere(t: Target, lands: Lands, night: Night) -> list[str]:
    it = "it" if len(lands.nowhere) == 1 else "them"
    title = f"in the file only: {counted(len(lands.nowhere), 'line')} no row of {t.key} carries"
    return [*_told(t.scene, title, lands.nowhere),
            *(f"  {line}" for line in carrying(lands.carrier, [t.key], it, protects=bool(night.plan.protect)))]


def _lands(t: Target, night: Night, base_too: bool) -> list[str]:
    """The changed lines of ``t`` by strip, under what brings them to the desk."""
    out, lands = [], t.lands
    for row, changes in lands.rows.items():
        out += _told(t.scene, f'row {row.number} "{row.name}" brings {len(changes)}', changes, lands.desk)
    if lands.base:
        out += _told(t.scene, f'row 1 "{night.plan.base_name}" brings {len(lands.base)}, with the whole desk',
                     lands.base, lands.desk)
    for row, changes in lands.others.items():
        out += _told(t.scene, f'row {row.number} "{row.name}" is cut from {row.band}\'s scene and brings its '
                              f"value: {counted(len(changes), 'line')}", changes)
    if lands.own:
        rest = "" if base_too else ", which --to base changes"
        out += _told(t.scene, f"the engineer's own, in no row by design: {counted(len(lands.own), 'line')}; "
                              f"the desk gets the base's{rest}", lands.own)
    return out + (_nowhere(t, lands, night) if lands.nowhere else [])


def _made(t: Target, path: Path | None, width: int, dry_run: bool) -> list[str]:
    """The file the change was made on, what was said of it, and the file it went into."""
    own = "" if t.source.pulled else ", the plan's own"
    made = [f"{t.source.path}{own if path is None else own + ';' * bool(own)}"]
    if own and path is not None:
        made += (f"{t.key} would be" if dry_run else f"from now on {t.key} is").split()
        made += "built from the file below".split()
    blank = " " * (width + _LEAD)
    out = [*fill(f"{t.key:<{width}}{'made on':<{_LEAD}}", made), *(f"{blank}{line}" for line in t.said)]
    if path is None:
        return [*out, f"{'':<{width}}unchanged: it had this already, so no file"]
    wrote = "would be" if dry_run else "wrote"
    return [*out, f"{'':<{width}}{wrote:<{_LEAD}}{path}   {counted(len(t.changes), 'line')}"]


def report(edited: Edited, files: dict[str, Path], plan: str, *, dry_run: bool,
           up: str | None = None) -> list[str]:
    """What the change did to each scene, ``files`` by key those written, and what is next, ``up`` the
    band whose mix has it already."""
    night, keys = edited.after, [t.key for t in edited.targets]
    width, out = max(map(len, keys)) + 3, []
    for t in edited.targets:
        out += [*_made(t, files.get(t.key), width, dry_run), *_lands(t, night, BASE in keys), ""]
    if edited.leaves:
        out += [*leaves(night), ""]
    old = blocking(edited.unsettled, "unsettled before this change, and still: ")
    out += [*old, ""] if old else []
    if not files:
        return [*out, "no file written: no scene changes" if up else "nothing written: no scene changes"]
    if dry_run:
        return [*out, "dry run: nothing written"]
    if up:
        changed = [t.key for t in edited.targets if t.changed]
        return [*out, *then(up, [key for key in changed if key != BASE], base=BASE in changed, plan=plan),
                *_after(night), f"and run show-go {shlex.quote(plan)} {up}: what its rows carry goes back to its "
                                "last save, the rest when row 1 is fired"]
    return [*out, *_next(shlex.quote(plan), night, settled=not old)]


def _after(night: Night) -> list[str]:
    return ["the files show-setup wrote before this are out of date",
            f"to take it back: move the files written above out of {night.plan.pulls}"]


def _next(plan: str, night: Night, *, settled: bool) -> list[str]:
    push, go = f"  x32scene show-push {plan}", f"  x32scene show-go {plan} BAND --reset"
    steps = ([f"{push:<{len(go)}}    PA and monitors off: the whole night into the desk's memory",
              f"{go}    then, for each band: row 1 and its rows"] if settled else
             ["  show-push stops until the above is settled; show-setup names each line"])
    return ["nothing is on the desk yet", *steps,
            "with no push, show-go brings a band what its own rows carry of it, and saves those rows",
            *_after(night)]


def refused(edited: Edited) -> list[str]:
    """What the change adds that stops ``show-setup``, in its words, and what was there before it."""
    night, out = edited.added, ["the change adds what stops show-setup:"]
    if night.protected:
        out += ["", *_protect(night)]
    if night.pairs:
        out += ["", *pairs(night)]
    if any(left.lines for left in night.left.values()):
        out += ["", *leaves(night)]
    old = blocking(edited.unsettled, "unsettled before the change: ")
    return [*out, *([""] + old if old else []), "", *blocking(night, "not written: ")]
