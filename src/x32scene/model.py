"""Faithful X32 / M32 scene (.scn) and channel-preset (.chn) model.

One OSC-style parameter per line, ``/path tok tok ...``, after a padded header line.

``Scene.parse(text).dump() == text`` for every real file: lines are stored verbatim and
rebuilt only when a transform changes one, so the token view is never the source of
truth for an untouched line.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from itertools import pairwise

from pw_foundation.utils.io import atomic_write_bytes


def write_file(path: str, data: bytes) -> None:
    """``atomic_write_bytes``, raising a failure's OSError against ``path`` rather than
    the temporary file it writes first."""
    try:
        atomic_write_bytes(path, data)
    except OSError as e:
        if e.errno is None:
            raise
        raise OSError(e.errno, e.strerror, path) from None


def read_file(path: str) -> str:
    """A console file's text, verbatim. Raises ValueError naming ``path`` when it is not
    UTF-8, rather than a codec error that names nothing."""
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"{path}: not a console text file (byte {e.start} is not UTF-8)"
                         ) from None


HEADER_WIDTH = 127
CR_ENDINGS = "CR line endings found — X32 files are LF-only; convert CRLF to LF before editing"
HEADER_RE = re.compile(r"^#\d+\.\d+#$")  # older firmware writes #2.7#, #3.1#
TOKEN_RE = re.compile(r'"[^"]*"?|[^ ]+')   # an unclosed quote runs to the end of the line
_NUMBER_RE = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?")
# a /grp field: '%' then one bit per group, the rightmost bit group 1
GROUP_MASK = re.compile(r"%[01]+")


def _spans(s: str) -> list[tuple[int, int]]:
    """(start, end) of each token ``tokenize`` returns."""
    return [m.span() for m in TOKEN_RE.finditer(s)]


def tokenize(s: str) -> list[str]:
    """Split an X32 line into tokens, treating a double-quoted run as one token.

    Quotes are kept in the returned tokens so a value round-trips exactly.
    """
    return TOKEN_RE.findall(s)


def check_token(tok: str) -> None:
    """Reject a value that would break the line's token structure on reparse.

    Round-trip cannot catch this: verbatim bytes still match while the token view shifts.
    """
    if "\n" in tok or "\r" in tok:
        raise ValueError(f"token contains a line break: {tok!r}")
    if tok.startswith('"'):
        if len(tok) < 2 or not tok.endswith('"') or '"' in tok[1:-1]:
            raise ValueError(f"malformed quoted token: {tok!r}")
    elif '"' in tok or " " in tok or not tok:
        raise ValueError(f"token must be quoted or contain no quotes/spaces: {tok!r}")


@dataclass
class Line:
    """One line: verbatim ``raw`` (no newline), leading ``path``, tokenized ``args``.

    Edit through ``set_arg``, ``set_args``, ``set_fields`` or ``take``: each checks first, so
    a refusal leaves the line as it was, and an edit that changes nothing keeps ``raw``.
    """

    raw: str
    path: str
    args: list[str]
    dirty: bool = False

    @classmethod
    def parse(cls, raw: str) -> "Line":
        toks = tokenize(raw)
        if not toks:
            return cls(raw=raw, path="", args=[])
        return cls(raw=raw, path=toks[0], args=toks[1:])

    def rebuild(self) -> None:
        """Regenerate ``raw`` from path + args. Header line is re-padded to width."""
        body = " ".join([self.path, *self.args]) if self.path else ""
        if HEADER_RE.match(self.path):
            body = body.ljust(HEADER_WIDTH)
        self.raw = body
        self.dirty = True

    def require(self, count: int) -> None:
        """Raise IndexError naming the line when it carries fewer than ``count`` values."""
        if len(self.args) < count:
            raise IndexError(f"{self.path} has {len(self.args)} value(s), too few for this edit")

    def set_arg(self, idx: int, value: str) -> None:
        check_token(value)
        self.require(idx + 1 if idx >= 0 else -idx)
        if self.args[idx] != value:
            self.args[idx] = value
            self.rebuild()

    def set_args(self, values: list[str], *, resize: bool = False) -> bool:
        """Replace every value at once. True when the line changed. Raises ValueError, leaving
        the line as it was, for a token ``check_token`` refuses or, unless ``resize``, a count
        other than the line's own."""
        values = list(values)
        for tok in values:
            check_token(tok)
        if not resize and len(values) != len(self.args):
            raise ValueError(f"{self.path} carries {len(self.args)} value(s), not {len(values)}")
        if values == self.args:
            return False
        self.args = values
        self.rebuild()
        return True

    def take(self, other: "Line") -> bool:
        """Adopt ``other``'s text verbatim, spacing included. True when the line changed.
        Raises ValueError when ``other`` is a line for another path."""
        if other.path != self.path:
            raise ValueError(f"{self.path} cannot take the line {other.path}")
        if other.raw == self.raw:
            return False
        self.raw, self.args, self.dirty = other.raw, list(other.args), True
        return True

    def padded_fields(self) -> list[str]:
        """The values, each with the whitespace the desk wrote in front of it (none for a
        token glued to a quote); ``set_fields`` takes them back."""
        spans = _spans(self.raw)
        return [self.raw[prev:end] for (_, prev), (_, end) in pairwise(spans)]

    def set_fields(self, fields: list[str]) -> bool:
        """Rebuild from ``padded_fields``-shaped values, keeping what precedes the path and
        follows the last value. True when the line changed. Raises ValueError, leaving the
        line as it was, when the values no longer split into the same tokens."""
        spans = _spans(self.raw)
        raw = self.raw[:spans[0][1]] + "".join(fields) + self.raw[spans[-1][1]:]
        if raw == self.raw:
            return False
        args = Line.parse(raw).args
        if args != [f.lstrip(" ") for f in fields]:
            raise ValueError(f"{self.path}: the edited values would split differently: {raw!r}")
        self.raw, self.args, self.dirty = raw, args, True
        return True


