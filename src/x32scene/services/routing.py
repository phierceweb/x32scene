"""Resolve X32 routing: channel input sources and the USB-card record map.

Two indirections this module untangles, both keyed by 8-wide blocks:

1. **Channel input.** ``/ch/NN/config`` ends with a source slot. Its block in the bank
   ``/config/routing`` selects (``/config/routing/IN``, or ``/PLAY`` under PLAY) is either
   ``UINk`` (look the slot up in ``/config/userrout/in``) or a direct domain
   (``ANk``/``Ak``/``Bk``/``CARDk``/``AUXk``).

2. **USB record map.** Each block in ``/config/routing/CARD`` names where 8 card sends
   come from — ``UOUTk`` dereferences ``/config/userrout/out``, decoded with the *output*
   enum. The result is the 32 tracks the DAW receives, in order.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import Line, Scene, slot_number
from ..tables import (AUX_BANK_USB, ROUTING_BLOCKS, SLOT_RETURNS, decode_out_source,
                      decode_source, routing_block_names, routing_vocab)


def unreadable_slot(scene: Scene, which: str) -> str | None:
    """What stops :func:`userrout` reading /config/userrout/``which``: the first slot holding
    no number, named with its line; None when every slot reads or the line is absent."""
    ln = scene.get(f"/config/userrout/{which}")
    for i, tok in enumerate(ln.args if ln else [], start=1):
        if slot_number(tok) is None:
            return f"{ln.path} slot {i} holds {tok!r}, not a number"
    return None


def userrout(scene: Scene, which: str) -> list[int]:
    """The /config/userrout/in (32) or /out (48) slot values; [] when the line is absent.
    ValueError with :func:`unreadable_slot`'s message for a token that is no number."""
    if (bad := unreadable_slot(scene, which)) is not None:
        raise ValueError(bad)
    ln = scene.get(f"/config/userrout/{which}")
    return [int(tok) for tok in ln.args] if ln else []


def block_start(block: str) -> int | None:
    """The number the ASCII digits before a routing token's first ``-`` spell (``UOUT9-16``
    -> 9, ``P161-8`` -> 161); None when there are none or too many to convert."""
    return slot_number("".join(c for c in block.split("-")[0] if c.isascii() and c.isdigit()))


def routing_blocks(scene: Scene, key: str) -> list[str]:
    """The block tokens on /config/routing/<key>; [] when the line is absent."""
    ln = scene.get(f"/config/routing/{key}")
    return list(ln.args) if ln else []


def _user_start(prefix: str, key: str, *, block: int, tok: str) -> int | None:
    names = routing_block_names(key)
    if (not tok.startswith(prefix) or block >= len(names)
            or tok not in routing_vocab(key, names[block])):
        return None
    return int(tok[len(prefix):].split("-")[0])


def uout_start(key: str, *, block: int, tok: str) -> int | None:
    """The first user-out slot of a UOUT token at 0-based block ``block`` of
    ``/config/routing/<key>``; None for another token, or a UOUT one the console does not
    write there (``UOUT``, ``UOUT0-7``)."""
    return _user_start("UOUT", key, block=block, tok=tok)


def uin_start(key: str, *, block: int, tok: str) -> int | None:
    """As :func:`uout_start`, for a UIN token: the first user-in slot it reads."""
    return _user_start("UIN", key, block=block, tok=tok)


def routing_switch(scene: Scene) -> str | None:
    """The ``/config/routing`` token as written, ``REC`` or ``PLAY`` from the desk; None
    without the line."""
    ln = scene.get("/config/routing")
    return ln.args[0] if ln and ln.args else None


def input_bank(scene: Scene) -> str:
    """``PLAY`` when ``/config/routing`` is exactly PLAY, else ``IN``: the
    ``/config/routing/<bank>`` line every channel slot resolves through."""
    return "PLAY" if routing_switch(scene) == "PLAY" else "IN"


PLAY_NOTE = "the routing switch is PLAY: sources resolve through the PLAY bank, not the IN bank"


