"""What a report tells of a changed line, worked out from the values of the files and the desk apart from
the code that prints it, and a report read back: its headings, and what is under each by strip."""

import re

Lines = dict[str, tuple[str, ...]]   # every line of a scene or a desk as a snippet writes it, by path
SEND = re.compile(r"/(?:ch|auxin|fxrtn|bus|main)/\w+/mix/\d\d")
SOURCE = re.compile(r"/(?:ch|auxin)/\d\d/config")
INPUTS = ((1, 32, "Local input"), (33, 80, "AES50-A input"), (81, 128, "AES50-B input"),
          (129, 160, "USB Card (DAW)"), (161, 166, "Aux In"))
FIRST = {"AN": 1, "A": 33, "B": 81, "CARD": 129, "AUX": 161}
PAST_AUX = ("USB player L", "USB player R", *(f"FX {n}{side}" for n in range(1, 5) for side in "LR"),
            *(f"Bus {n}" for n in range(1, 17)))   # the channel source slots from 39
HEADINGS = {   # what brings a line -> the heading over the lines it brings
    "row": r'  row (\d+) "(.*)" brings (\d+)',
    "base": r'  row (1) "(.*)" brings (\d+), with the whole desk',
    "other": r'  row (\d+) "(.*)" is cut from \S+\'s scene and brings its value: (\d+) lines?',
    "own": r"  the ()()engineer's own, in no row by design: (\d+) lines?; the desk gets the base's.*",
    "nowhere": r"  in the ()()file only: (\d+) lines? no row of \S+ carries",
}


def _input(number: int) -> str:
    return next((f"{name} {number - first + 1}" for first, last, name in INPUTS if first <= number <= last),
                {167: "Talkback Int", 168: "Talkback Ext"}.get(number, "OFF"))


def behind(slot: str, lines: Lines) -> str:
    """The input a channel's source slot has: through its routing block, and the user patch if that is a
    ``UIN`` one; past the aux ins what the slot itself is."""
    n = int(slot)
    if not 1 <= n <= 38:
        return PAST_AUX[n - 39] if n else "OFF"
    bank = "PLAY" if lines["/config/routing/routswitch"] == ("PLAY",) else "IN"
    block = ("1-8", "9-16", "17-24", "25-32", "AUX")[(n - 1) // 8]
    kind, first, last = re.fullmatch(r"([A-Z]+)(\d+)-(\d+)", lines[f"/config/routing/{bank}/{block}"][0]).groups()
    at = int(first) + (n - 1) % 8
    if n > 32 and (kind == "AUX" or at > int(last)):
        return _input(128 + n)
    return _input(int(lines["/config/userrout/in"][at - 1]) if kind == "UIN" else FIRST[kind] - 1 + at)


def reads(path: str, i: int, line: tuple[str, ...], was: tuple[str, ...], lines: Lines) -> str:
    """How value ``i`` of ``line`` is told, ``lines`` the others beside it and ``was`` what it was before."""
    if SEND.fullmatch(path) and i < 2:
        return line[1] if line[0] == "ON" else "off" if was[0] == "ON" else f"off {line[1]}"
    if SOURCE.fullmatch(path) and i == 3:
        return behind(line[3], lines)
    if path == "/config/userrout/in":
        return _input(int(line[i]))
    if path.endswith("/on"):
        return "off" if line[i] == "ON" else "on"
    if path.endswith("/grp"):
        return " ".join(str(n) for n, bit in enumerate(line[i][:0:-1], start=1) if bit == "1") or "none"
    return {"ON": "on", "OFF": "off"}.get(line[i], line[i])


def another_effect(path: str, a: Lines, b: Lines) -> bool:
    """Whether ``path`` holds the settings of an effect that is not the same in ``a`` and ``b``."""
    slot = re.fullmatch(r"(/fx/\d)/par", path)
    return slot is not None and a[slot[1]] != b[slot[1]]


def told(block: str) -> dict[tuple[str, str, str], tuple[int, dict[str, str]]]:
    """{(what brings the lines, its row, that row's name): (how many it says, {strip: what is told of it, on
    one line, less what each value was})} of one scene's part of a report."""
    out, strips, strip = {}, {}, None
    for line in block.splitlines():
        if head := next(((kind, m) for kind, words in HEADINGS.items() if (m := re.fullmatch(words, line))), None):
            strips, strip = {}, None
            out[head[0], head[1][1], head[1][2]] = int(head[1][3]), strips
        elif m := re.fullmatch(r" {4}(\S.*?) {3,}(\S.*)", line):
            strip = m[1]
            strips[strip] = m[2]
        elif re.match(r" {4}\S", line):
            strip = None   # the row that would carry them
        elif strip:
            strips[strip] += line
    return {head: (count, {strip: re.sub(r" \(was (?:[^()]|\([^()]*\))*\)", " |", " ".join(text.split()))
                           for strip, text in strips.items()}) for head, (count, strips) in out.items()}


def of_strip(strips: dict[str, str], path: str) -> str:
    """What ``strips`` tell of the strip ``path`` is on, a linked bus's under the pair's too; "" when it is
    told by what moved alone, without the values."""
    if m := re.match(r"/(ch|auxin|fxrtn|bus|mtx|dca|main)/(\w+)", path):
        odd = int(m[2]) - 1 + int(m[2]) % 2 if m[1] in ("bus", "mtx") else 0
        label = rf"{m[1]} (?:{m[2]}|{odd:02d}-{odd + 1:02d})(?: .*)?"
    else:
        label = {"headamp": r"ch \d\d(?: .*)?|headamp", "fx": "fx", "outputs": "outputs"}.get(
            path.split("/")[1], "routing" if re.match("/config/(routing|userrout)/", path) else "config")
    texts = [text for strip, text in strips.items() if re.fullmatch(label, strip)]
    assert texts, (path, strips)
    return "" if any("|" not in text for text in texts) else f" {' '.join(texts)} "
