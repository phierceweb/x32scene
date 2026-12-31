"""Whether a setting of a scene is the same thing on a desk: a head amp's gain is its channel's while the
channel reads it, a feed or a parameter its effect's while the slot has it, a source the input its slot gives."""

from __future__ import annotations

import re

from ..model import Line, Scene, slot_number
from .describe import effect
from .recall import written_lines
from .routing import channel_headamp_index, resolve_in_slot

_PATCHED = re.compile(r"/(ch|auxin)/\d\d/config")
_SOURCE = 3   # the field of such a line
_BANK = "/config/routing"   # REC or PLAY, which every strip's input goes by


def comparable(desk: Scene, scene: Scene) -> Scene:
    """``desk`` as the rest here takes it: on the bank ``scene`` is on, and with ``scene``'s line where it
    has none, which is one the desk was not asked for."""
    own = [scene.get(_BANK) or ln if ln.path == _BANK else ln for ln in desk.lines]
    return Scene(own + [ln for ln in scene.lines if desk.get(ln.path) is None])


def is_source(path: str, field: int) -> bool:
    return field == _SOURCE and _PATCHED.fullmatch(path) is not None


def source_of(ln: Line, scene: Scene) -> str | None:
    """The input the source slot of ``ln`` gives in ``scene``; None for a line cut short of its slot."""
    slot = slot_number(ln.args[_SOURCE]) if len(ln.args) > _SOURCE else None
    return None if slot is None else resolve_in_slot(scene, slot)


def owners(scene: Scene, desk: Scene) -> dict[int, int]:
    """{head amp: the channel it belongs to in ``scene``}: one that reads it on ``desk`` too, else the
    lowest that reads it."""
    read = {ch: n for ch in range(32, 0, -1) if (n := channel_headamp_index(scene, ch)) is not None}
    return {n: ch for ch, n in read.items()} | {
        n: ch for ch, n in read.items() if channel_headamp_index(desk, ch) == n}


def other_effect(path: str, scene: Scene, desk: Scene) -> bool:
    """Whether ``path`` is the feed or the parameters of an effect, and ``desk`` has another in the slot."""
    a, b = (effect(s, path.replace("/source", "/par")) for s in (scene, desk))
    return bool(a and b) and a != b


def alike(ln: Line, field: int, scene: Scene, desk: Scene) -> bool:
    """Whether ``field`` of ``ln``, a line of ``scene``, is the same thing on ``desk``."""
    if ln.path.startswith("/headamp/"):
        n = int(ln.path.removeprefix("/headamp/"))
        if (ch := owners(scene, desk).get(n)) is None:
            return n not in owners(desk, scene)
        return channel_headamp_index(desk, ch) == n
    if is_source(ln.path, field):
        return source_of(ln, scene) == source_of(ln, desk)
    return not other_effect(ln.path, scene, desk)


def in_terms_of(scene: Scene, desk: Scene) -> dict[str, Line]:
    """``desk``'s lines as a snippet writes them, by what each is in ``scene``: a head amp of a channel is the
    one the channel reads on ``desk``, a source ``scene``'s own when it gives the same input, and what is
    set in an effect that is not there on ``desk`` is left out."""
    on = comparable(desk, scene)
    out = {path: ln for path, ln in written_lines(desk).items() if not other_effect(path, scene, on)}
    for n, ch in owners(scene, on).items():
        there, mine = channel_headamp_index(on, ch), out.get(f"/headamp/{n:03d}")
        if mine and there is not None and (gain := desk.get(f"/headamp/{there:03d}")):
            mine.set_args(gain.args)
    for path in filter(_PATCHED.fullmatch, out):
        if (was := scene.get(path)) and (heard := source_of(was, scene)) and heard == source_of(out[path], on):
            out[path].set_arg(_SOURCE, was.args[_SOURCE])
    return out