def in_line_fault(scene: Scene, bank: str, *, short_only: bool = False) -> str | None:
    """What is wrong with ``/config/routing/<bank>`` when it does not carry its blocks:
    ``is missing``, or ``carries N block(s), not 5``. None for a whole line, and with
    ``short_only`` for one too long, which still reaches every slot."""
    line = scene.get(f"/config/routing/{bank}")
    if line is None:
        return "is missing"
    n, want = len(line.args), ROUTING_BLOCKS[bank]
    return None if n == want or short_only and n > want else f"carries {n} block(s), not {want}"


def _in_blocks(scene: Scene, bank: str | None = None) -> list[str]:
    return routing_blocks(scene, bank or input_bank(scene))


def unwritten_in_block(scene: Scene, slot: int, *, bank: str | None = None) -> str | None:
    """The token input ``slot`` reads through when the console does not write it at that
    block (``UIN``, ``UIN0-7``, ``A0-7``): such a slot has no source. None for a written
    token, or a block the line does not reach. ``bank`` reads ``IN`` or ``PLAY`` instead of
    the one the switch selects."""
    bank = bank or input_bank(scene)
    blocks, b = routing_blocks(scene, bank), (slot - 1) // 8
    if not 1 <= slot <= 40 or b >= len(blocks):
        return None
    tok = blocks[b]
    return None if tok in routing_vocab(bank, routing_block_names(bank)[b]) else tok


def _aux_past_span(scene: Scene, slot: int, bank: str | None = None) -> int | None:
    """The Aux In number an aux slot reads past its ``AUX`` token's span (``AN1-2`` remaps
    33-34, so 35-38 stay Aux In 3-6; ``AUX1-4`` means all six), else None."""
    blocks = _in_blocks(scene, bank)
    if 33 <= slot <= 38 and len(blocks) >= 5 and unwritten_in_block(scene, slot, bank=bank) is None:
        span = 6 if blocks[4].startswith("AUX") else int(blocks[4].rsplit("-", 1)[1])
        return 160 + slot - 32 if slot - 32 > span else None
    return None


def _unreached(scene: Scene, slot: int, bank: str | None = None) -> bool:
    """Routed slot 1-38 lies past the end of its bank's line, or the line is absent."""
    return 1 <= slot <= 38 and (slot - 1) // 8 >= len(_in_blocks(scene, bank))


def _uin_unread(scene: Scene, slot: int) -> bool:
    """The slot reads the user patch at an index ``/config/userrout/in`` does not hold."""
    idx = uin_in_index(scene, slot)
    return idx is not None and idx >= len(userrout(scene, "in"))


def uin_in_index(scene: Scene, slot: int, *, bank: str | None = None) -> int | None:
    """0-based /config/userrout/in index feeding ``slot``, honoring the UIN block's own range
    (``UIN9-16`` on bank 0 maps slot 1 -> index 8); None for a non-UIN or Aux In slot, for
    39-40, the USB player, and for a slot its routing line does not reach. ``bank`` as for
    :func:`unwritten_in_block`."""
    if (not 1 <= slot <= 38 or _unreached(scene, slot, bank)
            or unwritten_in_block(scene, slot, bank=bank) is not None
            or _aux_past_span(scene, slot, bank) is not None):
        return None
    blocks = _in_blocks(scene, bank)
    b = (slot - 1) // 8
    block = blocks[b]
    if block.rstrip("0123456789-") != "UIN":
        return None
    if (start := block_start(block)) is None:
        start = 8 * b + 1
    return start - 1 + (slot - 1) - 8 * b


_DIRECT_BASES = {"AN": 0, "A": 32, "B": 80, "CARD": 128, "AUX": 160}


def decode_direct_block(block: str, offset: int) -> int:
    """Source number at 0-based ``offset`` in a direct block, or 0 for a non-direct one.

    A block token names its own first input (``A17-24`` starts at AES50-A 17).
    """
    prefix = block.rstrip("0123456789-")
    base = _DIRECT_BASES.get(prefix)
    if base is None:
        return 0
    start = block_start(block)
    return base + (1 if start is None else start) + offset


