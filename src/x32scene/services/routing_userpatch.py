"""User-patch edits: a user-in slot's source, and the user-out slot a card record track reads,
by track. ``routing_edit.py`` edits the banks whose ``UIN`` and ``UOUT`` blocks point at the
slots."""

from __future__ import annotations

from ..model import Scene
from ..tables import decode_out_source, decode_source, routing_block_names
from .routing import record_map, slot_number, uout_start, userrout
from .routing_edit import SOURCE_KINDS, encode_input_source, typed_number
from .routing_out import user_out_readers


def set_user_in(scene: Scene, slot: int, source: str | int) -> tuple[str, str]:
    """Point user-in slot ``slot`` (1-32) at ``source``, an input in the words
    ``encode_input_source`` takes; returns the slot's source before and after in the words
    ``inputs`` prints. Everything that reads the slot changes with it, and no head amp
    travels."""
    if isinstance(slot, bool) or not isinstance(slot, int) or not 1 <= slot <= 32:
        raise ValueError(f"user-in slot must be 1-32, got {slot!r}")
    num = encode_input_source(source)
    ln = scene.get("/config/userrout/in")
    if ln is None:
        raise KeyError("no /config/userrout/in")
    ln.require(slot)
    before = userrout(scene, "in")[slot - 1]   # can refuse, so before the write
    ln.set_arg(slot - 1, str(num))
    return decode_source(before), decode_source(num)


_OUT_SOURCE_BY_NAME = {decode_out_source(n).lower(): n for n in range(209)}
_OUT_KINDS = {"output": (169, 16), "out": (169, 16), "p16": (185, 16), "aux out": (201, 6)}


def encode_out_source(text: str | int) -> int:
    """A user-out source number (0-208) from the words ``record-map`` prints
    (``"Output 9"``, ``"P16 5"``, ``"Aux Out 2"``, ``"Monitor L"``), the words
    ``encode_input_source`` takes, or a bare number."""
    if isinstance(text, bool):
        raise ValueError(f"user-out source must be a name or a number, got {text!r}")
    if (n := typed_number(text)) is not None:
        if not 0 <= n <= 208:
            raise ValueError(f"user-out source number must be 0-208, got {n}")
        return n
    key = " ".join(str(text).lower().split())
    if key in _OUT_SOURCE_BY_NAME:
        return _OUT_SOURCE_BY_NAME[key]
    kind, _, num = key.rpartition(" ")
    if kind in _OUT_KINDS and (k := slot_number(num)) is not None:
        base, size = _OUT_KINDS[kind]
        if not 1 <= k <= size:
            raise ValueError(f"{kind} sources run 1-{size}, got {num}")
        return base + k - 1
    if kind in SOURCE_KINDS and slot_number(num) is not None:
        return encode_input_source(key)
    raise ValueError(f"unknown user-out source {text!r}; use the words `record-map` prints "
                     "(Local input 5, Card 7, Output 9, P16 5, Aux Out 2, Monitor L), "
                     "local/aes50-a/aes50-b/card/aux N, or 0-208")


def record_slot(scene: Scene, track: int, *, fix: str | None = None) -> int:
    """The user-out slot (1-48) card record track ``track`` (1-32) reads through its
    ``/config/routing/CARD`` block; a block that is not UOUT has no slot and is refused,
    the refusal ending with ``fix`` when given, else the set-routing that re-patches it."""
    if isinstance(track, bool) or not isinstance(track, int) or not 1 <= track <= 32:
        raise ValueError(f"record track must be 1-32, got {track!r}")
    card = scene.get("/config/routing/CARD")
    if card is None:
        raise KeyError("no /config/routing/CARD")
    b = (track - 1) // 8
    card.require(b + 1)
    tok, label = card.args[b], routing_block_names("CARD")[b]
    fix = fix or f"set-routing CARD {label}=UOUT… re-patches it"
    if tok.rstrip("0123456789-") != "UOUT":
        raise ValueError(f"track {track}: CARD block {label} is {tok}, not a UOUT block, so no "
                         f"user-out slot feeds it; {fix}")
    start = uout_start("CARD", block=b, tok=tok)
    if start is None:
        raise ValueError(f"track {track}: CARD block {label} is {tok!r}, not a UOUT token the "
                         f"console writes (UOUT1-8 … UOUT41-48); {fix}")
    return start + (track - 1) % 8


def set_record(scene: Scene, track: int, source: str | int) -> str:
    """Point card record track ``track`` at ``source`` by writing the user-out slot its UOUT
    block reads; returns the source in the words ``record-map`` prints."""
    num = encode_out_source(source)
    slot = record_slot(scene, track)
    ln = scene.get("/config/userrout/out")
    if ln is None:
        raise KeyError("no /config/userrout/out")
    ln.set_arg(slot - 1, str(num))
    return decode_out_source(num)


def record_row(scene: Scene, track: int, before: str) -> dict:
    """Card record track ``track`` once written: its source ``before`` and after, its user-out
    slot, and every other destination that slot feeds (``user_out_readers``)."""
    slot = record_slot(scene, track)
    return {"track": track, "before": before, "after": dict(record_map(scene))[track],
            "slot": slot, "also_feeds": [r for r in user_out_readers(scene, slot)
                                         if r != f"CARD track {track}"]}
