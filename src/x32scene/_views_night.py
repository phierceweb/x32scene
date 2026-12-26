"""The report ``show-setup`` prints for a night. Presentation only: what was found, and the
words for it, come from the orchestrator and the services."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from itertools import zip_longest

from ._views_moves import WIDTH, comma, fill, moves_by_strip, things, things_by_strip
from .model import Scene
from .orchestrators._night_schema import BASE
from .orchestrators.show_night import Left, Night, counted
from .services.changeover import Carrier, Row, SplitPair, accept_patterns, moved
from .services.diff import Change
from .services.snippet_filter import spelled
from .services.snippets import SnippetHeader
from .services.strip_moves import StripMoves, strip_moves

_LABEL = 10
_LIST_WIDTH = 80
_WHERE = {"the base": "in the base", "the desk": "on the desk"}


def _labelled(label: str, lines: list[str]) -> list[str]:
    return [f"{'' if i else label:<{_LABEL}}{line}" for i, line in enumerate(lines)]


def _row_list(rows: list[Row]) -> str:
    return f"row{'s' * (len(rows) > 1)} " + ", ".join(str(row.number) for row in rows)


def _titled(row: Row) -> str:
    return f'row {row.number} "{row.name}"'


def and_list(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


# ---- the night as it is planned ------------------------------------------------------
def named_sources(night: Night) -> tuple[str | None, list[tuple[str, str]]]:
    """(the folder the names are told from, [(key, name)]) for the scene behind row 1 and each
    band's; None for a folder that is the plan's own, or when they share none."""
    paths = {BASE: night.base.path} | {key: b.source.path for key, b in night.bands.items()}
    shared = [f for f in night.base.path.parents if f != f.parent]
    folder = next((f for f in (night.plan.folder, *shared)
                   if all(p.is_relative_to(f) for p in paths.values())), None)
    named = [(key, str(path.relative_to(folder) if folder else path))
             for key, path in paths.items()]
    return (None if folder in (None, night.plan.folder) else str(folder)), named


def _sources(night: Night) -> list[str]:
    folder, named = named_sources(night)
    items = [f"{key} <- {name}" for key, name in named]
    width = max(len(item) for item in items[::2]) + 3
    lines = [f"{a:<{width}}{b}".rstrip()
             for a, b in zip_longest(items[::2], items[1::2], fillvalue="")]
    if max(map(len, lines)) > WIDTH - _LABEL:
        lines = items
    return _labelled("sources", [f"from {folder}", *lines] if folder else lines)


def _carried(source: Scene, row: Row, paths: list[str]) -> list[StripMoves]:
    return strip_moves(source, [Change(path, None, row.lines[path].raw) for path in paths])


def _protect(night: Night) -> list[str]:
    if not night.protected:
        return _labelled("protect", ["no row carries a protected line" if night.plan.protect
                                     else "the plan names nothing to protect"])
    out = []
    for row, paths in night.protected:
        out.append(f"{_titled(row)} carries {counted(len(paths), 'protected line')}:")
        out += things_by_strip(_carried(night.bands[row.band].source.scene, row, paths))
    return _labelled("protect", [
        *out, 'take them out of the row\'s "filter" or "strips", or narrow "protect"'])


def pairs(night: Night) -> list[str]:
    out = []
    for row in dict.fromkeys(pair.row for pair in night.pairs):
        split = [pair for pair in night.pairs if pair.row is row and not pair.both]
        if split:
            out.append(_split(row, split, night.linker))
        out += [_unequal(night.bands[row.band].source.scene, pair, night.linker)
                for pair in night.pairs if pair.row is row and pair.both]
    lead = " " * _LABEL
    # never broken between a strip's family and its number
    lines = [line[_LABEL:] for text in out for line in fill(lead, re.split(r" (?!\d)", text))]
    return _labelled("pairs", lines or [f"no row splits a pair {night.linker} links"])


def _strip(path: str) -> str:
    return path.strip("/").replace("/", " ")


def _split(row: Row, pairs: list[SplitPair], linker: str) -> str:
    named = ", ".join(f"{_strip(p.strip)} and not {_strip(p.other)}" for p in pairs)
    other, it = (_strip(pairs[0].other), "pair") if len(pairs) == 1 else ("the other side", "pairs")
    return (f"{_titled(row)} names {named}, which {linker} links: the desk may move {other} with "
            f'it. Name both ("strips": {json.dumps(pairs[0].strips)}) or unlink the {it}.')


def _unequal(source: Scene, pair: SplitPair, linker: str) -> str:
    (strip,) = _carried(source, pair.row, pair.lines)
    return (f"{_titled(pair.row)} names {_strip(pair.strip)} and {_strip(pair.other)}, which "
            f"{linker} links and {pair.row.band}'s scene does not, and their "
            f"{and_list(things(strip.moves))} differ: the desk may make them equal. Link the pair "
            f"in {pair.row.band}'s scene too, or unlink it {_WHERE[linker]}.")


# ---- what a band leaves --------------------------------------------------------------
def alike(night: Night, pick: Callable[[Left], dict[str, Row]]
          ) -> list[tuple[list[str], list[str], Left]]:
    """(bands that leave, bands they leave it in, what they leave) for the lines ``pick``
    takes, bands that leave the same in the same bands told once."""
    def said(left: Left) -> list[str]:
        return carrying(left.carrier, [""], "", protects=True)

    def same(a: Left, b: Left) -> bool:
        return pick(a) == pick(b) and said(a) == said(b)

    out: list[tuple[list[str], list[str], Left]] = []
    for by in night.bands:
        mine: list[tuple[list[str], Left]] = []
        for into in night.bands:
            left = night.left.get((by, into))
            if left is None or not pick(left):
                continue
            if found := next((bands for bands, other in mine if same(other, left)), None):
                found.append(into)
            else:
                mine.append(([into], left))
        for into, left in mine:
            if found := next((bands for bands, others, other in out
                              if others == into and same(other, left)), None):
                found.append(by)
            else:
                out.append(([by], into, left))
    return out


def left_moves(night: Night, into: str, lines: dict[str, Row]) -> list[str]:
    return moves_by_strip(strip_moves(night.bands[into].reference,
                                      moved(night.base.scene, lines)), "base")


def _pasted(key: str, items: list[str]) -> list[str]:
    """``"key": [items]`` as words a line may break between and stay JSON."""
    words = comma([json.dumps(item) for item in items])
    words[0] = f'"{key}": [{words[0]}'
    words[-1] += "]"
    return words


def _row_to_add(lead: str, header: SnippetHeader) -> list[str]:
    filters, strips = spelled(header)
    keys = [_pasted("filter", filters), *([_pasted("strips", strips)] if strips else [])]
    for words in keys[:-1]:
        words[-1] += ","
    whole = lead + " ".join(word for words in keys for word in words)
    if len(whole) <= WIDTH:
        return [whole]
    return [line for i, words in enumerate(keys)
            for line in fill(" " * len(lead) if i else lead, words)]


def carrying(carrier: Carrier, bands: list[str], it: str, *, protects: bool) -> list[str]:
    """The row to add for each of ``bands``, cut from its own scene, to carry what ``carrier`` holds."""
    scene, whose = ((bands[0], f"{bands[0]}'s") if len(bands) == 1 else
                    ("each band's own scene", "theirs"))
    out = []
    if carrier.lines:
        out += _row_to_add(f"  a row that carries {it}: ", carrier.header)
        held = len(carrier.protected)
        note = (f", {held} of them protected, so the plan would refuse that row" if held
                else ", none protected" if protects else "")
        out.append(f"      cut from {scene}: {counted(len(carrier.lines), 'line')}{note}")
    amps = [path for path in carrier.beyond if path.startswith("/headamp/")]
    if amps:
        out += fill(f"  no channel of {whose} reads, so no row can carry: ",
                    comma(accept_patterns(amps)))
    if rest := [path for path in carrier.beyond if path not in amps]:
        out += fill("  no snippet can carry: ", comma(accept_patterns(rest)))
    return out


def leaving(by: list[str], lines: dict[str, Row], into: list[str]) -> str:
    return (f"{and_list(by)} {'leaves' if len(by) == 1 else 'leave'} {counted(len(lines), 'line')} "
            f"in {' and in '.join(into)}")


def _left(night: Night, by: list[str], into: list[str], left: Left) -> list[str]:
    it = "them" if len(left.lines) > 1 else "it"
    whose = "their" if len(into) > 1 else f"{into[0]}'s"
    rows = list(dict.fromkeys(left.lines.values()))
    accept = accept_patterns(left.lines)
    if night.plan.accept:
        accepting = fill('  or add to "accept": ', comma([json.dumps(p) for p in accept]))
    else:
        accepting = fill(f"  or accept {it}: ", _pasted("accept", accept))
    return [f"{leaving(by, left.lines, into)}, until row 1 is fired:",
            f"written by {and_list([_titled(row) for row in rows])}; none of {whose} rows carries {it}",
            *left_moves(night, into[0], left.lines),
            *carrying(left.carrier, into, it, protects=bool(night.plan.protect)),
            *accepting]


def _cell(left: Left | None) -> str:
    if left is None:
        return "-"
    accepted = f"{len(left.accepted)} accepted" if left.accepted else ""
    if left.lines:
        return counted(len(left.lines), "line") + (f" ({accepted})" if accepted else "")
    return accepted or "nothing"


def _leaves(night: Night) -> list[str]:
    keys = list(night.bands)
    if len(keys) == 1:
        return _labelled("leaves", ["nothing: the night has one band"])
    table = [["leaves", *(f"in {key}" for key in keys)],
             *([by, *(_cell(night.left.get((by, into))) for into in keys)] for by in keys)]
    widths = [max(len(line[i]) for line in table) + 3 for i in range(len(keys) + 1)]
    widths[0] = max(widths[0], _LABEL)
    return ["".join(f"{cell:<{w}}" for cell, w in zip(line, widths, strict=True)).rstrip() for line in table]


def leaves(night: Night) -> list[str]:
    """What each band leaves in each other: a table, then what nobody has accepted, by strip."""
    out = _leaves(night)
    for by, into, left in alike(night, lambda left: left.lines):
        out += ["", *_left(night, by, into, left)]
    return out


def blocking(night: Night, lead: str) -> list[str]:
    """What the night still has to settle, a line each after ``lead``."""
    return [f"{' ' * len(lead) if i else lead}{why}" for i, why in enumerate(night.blocking)]


def report(night: Night, *, lead: str = "not written: ") -> list[str]:
    """The night's sources, rows and bands, and what stands in its way, after ``lead``."""
    rows = [f"1 {night.plan.base_name} (scene)", *(f"{row.number} {row.name}" for row in night.rows)]
    bands = [f"{key}: {_row_list(band.rows)}" for key, band in night.bands.items()]
    out = [*_sources(night),
           *fill(f"{'rows':<{_LABEL}}", rows, gap=" " * 3, width=_LIST_WIDTH),
           *fill(f"{'bands':<{_LABEL}}", bands, gap=" " * 6, width=_LIST_WIDTH),
           *_protect(night), *pairs(night), "", *leaves(night)]
    return [*out, "", *blocking(night, lead)] if night.blocking else out


def written(night: Night, folder: str, *, files: int, others: list[str]) -> list[str]:
    """What a build put into ``folder``, and what else of a show's is there."""
    named = [f"{night.plan.show}.shw with its scene and {counted(len(night.rows), 'snippet')}",
             *(f"{key}.state.scn" for key in night.bands), "night.md"]
    out = [f"wrote {files} files to {folder}: {', '.join(named)}"]
    missed = [f"{counted(len(band.not_carried), 'line')} of {key}'s"
              for key, band in night.bands.items() if band.not_carried]
    if missed:
        out.append(f"not carried: {', '.join(missed)} (listed in night.md)")
    if others:
        out.append(f"also in {folder}, not of this build: {', '.join(others)}")
    return out
