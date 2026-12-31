"""What a value of a line sets on the desk of a generated night: a channel's gain, a setting of an effect, the
input a strip has, one switch of several. Worked out from the lines alone, by the console's rules."""

import itertools
import random
import re
from collections.abc import Iterator

from tests.night_changes import Aim, an_input
from x32scene.model import Line

Held = dict[str, tuple[str, ...]]
Place = tuple[int, int | None]   # a value of a line, or one switch of it

BANKS = {"AN": 32, "A": 48, "B": 48, "CARD": 32, "AUX": 6}   # in the order a user-in slot counts them
FIRST = dict(zip(BANKS, itertools.accumulate(BANKS.values(), initial=1), strict=False))
CHANNELS = [f"/ch/{n:02d}/config" for n in range(1, 33)]
SOURCE = 3
_PATCHED = re.compile(r"/(ch|auxin)/\d\d/config")
_OF_EFFECT = re.compile(r"/fx/\d/(par|source)")


def places(was: tuple[str, ...], now: tuple[str, ...]) -> Iterator[Place]:
    """Where a line has moved."""
    for i, (a, b) in enumerate(zip(was, now, strict=True)):
        if b.startswith("%"):
            yield from ((i, k) for k in range(len(b)) if a[k] != b[k])
        elif a != b:
            yield i, None


def value(args: tuple[str, ...], place: Place) -> str:
    i, k = place
    return args[i] if k is None else args[i][k]


def put(args: tuple[str, ...], place: Place, new: str) -> tuple[str, ...]:
    i, k = place
    return (*args[:i], new if k is None else args[i][:k] + new + args[i][k + 1:], *args[i + 1:])


def jack(held: Held, config: str) -> tuple[str, int] | None:
    """The bank and the input of it that the slot of ``config`` is on; None for a slot on none."""
    slot = int(held[config][SOURCE])
    if not 1 <= slot <= 38:
        return None
    first = (slot - 1) // 8 * 8 + 1
    block = held[f"/config/routing/IN/{'AUX' if first == 33 else f'{first}-{first + 7}'}"][0]
    bank, start, end = re.fullmatch(r"([A-Z]+)(\d+)-(\d+)", block).groups()
    if (n := int(start) + slot - first) > int(end):   # a block of two or four leaves the other aux jacks as they are
        return "AUX", slot - first + 1
    return bank, n


def heard(held: Held, config: str) -> str:
    """The input the strip of ``config`` has, as ``AN9`` or ``B1``, or what it has for one."""
    bank, n = jack(held, config) or ("slot", int(held[config][SOURCE]))
    if bank == "UIN":
        bank, n = "user", int(held["/config/userrout/in"][n - 1])
        for name, first in FIRST.items():
            if first <= n < first + BANKS[name]:
                bank, n = name, n - first + 1
                break
    return f"{bank}{n}" if n else "OFF"


def amp(held: Held, config: str) -> str | None:
    """The head amp line the channel of ``config`` reads."""
    if m := re.fullmatch(r"(AN|A|B)(\d+)", heard(held, config)):
        return f"/headamp/{ {'AN': -1, 'A': 31, 'B': 79}[m[1]] + int(m[2]):03d}"
    return None


def reader(file: Held, on: Held, line: str) -> str | None:
    """The channel of ``file`` whose gain ``line`` is: the lowest that reads it ``on`` the desk too, or in ``file``."""
    reads = [config for config in CHANNELS if amp(file, config) == line]
    return next((config for config in reads if amp(on, config) == line), reads[0] if reads else None)


def is_so(file: Held, on: Held, line: str, place: Place) -> bool:
    """Whether what ``place`` of ``line`` says in ``file`` is so ``on`` the desk: the channel has the gain, on
    whatever head amp it is, the strip the input, by whatever slot, the effect the setting."""
    there = line
    if line.startswith("/headamp/"):
        channel = reader(file, on, line)
        there = amp(on, channel) if channel else line if all(amp(on, config) != line for config in CHANNELS) else None
    elif place[0] == SOURCE and _PATCHED.fullmatch(line):
        return heard(file, line) == heard(on, line)
    elif _OF_EFFECT.fullmatch(line) and file[line[:5]] != on[line[:5]]:
        return False
    return there is not None and value(on[there], place) == value(file[line], place)


