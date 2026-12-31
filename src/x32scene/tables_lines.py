"""The parameter lines of a scene: every path the console writes, in its order."""

from __future__ import annotations

from collections.abc import Iterable

_DYN = ["dyn", "dyn/filter"]


def _eq(bands: int) -> list[str]:
    return ["eq", *(f"eq/{n}" for n in range(1, bands + 1))]


def _mix(sends: int) -> list[str]:
    return ["mix", *(f"mix/{n:02d}" for n in range(1, sends + 1))]


def _each(family: str, names: Iterable[object], subs: list[str]) -> list[str]:
    """Each of ``names`` in ``family`` with its ``subs``; an empty one is the strip's own line."""
    return [f"{family}/{name}/{sub}".rstrip("/") for name in names for sub in subs]


def _numbers(n: int) -> list[str]:
    return [f"{i:02d}" for i in range(1, n + 1)]


_CONFIG = [
    "chlink", "auxlink", "fxlink", "buslink", "mtxlink", "mute", "linkcfg", "mono", "solo",
    "talk", "talk/A", "talk/B", "osc", "userrout/out", "userrout/in",
    "routing", *(f"routing/{key}" for key in ("IN", "AES50A", "AES50B", "CARD", "OUT", "PLAY")),
    *_each("userctrl", "ABC", ["", "enc", "btn"]),
    "tape", "amixenable", "dp48", "dp48/assign", "dp48/link", "dp48/grpname",
]
_MAIN = ["config", *_DYN, "insert", *_eq(6), *_mix(6), "grp"]

SCENE_PATHS = tuple([
    *(f"/config/{sub}" for sub in _CONFIG),
    *_each("/ch", _numbers(32), ["config", "delay", "preamp", "gate", "gate/filter", *_DYN, "insert",
                                 *_eq(4), *_mix(16), "grp", "automix"]),
    *_each("/auxin", _numbers(8), ["config", "preamp", *_eq(4), *_mix(16), "grp"]),
    *_each("/fxrtn", _numbers(8), ["config", *_eq(4), *_mix(16), "grp"]),
    *_each("/bus", _numbers(16), _MAIN),
    *_each("/mtx", _numbers(6), ["config", "preamp", *_DYN, "insert", *_eq(6), "mix", "grp"]),
    *_each("/main", ("st", "m"), _MAIN),
    *_each("/dca", range(1, 9), ["", "config"]),
    *_each("/fx", range(1, 5), ["", "source", "par"]),
    *_each("/fx", range(5, 9), ["", "par"]),
    *_each("/outputs/main", _numbers(16), ["", "delay"]),
    *_each("/outputs/aux", _numbers(6), [""]),
    *_each("/outputs/p16", _numbers(16), ["", "iQ"]),
    *_each("/outputs/aes", _numbers(2), [""]),
    *_each("/outputs/rec", _numbers(2), [""]),
    *(f"/headamp/{n:03d}" for n in range(128)),
])
