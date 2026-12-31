"""What the commands print that save or fire one band of the show a desk holds. Presentation only."""

from __future__ import annotations

import shlex
from fnmatch import fnmatchcase

from . import _views_waiting as _waiting
from ._views_moves import moves_by_strip
from ._views_night import and_list, blocking, carrying, leaves, pairs
from ._views_show_desk import LABEL, labelled, place, step_lines
from .model import Scene
from .orchestrators._looks import Nearer, Other
from .orchestrators._night_schema import BASE
from .orchestrators.show_band import Ahead, Dropped, Go, Gone, Resaved, Taken
from .orchestrators.show_desk import Kept
from .orchestrators.show_night import Night, counted
from .services.changeover import carrier
from .services.diff import Change
from .services.recall import untold
from .services.strip_moves import strip_moves


def _it(changes: list[Change]) -> str:
    return "it" if len(changes) == 1 else "them"


def other_show(other: Other) -> str:
    """Where the desk's show is not the plan's: "row 3 is "Walk on", not "Blue strip"."""
    slot = other.slot
    if other.name != slot.name:
        held = "empty" if other.name is None else f'"{other.name}"'
        return f'{place(slot)} is {held}, not "{slot.name}"'
    if slot.kind == "snippet":
        return f'{place(slot)} "{slot.name}" is saved with another filter'
    recalled = and_list([place(at) for at in other.recalls]) if other.recalls else "nothing"
    return f'{place(slot)} "{slot.name}" recalls {recalled}'


def safes(words: list[str]) -> list[str]:
    return labelled("safes", f"the desk keeps {and_list(words)} safe, which row 1 will not move".split(" "))


def nearer(near: Nearer, night: Night, key: str, plan: str) -> list[str]:
    """Why a save stops: the desk is not on the band it is asked to save, or not on all of it."""
    if near.row is not None:
        then = f", then {_rows([row.number for row in near.again])} again" if near.again else ""
        return [f'not saved: the desk looks like {key} with row {near.row.number} "{near.row.name}" never fired '
                f"({near.off} of {counted(near.lines, 'line')} off) more than {key} ({near.own} off)",
                f"fire row {near.row.number} at the desk{then}, over the mix it has, and save then;",
                "--anyway saves the desk as it is"]
    like = f'row 1 "{night.plan.base_name}"' if near.key == BASE else near.key
    return [f"not saved: the desk looks like {like} ({near.off} of {counted(near.lines, 'line')} off) "
            f"more than {key} ({near.own} off)",
            f"show-go {shlex.quote(plan)} {key} puts {key} on it first, over the mix it has;",
            "--anyway saves the desk as it is"]


def moving(changes: list[Change], pull: Scene) -> list[str]:
    """Why a save ends with no file: the desk moved under it."""
    return ["", *_moved_meanwhile(changes, pull),
            "No file was written. Leave the desk alone for a few seconds and run show-save again."]


def _moved_meanwhile(changes: list[Change], pull: Scene) -> list[str]:
    return [f"not finished: {counted(len(changes), 'line')} of what was saved moved meanwhile, so what "
            "the slots hold is not known:", *moves_by_strip(strip_moves(pull, changes), "at first")]


def cmd_step(step: Resaved | Dropped | Kept) -> None:
    if isinstance(step, Dropped):
        print("\n".join(_waiting.dropped(step)), flush=True)
    elif isinstance(step, Kept):
        print(f"{'kept':<{LABEL}}the desk as it is in {step.path}", flush=True)
    else:
        change = f"{counted(step.changed, 'line')} changed" if step.changed else "as it was"
        print(f"{f'row {step.row}':<{LABEL}}{step.name} saved, {change}", flush=True)


def left(taken_on: Scene, night: Night, lines: dict[tuple[str, ...], list[Change]],
         against: str = "base") -> list[str]:
    """What other bands' rows left on the desk; what the plan accepts, as a count."""
    out = []
    for by, changes in lines.items():
        who = " or ".join(by)
        accepted = [c for c in changes if any(fnmatchcase(c.path, p) for p in night.plan.accept)]
        if rest := [c for c in changes if c not in accepted]:
            out += [f"left by {who}, until row 1 is fired:",
                    *moves_by_strip(strip_moves(taken_on, rest), against)]
        if accepted:
            out.append(f"left by {who}, accepted: {counted(len(accepted), 'line')}")
    return out


_STILL = "  still on the desk, and in the file just kept"


def _band_rest(done: Taken, key: str) -> list[str]:
    night, rest, out = done.night, done.strays, []
    for row, changes in rest.rows.items():
        out += [f'not saved: row {row.number} "{row.name}" is {row.band}\'s',
                *moves_by_strip(strip_moves(done.pull, changes), f"row {row.number}"),
                _STILL]
    if changes := rest.moved:
        out += [f"not saved: {counted(len(changes), 'line')} none of {key}'s rows carries",
                *moves_by_strip(strip_moves(done.pull, changes), "base"),
                *carrying(carrier(done.pull, [c.path for c in changes], night.plan.protect, done.pull),
                          [key], _it(changes), protects=bool(night.plan.protect))]
    out += left(done.pull, night, rest.left)
    if changes := rest.own:
        out += [f"the engineer's own: {counted(len(changes), 'line')}, in no row by design",
                _STILL]
    return out


