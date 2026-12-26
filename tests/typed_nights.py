"""A generated night (``tests/night_inputs.py``) as a person types it: its names, spellings and
folders, a band's newest pull beside older ones, and a scene file with something wrong in it."""

import json
import random
import re
from collections.abc import Callable, Container
from pathlib import Path

from tests.edit_inputs import LINKS
from tests.night_desk import paired
from tests.night_inputs import Night, a_band, a_filter, header_of, named
from x32scene import Scene
from x32scene.services.recall import as_written
from x32scene.services.snippet_filter import filtered_snippet

NAMES = ("House", "Kit/OH", "Blåser", "it's on", "a|b", "#1", "100%", " Lead", "LEAD", "x", "-", "3", "strip",
         "base", "16 characters ok", "a  b", "`x`", "*", "$HOME", "\\", "null")
LETTERS = "abcXYZ019 -'&()#%|_.,åéß"
KEYS = ("red", "Blue", "GOLD", "a", "7", "b-2", "x_y", "night", "state", "base2", "house", "Band-1_a")
NEWEST, OLDER = "2026-02-03 040506", ("2025-12-31 235959", "2026-02-03 040505")


def _some_lines(rnd: random.Random, text: str, change: Callable[[str], str], often: int) -> str:
    lines = text.splitlines()
    for at in rnd.sample(range(1, len(lines)), often):
        lines[at] = change(lines[at])
    return "\n".join(line for line in lines if line) + "\n"


# what may be wrong with a scene file: the text it then has, None for no file at all
FAULTS: dict[str, Callable[[random.Random, str], str | None]] = {
    "no file": lambda rnd, text: None,
    "CRLF": lambda rnd, text: text.replace("\n", "\r\n"),
    "Latin-1": lambda rnd, text: text.replace('"', '"\udce9', 1),
    "empty": lambda rnd, text: "",
    "a snippet": lambda rnd, text: '#4.0# "x" 4 1 0 0 1\n/ch/01/eq ON\n',
    "no header": lambda rnd, text: text.split("\n", 1)[1],
    "lines missing": lambda rnd, text: _some_lines(rnd, text, lambda line: "", rnd.choice((1, 30, 300))),
    "a line twice": lambda rnd, text: text + rnd.choice(text.splitlines()[1:]) + "\n",
    "a line no desk has": lambda rnd, text: text + "/ch/33/mix ON -3.0 ON +0 OFF -oo\n",
    "a value missing": lambda rnd, text: _some_lines(rnd, text, lambda line: line.rsplit(" ", 1)[0], 1),
    "a value too many": lambda rnd, text: _some_lines(rnd, text, lambda line: f"{line} 1", 1),
}


def a_name(rnd: random.Random, taken: Container[str] = ()) -> str:
    while True:
        name = (rnd.choice(NAMES) if rnd.random() < 0.5
                else "".join(rnd.choices(LETTERS, k=rnd.randint(1, 16))))
        if name.strip() and name not in taken:
            return name


def respelled(rnd: random.Random, entry: dict) -> dict:
    """``entry``'s filter and strips in other letter case, order and spacing, some strips in one string."""
    def odd(word: str) -> str:
        word = rnd.choice((word, word.upper(), word.lower(), word.title(), word.replace(" ", "  ")))
        return f"{rnd.choice(('', ' '))}{word}{rnd.choice(('', ' '))}"
    strips = [rnd.choice((s, s.upper(), re.sub(r"(?<=[a-z])(\d)(?!\d)", r"0\1", s), f" {s}")) for s in entry["strips"]]
    while len(strips) > 1 and rnd.random() < 0.5:
        last = strips.pop()
        strips[rnd.randrange(len(strips))] += rnd.choice((",", ", ")) + last
    return {"filter": rnd.sample([odd(f) for f in entry["filter"]], len(entry["filter"])),
            "strips": rnd.sample(strips, len(strips))}


def selected(entry: dict, scene: Scene) -> set[str]:
    """The lines of ``scene`` a cue or protect entry names."""
    return set(as_written(filtered_snippet(scene, header_of(entry)).scene))


