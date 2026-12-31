"""What ``show-edit --up`` prints of the desk. Presentation only."""

from __future__ import annotations

import shlex

from ._views_live import as_held, edit_moves, edit_stops
from .orchestrators._looks import Nearer
from .orchestrators._night_schema import BASE
from .orchestrators.live import Edit, Written
from .orchestrators.show_night import Night, counted

IN_PART = "the desk may hold part of the change and no file was written: run the same command again to finish"


def not_up(near: Nearer, night: Night, key: str, plan: str) -> list[str]:
    like = f'row 1 "{night.plan.base_name}"' if near.key == BASE else near.key
    return [f"nothing written: the desk looks like {like} ({near.off} of {counted(near.lines, 'line')} off) "
            f"more than {key} ({near.own} off)",
            f"name the band that is up, or put {key} on the desk with show-go {shlex.quote(plan)} {key};",
            "--anyway makes the change on the desk as it is"]


def on_the_desk(edit: Edit, key: str, *, careful: bool, dry_run: bool) -> list[str]:
    head = f"on the desk, with {key} up:"
    if not edit.changes:
        return [head, *edit.said, "it holds this already", ""]
    out, stops = [head, *edit_moves(edit)], edit_stops(edit, careful=careful)
    if dry_run:
        return [*out, *stops, ""]
    return [*out, *stops, "nothing written, on the desk or in a file"] if stops else out


def written(edit: Edit, done: Written) -> list[str]:
    told = as_held(edit.after, done)
    if done.ok:
        return [f"written: {counted(len(done.paths), 'line')}, each read back", *told, ""]
    return [*told, "no file was written: run the same command again to finish"]


def then(key: str, bands: list[str], *, base: bool, plan: str) -> list[str]:
    """Who gets the change when, once it is on the mix of ``key`` and in the files of ``bands``."""
    plan, out = shlex.quote(plan), [f"{key}'s mix has the change; its slots get what they carry of it at its next "
                                    "show-save or show-go"]
    if others := [band for band in bands if band != key]:
        out += [f"  x32scene show-go {plan} {band}    brings {band} what its rows carry of it" for band in others]
    if base:
        out += ["row 1 gets it at the next show-push"]
    return out
