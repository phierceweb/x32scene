"""The show plan: every key, name and filter is checked before any scene is opened, so a
typo'd plan is refused rather than built without what it names."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..services.snippet_filter import header_from_names, needs_strips
from ..services.snippets import SnippetHeader, check_name
from ..tables import SHOW_NAME_MAX
from ._schema import PLAN_KEYS as BAND_PLAN_KEYS
from ._sections import _obj, _only

PLAN_KEYS = {"show", "base", "bands", "cues", "protect", "accept", "pulls"}
_CUE_KEYS = {"name", "from", "filter", "strips"}
BASE = "base"   # the whole-console scene's key, beside the bands' own
CUES_MAX = 99   # the desk's 100 rows, less the base's
_BAND_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class BandPlan:
    scene: Path
    recall: list[str]   # the cues that make this band, in firing order


@dataclass(frozen=True)
class CuePlan:
    source: str             # the band whose scene its lines are cut from
    header: SnippetHeader   # its name and its filter


@dataclass(frozen=True)
class ShowPlan:
    show: str
    base: Path
    base_name: str
    bands: dict[str, BandPlan]
    cues: list[CuePlan]
    protect: list[SnippetHeader]
    accept: list[str]
    pulls: Path | None
    folder: Path   # what a relative path in the plan is relative to


def _need(where: str, spec: dict, *keys: str) -> None:
    if missing := [k for k in keys if k not in spec]:
        raise ValueError(f"{where} needs {', '.join(missing)}")


def _text(where: str, value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{where} must be a string, got {value!r}")
    if not value.strip():
        raise ValueError(f"{where} is empty")
    return value


def _list(where: str, value: object, of: str = "") -> list:
    if not isinstance(value, list) or of and not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where} must be a list{of}, got {value!r}")
    return value


def _strings(where: str, value: object) -> list[str]:
    return [_text(f"{where}: an entry", v) for v in _list(where, value, " of strings")]


def _name(where: str, value: object) -> str:
    name = _text(where, value)
    try:
        check_name(name)
    except ValueError:
        raise ValueError(f"{where} holds a quote or a line break: {name!r}") from None
    if len(name) > SHOW_NAME_MAX:
        raise ValueError(f"{where} {name!r} is {len(name)} characters; the desk holds "
                         f"{SHOW_NAME_MAX}")
    return name


def _filter(where: str, spec: dict, name: str = "") -> SnippetHeader:
    """The header an entry's ``filter`` and ``strips`` spell."""
    _need(where, spec, "filter")
    categories = _strings(f"{where}: filter", spec["filter"])
    strips = _strings(f"{where}: strips", spec.get("strips", []))
    if not categories:
        raise ValueError(f"{where}: filter names no category")
    try:
        header = header_from_names(name, categories, strips)
    except ValueError as e:
        raise ValueError(f"{where}: {e}") from e
    if (category := needs_strips(header)) is not None:
        raise ValueError(f"{where}: {category} is recalled per strip: name the strips, such "
                         'as "strips": ["ch1-8", "bus9-10"]')
    return header


def _bands(spec: object, folder: Path) -> dict[str, BandPlan]:
    bands: dict[str, BandPlan] = {}
    taken = {BASE: "the base scene"}
    for key, band in _obj("bands", spec).items():
        if not _BAND_KEY.fullmatch(key):
            raise ValueError(f"band key {key!r} must be letters, digits, - and _, starting "
                             "with a letter or a digit")
        if key.lower() in taken:
            raise ValueError(f"band key {key!r} is taken by {taken[key.lower()]}: case does "
                             "not tell two apart")
        taken[key.lower()] = f"band {key}"
        where = f"band {key}"
        _only(where, _obj(where, band), {"scene", "recall"})
        _need(where, band, "scene", "recall")
        recall = _strings(f"{where}: recall", band["recall"])
        if not recall:
            raise ValueError(f"{where}: recall names no cue")
        if twice := [c for i, c in enumerate(recall) if c in recall[:i]]:
            raise ValueError(f"{where}: recall names {twice[0]!r} twice")
        bands[key] = BandPlan(folder / _text(f"{where}: scene", band["scene"]), recall)
    if not bands:
        raise ValueError("bands names no band")
    return bands


