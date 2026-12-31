"""Generated loads: a desk, the file put on it, and what the desk does with each write."""

import functools
import os
import random
import re
from dataclasses import dataclass, field

from tests.load_desk import Desk
from x32scene.model import Scene
from x32scene.services.load_keep import Keep
from x32scene.tables_steps import field_steps, nearest_steps

_FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
_FILE = re.compile(
    r"^(#4|/(config/((ch|aux|fx|bus|mtx)link|linkcfg)|ch/0[1-4]/(config|preamp|gate|dyn|eq/[1-4]|mix"
    r"|mix/0[1-4]|grp)|bus/0[1-4]/(config|dyn|eq/1|mix)|headamp/00[0-7]|main/st/(mix|dyn)"
    r"|fx/1|fx/1/par) )")
_FADERS = ("-12.5", "-30.0", "+2.0", "-oo")


@functools.lru_cache(maxsize=1)
def _base() -> str:
    with open(_FIXTURE, encoding="utf-8") as fh:
        return fh.read()


@dataclass
class LoadCase:
    desk: str
    file: str
    does: dict                      # Desk's keyword arguments
    passes: int = 3
    keep: Keep | None = None
    rounds: set[str] = field(default_factory=set)   # paths the desk stores on its steps

    def start(self) -> Desk:
        return Desk(self.desk, **self.does)


def typed_value(rnd: random.Random, steps) -> str:
    """A number in the field's range, spelled as a person types one."""
    lo, hi = sorted((steps.first, steps.last))
    v = rnd.choice([rnd.uniform(lo, hi), steps.value(rnd.randrange(steps.count))])
    text = f"{min(max(v, lo), hi):.{rnd.choice([0, 1, 2, 4])}f}"
    return text if lo <= float(text) <= hi else f"{lo:g}"


def _edit(rnd: random.Random, ln) -> None:
    stepped = [i for i in range(len(ln.args)) if field_steps(ln.path, len(ln.args), i)]
    if re.search(r"/mix(/\d\d)?$", ln.path) and rnd.random() < 0.6:
        ln.set_arg(*rnd.choice([(0, "OFF" if ln.args[0] == "ON" else "ON"),
                                (1, rnd.choice(_FADERS))]))
    elif stepped:
        for i in rnd.sample(stepped, rnd.randint(1, len(stepped))):
            ln.set_arg(i, typed_value(rnd, field_steps(ln.path, len(ln.args), i)))
    elif ln.path.startswith("/headamp/"):
        ln.set_arg(*rnd.choice([(0, "+31.5"), (1, "OFF" if ln.args[1] == "ON" else "ON")]))
    elif "link" in ln.path:
        i = rnd.randrange(len(ln.args))
        ln.set_arg(i, "OFF" if ln.args[i] == "ON" else "ON")


def _stored(rnd: random.Random, ln, how: str) -> str:
    """The line a desk stores for ``ln``: on its nearest steps, or one field elsewhere."""
    kept = Scene.parse(ln.raw + "\n").lines[0]
    for i in range(len(kept.args)):
        kept.set_arg(i, rnd.choice(nearest_steps(ln.path, ln.args, i) or (ln.args[i],)))
    if how == "wrong":
        i = rnd.randrange(len(kept.args))
        steps = field_steps(ln.path, len(ln.args), i)
        kept.set_arg(i, steps.text(steps.value(rnd.randrange(steps.count))) if steps else "OFF")
    return kept.raw


def load_case(rnd: random.Random) -> LoadCase:
    desk = Scene.parse(_base())
    file = Scene([ln for ln in Scene.parse(_base()).lines if _FILE.match(ln.raw)])
    body = [ln for ln in file.lines if ln.path.startswith("/")]
    for ln in rnd.sample(body, rnd.randint(0, 8)):
        _edit(rnd, ln)
    for ln in rnd.sample(body, rnd.randint(0, 3)):
        _edit(rnd, desk.get(ln.path))
    changed = [ln for ln in body if ln.raw != desk.get(ln.path).raw]
    snap, rounds = {}, set()
    for ln in changed:
        how = rnd.choices(["rounds", "verbatim", "wrong"], [6, 3, 1])[0]
        if how != "verbatim":
            snap[ln.path] = _stored(rnd, ln, how)
        if how == "rounds":
            rounds.add(ln.path)
            if rnd.random() < 0.2:
                desk.get(ln.path).take(Scene.parse(snap[ln.path] + "\n").lines[0])
    pick = [ln.path for ln in changed or body]
    does = {"snap": snap, "drop_writes": rnd.sample(pick, rnd.randint(0, min(2, len(pick)))),
            "mute_first_read": rnd.sample(pick, 1) if rnd.random() < 0.1 else ()}
    if rnd.random() < 0.2:
        hit, other = rnd.choice(pick), rnd.choice(body).path
        does["effects"] = {hit: {other: rnd.choice([file, desk]).get(other).raw}}
    keep = None
    if rnd.random() < 0.4:
        keep = Keep(buses=rnd.sample([1, 2, 3, 4], rnd.randint(0, 1)),
                    globs=rnd.sample(["/ch/01/eq/*", "/headamp/*", "/ch/03/*", "/ch/02/dyn"], 1))
    return LoadCase(desk.dump(), file.dump(), does, rnd.randint(1, 3), keep, rounds)
