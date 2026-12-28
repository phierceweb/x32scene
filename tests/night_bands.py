"""Bands sharing the fixtures' desk, for the show-plan tests. ``blue`` and ``red`` are the base
with edits made here, so what one leaves in the other follows from which edits its rows carry."""

import json
import os
import re
from pathlib import Path

from x32scene import Scene
from x32scene.services.channelfx import set_eq_band
from x32scene.services.headamp import set_channel_headamp
from x32scene.services.iem import set_iem_send
from x32scene.services.transforms import set_fader, set_mute

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def base() -> Scene:
    return Scene.load(os.path.join(FIX, "example.scn"))


def alt() -> Scene:
    return Scene.load(os.path.join(FIX, "example-alt.scn"))


# what a file of a whole console must have, then every line of the strips a small desk has
_SMALL = re.compile(r"#.*|/config/.*|/headamp/.*|/(ch|bus)/\d\d/config|"
                    r"/(ch/(0[1-35-9]|1[0-2]|2[02]|30)|(auxin|fxrtn|mtx)/01|bus/0[12]|main/(st|m)|dca/1|fx/1)(/.*)?")


def small(scene: Scene) -> Scene:
    """``scene`` as a desk of a few strips has it: a third of the lines."""
    return Scene([ln for ln in scene.lines if _SMALL.fullmatch(ln.path)])


def blue() -> Scene:
    sc = base()
    set_iem_send(sc, 5, 3, level_db=-20.0)
    set_iem_send(sc, 5, 4, level_db=-21.5)
    set_iem_send(sc, 6, 12, level_db=-9.0)
    set_fader(sc, 9, -3.0)
    set_eq_band(sc, 9, 2, gain=4.0)
    set_channel_headamp(sc, 9, gain_db=30.0)
    return sc


def red() -> Scene:
    sc = base()
    set_eq_band(sc, 9, 2, gain=-6.0)
    set_eq_band(sc, 10, 3, gain=2.0)
    set_mute(sc, 2)
    return sc


PLAN = {
    "show": "Night", "base": {"scene": "base.scn", "name": "House"},
    "bands": {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends"]},
              "red": {"scene": "red.scn", "recall": ["Red strips"]}},
    "cues": [
        {"name": "Blue sends", "from": "blue", "filter": ["Send 1-8"], "strips": ["ch5-7"]},
        {"name": "Blue strip", "from": "blue", "strips": ["ch9"],
         "filter": ["Preamp HA", "EQ", "Fader, Pan"]},
        {"name": "Red strips", "from": "red", "filter": ["EQ", "Mute"], "strips": ["ch2", "ch9-10"]},
    ],
}
BLUE_LEAVES = ["/ch/05/mix/03", "/ch/05/mix/04", "/ch/09/mix/fader", "/headamp/008"]   # in red
RED_LEAVES = ["/ch/02/mix/on", "/ch/10/eq/3"]                                          # in blue


def write_plan(folder: str | Path, scenes: dict[str, Scene] | None = None, **keys) -> str:
    """The plan with ``keys`` set over it, and the scenes it names, in ``folder``; ``scenes``
    replaces those of its keys."""
    for name, scene in ({"base": base(), "blue": blue(), "red": red()} | (scenes or {})).items():
        scene.save(os.path.join(folder, f"{name}.scn"))
    path = os.path.join(folder, "plan.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(PLAN | keys, fh)
    return path
