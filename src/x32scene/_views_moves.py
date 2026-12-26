"""What moved on each strip, as lines of text the night's reports share."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .services.strip_moves import Move, StripMoves

WIDTH, _CELLS_WIDTH = 100, 110
_SHOWN = 4   # a strip with more moves is told by what moved, without the values
_LEVEL = re.compile(r"[+-]\d+\.\d+|0\.0|-oo")


def fill(lead: str, words: Iterable[str], *, gap: str = " ", width: int = WIDTH) -> list[str]:
    """``words`` after ``lead``, broken only between them, later lines under the first word."""
    lines: list[str] = []
    for word in words:
        if lines and len(lead) + len(lines[-1]) + len(gap) + len(word) <= width:
            lines[-1] += gap + word
        else:
            lines.append(word)
    return [(" " * len(lead) if i else lead) + line for i, line in enumerate(lines)]


def comma(words: list[str]) -> list[str]:
    """``words`` with a comma on all but the last."""
    return [f"{word}," for word in words[:-1]] + words[-1:]


def things(moves: list[Move]) -> list[str]:
    """What ``moves`` touch, each once: "eq", "fader", "in Drums", or "in 6 mixes"."""
    own = dict.fromkeys(re.sub(r" (\d|filter)$", "", m.thing) for m in moves if not m.mix)
    mixes = dict.fromkeys(m.mix for m in moves if m.mix)
    return [*own, *([f"in {len(mixes)} mixes"] if len(mixes) > _SHOWN
                    else [f"in {mix}" for mix in mixes])]


def _leads(strips: list[StripMoves]) -> list[str]:
    label = max(len(s.label) for s in strips) + 3
    return [f"  {s.label:<{label}}" for s in strips]


def things_by_strip(strips: list[StripMoves]) -> list[str]:
    """A line for each strip: what is touched on it."""
    return [line for lead, s in zip(_leads(strips), strips, strict=True)
            for line in fill(lead, comma(things(s.moves)))]


def moves_by_strip(strips: list[StripMoves], against: str) -> list[str]:
    """A line for each strip: what moved, its value, and in brackets the one ``against`` holds."""
    told = [s.moves for s in strips if len(s.moves) <= _SHOWN]
    number = max((len(v) for moves in told for m in moves for v in (m.value, m.was)
                  if _LEVEL.fullmatch(v)), default=0)
    names = [max((len(moves[i].what) for moves in told
                  if i < len(moves) and _LEVEL.fullmatch(moves[i].value)), default=0)
             for i in range(_SHOWN)]

    def aligned(value: str) -> str:
        return f"{value:>{number}}" if _LEVEL.fullmatch(value) else value

    def cells(moves: list[Move]) -> list[str]:
        out = [f"{m.what:<{width if _LEVEL.fullmatch(m.value) else 0}} {aligned(m.value)}"
               for m, width in zip(moves, names, strict=False)]
        shared = {m.was for m in moves} if all(_LEVEL.fullmatch(m.was) for m in moves) else set()
        if len(moves) > 1 and len(shared) == 1:
            out[-1] += f" ({against} {moves[0].was} each)"
            return out
        return [f"{cell} ({against} {aligned(m.was)})" for cell, m in zip(out, moves, strict=True)]

    return [line for lead, s in zip(_leads(strips), strips, strict=True)
            for line in (fill(lead, comma(things(s.moves))) if len(s.moves) > _SHOWN
                         else fill(lead, cells(s.moves), gap="   ", width=_CELLS_WIDTH))]
