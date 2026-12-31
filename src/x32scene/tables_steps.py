"""The steps the desk keeps a strip's gate, compressor, EQ, low-cut, fader, send or pan value on, and
how it prints one.

A value between two steps reads back as the nearest, measured on the field's own scale."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass

from .tables import line_fields

_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?", re.ASCII)
_KILO = re.compile(r"(\d+)k(\d*)", re.ASCII)
_SECTION = re.compile(r"^/(?:(?:ch|auxin|fxrtn|bus|mtx)/\d\d|main/(?:st|m))/(preamp|gate|dyn|eq|mix)(?:/\d\d?)?$"
                      r"|^/dca/\d$")
_ALONE = re.compile(r"^/(?:(?:ch|auxin|fxrtn|bus|mtx)/\d\d/mix|main/(?:st|m)/mix|dca/\d)/(fader|pan|mlevel)$")


def _whole(v: float) -> str:
    return f"{v:.0f}"


def _tenths(v: float) -> str:
    return f"{v:.1f}"


def _four(v: float) -> str:
    return f"{v:.2f}"[:4].rstrip(".")   # cut, not rounded: 25.18 prints 25.1


def _gain(v: float) -> str:
    return f"{v:+.2f}"[:5]


def _q(v: float) -> str:
    return f"{v:.1f}"[:3].rstrip(".")


def _pan(v: float) -> str:
    return f"{v:+.0f}"


def _db(v: float) -> str:
    tenths = math.floor(abs(v) * 10 + 0.5 + 1e-9)   # half a tenth goes away from 0: -5.25 prints -5.3
    if v <= _OFF:
        return "-oo"
    return f"{'-' if v < 0 else '+'}{tenths / 10:.1f}" if abs(v) >= 0.1 else "0.0"


def _freq(v: float) -> str:
    if round(v, 1) < 1000:
        return f"{v:.1f}"
    tens = int(v / 10 + 1e-6)   # cut, not rounded
    return f"{tens // 100}k{tens % 100:02d}"


@dataclass(frozen=True)
class Steps:
    """``count`` values from ``first`` to ``last``, evenly spaced on a linear or a log scale.
    ``either``: which of two as near the desk takes is not known."""

    first: float
    last: float
    count: int
    log: bool
    text: Callable[[float], str]
    either: bool = False

    def value(self, k: int) -> float:
        at = k / (self.count - 1)
        if self.log:
            return self.first * (self.last / self.first) ** at
        return self.first + (self.last - self.first) * at

    def place(self, v: float) -> float:
        """Where ``v`` is on the scale, 0 at ``first`` and 1 at ``last``."""
        if self.log:
            return math.log(v / self.first) / math.log(self.last / self.first)
        return (v - self.first) / (self.last - self.first)

    def nearest(self, v: float) -> int | None:
        """The index of the step nearest ``v``, the later of two as near; None outside the range."""
        if not min(self.first, self.last) <= v <= max(self.first, self.last):
            return None
        return min(math.floor(self.place(v) * (self.count - 1) + 0.5 + 1e-9), self.count - 1)

    def as_near(self, v: float, k: int) -> bool:
        """Whether the step before ``k``, the nearest to ``v``, is as near."""
        return self.place(v) * (self.count - 1) - k + 0.5 < 1e-6


class Levels(Steps):
    """The steps of a fader or a send: even along its travel, whose four parts each hold more dB to
    the step than the one above."""

    def value(self, k: int) -> float:
        at = k / (self.count - 1)
        return next(slope * at - under for low, slope, under in _TRAVEL if at >= low)

    def place(self, v: float) -> float:
        return next((v + under) / slope for low, slope, under in _TRAVEL if v >= slope * low - under)


_OFF = -90.0
_TRAVEL = ((0.5, 40, 30), (0.25, 80, 50), (0.0625, 160, 70), (0, 480, 90))   # from, dB along the whole, less


_HOLD = Steps(0.02, 2000, 101, True, _four)
_RELEASE = Steps(5, 4000, 101, True, _whole)
_ATTACK = Steps(0, 120, 121, False, _whole)
_SEND = Levels(_OFF, 10, 161, False, _db, either=True)
_PAN = Steps(-100, 100, 101, False, _pan, either=True)
STEPS: dict[tuple[str, str], Steps] = {   # (section, field name in tables.line_fields)
    ("gate", "thr"): Steps(-80, 0, 161, False, _tenths),
    ("gate", "range"): Steps(3, 60, 58, False, _tenths),
    ("gate", "attack"): _ATTACK, ("gate", "hold"): _HOLD, ("gate", "release"): _RELEASE,
    ("dyn", "thr"): Steps(-60, 0, 121, False, _tenths),
    ("dyn", "makeup"): Steps(0, 24, 49, False, _four),
    ("dyn", "attack"): _ATTACK, ("dyn", "hold"): _HOLD, ("dyn", "release"): _RELEASE,
    ("eq", "freq"): Steps(20, 20000, 201, True, _freq),
    ("eq", "gain"): Steps(-15, 15, 121, False, _gain),
    ("eq", "q"): Steps(10, 0.3, 72, True, _q),
    ("preamp", "lowcut freq"): Steps(20, 400, 101, True, _whole),
    ("mix", "fader"): Levels(_OFF, 10, 1024, False, _db),
    ("mix", "level"): _SEND, ("mix", "mono level"): _SEND,
    ("mix", "pan"): _PAN, ("mix", "balance"): _PAN,
}


def field_steps(path: str, nargs: int, i: int) -> Steps | None:
    """The steps of field ``i`` on a line of ``nargs`` fields, or None when it has none here."""
    if alone := _ALONE.match(path):   # a snippet's line for one field of the mix
        return None if i else STEPS["mix", {"mlevel": "mono level"}.get(alone[1], alone[1])]
    section = _SECTION.match(path)
    names = line_fields(path, nargs) if section else None
    return STEPS.get((section[1] or "mix", names[i])) if names and i < len(names) else None


def nearest_steps(path: str, args: list[str], i: int) -> tuple[str, ...]:
    """What the desk keeps for field ``i`` of a line with these ``args``, as it prints it: two where
    it may be either. Empty for a field without an entry, a token that is not a number, or one
    outside the range."""
    steps = field_steps(path, len(args), i)
    if steps is None:
        return ()
    if steps.text is _freq and (kilo := _KILO.fullmatch(args[i])):
        v = float(f"{kilo[1]}.{kilo[2] or 0}") * 1000
    elif _NUMBER.fullmatch(args[i]):
        v = float(args[i])
    else:
        return ()
    k = steps.nearest(v)
    if k is None:
        return ()
    kept = (k - 1, k) if steps.either and steps.as_near(v, k) else (k,)
    return tuple(steps.text(steps.value(at)) for at in kept)


def nearest_step(path: str, args: list[str], i: int) -> str | None:
    """The first of ``nearest_steps``, or None."""
    return next(iter(nearest_steps(path, args, i)), None)