def _base_rest(done: Taken) -> list[str]:
    rest, out = done.strays, []
    if rest.moved:
        out += ["row 1 now brings back:", *moves_by_strip(strip_moves(done.pull, rest.moved), "before")]
    for by, changes in rest.left.items():
        out += [f"and what {' or '.join(by)}'s rows write, which is now the base for every band:",
                *moves_by_strip(strip_moves(done.pull, changes), "before")]
    if rest.left:
        out.append("  to take it back: move the file just kept out of its folder and run show-push")
    return out


def taken(done: Taken, key: str) -> list[str]:
    """After a save: what it did not take, what the bands now leave in each other, what is next."""
    night = done.night
    parts = [_base_rest(done) if key == BASE else _band_rest(done, key),
             pairs(night) if night.pairs else [], leaves(night) if done.leaves else []]
    proof = "a show-go with --reset" if key == BASE else f"the next show-go to {key}"
    parts.append([f"saved, not recalled: {proof} proves it",
                  "the files show-setup wrote before this save are out of date",
                  *blocking(night, "still to settle: ")])
    return [line for part in parts if part for line in ["", *part]]


def ahead(rows: list[Ahead], night: Night) -> list[str]:
    """Before a band's rows are fired: what the night has to settle, and what each will move."""
    out = blocking(night, "still to settle: ")
    for row in rows:
        own = "" if not row.own else ", the engineer's own" if row.own == row.lines else (
            f", {row.own:,} of them the engineer's own")
        moves = f"{counted(row.lines, 'line')} to move{own}" if row.lines else "nothing to move"
        out.append(f"{f'row {row.row}':<{LABEL}}{row.name}: {moves}")
    return out


def _rows(numbers: list[int]) -> str:
    return f"row{'s' * (len(numbers) > 1)} {and_list([str(n) for n in numbers])}"


def would_bring(go: Go) -> list[str]:
    """The end of a dry run: what a slot holds is not known until its row is fired."""
    more = ["a real run also writes, and saves in their slots, lines changed since those were saved"]
    return [*(more if go.may_bring() else []), "dry run: nothing fired"]


def firing(go: Go) -> str:
    return f"{'firing':<{LABEL}}{_rows([n for n, *_ in go.rows])}, then reading the desk back"


def so_far(go: Go) -> str:
    """What a ``show-go`` that ended early had done."""
    if not go.fired:
        return "nothing was fired"
    if go.wrote:
        saved = f"{_rows(go.saved)} {'were' if len(go.saved) > 1 else 'was'}" if go.saved else "no slot was"
        return (f"{_rows(go.fired)} {'were' if len(go.fired) > 1 else 'was'} fired, "
                f"{counted(len(go.wrote), 'line')} changed since written to the desk, and {saved} saved again: "
                "run show-go again")
    done, rest = _rows(go.fired), [n for n, *_ in go.rows][len(go.fired):]
    were = "were" if len(go.fired) > 1 else "was"
    if not rest:
        return f"{done} {were} fired, and whether {'they' if were == 'were' else 'it'} landed was not read"
    return (f"{done} {were} fired and {_rows(rest)} {'were' if len(rest) > 1 else 'was'} not: "
            "run show-go again")


def gone(done: Gone, night: Night, key: str, plan: str, *, safes: bool) -> list[str]:
    """After a band's rows were fired: whether each landed, and what else the desk holds."""
    rest, out = done.strays, [line for row in done.rows for line in step_lines(row)]
    if done.brought:
        out += _waiting.after_rows(done.brought, done.pull)
    if moved := untold(done.moved, done.brought.written.besides if done.brought else []):
        out += ["moved meanwhile, by a hand on the desk or by the desk itself:",
                *moves_by_strip(strip_moves(done.pull, moved), "before")]
    out += left(done.pull, night, rest.left)
    if rest.moved:
        out += [f"moved on the desk, in none of {key}'s rows:",
                *moves_by_strip(strip_moves(done.pull, rest.moved), "base")]
    if rest.own:
        out.append(f"the engineer's own: {counted(len(rest.own), 'line')}, in no row by design")
    out += [done.stopped] if done.stopped else _waiting.left(done.waiting, key, plan)
    if done.brought and (moved := done.brought.moved):
        bands = and_list(list(dict.fromkeys(row.band for row in done.brought.saved)))
        return [*out, *_moved_meanwhile(moved, done.pull),
                f"Put them right at the desk and run show-save for {bands}."]
    if done.off:
        first = "clear the desk's safes and " if safes and 1 in done.off else ""
        return [*out, f"{_rows(done.off)} did not land: {first}run show-go again"]
    if done.moved:
        return [*out, f"{key}'s rows landed, and {counted(len(done.moved), 'line')} they do not write moved"]
    return [*out, f"{key} is on the desk: every row landed"]
