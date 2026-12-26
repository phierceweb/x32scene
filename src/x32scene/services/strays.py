"""What a desk holds that a band's rows did not bring, sorted by whose it is."""

from __future__ import annotations

from collections.abc import Container, Iterable
from dataclasses import dataclass, field

from ..model import Scene
from .changeover import Row, protected, writes
from .diff import Change
from .recall import as_written, differs, same
from .snippets import SnippetHeader


@dataclass(frozen=True)
class Strays:
    """The lines a desk does not hold as a changeover to a band ends: the value it ends at,
    then the desk's."""

    rows: dict[Row, list[Change]] = field(default_factory=dict)   # written by the band's own
    left: dict[tuple[str, ...], list[Change]] = field(default_factory=dict)   # as these bands' rows write them
    own: list[Change] = field(default_factory=list)     # a protect entry selects them
    moved: list[Change] = field(default_factory=list)   # the rest


def strays(want: Scene, desk: Scene, rows: Iterable[Row], bands: dict[str, list[Row]],
           protect: Iterable[SnippetHeader], told: Container[str] = ()) -> Strays:
    """Sort where ``desk`` differs from ``want``, what the band ``rows`` make ends at; ``bands``
    are the rows of each band of the night, and the paths ``told`` are left out."""
    changes = [c for c in differs(want, desk) if c.path not in told]
    held, mine = as_written(desk), writes(rows)
    theirs = {key: writes(rows) for key, rows in bands.items()}
    own = set(protected(desk, protect, [c.path for c in changes]))
    out = Strays()
    for change in changes:
        path = change.path
        if path in mine:
            out.rows.setdefault(mine[path], []).append(change)
        elif path in own:
            out.own.append(change)
        elif by := tuple(key for key, lines in theirs.items() if path in lines
                         and same(path, lines[path].lines[path].args, held.get(path, []))):
            out.left.setdefault(by, []).append(change)
        else:
            out.moved.append(change)
    return out
