"""JSON rendering for the CLI — presentation layer, like _views but for machines."""

from __future__ import annotations

import json
import math

from pw_foundation.exceptions import InvalidInputError

from . import _views
from . import _views_ports as _ports
from ._views_desk import clock_text
from .model import Scene
from .services import describe as _describe
from .services import fx as _fx
from .services.console import console_sections
from .services.desk import DeskInfo, state_words
from .services.meters import Peaks, slot_names, to_db
from .services import history as _history
from .services.matrix import Matrix
from .services import groups as _groups
from .services import routing as _routing
from .services.diff import Change
from .services.load import LoadPlan, LoadResult
from .services.preflight import Finding
from .services import preset_library as _presetlib
from .tables import ROUTING_BLOCKS, SOURCE_DOMAINS, decode_tap, routing_block_names, routing_vocab
from .tables_fx import FX_DISPLAY_TYPE, FX_ENUM_VALUES, FX_SIDE_RACK_TYPES, FX_TYPES, decode_fx
from .services.show import Show
from .services.snippets import Snippet
from .services.watch import Changed, Summary


def dump(doc: dict) -> None:
    print(json.dumps(doc, indent=2))


def dump_line(doc: dict) -> None:
    """One JSON-lines record, flushed so a reader sees it as it happens."""
    print(json.dumps(doc), flush=True)


def preflight_doc(findings: list[Finding], checked: dict[str, int] | None = None) -> dict:
    return {"ok": not any(f.severity == "FAIL" for f in findings),
            "findings": [{"severity": f.severity, "area": f.area,
                          "message": f.message, "path": f.path} for f in findings],
            "checked": dict(checked or {})}


def presets_ok(results: list[_presetlib.PresetCheck]) -> bool:
    return not any(r.status in (_presetlib.DRIFT, _presetlib.UNREADABLE) for r in results)


def presets_diff_doc(results: list[_presetlib.PresetCheck]) -> dict:
    return {"ok": presets_ok(results),
            "presets": [{"file": r.file, "status": r.status, "name": r.name,
                         "channels": r.channels, "compared": r.compared,
                         "drift": [{"path": d.path, "preset": d.preset, "scene": d.scene}
                                   for d in r.drift],
                         "uncompared": r.uncompared, "skipped": r.skipped,
                         "reason": r.reason} for r in results],
            "counts": {s: sum(r.status == s for r in results) for s in _presetlib.STATUSES}}


def ports_doc(scene: Scene, bank: str = "main", stage: dict | None = None,
              *, physical: int | None = None) -> dict:
    return {"physical_outputs": physical,
            "outputs": _ports.ports_rows(scene, bank, stage, physical=physical)}


def diff_doc(changes: list[Change], scene: Scene | None = None) -> dict:
    """Path-level changes; with the after-side ``scene``, each also carries its group,
    what it is, and the named fields that moved."""
    if scene is None:
        return {"changes": [{"path": c.path, "before": c.before, "after": c.after}
                            for c in changes]}
    by_path = {c.path: c for c in changes}
    return {"changes": [
        {"path": d.path, "before": by_path[d.path].before, "after": by_path[d.path].after,
         "group": d.group, "label": d.label, "what": d.what, "note": d.note,
         "fields": [{"name": n, "before": b, "after": a} for n, b, a in d.fields]}
        for d in _describe.describe_all(scene, changes)]}


def history_doc(lib: list[tuple[str, Scene]], paths: list[str]) -> dict:
    return {"paths": {p: [{"scene": name, "line": raw} for name, raw in _history.history(lib, p)]
                      for p in paths}}


def inputs_doc(scene: Scene) -> dict:
    return {"switch": _routing.routing_switch(scene),
            "channels": [{"ch": cs.ch, "name": cs.name, "slot": cs.slot, "source": cs.source}
                         for cs in _routing.channel_sources(scene)]}


def record_map_doc(scene: Scene) -> dict:
    return {"tracks": [{"track": n, "source": src} for n, src in _routing.record_map(scene)],
            "card_sourced": [{"ch": cs.ch, "name": cs.name, "source": cs.source}
                             for cs in _routing.card_sourced_channels(scene)]}


def fx_doc(scene: Scene) -> dict:
    return {"slots": [{"slot": f.slot, "code": f.code, "name": f.name,
                       "source": f.source, "params": f.params, "verified": f.verified}
                      for f in _fx.read_fx(scene)]}


def groups_doc(scene: Scene) -> dict:
    names = _groups.dca_names(scene)
    return {"dca": [{"n": n, "name": names.get(n, ""), "members": members}
                    for n, members in _groups.dca_members(scene).items()],
            "mute_groups": [{"n": g, "members": members}
                            for g, members in _groups.mute_members(scene).items()]}


def _finite(level: float):
    """JSON has no Infinity token; represent a non-finite send level as the string "-oo"."""
    return level if math.isfinite(level) else "-oo"


def iem_doc(scene: Scene, bus: int) -> dict:
    return {"bus": bus, "sends": [{"strip": strip, "name": name,
                                   "level_db": _finite(level), "args": args}
                                  for level, strip, name, args in _views.iem_rows(scene, bus)]}