def _cues(spec: object, bands: dict[str, BandPlan]) -> list[CuePlan]:
    entries = _list("cues", spec)
    if len(entries) > CUES_MAX:
        raise ValueError(f"cues lists {len(entries)} cues; the desk has rows for {CUES_MAX} "
                         "after the base")
    cues: list[CuePlan] = []
    for n, cue in enumerate(entries, start=1):
        if "name" not in _obj(f"cue {n}", cue):
            _only(f"cue {n}", cue, _CUE_KEYS)
            _need(f"cue {n}", cue, "name")
        name = _name(f"cue {n}: name", cue["name"])
        where = f"cue {name!r}"
        if any(name == c.header.name for c in cues):
            raise ValueError(f"two cues are named {name!r}")
        _only(where, cue, _CUE_KEYS)
        _need(where, cue, "from")
        source = _text(f"{where}: from", cue["from"])
        if source not in bands:
            raise ValueError(f"{where}: no band {source!r}; the bands are {', '.join(bands)}")
        cues.append(CuePlan(source, _filter(where, cue, name)))
    return cues


def _check_recalls(bands: dict[str, BandPlan], cues: list[CuePlan]) -> None:
    names = [c.header.name for c in cues]
    for key, band in bands.items():
        if unknown := [c for c in band.recall if c not in names]:
            raise ValueError(f"band {key}: no cue {unknown[0]!r}; the cues are "
                             f"{', '.join(names)}")
    if orphans := [n for n in names if not any(n in b.recall for b in bands.values())]:
        raise ValueError(f"cue {orphans[0]!r} is in no band's recall")


def parse_plan(plan: dict) -> ShowPlan:
    """The show plan ``plan`` spells. Raises ValueError naming the entry for an unknown or
    missing key, a value of the wrong type, a name the desk cannot hold, a band or cue that
    is not there, or a filter the desk does not have."""
    if not isinstance(plan, dict):
        raise ValueError(f"a show plan must be an object, got {type(plan).__name__}")
    unknown = sorted(k for k in plan if k not in PLAN_KEYS and not k.startswith("_"))
    if unknown and set(unknown) <= BAND_PLAN_KEYS and not {"bands", "cues"} & set(plan):
        raise ValueError("this is a band plan: band-setup takes this. A show plan has show, "
                         "base, bands and cues")
    _only("plan", {k: None for k in unknown}, set())
    _need("a show plan", plan, "show", "base", "bands", "cues")
    show = _name("show", plan["show"])
    if "/" in show or "\\" in show:
        raise ValueError(f"show {show!r} holds a path separator, and names files")
    folder = Path(plan.get("_dir", "."))
    base = _obj("base", plan["base"])
    _only("base", base, {"scene", "name"})
    _need("base", base, "scene")
    bands = _bands(plan["bands"], folder)
    cues = _cues(plan["cues"], bands)
    _check_recalls(bands, cues)
    protect = []
    for n, entry in enumerate(_list("protect", plan.get("protect", [])), start=1):
        _only(f"protect {n}", _obj(f"protect {n}", entry), {"filter", "strips"})
        protect.append(_filter(f"protect {n}", entry))
    return ShowPlan(show=show, base=folder / _text("base: scene", base["scene"]),
                    base_name=_name("base: name", base.get("name", BASE)), bands=bands,
                    cues=cues, protect=protect,
                    accept=_strings("accept", plan.get("accept", [])),
                    pulls=folder / _text("pulls", plan["pulls"]) if "pulls" in plan else None,
                    folder=folder)