def nothing_to_settle(rnd: random.Random, night: Night) -> Night:
    """``night`` with nothing in its way but what its bands leave: its house's links on every band,
    both sides of each in every cue that names one, and a protect entry that selects no line of any row."""
    for band in night.bands.values():
        for line in LINKS.values():
            band.get(line).set_fields(night.house.get(line).padded_fields())
    for cue in night.plan["cues"]:
        cue["strips"] = list(cue["strips"])
        for family, line in LINKS.items():
            for i, linked in enumerate(night.house.get(line).args):
                sides = [n for n in (2 * i + 1, 2 * i + 2) if f"{family}/{n:02d}" in named(cue)]
                if linked == "ON" and len(sides) == 1:
                    cue["strips"].append(f"{family[1:]}{4 * i + 3 - sides[0]}")
    for scene in (night.house, *night.bands.values()):
        paired(scene)
    rows = night.rows().values()
    entry = a_filter(rnd)
    while any(set(row.lines) & selected(entry, night.bands[row.band]) for row in rows):
        entry = a_filter(rnd)
    night.plan["protect"] = [entry]
    return night


class Typed:
    """``night`` on disk in ``folder``: ``path`` is its plan and ``plan`` what that says, ``cues``
    and ``keys`` what the night's cues and bands are called there. ``fault``, one of ``FAULTS``, is
    done to the scene of ``faulty``, a band or the base."""

    def __init__(self, rnd: random.Random, night: Night, folder: Path, *, fault: str | None = None,
                 pulls: str | None = None):
        self.night, self.folder, self.fault = night, folder, fault
        self.cues: dict[str, str] = {}
        for cue in night.plan["cues"]:
            self.cues[cue["name"]] = a_name(rnd, list(self.cues.values()))
        self.keys = dict(zip(night.bands, rnd.sample(KEYS, len(night.bands)), strict=True))
        self.show = a_name(rnd).replace("/", "-").replace("\\", "-")
        self.base = a_name(rnd) if rnd.random() < 0.8 else None
        self.pulls = pulls or rnd.choice((None, "pulls", "kept/pulls"))
        self.faulty = rnd.choice(["base", *self.keys.values()]) if fault else None
        self.plan = {
            "show": self.show, "base": {"name": self.base} if self.base else {},
            "bands": {self.keys[key]: {"recall": [self.cues[cue] for cue in band["recall"]]}
                      for key, band in night.plan["bands"].items()},
            "cues": [{"name": self.cues[cue["name"]], "from": self.keys[cue["from"]], **respelled(rnd, cue)}
                     for cue in night.plan["cues"]],
            "protect": [respelled(rnd, entry) for entry in night.plan["protect"]], "_why": ["a note"]}
        if self.pulls:
            self.plan["pulls"] = rnd.choice((self.pulls, str(folder / self.pulls)))
        for key, scene in {"base": night.house, **{self.keys[k]: s for k, s in night.bands.items()}}.items():
            self._place(rnd, key, scene.dump())
        self.path = folder / rnd.choice(("plan.json", "my show.json", "it's.json"))
        self.save()

    def _place(self, rnd: random.Random, key: str, text: str) -> None:
        """The scene ``key`` is read from, under the name the plan has or as its newest pull."""
        at = self.folder / rnd.choice(("", "scenes", "Scènes of 2026")) / f"{rnd.choice((key, f'a b {key}'))}.scn"
        entry = self.plan["base"] if key == "base" else self.plan["bands"][key]
        entry["scene"] = rnd.choice((str(at.relative_to(self.folder)), str(at)))
        if key == self.faulty:
            text = FAULTS[self.fault](rnd, text)
        elif self.pulls and rnd.random() < 0.4:
            other = a_band(rnd, self.night.house).dump()
            stamped = [f"{key} {old}.scn" for old in OLDER]
            for name in (*stamped, f"{key}_ 2027-01-01 000000.scn", f"{key} 2027-13-01 000000.scn",
                         f"{key} 2027-01-01 000000.scn.bak", "_found 2027-01-01 000000.scn"):
                _write(self.folder / self.pulls / name, other)
            _write(at, other)
            at = self.folder / self.pulls / f"{key} {NEWEST}.scn"
        if text is not None:
            _write(at, text)

    def save(self, **keys) -> None:
        self.plan |= keys
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8", "surrogateescape"))