def iem_matrix_doc(m: Matrix) -> dict:
    return {"compare": m.compare,
            "columns": [{"bus": c.bus, "buses": list(c.buses), "label": c.label}
                        for c in m.columns],
            "rows": [{"strip": r.strip, "label": r.label,
                      "cells": {str(bus): {"level": c.level, "asym": c.asym,
                                           "before": c.before, "changed": c.changed}
                                for bus, c in r.cells.items()}}
                     for r in m.rows]}


def show_doc(show: Show) -> dict:
    return {"name": show.name, "writer": show.writer,
            "entries": [{"kind": e.kind, "index": e.index, "name": e.name, "args": e.args,
                         **e.decoded} for e in show.entries]}


def fx_types_doc(code: str | None) -> dict:
    if code is not None and code not in FX_TYPES:
        raise InvalidInputError(f"unknown FX type {code!r}")
    codes = list(FX_TYPES) if code is None else [code]
    return {"types": [{"code": c, "name": decode_fx(c),
                       "slots": "1-8" if c in FX_SIDE_RACK_TYPES else "1-4",
                       "display_type": FX_DISPLAY_TYPE[c],
                       "params": [{"name": n, "default": d,
                                   "values": list(FX_ENUM_VALUES[c][n])
                                   if n in FX_ENUM_VALUES.get(c, {}) else None}
                                  for n, d in
                                  zip(_fx.param_names(c), _fx.fx_defaults(c), strict=False)]}
                      for c in codes]}


def vocab_doc(what: str, key: str | None) -> dict:
    if what == "routing":
        keys = [key] if key else list(ROUTING_BLOCKS)
        return {"routing": {k: {label: routing_vocab(k, label) for label in routing_block_names(k)}
                            for k in keys}}
    if what == "taps":
        return {"taps": [{"number": i, "name": decode_tap(i)} for i in range(77)]}
    return {"sources": [{"from": lo, "to": hi, "label": label} for lo, hi, label in SOURCE_DOMAINS]
            + [{"from": 167, "to": 168, "label": "Talkback"}]}


def console_doc(scene: Scene) -> dict:
    return {"sections": [{"title": sec.title, "rows": [{"name": k, "value": v} for k, v in sec.rows]}
                         for sec in console_sections(scene)]}


def desk_doc(info: DeskInfo) -> dict:
    return {"ip": info.ip, "name": info.name, "model": info.model, "firmware": info.firmware,
            "state": state_words(info.stat), "stat": info.stat, "prefs": info.prefs,
            "show": info.show,
            "slots": None if info.slots is None else {
                k: [{"index": i, "name": n, "fields": e} for i, n, e in v]
                for k, v in info.slots.items()}}


def meters_doc(peaks: Peaks, scene: Scene | None) -> dict:
    return {"meter": peaks.meter, "frames": peaks.frames,
            "slots": [{"slot": k, "name": slot_names(scene, k), "peak": v,
                       "db": None if v <= 0 else round(to_db(v), 1)}
                      for k, v in peaks.peak.items()]}


def watch_change_doc(ev: Changed, scene: Scene) -> dict:
    change = diff_doc([Change(ev.path, ev.before, ev.after)], scene)["changes"][0]
    return {"event": "change", "time": clock_text(ev.at), **change}


def watch_summary_doc(summary: Summary, end: Scene, out: str | None, snip: Snippet | None,
                      written: bool) -> dict:
    """``out`` is the --snippet file when one was asked for; ``snip`` is what the net change
    made, None when there was none."""
    return {"event": "summary", "logged": summary.logged, "transient": summary.transient,
            "ignored": summary.ignored, "unanswered": summary.unanswered,
            "net": diff_doc(summary.net, end)["changes"],
            "snippet": None if out is None else {
                "file": out, "written": written,
                "lines": len(snip.scene.lines) - 1 if written and snip else 0,
                "skipped": snip.skipped if snip else []}}


def load_plan_doc(path: str, plan: LoadPlan) -> dict:
    """``before`` is the desk's line, None for a path it did not answer, ``after`` the file's."""
    return {"file": path, "dry_run": True, "writes": diff_doc(plan.writes)["changes"],
            "head_amps": diff_doc(plan.head_amps)["changes"], "unmutes": plan.unmutes,
            "unanswered": list(plan.unanswered), "kept": _kept_doc(plan.kept)}


def _kept_doc(kept: list[tuple[str, list[str]]]) -> list[dict]:
    return [{"what": w, "paths": list(ps)} for w, ps in kept]


def load_doc(path: str, result: LoadResult, target: Scene | None = None) -> dict:
    """With ``target``, the file loaded, each rounded line carries its named fields."""
    return {"file": path, "ok": result.ok, "passes": result.passes, "written": result.written,
            "stuck": diff_doc(result.stuck)["changes"], "unanswered": list(result.unanswered),
            "kept": _kept_doc(result.kept),
            "moved": diff_doc(result.moved)["changes"],
            "rounded": diff_doc(result.rounded, target)["changes"],
            "error": result.error, "interrupted": result.interrupted}
