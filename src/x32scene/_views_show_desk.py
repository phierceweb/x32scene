"""What the commands print that write and fire the show a desk holds. Presentation only."""

from __future__ import annotations

import shlex
import sys
from collections.abc import Iterable
from pathlib import Path

from ._views_desk import cmd_load
from ._views_moves import comma, fill, moves_by_strip
from ._views_night import and_list
from .orchestrators._night_schema import BASE
from .orchestrators.show_desk import (
    Fired, Kept, Listed, Look, NotLoaded, Push, Pushed, PutBack, Slot, Step, Stopped, Stored,
)
from .orchestrators.show_night import counted
from .services.strip_moves import strip_moves

LABEL = 10
_KINDS = {"scene": "scene", "snippet": "snippet", "cue": "row"}
CAUTION = "the whole mix moves until it is put back, mutes and +48V too: keep the PA and the monitors off"


def labelled(label: str, words: Iterable[str]) -> list[str]:
    return fill(f"{label:<{LABEL - 1}} ", words)


def _lines(n: int) -> str:
    return f"({n:,} line{'s' * (n != 1)})"


def place(slot: Slot) -> str:
    """As the desk counts it: "row 3", "snippet 0"."""
    return f"{_KINDS[slot.kind]} {slot.place + (slot.kind == 'cue')}"


def named(slots: list[Slot]) -> list[str]:
    """``slots``, which are of one kind, as words a line may break between."""
    words = [f"{s.place + (s.kind == 'cue')} " + (f'"{s.name}"' if s.name else "(no name)")
             for s in slots]
    return comma([f"{_KINDS[slots[0].kind]}{'s' * (len(slots) > 1)} {words[0]}", *words[1:]])


def _by_kind(slots: list[Slot]) -> list[list[str]]:
    kinds = dict.fromkeys(s.kind for s in slots)
    return [named([s for s in slots if s.kind == kind]) for kind in kinds]


def _phrases(groups: list[list[str]]) -> list[str]:
    """Each group's words, a semicolon between the groups."""
    return [word + (";" if i == len(group) - 1 and group is not groups[-1] else "")
            for group in groups for i, word in enumerate(group)]


def in_the_way(look: Look) -> list[str]:
    """Why a push does not go on."""
    if look.safes:
        return fill("", (f"not pushed: the desk keeps {and_list(look.safes)} safe, which a scene recall "
                         "skips, so row 1 cannot be proven. Clear them on its Scenes screen "
                         "(Parameter Safe and Channel Safe) and push again.").split())
    out = ["not pushed: the desk holds something else where this show goes"]
    out += [f'  show "{look.show}"'] if look.show else []
    for words in _by_kind(look.over):
        out += fill("  ", words)
    if look.after:
        out += fill("  ", [*named(look.after)[:-1], named(look.after)[-1] + ",",
                           "after this show's last"])
    return [*out, "What a slot holds cannot be read over the network, so nothing here can bring it back.",
            "show-push --replace writes this show over it."]


def replaced(look: Look) -> list[str]:
    """What a push writes over, empties and keeps of another show."""
    over = [[f'show "{look.show}"']] * bool(look.show) + _by_kind(look.over)
    kept = _by_kind(look.others)
    if look.silent:
        kept.append([f"{counted(look.silent, 'slot')} the desk did not answer for"])
    return [line for label, groups in (("replaces", over), ("empties", _by_kind(look.after)),
                                       ("keeps", kept)) if groups
            for line in labelled(label, _phrases(groups))]


def would(push: Push, look: Look) -> list[str]:
    """A push's steps, for a dry run."""
    night, plan = push.night, push.night.plan
    fired = ["1", *(str(row.number) for band in night.bands.values() for row in band.rows)]
    rows = f"write rows 1 to {len(night.cues)}"
    titled = (f'name the show "{plan.show}", {rows} and empty {len(look.after)}' if look.after
             else f'name the show "{plan.show}" and {rows}')
    sources = {BASE: night.base} | {key: band.source for key, band in night.bands.items()}
    steps = [[f"keep the mix as it is in {plan.pulls}"],
             *([f"load {source.path.name} and save", *named(slots)]
               for key, source in sources.items() if (slots := push.slots(key))),
             [titled], ["fire rows", *comma(fired), "and read the desk after each"],
             ["put the mix back"]]
    return ["dry run: nothing written. A push would",
            *(line for words in steps for line in fill("  ", words)), CAUTION]


def step_lines(step: Step) -> list[str]:
    """One step, as it is done."""
    match step:
        case Kept(path):
            return [f"{'found':<{LABEL}}the mix as it was is in {path}"]
        case Stored(key, written, slots):
            return labelled(key, ["loaded", f"{_lines(written)},", "saved as", *named(slots)])
        case Listed(show, rows, emptied):
            return [f'{"show":<{LABEL}}named "{show}", rows 1 to {rows} written'
                    + (f", {emptied} emptied" if emptied else "")]
        case Fired(row, name, want, off):
            head = f"{f'row {row}':<{LABEL}}{name}"
            if not off:
                return [f"{head} landed"]
            moves = moves_by_strip(strip_moves(want, off), "the show")
            return [f"{head}: {counted(len(off), 'line')} off",
                    *(f"{'':<{LABEL}}{line}" for line in moves)]
        case Stopped(why):
            return labelled("stopped", why.split(" "))
        case PutBack(written):
            return [f"{'found':<{LABEL}}the mix is back as it was {_lines(written)}"]
    raise TypeError(step)


def cmd_step(step: Step) -> None:
    if isinstance(step, NotLoaded):
        print(f"{step.path.name} is not on the desk as it is in the file:")
        cmd_load(step.result, step.scene, step.path.name, len(step.result.passes))
    else:
        print("\n".join(step_lines(step)))
    sys.stdout.flush()   # a pipe or a file is told now too


def put_back(found: Path, ip: str) -> list[str]:
    """That the mix is not back, and the command that does it."""
    return ["the mix is not back as it was; this puts it back, before another show-push:",
            f"  {shlex.join(['x32scene', 'load', str(found), '--ip', ip])}"]


def closing(pushed: Pushed, found: Path, ip: str) -> list[str]:
    if not pushed.finished:
        out = ["the show on the desk is not finished: run show-push again"]
    elif pushed.off:
        out = [f"the show is on the desk; row{'s' * (len(pushed.off) > 1)} "
               f"{and_list([str(n) for n in pushed.off])} did not land"]
    else:
        out = ["the show is on the desk and every row landed"]
    return out if pushed.back else [*out, *put_back(found, ip)]