def resolve_in_slot_number(scene: Scene, slot: int, *, bank: str | None = None) -> int:
    """Resolve a 1-based input slot to its physical source *number*, 0 = OFF. Slots 1-32 are
    the channel banks, 33-38 the aux ins; 39-40 (the USB player) and 41-64 read no routed
    input and give 0, as does a slot its routing line does not reach. Offset blocks
    (``A17-24``, ``UIN9-16``) and a partial ``AUX`` token (``AN1-2``) are honored. ``bank``
    as for :func:`unwritten_in_block`."""
    if (not 1 <= slot <= 38 or _unreached(scene, slot, bank)
            or unwritten_in_block(scene, slot, bank=bank) is not None):
        return 0
    if (aux := _aux_past_span(scene, slot, bank)) is not None:
        return aux
    idx = uin_in_index(scene, slot, bank=bank)
    if idx is not None:
        uin = userrout(scene, "in")
        return uin[idx] if 0 <= idx < len(uin) else 0
    blocks = _in_blocks(scene, bank)
    b = (slot - 1) // 8
    return decode_direct_block(blocks[b], (slot - 1) - 8 * b)


def resolve_in_slot(scene: Scene, slot: int) -> str:
    """Resolve a channel source slot (0-64) to a source label. Slots 39/40 are the aux
    bank's USB player and 41-64 the FX returns and buses, which no routed-input number names.
    ``?`` for a slot outside 0-64, for one whose block holds a token the console does not
    write or lies past the end of its routing line, and for a user-in slot the user patch
    does not hold."""
    if not 0 <= slot <= 64:
        return "?"
    named = AUX_BANK_USB.get(slot) or SLOT_RETURNS.get(slot)
    if named:
        return named
    if (unwritten_in_block(scene, slot) is not None or _unreached(scene, slot)
            or _uin_unread(scene, slot)):
        return "?"
    return decode_source(resolve_in_slot_number(scene, slot))


def config_slot(cfg: Line) -> int:
    """The source slot ending a ``/ch/NN/config`` line; ValueError naming the line when its
    last field is no number."""
    slot = slot_number(cfg.args[-1])
    if slot is None:
        raise ValueError(f"{cfg.path} ends in {cfg.args[-1]!r}, not a source slot")
    return slot


def channel_headamp_index(scene: Scene, ch: int) -> int | None:
    """The /headamp index feeding a channel, or None if its source has no head amp.

    Index is source number - 1 for sources 1-128, the local and AES50 inputs; no other
    source has one.
    """
    cfg = scene.get(f"/ch/{ch:02d}/config")
    if not cfg or not cfg.args:
        return None
    num = resolve_in_slot_number(scene, config_slot(cfg))
    return num - 1 if 1 <= num <= 128 else None


@dataclass
class ChannelSource:
    ch: int
    name: str
    slot: int
    source: str


def channel_sources(scene: Scene) -> list[ChannelSource]:
    out: list[ChannelSource] = []
    for ch in range(1, 33):
        cfg = scene.get(f"/ch/{ch:02d}/config")
        if not cfg or not cfg.args:
            continue
        name = cfg.args[0].strip('"')
        slot = config_slot(cfg)
        out.append(ChannelSource(ch, name, slot, resolve_in_slot(scene, slot)))
    return out


def record_map(scene: Scene) -> list[tuple[int, str]]:
    """The USB record tracks the DAW sees: [(track_no, source_label), ...]."""
    card = scene.get("/config/routing/CARD")
    uout = userrout(scene, "out")
    tracks: list[tuple[int, str]] = []
    blocks = list(card.args) if card else ["UOUT1-8", "UOUT9-16", "UOUT17-24", "UOUT25-32"]
    track_no = 1
    for b, block in enumerate(blocks):
        prefix = block.rstrip("0123456789-")
        start = block_start(block)
        start = 1 if start is None else start
        first = uout_start("CARD", block=b, tok=block)
        for off in range(8):
            k = start + off
            if prefix == "UOUT":
                slot = None if first is None else first + off
                src = decode_out_source(uout[slot - 1]) if slot and slot <= len(uout) else "?"
            elif prefix == "CARD":
                src = f"USB Card {k}"
            else:  # direct block: the factory-default card patch
                num = decode_direct_block(block, off)
                src = decode_source(num) if num else f"{block}:{k}"
            tracks.append((track_no, src))
            track_no += 1
    return tracks


def card_sourced_channels(scene: Scene) -> list[ChannelSource]:
    """Channels whose input is a USB card return (DAW playback / loopback / reamp)."""
    return [cs for cs in channel_sources(scene) if "Card" in cs.source]
