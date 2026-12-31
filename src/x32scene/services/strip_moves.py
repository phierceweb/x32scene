"""Changed lines told strip by strip in the words of the desk's surface: a fader, a mute, a mix
by its name, each with its value and the one it is held against. A linked bus pair is one mix.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from ..model import Line, Scene, slot_number
from ..tables import decode_source
from .alike import comparable, owners
from .channelfx import pair_linked
from .describe import (
    Described, _headamp_owners, _names, _place, _rank, _value, describe, effect, strip_label,
)
from .diff import Change
from .recall import same
from .routing import channel_headamp_index, resolve_in_slot
from .snippets import field_of

_SEND = re.compile(r"^/(?:(?:ch|auxin|fxrtn|bus)/\d\d|main/(?:st|m))/mix/(\d\d)$")
_MIX = re.compile(r"^(/bus|/mtx)/(\d\d)$")
_UNPREFIXED = ("mix", "level", "config", "preamp", "groups")   # their fields' names are enough
_LINES = {"dyn": "comp", "dyn filter": "comp filter", "chlink": "ch link", "auxlink": "aux link",
          "fxlink": "FX return link", "buslink": "bus link", "mtxlink": "matrix link",
          "mute": "mute group"}
_FIELDS = {"dca": "DCAs", "mute": "mute groups", "lr": "main LR", "mono": "main M/C",
           "mono level": "M/C level"}
_ABSENT = "absent"


@dataclass(frozen=True)
class Move:
    """One setting that moved, with its value and the one it is held against."""

    thing: str      # "fader", "eq 2", "in Drums", "in Drums L" for a side that moved alone
    field: str      # "" for a thing that is one value: a fader, a mute, a level in a mix
    value: str
    was: str
    mix: str = ""   # of a send, the mix it feeds: "Drums"

    @property
    def what(self) -> str:
        return f"{self.thing} {self.field}".rstrip()


@dataclass(frozen=True)
class StripMoves:
    label: str   # "ch 09 Floor 1"; a line of no strip goes by its section, "config"
    moves: list[Move]


def _described(scene: Scene, change: Change, owners: dict[int, int]) -> Described:
    """``describe``, with one field of a combined line told as that line's."""
    at = field_of(change.path)
    line = scene.get(at[0]) if at else None
    if line is None:
        return describe(scene, change, owners)
    group, what = _place(scene, line.path, owners)
    name = _names(scene, line.path, len(line.args))[at[1]]
    was, value = (Line.parse(raw).args[0] if raw else _ABSENT
                  for raw in (change.before, change.after))
    return Described(change.path, group, strip_label(scene, group), what, [(name, was, value)])


def _thing(d: Described) -> str:
    if d.what.startswith("send "):
        return "in"
    if d.what.startswith("headamp "):
        return d.what.removeprefix("headamp ") if d.group == "headamp" else "head amp"
    return _LINES.get(d.what, d.what)


def _named(d: Described, field: str) -> tuple[str, str]:
    """(thing, field) for a field of ``d``."""
    thing = _thing(d)
    if thing == "in":
        return thing, "" if field in ("on", "level") else field
    if thing == "head amp":
        return ("+48V" if field == "phantom" else thing), ""
    if d.what in ("mix", "level") and field == "on":
        return "mute", ""
    if d.what in _UNPREFIXED:
        return _FIELDS.get(field, field), ""
    return thing, "" if field in ("on", d.what.split()[-1]) else field.removeprefix("group ")


def _told(scene: Scene, thing: str, token: str) -> str:
    if token == _ABSENT:
        return token
    if thing == "mute":
        return "off" if token == "ON" else "on"
    if thing in ("DCAs", "mute groups"):
        bits = token.lstrip("%")[::-1]
        return " ".join(str(n) for n, bit in enumerate(bits, start=1) if bit == "1") or "none"
    if (n := slot_number(token)) is not None:
        if thing == "source":
            return resolve_in_slot(scene, n)
        if thing == "user-in":
            return decode_source(n)
    return {"ON": "on", "OFF": "off"}.get(token, token)


def _heard(change: Change) -> Move:
    """A send whose switch or level moved, as it is heard: its level, or "off"."""
    sides = [Line.parse(raw).args for raw in (change.after, change.before)]
    parked = all(args[0] == "OFF" for args in sides)
    value, was = (args[1] if args[0] == "ON" else f"off {args[1]}" if parked else "off"
                  for args in sides)
    return Move("in", "", value, was)


def _moves(scene: Scene, d: Described, change: Change, on: Scene, held: Scene | None = None) -> list[Move]:
    """``d`` by what it touches; a source is the input its slot has in ``on``, on the before side in
    ``held`` or ``scene``."""
    if d.note in ("added", "removed"):
        sides = ("present", _ABSENT) if d.note == "added" else (_ABSENT, "present")
        return [Move(_thing(d), "", *sides)]
    out = []
    for name, was, value in d.fields:
        thing, field = _named(d, name)
        if thing != "in" or field:
            out.append(Move(thing, field, _told(on, thing, value), _told(held or scene, thing, was)))
        elif not out:
            out.append(_heard(change))
    if d.note:
        was, value = re.findall(r"\d+", d.note)
        out.append(Move(_thing(d), "fields", value, was))
    return out


