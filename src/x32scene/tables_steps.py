"""The steps the desk keeps a channel's gate, compressor, EQ or low-cut value on, and how it
prints one.

A value between two steps reads back as the nearest, measured on the field's own scale."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass

from .tables import line_fields

_NUMBER = re.compile(r"[+-]?\d+(?:\.\d+)?", re.ASCII)
_KILO = re.compile(r"(\d+)k(\d*)", re.ASCII)
_SECTION = re.compile(r"^/ch/\d\d/(preamp|gate|dyn|eq)(?:/\d)?$")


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


def _freq(v: float) -> str:
    if round(v, 1) < 1000:
        return f"{v:.1f}"
    tens = int(v / 10 + 1e-6)   # cut, not rounded
    return f"{tens // 100}k{tens % 100:02d}"


@dataclass(frozen=True)
class Steps:
    """``count`` values from ``first`` to ``last``, evenly spaced on a linear or a log scale."""

    first: float
    last: float
    count: int
    log: bool
    text: Callable[[float], str]

    def value(self, k: int) -> float:
        at = k / (self.count - 1)
        if self.log:
            return self.first * (self.last / self.first) ** at
        return self.first + (self.last - self.first) * at

    def nearest(self, v: float) -> int | None:
        """The index of the step nearest ``v``, the later of two as near; None outside the range."""
        if not min(self.first, self.last) <= v <= max(self.first, self.last):
            return None
        at = (math.log(v / self.first) / math.log(self.last / self.first) if self.log
              else (v - self.first) / (self.last - self.first))
        return min(math.floor(at * (self.count - 1) + 0.5 + 1e-9), self.count - 1)


_HOLD = Steps(0.02, 2000, 101, True, _four)
_RELEASE = Steps(5, 4000, 101, True, _whole)
_ATTACK = Steps(0, 120, 121, False, _whole)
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
}


def field_steps(path: str, nargs: int, i: int) -> Steps | None:
    """The steps of field ``i`` on a scene line of ``nargs`` fields, or None when it has none here."""
    section = _SECTION.match(path)
    names = line_fields(path, nargs) if section else None
    return STEPS.get((section[1], names[i])) if names and i < len(names) else None


def nearest_step(path: str, args: list[str], i: int) -> str | None:
    """What the desk keeps for field ``i`` of a line with these ``args``, as it prints it. None
    for a field without an entry, a token that is not a number, or one outside the range."""
    steps = field_steps(path, len(args), i)
    if steps is None:
        return None
    if steps.text is _freq and (kilo := _KILO.fullmatch(args[i])):
        v = float(f"{kilo[1]}.{kilo[2] or 0}") * 1000
    elif _NUMBER.fullmatch(args[i]):
        v = float(args[i])
    else:
        return None
    k = steps.nearest(v)
    return None if k is None else steps.text(steps.value(k))
