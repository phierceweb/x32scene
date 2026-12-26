"""What a changeover between bands sharing a desk leaves behind, worked out from their rows.

A band is always reached by firing all of its rows, so a line they write ends at their value
whatever the desk held, and a line they do not write is the base scene's unless another band's
row wrote it. Lines are compared in the form a snippet writes them (``recall.written_lines``).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase

from ..model import Line, Scene, slot_number
from ..tables import LINK_LINES, LINK_WIDTHS
from .channelfx import pair_linked
from .diff import Change
from .recall import apply_snippet, as_written, same, written_lines
from .routing import channel_headamp_index
from .snippet_filter import filtered_snippet, number_runs, spelled
from .snippets import Snippet, SnippetHeader, classify


@dataclass(frozen=True, eq=False)
class Row:
    """One row of the cue list that recalls a snippet slot."""

    number: int              # as the desk lists it; row 1 is the base scene
    band: str                # whose scene it is cut from
    slice: Snippet
    lines: dict[str, Line]   # the slice's, by path

    @property
    def name(self) -> str:
        return self.slice.header.name


@dataclass(frozen=True)
class Leaves:
    """The lines one band leaves in another, each with the row that wrote it."""

    lines: dict[str, Row]
    accepted: dict[str, Row]


@dataclass(frozen=True)
class Carrier:
    """The filter a row would need to carry some lines."""

    header: SnippetHeader
    lines: list[str]       # all it cuts from the scene it was worked out for
    protected: list[str]   # those of them a protect entry selects
    beyond: list[str]      # the lines asked for that no row cut from that scene could carry


@dataclass(frozen=True)
class SplitPair:
    """A stereo pair the desk links and a row does not write alike on both sides."""

    row: Row
    strip: str         # the side the row names; the odd one when it names both
    other: str
    both: bool
    lines: list[str]   # what the row writes of ``strip``; of both, those that are not equal
    strips: list[str]  # the row's strips with both sides of every linked pair it names


def cut(base: Scene, source: Scene, *, number: int, band: str, header: SnippetHeader) -> Row:
    """The row ``header``'s filter cuts from ``band``'s scene ``source``. Raises ValueError
    naming the cue and the band when it selects nothing, or a line ``base`` does not have."""
    where = f"cue {header.name!r}"
    try:
        slice_ = filtered_snippet(source, header)
    except ValueError as e:
        raise ValueError(f"{where}: {band}'s scene: {e}") from e
    lines = written_lines(slice_.scene)
    if not lines:
        raise ValueError(f"{where}: its filter selects no line of {band}'s scene")
    held = as_written(base)
    if missing := [path for path in lines if path not in held]:
        raise ValueError(f"{where}: {band}'s scene has {missing[0]}, which the base scene does "
                         f"not ({len(missing)} such line(s) in the filter)")
    return Row(number, band, slice_, lines)


def writes(rows: Iterable[Row]) -> dict[str, Row]:
    """Each path ``rows`` write, with the row whose value stands once all are fired in order."""
    return {path: row for row in rows for path in row.lines}


def reference(base: Scene, rows: Iterable[Row]) -> Scene:
    """``base`` with ``rows`` fired over it in order: where a changeover to their band ends."""
    state = Scene.parse(base.dump())
    for row in rows:
        apply_snippet(state, row.slice.scene)
    return state


def leaves(base: Scene, rows: Iterable[Row], into: Iterable[Row], *,
           accept: Iterable[str] = ()) -> Leaves:
    """What the band ``rows`` make leaves in the band ``into`` makes, until the base scene is
    recalled: the lines ``into`` does not write and ``rows`` leave at another value than the
    base's. Those matching an ``accept`` pattern (``fnmatch``) are set aside."""
    held, covered, patterns = as_written(base), writes(into), list(accept)
    left = {path: row for path, row in writes(rows).items()
            if path not in covered and not same(path, row.lines[path].args, held[path])}
    accepted = {path: row for path, row in left.items()
                if any(fnmatchcase(path, p) for p in patterns)}
    return Leaves({path: row for path, row in left.items() if path not in accepted}, accepted)


def moved(base: Scene, lines: dict[str, Row]) -> list[Change]:
    """``lines``, as :class:`Leaves` holds them, as changes from the base's."""
    held = written_lines(base)
    return [Change(path, held[path].raw, row.lines[path].raw) for path, row in lines.items()]


def protected(source: Scene, protect: Iterable[SnippetHeader], paths: Iterable[str]) -> list[str]:
    """Those of ``paths`` a filter in ``protect`` selects from ``source``."""
    own = {path for header in protect for path in as_written(filtered_snippet(source, header).scene)}
    return [path for path in paths if path in own]


