"""FX rack read/edit.

``FX_PARAMS`` holds the parameter order for every effect type, each corroborated against a
line a console wrote; those read and write. The graphic EQs carry 31 ISO bands plus a master
per side; GEQ and GEQ2 write (band order desk-verified), TEQ and TEQ2 read only.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from ..model import HEADER_WIDTH, Scene, check_token
from ..tables_fx import (
    FX_DEFAULTS, FX_DISPLAY_TYPE, FX_ENUM_VALUES, FX_PARAMS, FX_SIDE_RACK_TYPES, FX_TYPES,
    GEQ_GAIN_DB, decode_fx, geq_param_names,
)
from .draft import Draft

FX_SOURCES = ("INS", *[f"MIX{n}" for n in range(1, 17)], "M/C")
_K_NOTATION = re.compile(r"(\d+)k(\d+)", re.ASCII)
_KHZ = re.compile(r"(\d+(?:\.\d+)?)k", re.ASCII)


_GEQ_NAMES = {"GEQ": geq_param_names(dual=False), "GEQ2": geq_param_names(dual=True),
              "TEQ": geq_param_names(dual=False), "TEQ2": geq_param_names(dual=True)}
_GEQ_WRITABLE = frozenset({"GEQ", "GEQ2"})


@dataclass
class FxSlot:
    slot: int
    code: str
    name: str
    source: str | None
    params: dict[str, str]  # empty if the type's layout is unknown
    verified: bool = False  # order corroborated against a real file (FX_PARAMS)


def read_fx(scene: Scene) -> list[FxSlot]:
    out: list[FxSlot] = []
    for n in range(1, 9):
        tline = scene.get(f"/fx/{n}")
        if not tline or not tline.args:
            continue
        code = tline.args[0]
        src = scene.get(f"/fx/{n}/source")
        source = src.args[0] if src and src.args else None
        params: dict[str, str] = {}
        names = FX_PARAMS.get(code) or _GEQ_NAMES.get(code)
        par = scene.get(f"/fx/{n}/par")
        if names and par:
            params = {nm: par.args[i] for i, nm in enumerate(names) if i < len(par.args)}
        out.append(FxSlot(n, code, decode_fx(code), source, params, code in FX_PARAMS))
    return out


def _refuse_unwritable(code: str) -> None:
    if code in _GEQ_NAMES:
        alt = "GEQ2" if code == "TEQ2" else "GEQ"
        raise ValueError(f"{code} ({decode_fx(code)}) parameters cannot be written: its band "
                         f"order is not desk-verified. Set them on the desk, or switch the "
                         f"slot to {alt} (`set-fx --type {alt}`)")
    raise ValueError(f"{code!r} is not a known FX type, so its parameters cannot be written; "
                     "see `x32scene fx-types`")


def _enum_token(code: str, name: str, value: object) -> str:
    """``value`` when it is one of the parameter's tokens as the desk writes them; anything
    else, a number included, is a ValueError naming the set."""
    tokens = FX_ENUM_VALUES[code][name]
    if not isinstance(value, str) or value not in tokens:
        raise ValueError(f"{code} {name!r} = {value!r}: one of {' '.join(tokens)}")
    return value


def _check_range(code: str, param: str, tok: str) -> None:
    """Refuse an enum token outside its set and a graphic-EQ gain the desk would not take;
    other number ranges are not checked."""
    if param in FX_ENUM_VALUES.get(code, {}):
        _enum_token(code, param, tok)
        return
    if code not in _GEQ_NAMES:
        return
    lo, hi = GEQ_GAIN_DB
    try:
        ok = lo <= float(tok) <= hi
    except ValueError:
        ok = False
    if not ok:
        raise ValueError(f"{code} {param!r} = {tok!r}: a graphic-EQ gain runs {lo} to {hi} dB")


def set_fx_param(scene: Scene | Draft, slot: int, param: str, raw_value: str) -> None:
    """Set one FX parameter by name. raw_value is the exact X32 token (e.g. '5k06', '+10',
    '30') — FX params have type-specific formats, so the caller supplies the literal token.
    An enum token outside its set, or a graphic-EQ gain outside ``GEQ_GAIN_DB``, raises
    ValueError.
    """
    tline = scene.get(f"/fx/{slot}")
    if not tline or not tline.args:
        raise KeyError(f"no /fx/{slot}")
    code = tline.args[0]
    names = FX_PARAMS.get(code) or (_GEQ_NAMES.get(code) if code in _GEQ_WRITABLE else None)
    if not names:
        _refuse_unwritable(code)
    try:
        i = names.index(param)
    except ValueError:
        raise ValueError(f"{param!r} not in {code} params {names}") from None
    _check_range(code, param, raw_value)
    par = scene.get(f"/fx/{slot}/par")
    if par is None:
        raise KeyError(f"no /fx/{slot}/par")
    if i >= len(par.args):
        raise ValueError(f"/fx/{slot}/par carries {len(par.args)} value(s) — "
                         f"no slot {i} for {param!r}")
    par.set_arg(i, raw_value)


# ---- writing: values by name, type changes, effect presets -------------------------
def param_names(code: str) -> list[str]:
    return FX_PARAMS.get(code) or _GEQ_NAMES.get(code) or []


def fx_defaults(code: str) -> list[str]:
    """The 64 parameter tokens a console writes when a slot switches to ``code``."""
    toks = FX_DEFAULTS[code].split(" ")
    return toks + ["0"] * (64 - len(toks))


def format_like(default: str, value: float | int | str) -> str:
    """A parameter token in the format of the desk's own default for that slot: the same
    decimals; a sign under a signed default, zero as desk files write it (``+0``, ``0.0``),
    never ``-0``; the default's `k` notation from 1000 up. A string ``float()`` does not read
    (``SER``, ``3/8``, ``7k2``) is returned as typed; ``nan`` and ``inf`` are formatted."""
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return value
    if "k" in default:
        digits = len(default.split("k")[1])
        if value >= 1000:
            return f"{value / 1000:.{digits}f}".replace(".", "k")
        tok = f"{value:.0f}" if digits == 1 else f"{value:.1f}"
        return tok.lstrip("-") if float(tok) == 0 else tok
    sign = "+" if default.startswith("+") or default.startswith("-") and default != "-0" else ""
    if "." in default:
        tok = f"{value:{sign}.{len(default.split('.')[1])}f}"
    else:
        tok = f"{value:{sign}.0f}"
    if tok.startswith("-") and float(tok) == 0:
        return format_like(default, 0)
    return tok.replace("+0.", "0.") if sign and tok.startswith("+0.") and float(tok) == 0 else tok


def _read_number(value: float | int | str) -> float | None:
    if not isinstance(value, str):
        return float(value)
    k = _K_NOTATION.fullmatch(value)
    try:
        return float(f"{k[1]}.{k[2]}e3") if k else float(value)
    except ValueError:
        return None


def _number(code: str, name: str, default: str, value: float | int | str) -> float:
    """A number parameter's value; anything else raises ValueError naming the parameter."""
    num = _read_number(value)
    if num is not None and math.isfinite(num):
        return num
    khz = _KHZ.fullmatch(value) if isinstance(value, str) and "k" in default else None
    if khz and math.isfinite(hz := float(f"{khz[1]}e3")):
        hint = f"; for {khz[1]} kHz type {format_like('0', hz)} or {format_like(default, hz)}"
    elif "k" in default:
        hint = f" (the default is {default}, or {format_like('0', _read_number(default))})"
    else:
        hint = f" (the default is {default})"
    what = "not a number" if num is None else "not a finite number"
    raise ValueError(f"{code} {name!r} = {value!r}: {what}{hint}")


