"""``user_in_readers`` over generated routing: each case is example.scn's routing, user-patch and
strip-config lines with generated values. The expected readers come from the generator's own
choice for each block, never from the routing resolver."""

import os
import random
import unittest
from collections import Counter

from x32scene import Scene
from x32scene.services.routing_out import user_in_readers
from x32scene.services.routing_userpatch import set_user_in

CASES = 3000
EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
_KEEP = ("/config/userrout/in ", "/config/routing")
_STRIPS = [("ch", n) for n in range(1, 33)] + [("auxin", n) for n in range(1, 9)]
_DIRECT = ["AN1-8", "A9-16", "B17-24", "CARD25-32", "A41-48"]
_UNWRITTEN = ["UIN0-7", "UIN", "UIN33-40"]
_AUX_DIRECT = ["AUX1-4", "AN1-2", "AN1-4", "AN1-6", "A1-2", "A1-4", "A1-6", "B1-2", "B1-4",
               "B1-6", "CARD1-2", "CARD1-4", "CARD1-6"]
_DESTS = [("AES50A", "AES50-A", 6), ("AES50B", "AES50-B", 6), ("CARD", "CARD track", 4)]
FORCED = (1, 8, 9, 16, 17, 24, 25, 32)


def _base() -> list[str]:
    with open(EXAMPLE, encoding="utf-8") as fh:
        return [ln for ln in fh.read().split("\n") if ln.startswith(_KEEP)]


BASE = _base()


def _input_line(rnd):
    """A /config/routing/IN or PLAY line and, per block, what it reads: ``first`` user-in slot
    for blocks 1-4, the user-in span for the AUX block, None for no user-in read."""
    toks, firsts = [], []
    for b in range(4):
        pick = rnd.random()
        if pick < 0.55:
            first = 8 * b + 1 if rnd.random() < 0.6 else 8 * rnd.randrange(4) + 1
            toks.append(f"UIN{first}-{first + 7}")
            firsts.append(first)
        else:
            toks.append(rnd.choice(_DIRECT if pick < 0.85 else _UNWRITTEN))
            firsts.append(None)
    pick = rnd.random()
    if pick < 0.5:
        span = rnd.choice((2, 4, 6))
        toks.append(f"UIN1-{span}")
    else:
        span = None
        toks.append(rnd.choice(_AUX_DIRECT) if pick < 0.95 else "UIN1-8")
    firsts.append(span)
    shape = rnd.random()
    if shape < 0.08:
        return None, []
    if shape < 0.18:
        keep = rnd.randrange(1, 5)
        toks, firsts = toks[:keep], firsts[:keep]
    elif shape < 0.25:
        toks.append(rnd.choice(["UIN1-8", "AUX1-4"]))
    return toks, firsts


def _reads(firsts, src: int) -> int | None:
    """The user-in slot input ``src`` reads through a bank, from the generator's choices."""
    if not 1 <= src <= 38 or (src - 1) // 8 >= len(firsts):
        return None
    b, off = (src - 1) // 8, (src - 1) % 8
    got = firsts[b]
    if got is None:
        return None
    if b < 4:
        return got + off
    return off + 1 if off < got else None


def _dest_line(rnd, n):
    toks, firsts = [], []
    for _ in range(n):
        pick = rnd.random()
        if pick < 0.4:
            first = 8 * rnd.randrange(4) + 1
            toks.append(f"UIN{first}-{first + 7}")
            firsts.append(first)
        else:
            toks.append(rnd.choice(["UIN0-7", "UIN", "UIN29-32", "UIN33-40"] if pick < 0.6
                                   else ["UOUT1-8", "OUT1-8", "A1-8", "P161-8"]))
            firsts.append(None)
    if rnd.random() < 0.1:
        return None, []
    shape = rnd.random()
    if shape < 0.1:
        cut = rnd.randrange(n)
        toks, firsts = toks[:cut], firsts[:cut]
    elif shape < 0.2:
        toks.append(rnd.choice(["UIN1-8", "UIN9-16", "UIN17-24", "UIN25-32"]))
    return toks, firsts


def _out_line(rnd):
    toks, firsts = [], []
    for b in range(4):
        high = b % 2
        pick = rnd.random()
        lo = 8 * rnd.randrange(4) + 1
        if pick < 0.45:
            first = lo + 4 * high
            toks.append(f"UIN{first}-{first + 3}")
            firsts.append(first)
        elif pick < 0.65:
            toks.append(f"UIN{lo + 4 * (1 - high)}-{lo + 4 * (1 - high) + 3}")
            firsts.append(None)
        else:
            toks.append(rnd.choice(["OUT1-4", "OUT5-8", "AN1-4", "UOUT5-8"]))
            firsts.append(None)
    if rnd.random() < 0.1:
        toks.append("UIN29-32")
    return (None, []) if rnd.random() < 0.1 else (toks, firsts)