def _linked_pairs(links: Scene) -> Iterator[tuple[str, str]]:
    for family, line in LINK_LINES.items():
        for odd in range(1, 2 * LINK_WIDTHS[line], 2):
            strip = f"{family}/{odd:02d}"
            if (other := pair_linked(links, strip)) is not None:
                yield strip, other


def _strip_bit(strip: str) -> tuple[str, int]:
    _, mask, bit = classify(f"{strip}/config")
    return mask, bit


def _names(header: SnippetHeader, strip: str) -> bool:
    mask, bit = _strip_bit(strip)
    return bool(getattr(header, mask) >> bit & 1)


def _whole_pairs(header: SnippetHeader, links: Scene) -> SnippetHeader:
    """``header`` with both sides of every pair ``links`` has that it names a side of."""
    out = replace(header)
    for pair in _linked_pairs(links):
        if any(_names(header, side) for side in pair):
            for mask, bit in map(_strip_bit, pair):
                setattr(out, mask, getattr(out, mask) | 1 << bit)
    return out


def carrier(source: Scene, paths: Iterable[str], protect: Iterable[SnippetHeader],
            links: Scene) -> Carrier:
    """The filter of a row cut from ``source`` that carries ``paths``: their categories and
    strips, a head amp by the channels that read it there, and the other side of any strip
    ``links`` pairs, without which the row would split it."""
    held, header, beyond = as_written(source), SnippetHeader(""), []
    for path in paths:
        if path.startswith("/headamp/"):
            scopes = [(0, "channels", ch - 1) for ch in range(1, 33)
                      if channel_headamp_index(source, ch) == int(path.rpartition("/")[2])]
        else:
            scopes = [scope for scope in (classify(path),) if scope is not None]
        if path not in held or not scopes:
            beyond.append(path)
            continue
        for scope in scopes:
            header.select(*scope)
    header = _whole_pairs(header, links)
    lines = list(as_written(filtered_snippet(source, header).scene))
    return Carrier(header, lines, protected(source, protect, lines), beyond)


def not_carried(source: Scene, state: Scene) -> list[Change]:
    """Where a band's own scene differs from ``state``, the desk its rows leave: the desk's
    line, then its own, None on the side that has no such line."""
    own, desk = written_lines(source), written_lines(state)
    return [Change(path, desk[path].raw if path in desk else None,
                   own[path].raw if path in own else None)
            for path in dict.fromkeys([*own, *desk])
            if path not in own or path not in desk
            or not same(path, own[path].args, desk[path].args)]


def _mirrored(row: Row, strip: str) -> dict[str, list[str]]:
    """What ``row`` writes of ``strip`` that a linked pair shares, by sub-path: all but the
    scribble strip with the source, and the pans, which stay each side's own."""
    out = {}
    for path, line in row.lines.items():
        sub, args = path.removeprefix(f"{strip}/"), line.args
        if sub != path and sub not in ("config", "mix/pan"):
            send = sub.startswith("mix/") and slot_number(sub[4:]) is not None
            out[sub] = args[:2] + args[3:] if send else args
    return out


def split_pairs(links: Scene, source: Scene, row: Row) -> list[SplitPair]:
    """The stereo pairs ``links`` has on that ``row``, cut from ``source``, writes one side of,
    or both sides of unequal while ``source`` does not link them. The desk copies a write
    across a linked pair, so neither ends as the row has it."""
    header, out = row.slice.header, []
    strips = spelled(_whole_pairs(header, links))[1]
    for odd, even in _linked_pairs(links):
        if _names(header, odd) != _names(header, even):
            strip, other = (odd, even) if _names(header, odd) else (even, odd)
            lines = [path for path in row.lines if path.startswith(f"{strip}/")]
            if lines:
                out.append(SplitPair(row, strip, other, False, lines, strips))
        elif _names(header, odd) and pair_linked(source, odd) is None:
            a, b = _mirrored(row, odd), _mirrored(row, even)
            if lines := [f"{odd}/{sub}" for sub, args in a.items()
                         if not same(f"{odd}/{sub}", args, b.get(sub, []))]:
                out.append(SplitPair(row, odd, even, True, lines, strips))
    return out


def accept_patterns(paths: Iterable[str]) -> list[str]:
    """``fnmatch`` patterns that match ``paths`` and no other line, neighbours in one:
    ``/ch/05/mix/0[3-6]``."""
    stems: dict[str, list[str]] = {}
    for path in paths:
        stem = path if slot_number(path[-1]) is None else path[:-1]
        stems.setdefault(stem, []).append(path[len(stem):])
    out = []
    for stem, digits in stems.items():
        if len(digits) == 1:
            out.append(stem + digits[0])
            continue
        runs = number_runs(sorted(int(d) for d in digits))
        out.append(f"{stem}[{''.join(_digits(a, b) for a, b in runs)}]")
    return out


def _digits(first: int, last: int) -> str:
    return f"{first}-{last}" if last > first + 1 else "".join(str(n) for n in range(first, last + 1))