def _refuse_too_large(code: str, name: str, value: float | int | str) -> None:
    """Any kind of parameter: format_like() formats a number as a float."""
    if isinstance(value, int):
        try:
            float(value)
        except OverflowError:
            raise ValueError(f"{code} {name!r} = {value!r}: too large") from None


def set_fx_type(scene: Scene | Draft, slot: int, code: str) -> None:
    """Switch a slot's effect type and reset its parameters to the desk's defaults, as
    the console does; slots 5-8 take only the side-rack types."""
    if code not in FX_TYPES:
        raise ValueError(f"unknown FX type {code!r}; see `x32scene fx-types`")
    if slot >= 5 and code not in FX_SIDE_RACK_TYPES:
        raise ValueError(f"{code} ({decode_fx(code)}) cannot go in FX{slot}: slots 5-8 take "
                         "the insert-style types only (`x32scene fx-types`)")
    tline = scene.get(f"/fx/{slot}")
    par = scene.get(f"/fx/{slot}/par")
    if tline is None or par is None:
        raise KeyError(f"no /fx/{slot}")
    tline.set_args([code], resize=True)
    par.set_args(fx_defaults(code), resize=True)


def set_fx_source(scene: Scene | Draft, slot: int, left: str, right: str | None = None) -> None:
    ln = scene.get(f"/fx/{slot}/source")
    if ln is None:
        raise KeyError(f"/fx/{slot} has no source line (slots 5-8 are inserts)")
    for tok in (left, right or left):
        if tok not in FX_SOURCES:
            raise ValueError(f"FX source must be one of {', '.join(FX_SOURCES)}, got {tok!r}")
    ln.set_args([left, right or left], resize=True)