def put_field(fields: list[str], i: int, tok: str) -> None:
    """Replace one of ``Line.padded_fields`` with ``tok``, keeping the padding in front."""
    check_token(tok)
    fields[i] = fields[i][:len(fields[i]) - len(fields[i].lstrip(" "))] + tok


def put_level(fields: list[str], i: int, tok: str) -> None:
    """Replace a level in ``Line.padded_fields`` as the desk writes one: right-aligned to five
    characters after one space (``  -oo``, `` -7.9``, ``-12.0``)."""
    check_token(tok)
    fields[i] = " " + tok.rjust(5)


def slot_number(tok: str) -> int | None:
    """The number a slot token holds as the console writes one, ASCII digits with no sign;
    None for any other token."""
    try:
        return int(tok) if tok.isascii() and tok.isdigit() else None
    except ValueError:   # more digits than int() converts
        return None


def _field(line: Line, field: int) -> str:
    if not 1 <= field <= len(line.args):
        raise ValueError(f"{line.path} has no field {field}")
    return line.args[field - 1]


def _not_a_number(line: Line, field: int, tok: str) -> ValueError:
    return ValueError(f"{line.path} field {field} holds {tok!r}, not a number")


def field_int(line: Line, field: int, *, signed: bool = False) -> int:
    """Field ``field`` (1-based) as the console writes a whole number: ASCII digits, after one
    leading minus when ``signed``. ValueError naming the line, the field and the token for
    any other token, or when the line has no such field."""
    tok = _field(line, field)
    negative = signed and tok.startswith("-")
    n = slot_number(tok[1:] if negative else tok)
    if n is None:
        raise _not_a_number(line, field, tok)
    return -n if negative else n


def field_float(line: Line, field: int) -> float:
    """Field ``field`` (1-based) as the console writes a finite number (``-7.9``, ``+22.5``,
    ``10``); ``-oo`` and every other token raise ValueError as :func:`field_int` does."""
    tok = _field(line, field)
    value = float(tok) if _NUMBER_RE.fullmatch(tok) else math.nan
    if not math.isfinite(value):
        raise _not_a_number(line, field, tok)
    return value


class Scene:
    """An ordered list of :class:`Line` with a path index for fast lookup."""

    def __init__(self, lines: list[Line], trailing_newline: bool = True):
        self.lines = lines
        self.trailing_newline = trailing_newline
        self._index: dict[str, int] = {}
        self._reindex()

    def _reindex(self) -> None:
        self._index = {ln.path: i for i, ln in enumerate(self.lines) if ln.path}

    # ---- IO ---------------------------------------------------------------
    @classmethod
    def parse(cls, text: str) -> "Scene":
        if "\r" in text:
            raise ValueError(CR_ENDINGS)
        trailing_newline = text.endswith("\n")
        body = text[:-1] if trailing_newline else text
        # An empty file splits to [''] which we must not treat as a line.
        raws = body.split("\n") if body != "" else []
        return cls([Line.parse(r) for r in raws], trailing_newline)

    @classmethod
    def load(cls, path: str) -> "Scene":
        return cls.parse(read_file(path))

    def dump(self) -> str:
        text = "\n".join(ln.raw for ln in self.lines)
        if self.trailing_newline:
            text += "\n"
        return text

    def save(self, path: str) -> None:
        # bytes, not text: a text-mode write translates "\n" to the platform newline, and
        # an X32 file is LF-only on every platform (parse() rejects CR).
        write_file(path, self.dump().encode("utf-8"))

    # ---- lookup -----------------------------------------------------------
    def get(self, path: str) -> Line | None:
        idx = self._index.get(path)
        return self.lines[idx] if idx is not None else None

    def find(self, prefix: str) -> list[Line]:
        """All lines whose path starts with ``prefix`` (e.g. ``/headamp/``)."""
        return [ln for ln in self.lines if ln.path.startswith(prefix)]

    @property
    def name(self) -> str:
        """Scene title from the header, or "" for a headerless file (a bare .chn)."""
        if not self.lines:
            return ""
        hdr = self.lines[0]
        if not HEADER_RE.match(hdr.path) or not hdr.args:
            return ""
        return hdr.args[0].strip('"')
