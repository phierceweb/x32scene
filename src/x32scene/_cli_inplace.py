"""The in-place edits: the set-* commands and the preset loads that change lines of one scene,
shared by the edit commands and `snippet --edit`."""

from __future__ import annotations

from pw_foundation.exceptions import InvalidInputError

from ._cli_files import file_kind, read_lf
from ._cli_presets import apply_preset_edit
from ._cli_record import USER_PATCH_COMMANDS, user_patch_edit
from ._cli_sends import SEND_COMMANDS, send_tap_edit
from .model import Scene
from .services import channelfx as _cfx
from .services import fx as _fx
from .services import groups as G
from .services import headamp as _ha
from .services import preamp as _pre
from .services import routing_edit as _rt
from .services.routing import PLAY_NOTE, routing_switch
from .services import transforms as T
from .tables import decode_source


def _mirrored(paths: list[str]) -> str:
    """Name each partner a stereo link added, so a 2-line edit never reads as 1."""
    return f" (mirrored to {', '.join(paths[1:])})" if len(paths) > 1 else ""


def _on(args) -> bool | None:
    return True if args.on else (False if args.off else None)


def _set_eq(sc: Scene, args, linked: bool | None) -> str:
    band_knob = any(v is not None for v in (args.type, args.freq, args.gain, args.q))
    if band_knob and args.band is None:
        raise InvalidInputError("BAND is required with --type, --freq, --gain or --q")
    if args.band is not None and not band_knob:
        raise InvalidInputError("BAND takes --type, --freq, --gain or --q; "
                                "--on and --off switch the whole EQ")
    did, edited = [], []
    if band_knob:
        edited = _cfx.set_eq_band(sc, args.strip, args.band, type=args.type, freq=args.freq,
                                  gain=args.gain, q=args.q, linked=linked)
        did.append(f"EQ band {args.band}")
    if _on(args) is not None:
        edited = _cfx.set_eq_on(sc, args.strip, _on(args), linked=linked)
        did.append(f"EQ {'on' if args.on else 'off'}")
    return f"set {args.strip} {', '.join(did)}{_mirrored(edited)}"


def _set_headamp(sc: Scene, args, linked: bool | None) -> str:
    if file_kind(args.scene) != "scn":
        raise InvalidInputError(f"set-headamp edits a scene (.scn) only, not {args.scene}")
    if args.ch is None and args.input is None:
        raise InvalidInputError("name a channel 1-32 or --input SOURCE")
    if args.ch is not None and args.input is not None:
        raise InvalidInputError("name a channel or --input SOURCE, not both")
    kw = {"gain_db": args.gain, "linked": linked,
          "phantom": None if args.phantom is None else args.phantom == "on"}
    edited = (_ha.set_input_headamp(sc, args.input, **kw) if args.ch is None
              else _ha.set_channel_headamp(sc, args.ch, **kw))
    gain, phantom = sc.get(edited[0]).args[:2]
    did = [] if args.gain is None else [f"gain {gain}"]
    did += [] if args.phantom is None else [f"phantom {phantom}"]
    return (f"set {edited[0]} ({decode_source(int(edited[0][-3:]) + 1)}): "
            f"{', '.join(did)}{_mirrored(edited)}")


def require_a_knob(args) -> None:
    """Refuse a zero-flag edit — args.knobs (flag -> dest) is declared per editor in the
    `_parsers*` modules. `is` checks: 0.0 == False, and a zero-valued knob is a real edit."""
    if all(getattr(args, dest) is None or getattr(args, dest) is False
           or getattr(args, dest) == [] for dest in args.knobs.values()):
        raise InvalidInputError(
            f"nothing to set: pass at least one of {' '.join(args.knobs)}")


IN_PLACE = frozenset({"set-comp", "set-gate", "set-lowcut", "set-eq", "set-fader",
                      "set-mute", "set-dca", "set-mute-group", "set-pan", "set-assign",
                      "rename", "set-scribble", "set-preamp", "set-headamp",
                      "apply-preset", "set-fx", "apply-fx",
                      "set-routing", "set-input", "set-output", "apply-routing"}
                     ) | SEND_COMMANDS | USER_PATCH_COMMANDS


