"""The /config/routing bank vocabulary: block counts and labels, and every token the
console accepts in each block, spelled as it writes them."""

from __future__ import annotations

# /config/routing/<KEY> block counts. OUT's four blocks are 4 wide with their own
# vocabulary; the rest are 8 wide, and IN/PLAY end with an AUX-bank block.
ROUTING_BLOCKS = {"IN": 5, "PLAY": 5, "AES50A": 6, "AES50B": 6, "CARD": 4, "OUT": 4}
_ROUTING_RANGES = {"AN": 4, "A": 6, "B": 6, "CARD": 4, "UIN": 4}   # 8-wide blocks per prefix
_AUX_BLOCK = ["AUX1-4", "AN1-2", "AN1-4", "AN1-6", "A1-2", "A1-4", "A1-6", "B1-2", "B1-4",
              "B1-6", "CARD1-2", "CARD1-4", "CARD1-6", "UIN1-2", "UIN1-4", "UIN1-6"]


def _eights(prefix: str, n: int) -> list[str]:
    return [f"{prefix}{8 * i + 1}-{8 * i + 8}" for i in range(n)]


def routing_vocab(key: str, block: str) -> list[str]:
    """Every token the console accepts on ``/config/routing/<key>`` at ``block``
    (``1-8``, ``AUX``, ``5-8`` …), in enumeration order."""
    if key not in ROUTING_BLOCKS:
        raise ValueError(f"routing key must be one of {', '.join(ROUTING_BLOCKS)}, got {key!r}")
    if key in ("IN", "PLAY"):
        if block == "AUX":
            return list(_AUX_BLOCK)
        return [t for p, n in _ROUTING_RANGES.items() for t in _eights(p, n)]
    if key == "OUT":
        lo = int(block.split("-")[0])
        half = 0 if lo in (1, 9) else 4   # 1-4/9-12 take the low halves, 5-8/13-16 the high
        out = []
        for p, n in (("AN", 4), ("A", 6), ("B", 6), ("CARD", 4), ("OUT", 2), ("P16", 2)):
            out += [f"{p}{8 * i + 1 + half}-{8 * i + 4 + half}" for i in range(n)]
        out += ["AUX/CR", "AUX/TB"]
        for p, n in (("UOUT", 6), ("UIN", 4)):
            out += [f"{p}{8 * i + 1 + half}-{8 * i + 4 + half}" for i in range(n)]
        return out
    out = [t for p, n in (("AN", 4), ("A", 6), ("B", 6), ("CARD", 4)) for t in _eights(p, n)]
    out += ["OUT1-8", "OUT9-16", "P161-8", "P169-16", "AUX/CR", "AUX/TB"]
    return out + _eights("UOUT", 6) + _eights("UIN", 4)


def routing_block_names(key: str) -> list[str]:
    """The block labels of a routing line, in field order (``1-8`` … ``AUX``)."""
    n = ROUTING_BLOCKS[key]
    if key == "OUT":
        return ["1-4", "5-8", "9-12", "13-16"]
    names = _eights("", 4)
    return names[:n] if n <= 4 else names + (["AUX"] if key in ("IN", "PLAY") else _eights("", 6)[4:])
