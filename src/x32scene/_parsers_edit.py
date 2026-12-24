"""argparse construction for the commands that edit or move a strip, move a preset around or move
inputs to a stage box."""

from __future__ import annotations

import argparse

from .model import slot_number
from .services.scopes import SCOPES
from .tables import SEND_TAPS


def _move_arg(s: str) -> tuple[int, int]:
    """One stage-box move on the CLI: ``CH:IN``."""
    ch, sep, aes = s.partition(":")
    pair = slot_number(ch), slot_number(aes)
    if not sep or None in pair:
        raise argparse.ArgumentTypeError(f"a move is CH:IN, like 1:13 — got {s!r}")
    return pair


def _strip_move_arg(s: str) -> tuple[int, int]:
    """One strip move on the CLI: ``FROM:TO``."""
    frm, sep, to = s.partition(":")
    pair = slot_number(frm), slot_number(to)
    if not sep or None in pair:
        raise argparse.ArgumentTypeError(f"a move is FROM:TO, like 5:12 — got {s!r}")
    return pair


def _folded(*choices: str):
    """A choice typed in any case, given back in its listed spelling; refused quoting what
    was typed."""
    listed = {c.casefold(): c for c in choices}

    def parse(s: str) -> str:
        if s.casefold() not in listed:
            raise argparse.ArgumentTypeError(
                f"invalid choice: {s!r} (choose from {', '.join(choices)})")
        return listed[s.casefold()]
    return parse


def _choice(*choices: str) -> dict:
    """``add_argument`` keywords for a word choice: either case, canonical in --help."""
    return {"type": _folded(*choices), "choices": choices}


def _on_off(s) -> None:
    onoff = s.add_mutually_exclusive_group()
    onoff.add_argument("--on", action="store_true")
    onoff.add_argument("--off", action="store_true")