def apply_edit(sc: Scene, args) -> str:
    """Apply one IN_PLACE edit command to ``sc`` and say what changed."""
    linked = False if getattr(args, "no_link", False) else None
    if args.cmd in ("set-comp", "set-gate", "set-lowcut", "set-eq", "set-fx", "set-output",
                    "set-assign", "set-scribble", "set-preamp", "set-headamp"):
        require_a_knob(args)
    if args.cmd == "set-comp":
        edited = _cfx.set_comp(sc, args.strip, thr=args.thr, ratio=args.ratio,
                               makeup=args.makeup, attack=args.attack,
                               release=args.release, on=_on(args), knee=args.knee,
                               det=args.det, hold=args.hold, linked=linked)
    elif args.cmd == "set-gate":
        edited = _cfx.set_gate(sc, args.strip, thr=args.thr, rng=args.rng,
                               attack=args.attack, release=args.release, on=_on(args),
                               hold=args.hold, linked=linked)
    elif args.cmd == "set-lowcut":
        edited = _cfx.set_lowcut(sc, args.strip, on=_on(args), freq=args.freq, linked=linked)
    elif args.cmd == "set-eq":
        return _set_eq(sc, args, linked)
    elif args.cmd == "set-fader":
        edited = T.set_fader(sc, args.strip, T.parse_level(args.level), linked=linked)
    elif args.cmd == "set-mute":
        edited = T.set_mute(sc, args.strip, args.state == "on", linked=linked)
    elif args.cmd == "set-dca":
        edited = G.set_dca(sc, args.strip, args.group, args.state == "on", linked=linked)
        return f"{edited[0]} DCA {args.group} {args.state}{_mirrored(edited)}"
    elif args.cmd == "set-mute-group":
        edited = G.set_mute_group(sc, args.strip, args.group, args.state == "on",
                                  linked=linked)
        return f"{edited[0]} mute group {args.group} {args.state}{_mirrored(edited)}"
    elif args.cmd == "set-pan":
        edited = T.set_pan(sc, args.strip, args.pan)
    elif args.cmd == "set-assign":
        lr = None if args.lr is None else args.lr == "on"
        edited = T.set_assign(sc, args.strip, lr=lr, linked=linked)
    elif args.cmd == "rename":
        edited = T.rename_strip(sc, args.strip, args.name)
    elif args.cmd == "set-preamp":
        inv = None if args.invert is None else args.invert == "on"
        edited = _pre.set_preamp(sc, args.strip, trim=args.trim, invert=inv, linked=linked)
    elif args.cmd == "set-headamp":
        return _set_headamp(sc, args, linked)
    elif args.cmd == "set-scribble":
        edited = T.set_scribble(sc, args.strip, colour=args.colour, icon=args.icon, linked=linked)
        did = [] if args.colour is None else [f"colour {T.colour_token(args.colour)}{_mirrored(edited)}"]
        return f"set {args.strip} " + ", ".join(did + ([] if args.icon is None else [f"icon {args.icon}"]))
    elif args.cmd == "apply-preset":
        return apply_preset_edit(sc, args)
    elif args.cmd == "set-fx":
        did = []
        if args.type:
            _fx.set_fx_type(sc, args.slot, args.type)
            did.append(f"type {args.type} (params reset to defaults)")
        if args.source:
            _fx.set_fx_source(sc, args.slot, *args.source.split(",", 1))
            did.append(f"source {args.source}")
        if args.set:
            values = {}
            for item in args.set:
                name, sep, value = item.partition("=")
                if not sep:
                    raise InvalidInputError(f"--set wants NAME=VALUE, got {item!r}")
                values[name.strip()] = value.strip()
            written = _fx.set_fx_params(sc, args.slot, values)
            did.append(", ".join(f"{k}={v}" for k, v in written.items()))
        return f"FX{args.slot}: " + "; ".join(did)
    elif args.cmd == "apply-fx":
        code = _fx.apply_fx(sc, args.slot, read_lf(args.preset), source=args.source)
        return f"loaded {code} preset into FX{args.slot}"
    elif args.cmd == "set-routing":
        if args.key == "switch":
            return f"routing switch {_rt.set_routswitch(sc, args.blocks[0])}"
        blocks = {}
        for item in args.blocks:
            label, sep, value = item.partition("=")
            if not sep:
                raise InvalidInputError(f"want BLOCK=TOKEN, got {item!r}")
            blocks[label] = value
        _rt.set_routing(sc, args.key, blocks)
        return f"routing {args.key}: " + ", ".join(f"{k}={v}" for k, v in blocks.items())
    elif args.cmd == "set-input":
        note = f"; note: {PLAY_NOTE}" if routing_switch(sc) == "PLAY" else ""
        return f"ch{args.ch:02d} source -> {_rt.set_input(sc, args.ch, args.source)}{note}"
    elif args.cmd == "set-output":
        inv = None if args.invert is None else args.invert == "on"
        words = _rt.set_output(sc, args.bank, args.n, src=args.src, pos=args.pos, invert=inv)
        return f"{args.bank} {args.n:02d}: {words}"
    elif args.cmd in SEND_COMMANDS:
        return send_tap_edit(sc, args, linked)
    elif args.cmd in USER_PATCH_COMMANDS:
        return user_patch_edit(sc, args)
    elif args.cmd == "apply-routing":
        keys = _rt.apply_routing(sc, read_lf(args.preset), args.bank)
        return f"applied routing banks {', '.join(keys)}"
    else:
        raise InvalidInputError(f"{args.cmd} does not edit a scene in place")
    return f"edited {args.strip}{_mirrored(edited)}"
