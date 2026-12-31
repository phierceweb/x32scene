"""Changed lines to be careful of on a running desk: head amps, the patch, and what opens audio."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from ..model import Line, Scene
from .groups import dca_members, mute_members

HEAD_AMP, PATCH, OPENS = "head amp", "patch", "opens"
_PATCH = re.compile(r"^/(config/(routing|userrout)(/|$)|outputs/)")
_SOURCE = re.compile(r"^/(ch|auxin)/\d\d/config$")
_SOURCE_FIELD = 3
_ON = re.compile(r"^(/(?:ch|auxin|fxrtn|bus|mtx)/\d\d|/main/(?:st|m))/mix$|^(/dca/[1-8])$")


@dataclass(frozen=True)
class Careful:
    kind: str    # HEAD_AMP, PATCH or OPENS
    path: str    # the changed line
    group: str   # the strip or DCA it is of, else the line's own path


def careful(before: Scene, after: Scene) -> list[Careful]:
    """The lines ``after`` changes that touch a head amp or the patch, or that let a strip, a main
    or a DCA be heard: its ``on`` going ON, or a strip leaving a muted DCA or an engaged mute group."""
    out = []
    for ln in after.lines:
        was = before.get(ln.path)
        if was is None or was.args == ln.args:
            continue
        if ln.path.startswith("/headamp/"):
            out.append(Careful(HEAD_AMP, ln.path, ln.path))
        elif _PATCH.match(ln.path) or (_SOURCE.match(ln.path)
                                       and was.args[_SOURCE_FIELD:] != ln.args[_SOURCE_FIELD:]):
            out.append(Careful(PATCH, ln.path, ln.path))
        elif (m := _ON.match(ln.path)) and (was.args[:1], ln.args[:1]) == (["OFF"], ["ON"]):
            out.append(Careful(OPENS, ln.path, m[1] or m[2]))
    return out + [Careful(OPENS, f"{strip}/grp", strip) for strip in _let_go(before, after)]


def _let_go(before: Scene, after: Scene) -> Iterator[str]:
    groups = before.get("/config/mute")
    engaged = {n for n, arg in enumerate(groups.args if groups else [], start=1) if arg == "ON"}

    def muted_dca(n: int) -> bool:
        dca: Line | None = before.get(f"/dca/{n}")
        return dca is not None and dca.args[:1] == ["OFF"]

    def left(members: Callable[[Scene], dict[int, list[str]]], n: int) -> list[str]:
        now = members(after)[n]
        return [strip for strip in members(before)[n] if strip not in now]

    yield from dict.fromkeys([
        *(strip for n in dca_members(before) if muted_dca(n) for strip in left(dca_members, n)),
        *(strip for n in mute_members(before) if n in engaged for strip in left(mute_members, n))])