def _add_edits(sub, _out, _strip_arg) -> None:
    s = sub.add_parser("move-inputs", help="re-source channels from AES50 stage-box inputs, "
                                           "head-amp gain and phantom travelling with them")
    s.add_argument("scene")
    s.add_argument("moves", nargs="+", type=_move_arg, metavar="CH:IN",
                   help="channel 1-32 : stage-box input 1-48 on the --to port")
    s.add_argument("--to", required=True, **_choice("A", "B"),
                   help="the AES50 port the stage box is on; no default")
    _out(s)
    s.add_argument("--no-gain", action="store_true",
                   help="leave the new inputs' head-amp gain and phantom as they are")
    s = sub.add_parser("extract-preset", help="one channel as a channel preset (.chn), or "
                                              "every named channel into a folder with --all")
    s.add_argument("scene")
    s.add_argument("ch", type=int, nargs="?", help="channel 1-32; omit with --all")
    _out(s, help="OUT.chn, or with --all a directory (created if missing)")
    s.add_argument("--all", action="store_true",
                   help="one <scribble name>.chn per named channel; channels sharing "
                        "a file name are skipped")
    s.add_argument("--scope", action="append", **_choice(*SCOPES),
                   help="limit to these scopes (repeatable); default = all")
    s.add_argument("--header", action="store_true",
                   help="write a #4.0# header naming the preset after the channel "
                        "(opt-in: the flag bit order is inferred, LOAD-TEST it)")
    s = sub.add_parser("apply-preset", help="load a channel preset (.chn) onto a channel")
    s.add_argument("scene")
    s.add_argument("ch", type=int)
    s.add_argument("preset")
    _out(s)
    s.add_argument("--scope", action="append", **_choice(*SCOPES))
    s = sub.add_parser("presets-diff", help="which channel presets in a folder no longer "
                                            "match the channel they are named for")
    s.add_argument("dir", metavar="DIR", help="folder of .chn files (not recursive)")
    s.add_argument("scene")
    s.add_argument("--scope", action="append", **_choice(*SCOPES),
                   help="compare only these scopes (repeatable); default = all")
    s.add_argument("--json", action="store_true")
    nolink_help = "edit only this strip, even on a stereo-linked pair"
    s = sub.add_parser("set-send-tap", help="set where a strip's send to a mix bus taps the "
                                            "signal; an even bus sets its odd partner's tap")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg, help="channel 1-32, /auxin/NN or /fxrtn/NN")
    s.add_argument("bus", type=int, metavar="BUS", help="mix bus 1-16")
    s.add_argument("tap", metavar="TAP", **_choice(*SEND_TAPS),
                   help=f"one of {', '.join(SEND_TAPS)}, in either case")
    _out(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s = sub.add_parser("set-eq", help="set an EQ band: type, frequency, gain, Q; or switch "
                                      "the whole EQ on or off")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("band", type=int, nargs="?", help="needed with --type, --freq, --gain, --q")
    _out(s)
    s.add_argument("--type")
    s.add_argument("--freq", type=float)
    s.add_argument("--gain", type=float)
    s.add_argument("--q", type=float)
    _on_off(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    # knobs: the flags require_a_knob demands at least one of (flag -> args dest)
    s.set_defaults(knobs={"--type": "type", "--freq": "freq", "--gain": "gain", "--q": "q",
                          "--on": "on", "--off": "off"})
    s = sub.add_parser("set-comp", help="set the compressor: threshold, ratio, makeup, attack, "
                                        "release, on/off, knee, detector, hold")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    _out(s)
    s.add_argument("--thr", type=float)
    s.add_argument("--ratio")
    s.add_argument("--makeup", type=float)
    s.add_argument("--attack", type=float)
    s.add_argument("--release", type=float)
    _on_off(s)
    s.add_argument("--knee", type=int, help="0-5")
    s.add_argument("--det", **_choice("PEAK", "RMS"), help="detector, in either case")
    s.add_argument("--hold", type=float, help="ms, 0.02-2000")
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s.set_defaults(knobs={"--thr": "thr", "--ratio": "ratio", "--makeup": "makeup",
                          "--attack": "attack", "--release": "release", "--on": "on",
                          "--off": "off", "--knee": "knee", "--det": "det", "--hold": "hold"})
    s = sub.add_parser("set-gate", help="set the gate: threshold, range, attack, release, "
                                        "on/off, hold")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    _out(s)
    s.add_argument("--thr", type=float)
    s.add_argument("--range", type=float, dest="rng")
    s.add_argument("--attack", type=float)
    s.add_argument("--release", type=float)
    _on_off(s)
    s.add_argument("--hold", type=float, help="ms, 0.02-2000")
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s.set_defaults(knobs={"--thr": "thr", "--range": "rng", "--attack": "attack",
                          "--release": "release", "--on": "on", "--off": "off",
                          "--hold": "hold"})
    s = sub.add_parser("set-lowcut", help="switch a strip's low cut on/off and set its frequency")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    _out(s)
    _on_off(s)
    s.add_argument("--freq", type=float)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s.set_defaults(knobs={"--on": "on", "--off": "off", "--freq": "freq"})
    s = sub.add_parser("set-fader",
                       help="set a strip's fader level (dB, or oo for -infinity)")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("level", help="dB, or oo (also -oo) for -infinity")
    _out(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s = sub.add_parser("set-mute", help="mute/unmute a strip")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("state", **_choice("on", "off"), help="on = muted")
    _out(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s = sub.add_parser("set-dca", help="add a strip to a DCA group or take it out")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("group", type=int, metavar="DCA", help="DCA 1-8")
    s.add_argument("state", **_choice("on", "off"), help="on = a member")
    _out(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s = sub.add_parser("set-mute-group", help="add a strip to a mute group or take it out")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("group", type=int, metavar="GROUP", help="mute group 1-6")
    s.add_argument("state", **_choice("on", "off"), help="on = a member")
    _out(s)
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s = sub.add_parser("set-pan", help="set a strip's pan/balance (-100..+100)")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("pan", type=int, help="-100 (L) .. +100 (R)")
    _out(s)
    s = sub.add_parser("set-assign", help="assign a strip to the LR bus or take it off")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg,
                   help="channel 1-32, /auxin/NN, /fxrtn/NN or /bus/NN")
    _out(s)
    s.add_argument("--lr", **_choice("on", "off"), help="on = assigned to LR")
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s.set_defaults(knobs={"--lr": "lr"})
    s = sub.add_parser("set-bus-link", help="link or unlink a stereo mix-bus pair as the desk "
                                            "does: linking copies the odd bus onto the even")
    s.add_argument("scene")
    s.add_argument("bus", type=int, metavar="BUS", help="either bus of the pair, 1-16")
    s.add_argument("state", **_choice("on", "off"),
                   help="on = linked")
    _out(s)
    s = sub.add_parser("swap-strips", help="two channel strips trade places, every reference "
                                           "to either channel following it")
    s.add_argument("scene")
    s.add_argument("a", type=int, metavar="A", help="channel 1-32")
    s.add_argument("b", type=int, metavar="B", help="channel 1-32")
    _out(s)
    s = sub.add_parser("move-strip", help="move a channel strip to another position; the "
                                          "strips between shift by one")
    s.add_argument("scene")
    s.add_argument("frm", type=int, metavar="FROM", help="channel 1-32")
    s.add_argument("--to", type=int, required=True, metavar="TO", help="channel 1-32")
    _out(s)
    s = sub.add_parser("reorder-strips", help="move channel strips by a full mapping")
    s.add_argument("scene")
    s.add_argument("moves", nargs="+", type=_strip_move_arg, metavar="FROM:TO",
                   help="channel 1-32 : its new position; together a permutation")
    _out(s)
    s = sub.add_parser("rename", help="rename a strip (channel, bus, DCA, etc.)")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    s.add_argument("name")
    _out(s)
    s = sub.add_parser("set-preamp", help="set a channel's or aux-in's trim and polarity")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg, help="channel 1-32 or /auxin/NN")
    _out(s)
    s.add_argument("--trim", type=float, metavar="DB", help="-18 to +18 in 0.5 dB steps")
    s.add_argument("--invert", **_choice("on", "off"), help="polarity, in either case")
    s.add_argument("--no-link", action="store_true", help=nolink_help)
    s.set_defaults(knobs={"--trim": "trim", "--invert": "invert"})
    s = sub.add_parser("set-headamp", help="set a head amp's gain and +48V phantom power, by the "
                                           "channel that reads it or by input")
    s.add_argument("scene")
    s.add_argument("ch", type=int, nargs="?", metavar="CH", help="channel 1-32")
    s.add_argument("--input", metavar="SOURCE", help='in place of CH: "local 5", "aes50-a 21", '
                   'any source `inputs` prints for a local or AES50 input, or 1-128')
    _out(s)
    s.add_argument("--gain", type=float, metavar="DB", help="-12 to +60 in 0.5 dB steps")
    s.add_argument("--phantom", **_choice("on", "off"), help="+48V, in either case")
    s.add_argument("--no-link", action="store_true",
                   help="edit only this head amp in the file; a desk with hadly ON still "
                        "copies gain and +48V across a linked pair")
    s.set_defaults(knobs={"--gain": "gain", "--phantom": "phantom"})
    s = sub.add_parser("set-scribble", help="set a strip's scribble colour and icon")
    s.add_argument("scene")
    s.add_argument("strip", type=_strip_arg)
    _out(s)
    s.add_argument("--colour", metavar="C", help="RD, YEi …, or red, yellow …, in either case")
    s.add_argument("--icon", type=int, metavar="N", help="1-74")
    s.add_argument("--no-link", action="store_true",
                   help="colour on this strip only (the icon never mirrors)")
    s.set_defaults(knobs={"--colour": "colour", "--icon": "icon"})