def told_alike(change: Change, scene: Scene, desk: Scene, held: Line) -> bool:
    """Whether what is told of ``change``, made in ``scene``, is so on ``desk``, whose line is
    ``held``: the line is the same, or each value that moved reads the same on both."""
    was, now = (Line.parse(raw).args if raw else [] for raw in (change.before, change.after))
    if effect(scene, held.path) != effect(desk, held.path):
        return False
    if same(held.path, now, held.args):
        return True
    if not len(was) == len(now) == len(held.args):
        return False
    args = [n if same(held.path, now, [*now[:i], h, *now[i + 1:]]) else h
            for i, (n, h) in enumerate(zip(now, held.args, strict=True))]
    d = _described(scene, change, {})
    moved = [h for a, b, h in zip(was, now, args, strict=True) if a != b]
    fields = [(name, a, _value(held.path, name, h)) for (name, a, _), h in zip(d.fields, moved, strict=True)]
    there = _moves(scene, replace(d, fields=fields), replace(change, after=" ".join([held.path, *args])), desk)
    return [m.value for m in _moves(scene, d, change, scene)] == [m.value for m in there]


def _label(scene: Scene, group: str) -> str:
    return strip_label(scene, group).replace('"', "")


def _mix_name(scene: Scene, family: str, n: int) -> str:
    cfg = scene.get(f"{family}/{n:02d}/config")
    name = cfg.args[0].strip('"') if cfg and cfg.args else ""
    return name or f"{'matrix' if family == '/mtx' else 'bus'} {n}"


def mix_names(scene: Scene, buses: Iterable[int]) -> list[str]:
    """The mixes ``buses`` make by name, a linked pair once."""
    return list(dict.fromkeys(
        _mix_name(scene, "/bus", n) if pair_linked(scene, f"/bus/{n:02d}") is None
        else _pair_name(scene, "/bus", n - 1 + n % 2) for n in buses))


def _pair_name(scene: Scene, family: str, odd: int) -> str:
    a, b = _mix_name(scene, family, odd), _mix_name(scene, family, odd + 1)
    if a.endswith(" L") and b == f"{a[:-1]}R":
        return a[:-2]
    if a.endswith(f" {odd}") and b == f"{a.removesuffix(str(odd))}{odd + 1}":
        return f"{a}/{odd + 1}"
    return a if a == b else f"{a}/{b}"


def _mixes(scene: Scene, family: str, sends: dict[int, list[Move]]) -> list[Move]:
    """A strip's send moves by mix; what both sides of a linked pair share is told once."""
    def shared(n: int) -> list[Move]:
        return [m for m in sends.get(n, []) if not m.field]

    out = []
    for n, moves in sorted(sends.items()):
        odd, side = n - 1 + n % 2, _mix_name(scene, family, n)
        linked = pair_linked(scene, f"{family}/{n:02d}") is not None
        mix = _pair_name(scene, family, odd) if linked else side
        alike = linked and shared(odd) == shared(odd + 1)
        out += [replace(m, thing=f"in {mix if alike or m.field else side}", mix=mix)
                for m in moves if n == odd or m.field or not alike]
    return out


def _by_mix(scene: Scene, told: dict[str, list[Move]]) -> list[StripMoves]:
    """The strips with their moves, a linked mix's two as one for what both share."""
    out = []
    for group, moves in told.items():
        mix = _MIX.match(group)
        other = pair_linked(scene, group) if mix else None
        shared = [m for m in moves if m in told.get(other, [])] if other else []
        if shared and group < other:
            family, odd = mix[1], int(mix[2])
            unnamed = [_label(scene, g) for g in (group, other)] == [
                f"{family[1:]} {n:02d}" for n in (odd, odd + 1)]
            name = "" if unnamed else f" {_pair_name(scene, family, odd)}"
            out.append(StripMoves(f"{family[1:]} {odd:02d}-{odd + 1:02d}{name}", shared))
        if apart := [m for m in moves if m not in shared]:
            out.append(StripMoves(_label(scene, group), apart))
    return out


def strip_moves(scene: Scene, changes: Iterable[Change], desk: Scene | None = None, *,
                held: Scene | None = None, patched: Scene | None = None) -> list[StripMoves]:
    """``changes``, their lines in the form a snippet writes them, as what moved on each strip:
    strips in console order, then the console-wide sections. A change's after side is the
    value, its before side what that is held against; ``scene`` names strips and mixes and
    says which buses are linked. Given ``desk``, a source whose line it holds is the input that
    slot has there. Given ``held``, the desk the before sides are of, a source's is the input its slot
    has there, and a head amp goes by the channel that reads it on ``patched`` or ``held``, else by number."""
    def on(change: Change) -> Scene:
        held = desk.get(change.path) if desk and change.after else None
        return desk if held and held.args == Line.parse(change.after).args else scene

    if held is None:
        reads = _headamp_owners(scene)
    else:
        held, by = comparable(held, scene), comparable(patched or held, scene)
        reads = {n: ch for n, ch in owners(scene, by).items() if channel_headamp_index(by, ch) is not None}
    own: dict[str, list[Move]] = {}
    sends: dict[str, dict[int, list[Move]]] = {}
    for change in changes:
        d = _described(scene, change, reads)
        own.setdefault(d.group, [])
        if m := _SEND.match(change.path):
            sends.setdefault(d.group, {})[int(m[1])] = _moves(scene, d, change, scene)
        else:
            own[d.group] += _moves(scene, d, change, on(change), held)
    return _by_mix(scene, {
        group: own[group] + _mixes(scene, "/mtx" if group.startswith(("/bus/", "/main/"))
                                   else "/bus", sends.get(group, {}))
        for group in sorted(own, key=_rank)})
