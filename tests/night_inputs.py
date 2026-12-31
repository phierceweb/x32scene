"""Generated nights, each from one seed: a house scene, bands made from it out of the fixtures'
own lines, cues whose filters are drawn by the names a plan spells, and the desk they are fired
on, kept as a dict of the lines it holds."""

import functools
import random
import re
from dataclasses import dataclass

from tests.edit_inputs import LINKS
from tests.night_bands import alt, base
from x32scene import Scene
from x32scene.model import Line
from x32scene.services.changeover import Row, cut
from x32scene.services.recall import as_written
from x32scene.services.snippet_filter import filtered_snippet, header_from_names
from x32scene.services.snippets import EVENTTYP_BITS, SnippetHeader
from x32scene.tables_steps import nearest_steps

STRIPS = {"ch": 32, "auxin": 8, "fxrtn": 8, "bus": 16, "mtx": 6, "dca": 8}
MAINS = ("main/st", "main/m")
PER_STRIP, WHOLE_DESK = EVENTTYP_BITS[:13], EVENTTYP_BITS[13:]
_NUMBERED = re.compile(rf"^/({'|'.join([*STRIPS, 'headamp'])})/\d+")
_SPEC = re.compile(r"([a-z/]+)(\d+)?(?:-(\d+))?")


def _shape(ln) -> tuple[str, int]:
    return _NUMBERED.sub(r"/\1/N", ln.path), len(ln.args)


@functools.cache
def _donors() -> dict[tuple[str, int], list[list[str]]]:
    """{a line with its strip number left out: how each strip of both fixtures has it}."""
    out: dict[tuple[str, int], list[list[str]]] = {}
    for ln in [*base().lines[1:], *alt().lines[1:]]:
        out.setdefault(_shape(ln), []).append(ln.padded_fields())
    return out


@functools.lru_cache(maxsize=None)
def _kept(path: str, args: tuple[str, ...]) -> tuple[str, ...]:
    last = -(sum(map(ord, path)) % 2)   # of two steps as near, one line's desk keeps the first and another's the last
    return tuple((nearest_steps(path, list(args), i) or (arg,))[last] for i, arg in enumerate(args))


@functools.lru_cache(maxsize=None)
def _between(path: str, args: tuple[str, ...]) -> bool:
    return any(len(nearest_steps(path, list(args), i)) > 1 for i in range(len(args)))


def between_steps(scene: Scene) -> set[str]:
    """The lines a snippet can carry of ``scene`` with a value as near to two of the desk's steps."""
    return {path for path, args in as_written(scene).items() if _between(path, tuple(args))}


def on_steps(ln: Line) -> None:
    """Make each value of ``ln`` the one a desk keeps for it."""
    if (kept := _kept(ln.path, tuple(ln.args))) != tuple(ln.args):
        ln.set_fields([f" {arg}" for arg in kept])


def _relinked(rnd: random.Random, scene: Scene, often: float) -> Scene:
    for line in LINKS.values():
        if rnd.random() < often:
            pairs = scene.get(line)
            for i in range(len(pairs.args)):
                pairs.set_arg(i, rnd.choice(("ON", "OFF")))
    return scene


def a_house(rnd: random.Random) -> Scene:
    """A fixture, some of its link lines shuffled."""
    return _relinked(rnd, rnd.choice((base, alt))(), 0.5)


def a_band(rnd: random.Random, house: Scene) -> Scene:
    """``house`` with none, some or many of its lines as another strip or fixture has them, a
    link line shuffled now and then, and half the time each value as a desk saves it."""
    band = _relinked(rnd, Scene.parse(house.dump()), 0.2)
    lines = band.lines[1:]
    for ln in rnd.sample(lines, min(len(lines), rnd.choice((0, 60, 400, 1200)))):
        ln.set_fields(rnd.choice(_donors()[_shape(ln)]))
    if rnd.random() < 0.5:
        for ln in band.lines[1:]:
            on_steps(ln)
    return band


def _strip_spec(rnd: random.Random) -> str:
    family = rnd.choice(("ch", "ch", "ch", "bus", *STRIPS, *MAINS))
    if family in MAINS or rnd.random() < 0.15:
        return family
    first, last = sorted(rnd.choices(range(1, STRIPS[family] + 1), k=2))
    return f"{family}{first}" if rnd.random() < 0.5 else f"{family}{first}-{last}"


def a_filter(rnd: random.Random) -> dict[str, list[str]]:
    """The ``filter`` and ``strips`` of a cue or a protect entry, as a plan spells them."""
    names = ["strip"] if rnd.random() < 0.3 else rnd.sample(PER_STRIP, rnd.choice((1, 1, 2, 5)))
    if rnd.random() < 0.3:
        names += rnd.sample(WHOLE_DESK, rnd.randint(1, 3))
    return {"filter": names, "strips": [_strip_spec(rnd) for _ in range(rnd.randint(1, 5))]}