def set_fx_params(scene: Scene, slot: int, values: dict[str, float | int | str]) -> dict[str, str]:
    """Set parameters by name with values formatted like the desk's defaults; returns each
    name's token as written. An enum, one in ``FX_ENUM_VALUES``, takes one of its tokens
    exactly as the desk writes it, else ValueError naming them. A number parameter takes a
    finite number or a string that reads as one (the desk's ``7k2`` included), else
    ValueError; an integer too large for a float is a ValueError for any parameter. Every
    value, and the ``par`` line's length, is checked before any is written."""
    tline = scene.get(f"/fx/{slot}")
    if not tline or not tline.args:
        raise KeyError(f"no /fx/{slot}")
    code = tline.args[0]
    if code not in FX_TYPES or code in _GEQ_NAMES and code not in _GEQ_WRITABLE:
        _refuse_unwritable(code)
    defaults = fx_defaults(code)
    names = param_names(code)
    enums = FX_ENUM_VALUES.get(code, {})
    written = {}
    for name, value in values.items():
        if name not in names:
            raise ValueError(f"{name!r} is not a {code} parameter; "
                             f"see `x32scene fx-types {code}`")
        _refuse_too_large(code, name, value)
        if name in enums:
            written[name] = _enum_token(code, name, value)
            continue
        default = defaults[names.index(name)]
        if code in FX_PARAMS:
            value = _number(code, name, default, value)
        written[name] = format_like(default, value)
        _check_range(code, name, written[name])
    draft = Draft(scene)
    for name, tok in written.items():
        set_fx_param(draft, slot, name, tok)
    draft.write()
    return written


def extract_fx(scene: Scene, slot: int, name: str) -> str:
    """The slot as an effect preset (`.efx`): header, then the slash-less
    ``type`` / ``source`` / ``par`` lines the console's library writes."""
    tline, par = scene.get(f"/fx/{slot}"), scene.get(f"/fx/{slot}/par")
    if not tline or not tline.args or par is None:
        raise KeyError(f"no /fx/{slot}")
    code = tline.args[0]
    check_token(f'"{name}"')
    head = f'#4.0# 1 "{name}" 1 {FX_DISPLAY_TYPE.get(code, 0)} 1'.ljust(HEADER_WIDTH)
    lines = [head, f"type {code}"]
    src = scene.get(f"/fx/{slot}/source")
    if src is not None:
        lines.append("source " + " ".join(src.args))
    lines.append("par" + par.raw[len(par.path):])
    return "\n".join(lines) + "\n"


def apply_fx(scene: Scene, slot: int, text: str, *, source: bool = False) -> str:
    """Load an effect preset into a slot: type and parameters, and the source only when
    asked (the console's library load leaves the source alone); all or nothing."""
    body = {ln.path: ln for ln in Scene.parse(text).lines if ln.path in ("type", "source", "par")}
    if "type" not in body or "par" not in body:
        raise ValueError("not an effect preset: needs `type` and `par` lines")
    if not body["type"].args:
        raise ValueError("not an effect preset: its `type` line names no type")
    code = body["type"].args[0]
    draft = Draft(scene)
    set_fx_type(draft, slot, code)
    draft.get(f"/fx/{slot}/par").set_args(body["par"].args, resize=True)
    if source and "source" in body and draft.get(f"/fx/{slot}/source") is not None:
        set_fx_source(draft, slot, *body["source"].args[:2])
    draft.write()
    return code