def missed(file: Held, on: Held, line: str, places: list[Place]) -> tuple[str, tuple[str, ...]] | None:
    """What the desk ``on`` lacks of ``file``'s values at ``places`` of ``line``, as a line and its values: a gain
    beside the one its channel has there, an effect for its settings, no slot that gives the same input."""
    have = on[line]
    if line.startswith("/headamp/") and (channel := reader(file, on, line)) and (there := amp(on, channel)):
        have = on[there]
    elif _OF_EFFECT.fullmatch(line) and file[line[:5]] != on[line[:5]]:
        return line[:5], file[line[:5]]
    elif _PATCHED.fullmatch(line) and heard(file, line) == heard(on, line):
        have = put(have, (SOURCE, None), file[line][SOURCE])
    now = have
    for place in places:
        now = put(now, place, value(file[line], place))
    return (line, now) if now != have else None


def a_thing(rnd: random.Random, aim: Aim) -> list[list[str]]:
    """An edit of what a hand can make another thing: a gain, an input, or an effect's type, feed or setting."""
    channel, slot = aim.channel(), str(rnd.randint(1, 4))
    gain, put = ["set-headamp", channel, "--gain", str(rnd.randint(0, 40))], ["set-input", channel, an_input(rnd, channel)]
    return rnd.choice(([gain], [gain], [put], [put, gain], [["set-fx", slot, "--type", rnd.choice(("HALL", "PLAT")), "--source", "MIX9,MIX10"]],
                       [["set-fx", "1", "--set", f"Decay={rnd.choice(('2.0', '3.1'))}"]]))


def made_another(rnd: random.Random, file: Held, lines: dict[str, str], on: Held, line: str) -> tuple[str, list[str]] | None:
    """A line of the desk and its fields, after which what ``line`` sets in ``file`` is another thing there, or one more
    switch of it is moved."""
    def turned(path: str, i: int, new: str) -> tuple[str, list[str]]:
        fields = Line.parse(lines[path]).padded_fields()
        return path, [*fields[:i], new, *fields[i + 1:]]
    def user_in(config: str, n: int) -> tuple[str, list[str]] | None:
        at = jack(on, config)
        return turned("/config/userrout/in", at[1] - 1, f" {n}") if at and at[0] == "UIN" else None
    if line.startswith("/headamp/") and (channel := reader(file, on, line)):
        return rnd.random() < 0.3 and user_in(channel, rnd.randint(1, 80)) or turned(channel, SOURCE, f" {rnd.randint(1, 40)}")
    typed = re.fullmatch(r"([A-Z]+)(\d+)", heard(file, line)) if _PATCHED.fullmatch(line) else None
    if typed and typed[1] in BANKS and rnd.random() < 0.5 and (way := user_in(line, FIRST[typed[1]] + int(typed[2]) - 1)):
        return way   # the input it was given in the file, by the slot it has
    if _PATCHED.fullmatch(line) and 1 <= (slot := int(file[line][SOURCE])) <= 32:
        first = rnd.choice((1, 9, 17))
        return turned("/config/routing/IN", (slot - 1) // 8, f" {rnd.choice(('AN', 'A', 'UIN', 'CARD'))}{first}-{first + 7}")
    if re.match(r"/fx/\d", line):
        return turned(line[:5], 0, f" {rnd.choice(('AMBI', 'DLY', 'VRM', 'PLAT'))}")
    if line.endswith("/grp"):
        i = rnd.randrange(2)
        was = Line.parse(lines[line]).args[i]
        k = rnd.randrange(1, len(was))
        return turned(line, i, f" {was[:k]}{1 - int(was[k])}{was[k + 1:]}")
    return None