def header_of(entry: dict) -> SnippetHeader:
    return header_from_names(entry.get("name", ""), entry["filter"], entry["strips"])


def named(entry: dict) -> set[str]:
    """The strips an entry's ``strips`` name, as paths, read here and not off the masks."""
    out = set()
    for spec in entry["strips"]:
        family, first, last = _SPEC.fullmatch(spec).groups()
        numbers = range(int(first or 1), int(last or first or STRIPS.get(family, 0)) + 1)
        out |= {f"/{family}"} if family in MAINS else {f"/{family}/{n:02d}" for n in numbers}
    return out


@dataclass(frozen=True)
class Night:
    house: Scene
    bands: dict[str, Scene]
    plan: dict   # as a person types it, its scenes named for their bands

    def rows(self) -> dict[str, Row]:
        return {cue["name"]: cut(self.house, self.bands[cue["from"]], number=n, band=cue["from"],
                                 header=header_of(cue))
                for n, cue in enumerate(self.plan["cues"], start=2)}

    def rows_of(self) -> dict[str, list[Row]]:
        rows = self.rows()
        return {key: [rows[cue] for cue in band["recall"]] for key, band in self.plan["bands"].items()}


def a_night(rnd: random.Random) -> Night:
    house = a_house(rnd)
    bands = {key: a_band(rnd, house) for key in ("red", "blue", "gold")[:rnd.choice((1, 2, 2, 3, 3))]}
    cues: list[dict] = []
    for n in range(rnd.randint(1, 6)):
        cue = {"name": f"cue {n}", "from": rnd.choice(list(bands))}
        while True:
            earlier = rnd.choice(cues) if cues and rnd.random() < 0.4 else a_filter(rnd)
            cue |= {key: earlier[key] for key in ("filter", "strips")}
            if len(filtered_snippet(bands[cue["from"]], header_of(cue)).scene.lines) > 1:
                break
        cues.append(cue)
    names = [cue["name"] for cue in cues]
    recalls = {key: rnd.sample(names, rnd.randint(1, len(names) // 2 + 1)) for key in bands}
    for name in names:
        if not any(name in recall for recall in recalls.values()):
            rnd.choice(list(recalls.values())).append(name)
    return Night(house, bands, {
        "show": "Generated", "base": {"scene": "house.scn", "name": "House"},
        "bands": {key: {"scene": f"{key}.scn", "recall": recalls[key]} for key in bands},
        "cues": cues, "protect": [a_filter(rnd) for _ in range(rnd.choice((0, 0, 1, 2)))]})


_KEPT = re.compile(r"/ch/\d\d/config|/bus/\d\d/config")   # with the head amps, what makes a file a whole console's


def on_a_few_strips(rnd: random.Random, night: Night) -> Night:
    """``night`` with every line of a third of its strips, pairs whole, and of others only what a
    file must have; each cue still carries something."""
    pairs = [{f"/{family}/{n:02d}", f"/{family}/{n + 1:02d}"} for family, last in STRIPS.items()
             for n in range(1, last, 2)] + [{f"/{main}"} for main in MAINS]
    keep = set().union(*rnd.sample(pairs, len(pairs) // 3))

    def cut_down(scene: Scene) -> Scene:
        def stays(path: str) -> bool:
            strip = re.match(r"/(dca|ch|auxin|fxrtn|bus|mtx)/(\d+)|/main/(st|m)", path)
            return strip is None or _KEPT.fullmatch(path) is not None or (
                f"/{strip[1]}/{int(strip[2]):02d}" if strip[1] else strip[0]) in keep
        return Scene([ln for ln in scene.lines if stays(ln.path)])

    for cue in night.plan["cues"]:
        rest = [pair for pair in pairs if pair & named(cue)]
        while len(filtered_snippet(cut_down(night.bands[cue["from"]]), header_of(cue)).scene.lines) < 2:
            keep |= rest.pop()
    return Night(cut_down(night.house), {key: cut_down(band) for key, band in night.bands.items()}, night.plan)


def desk(scene: Scene) -> dict[str, tuple[str, ...]]:
    """What a desk keeps of the lines of ``scene``, by the path a snippet writes each to."""
    return {path: _kept(path, tuple(args)) for path, args in as_written(scene).items()}


def fire(held: dict[str, tuple[str, ...]], rows: list[Row]) -> dict[str, tuple[str, ...]]:
    """``held`` once ``rows`` are fired in order."""
    for row in rows:
        held = held | desk(row.slice.scene)
    return held


def off(held: dict, want: dict) -> set[str]:
    return {path for path in held.keys() | want.keys() if held.get(path) != want.get(path)}
