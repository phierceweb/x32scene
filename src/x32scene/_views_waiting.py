"""What the show commands print of lines waiting: changed in a band's newest scene, and not yet on the
desk. Presentation only."""

from __future__ import annotations

import shlex

from ._views_live import as_held
from ._views_moves import moves_by_strip
from ._views_show_desk import LABEL
from .model import Scene
from .orchestrators.live import Written
from .orchestrators.show_band import Brought, Dropped
from .orchestrators.show_night import counted
from .services.changeover import Row
from .services.diff import Change
from .services.strip_moves import strip_moves


def _lines(changes: list[Change]) -> str:
    return counted(len(changes), "line")


def _them(changes: list[Change]) -> str:
    return "it" if len(changes) == 1 else "them"


def _values(scene: Scene, changes: list[Change], against: str, held: Scene | None = None,
            patched: Scene | None = None) -> list[str]:
    return moves_by_strip(strip_moves(scene, changes, held=held, patched=patched), against)


def stop(changes: list[Change], rest: Dropped, scene: Scene, desk: Scene, key: str, plan: str) -> list[str]:
    """Why a save stops: it would take ``changes`` out of ``key``'s files. ``rest``, which is of the desk
    once it has them, it drops all the same."""
    return [f"not saved: {_lines(changes)} changed in {key}'s newest scene, and the desk does not have {_them(changes)}:",
            *_values(scene, changes, "desk", desk, rest.desk),
            f"show-save {shlex.quote(plan)} {key} --bring puts {_them(changes)} on the desk, heard at once, and saves;",
            f"--anyway saves the desk as it is, without {_them(changes)}",
            *(dropped(rest, lead="either way the save drops") if rest.lines else [])]


def dropped(rest: Dropped, lead: str = "this save drops") -> list[str]:
    return [f"{lead} {_lines(rest.lines)} changed in {rest.key}'s newest scene, which the desk does not have:",
            *_values(rest.scene, rest.lines, "desk", rest.desk)]


def put(changes: list[Change], scene: Scene, desk: Scene, done: Written) -> list[str]:
    """After lines waiting were written to ``desk``, before a save."""
    if done.ok:
        head = f"{'brought':<{LABEL}}{_lines(changes)} to the desk, each read back"
        return [head, *_values(scene, changes, "was", desk, done.now), *as_held(done.now, done)]
    return [*as_held(done.now, done), "not saved: the desk does not hold what was brought to it"]


def _saved(row: Row) -> str:
    return f"{f'row {row.number}':<{LABEL}}{row.name} saved again"


def after_rows(brought: Brought, scene: Scene) -> list[str]:
    """What ``show-go`` did with lines its rows left short."""
    changes, done = brought.lines, brought.written
    since = f"{_lines(changes)} changed since {'its row was' if len(changes) == 1 else 'their rows were'} saved"
    if not done.ok:
        return [f"{since}, written to the desk and not all held; no slot was saved:", *as_held(done.now, done)]
    out = [f"{'brought':<{LABEL}}{since}, read back:",
           *_values(scene, changes, "was"), *as_held(done.now, done), *map(_saved, brought.saved)]
    for row in brought.unsaved:
        out += [f"{f'row {row.number}':<{LABEL}}{row.name} not saved again: the desk holds part of it otherwise, "
                "by a later row or a source no row carries", f"{'':<{LABEL}}each show-go brings its lines, until a show-push"]
    return out


def left(count: int, key: str, plan: str) -> list[str]:
    """That some of what did not land is waiting, when not all of it is."""
    if not count:
        return []
    are, them = ("is", "it") if count == 1 else ("are", "them")
    return [f"{counted(count, 'line')} changed in {key}'s newest scene {are} not on the desk: "
            f"show-save {shlex.quote(plan)} {key} --bring writes {them}"]