def _strip_config(rnd, kind, n):
    """The config line, its label, and the input slot it names (None when it names none)."""
    name = rnd.choice(["", f"S{n}"])
    label = f"{kind} {n:02d}" + (f' "{name}"' if name else "")
    path = f"/{kind}/{n:02d}/config"
    pick = rnd.random()
    if pick < 0.05:
        return path, label, None
    if pick < 0.1:
        bad = rnd.choice(["x", f"+{n}", "".join(chr(0xFF10 + int(d)) for d in str(n))])
        return f'{path} "{name}" 1 YE {bad}', label, None
    if pick < 0.5:
        src = n if kind == "ch" else 32 + n
    elif pick < 0.9:
        src = rnd.randint(1, 38)
    else:
        src = rnd.choice([0, 39, 40, rnd.randint(41, 64)])
    return f'{path} "{name}" 1 YE {src}', label, src


def make_case(rnd):
    """(scene text, target slot, expected readers, the case's kinds)."""
    lines = list(BASE)
    kinds = set()
    switch = rnd.choice(["REC", "PLAY", "OFF", None])
    banks = {key: _input_line(rnd) for key in ("IN", "PLAY")}
    bank = "PLAY" if switch == "PLAY" else "IN"
    if bank == "PLAY":
        kinds.add("play")
    firsts = banks[bank][1]
    dests = {key: _dest_line(rnd, n) for key, _, n in _DESTS}
    dests["OUT"] = _out_line(rnd)
    slot = rnd.choice(FORCED) if rnd.random() < 0.4 else rnd.randint(1, 32)

    def put(path, toks):
        i = next((i for i, ln in enumerate(lines) if ln.split(" ", 1)[0] == path), None)
        new = None if toks is None else " ".join([path, *toks])
        if i is None and new is not None:
            lines.append(new)
        elif new is None and i is not None:
            del lines[i]
        elif i is not None:
            lines[i] = new

    put("/config/routing", None if switch is None else [switch])
    for key, (toks, _) in {**banks, **dests}.items():
        put(f"/config/routing/{key}", toks)
    strips, damaged = [], False
    for kind, n in _STRIPS:
        line, label, src = _strip_config(rnd, kind, n)
        lines.append(line)
        damaged |= src is None
        reads = None if src is None else _reads(firsts, src)
        if reads == slot:
            strips.append(label)
            if kind == "auxin":
                kinds.add("auxin")
            if src <= 32 and firsts[(src - 1) // 8] != 8 * ((src - 1) // 8) + 1:
                kinds.add("offset")
        if src and 33 <= src <= 38 and len(firsts) >= 5 and firsts[4] and src - 32 > firsts[4]:
            kinds.add("past span")
    readers = []
    for key, label, width in [*((k, lb, 8) for k, lb, _ in _DESTS), ("OUT", "XLR-out routing", 4)]:
        toks, firsts_d = dests[key]
        if any(t.startswith("UIN") and f is None for t, f in zip(toks or [], firsts_d, strict=False)):
            kinds.add("unwritten dest")
        for b, first in enumerate(firsts_d):
            if first is not None and first <= slot < first + width:
                readers.append(f"{label} {width * b + 1 + slot - first}")
    expected = strips + readers
    if damaged and any(_reads(firsts, s) == slot for s in range(1, 39)):
        kinds.add("damaged on a mapped slot")
    kinds |= {"dest"} if readers else set()
    kinds |= {"none"} if not expected else set()
    kinds |= {"two strips"} if len(strips) >= 2 else set()
    return "\n".join(lines) + "\n", slot, expected, kinds


class UserInReadersGeneratedTest(unittest.TestCase):
    def test_readers_match_the_generator(self):
        rnd = random.Random(1801)
        seen = Counter()
        for case in range(CASES):
            text, slot, expected, kinds = make_case(rnd)
            seen.update(kinds)
            sc = Scene.parse(text)
            self.assertEqual(user_in_readers(sc, slot), expected, (case, slot))
            set_user_in(sc, slot, "local 1")
            self.assertEqual(user_in_readers(sc, slot), expected, (case, slot))
        for kind in ("dest", "auxin", "none", "play", "offset", "past span",
                     "damaged on a mapped slot", "unwritten dest", "two strips"):
            self.assertGreaterEqual(seen[kind], 100, (kind, seen))


if __name__ == "__main__":
    unittest.main()
