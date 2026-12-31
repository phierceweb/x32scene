"""argparse construction for the CLI — presentation layer."""

from __future__ import annotations

import argparse

from pw_foundation.utils.env import resolve_str

from . import __version__
from .services.scopes import SCOPES
from .services.validate import KINDS
from ._parsers_edit import _add_edits, _choice
from ._parsers_live import _add_live, _add_scene, _timeout_default
from ._parsers_night import _add_night
from ._parsers_routing import _add_fx_routing
from .model import slot_number
from .tables import OUTPUT_BANKS


def _strip_arg(s: str):
    """A strip target on the CLI: a bare number (channel) or a path like /bus/01, /main/st."""
    n = slot_number(s)
    return s if n is None else n


# the views registered in a loop; every other command carries help= at its add_parser
_VIEW_HELP = {
    "info": "the scene at a glance: title, line count, channel and bus names",
    "buses": "the 16 mix buses: stereo pairs, names, FX assignment, send tap",
    "explain": "a whole scene read out in words, for troubleshooting",
    "inputs": "each channel resolved to the physical jack feeding it",
    "record-map": "the USB card tracks a DAW receives, and the channels fed back from it",
    "fx": "the eight FX slots: type, source and parameters",
    "dca": "DCA and mute-group membership",
}


def _out(s, **kw) -> None:
    """The output path an edit command writes, and the flag that lets it land on a file
    that is already there. Every writer takes both, so the guard is impossible to omit."""
    s.add_argument("-o", "--out", required=True, **kw)
    s.add_argument("--force", action="store_true", help="overwrite OUT if it already exists")


def _bus_list(s: str) -> list[int]:
    """A comma-separated bus list on the CLI: ``1,3,9``."""
    try:
        return [int(x) for x in s.split(",") if x.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"buses must be numbers like 1,3,9 — got {s!r}") from None


class _Subcommands(argparse._SubParsersAction):
    """Every subcommand's ``--help`` opens with its one-line ``help=`` text."""

    def add_parser(self, name, **kwargs):
        kwargs.setdefault("description", kwargs.get("help"))
        return super().add_parser(name, **kwargs)


DESCRIPTION = ("Read, diff and edit Behringer X32 / M32 scene, snippet and preset files, build a "
               "night of several bands from them, and read a live console over OSC, load a file "
               "onto it or run that night on it. An edit writes a new file, never its input. "
               "Run `x32scene <command> --help` for one command; docs/cli.md in the repository "
               "is the full reference.")


def _build_parser(description: str | None, *, desk: bool = False) -> argparse.ArgumentParser:
    """The parser; with ``desk``, the one whose read-outs take ``--desk`` and no SCENE."""
    p = argparse.ArgumentParser(prog="x32scene", description=description)
    p.add_argument("--version", action="version", version=f"x32scene {__version__}")
    p.add_argument("--kind", **_choice(*KINDS),
                   help="the kind of a named file whose extension is none of these "
                        "(gig.scn.bak); a file named .scn, .snp … keeps its own. Goes "
                        "before the command")
    sub = p.add_subparsers(dest="cmd", required=True, action=_Subcommands)

    # resolved once: every subparser reading them shares it, and a malformed value warns once
    config_default = resolve_str(None, "X32SCENE_CONFIG", default=None)
    stage_default = resolve_str(None, "X32SCENE_STAGE", default=None)
    stage_help = "stage sidecar JSON, or set X32SCENE_STAGE (start from config/example-stage.json)"
    console_default = resolve_str(None, "X32SCENE_CONSOLE", default=None)
    timeout_default = _timeout_default()
    console_help = ("console model, e.g. X32RACK or \"X32 Rack\", for its main output jack "
                    "count (or set X32SCENE_CONSOLE)")

    def scene(s) -> None:
        _add_scene(s, timeout_default, desk=desk)

    for name in ("info", "buses", "explain"):
        s = sub.add_parser(name, help=_VIEW_HELP[name])
        scene(s)
        s.add_argument("--json", action="store_true")
    s = sub.add_parser("ports", help="outputs -> source per bank; a sidecar adds jack/wearer")
    scene(s)
    s.add_argument("--bank", **_choice(*OUTPUT_BANKS, "all"), default="main")
    s.add_argument("--config", default=config_default,
                   help="preflight config, read for monitor.physical_outputs "
                        "(or set X32SCENE_CONFIG)")
    s.add_argument("--stage", default=stage_default, help=stage_help)
    s.add_argument("--console", default=console_default, metavar="MODEL", help=console_help)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("console", help="the console-wide settings in words: monitor, talkback, "
                                       "oscillator, recorder, DP48, delays, iQ, user assign")
    scene(s)
    s.add_argument("--json", action="store_true")
    for name in ("inputs", "record-map", "fx", "dca"):
        s = sub.add_parser(name, help=_VIEW_HELP[name])
        scene(s)
        s.add_argument("--json", action="store_true")
    s = sub.add_parser("iem", help="one monitor bus: the sends feeding it, loud to quiet")
    scene(s)
    s.add_argument("bus", type=int, choices=range(1, 17), metavar="BUS",
                   help="mix bus 1-16")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("report", help="the scene as a markdown snapshot")
    scene(s)
    s.add_argument("--config", default=config_default,
                   help="preflight config, read for monitor.physical_outputs "
                        "(or set X32SCENE_CONFIG)")
    s.add_argument("--stage", default=stage_default, help=stage_help)
    s.add_argument("--console", default=console_default, metavar="MODEL", help=console_help)
    s = sub.add_parser("iem-matrix", help="every monitor mix at once: senders x buses")
    scene(s)
    s.add_argument("--buses", type=_bus_list, default=None, metavar="1,3,9",
                   help="columns (default: every bus that is not an FX send)")
    s.add_argument("--all", action="store_true", help="every send strip, silent ones too")
    s.add_argument("--compare", metavar="OTHER", help="show before>after against another scene")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("diff", help="what changed between two files, path by path")
    s.add_argument("a")
    s.add_argument("b")
    s.add_argument("--by-strip", action="store_true",
                   help="group changes by strip and name the fields that moved")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("history", help="one path's timeline across a scene library")
    s.add_argument("paths", nargs="+", metavar="PATH")
    s.add_argument("--dir", default=resolve_str(None, "X32SCENE_CORPUS", default=None),
                   help="directory of .scn files (or set X32SCENE_CORPUS)")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("snippet", help="a .snp the console recalls in place: the delta "
                                       "between two scenes, edits applied to one, or the "
                                       "lines of one a filter selects")
    s.add_argument("scenes", nargs="+", metavar="SCENE",
                   help="A B for a delta; one scene with --edit, or with "
                        "--bus/--only/--filter/--like to take those lines as they are")
    _out(s, metavar="OUT.snp")
    s.add_argument("--edit", action="append", default=[], metavar='"set-eq 5 2 --gain 3"',
                   help="an edit command without its scene and -o, applied in memory "
                        "(repeatable; any set-* but set-bus-link, and rename, apply-preset, "
                        "apply-fx, apply-routing); one that writes a line a snippet cannot "
                        "carry, such as set-routing switch, is refused")
    s.add_argument("--name", help="snippet name (default: the output file's stem)")
    s.add_argument("--bus", type=int, action="append", default=[], metavar="N",
                   help="keep only bus N's monitor mix: its strip and every send to it, "
                        "both sides of a pair (repeatable)")
    s.add_argument("--only", action="append", default=[], metavar="GLOB",
                   help="keep only paths matching, e.g. '/ch/01/*' (repeatable)")
    s.add_argument("--filter", action="append", default=[], metavar="NAME",
                   help="one scene's lines a desk snippet slot saved with this filter recalls: "
                        "a category as `header` prints it (\"Send 9-12\", Config, \"Fader, "
                        "Pan\"), or strip for every per-strip category (repeatable; not with "
                        "--edit, --bus or --only)")
    s.add_argument("--strips", action="append", default=[], metavar="SPEC",
                   help="the strips --filter applies to: ch1-14,ch17, auxin, fxrtn, bus9-10, "
                        "mtx, dca, main/st, main/m; a bare family is all of it (repeatable, "
                        "comma-separated)")
    s.add_argument("--like", metavar="SLOT.snp",
                   help="one scene's lines the filter in this snippet's header recalls: "
                        "--filter's slice, the filter read from a file instead of typed (not "
                        "with --filter, --strips, --edit, --bus or --only)")
    _add_fx_routing(sub, _out)
    s = sub.add_parser("transplant", help="carry lines from SRC into DST and touch nothing "
                                          "else: a monitor bus, path patterns, channel sections")
    s.add_argument("src")
    s.add_argument("dst")
    _out(s)
    s.add_argument("--bus", type=int, action="append", default=[], metavar="N",
                   help="bus N's whole monitor mix (strip + every send), pair-aware (repeatable)")
    s.add_argument("--path", action="append", default=[], metavar="GLOB",
                   help="paths matching a pattern, e.g. /headamp/000 or '/ch/03/eq/*' (repeatable)")
    s.add_argument("--ch", type=int, action="append", default=[], metavar="N",
                   help="a channel's sections as a preset load would (repeatable)")
    s.add_argument("--scope", action="append", **_choice(*SCOPES),
                   help="with --ch: limit to these sections (default: all)")
    s = sub.add_parser("header", help="decode a file's header: scene safes, snippet filters, "
                                      "preset flags")
    s.add_argument("file")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("show", help="list a .shw index: scenes, snippets, cues")
    s.add_argument("file")
    s.add_argument("--json", action="store_true")
    s.add_argument("--check", action="store_true",
                   help="exit 1 unless every cue's slots and companion files are sound")
    s = sub.add_parser("show-build", help="write a show (.shw plus companions) from scenes, "
                                          "snippets and cues, the way X32-Edit imports one")
    s.add_argument("-o", "--dir", required=True, metavar="DIR", help="directory to write into")
    s.add_argument("--force", action="store_true",
                   help="overwrite show files that already exist in DIR")
    s.add_argument("--name", required=True, help="show name; files are NAME.shw, NAME.NNN.scn …")
    s.add_argument("--scene", action="append", default=[], metavar="FILE.scn",
                   help="scene slot in order given (repeatable)")
    s.add_argument("--snippet", action="append", default=[], metavar="FILE.snp",
                   help="snippet slot in order given (repeatable)")
    s.add_argument("--cue", action="append", default=[], metavar='"1 Opener scene=0 snippet=1"',
                   help="a cue: number, name words, scene=N, snippet=N, skip (repeatable)")
    _add_night(sub, timeout_default)
    s = sub.add_parser("port-iem",
                       help="copy SRC's main and aux output patch onto DST")
    s.add_argument("src")
    s.add_argument("dst")
    _out(s)
    s = sub.add_parser("audit", help="check a scene library's invariants and surface rig drift over time")
    s.add_argument("dir", nargs="?", default=resolve_str(None, "X32SCENE_CORPUS", default=None),
                   help="directory of .scn files (or set X32SCENE_CORPUS)")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("preflight",
                       help="check a scene against the documented rig (FAIL/WARN report), "
                            "or write that config from the scene")
    scene(s)
    # env defaults live apart so --regenerate can refuse only flags actually typed
    s.set_defaults(config_env=config_default, stage_env=stage_default)
    s.add_argument("--config", help="expected-config JSON, or set X32SCENE_CONFIG "
                                    "(start from config/example-preflight.json)")
    s.add_argument("--stage", help=stage_help)
    s.add_argument("--console", default=console_default, metavar="MODEL",
                   help=console_help + "; with --regenerate, writes monitor.physical_outputs")
    s.add_argument("--json", action="store_true")
    s.add_argument("--regenerate", metavar="OUT.json",
                   help="write the expected-config this scene satisfies instead of checking")
    s.add_argument("--force", action="store_true",
                   help="with --regenerate: overwrite OUT.json if it already exists")
    s = sub.add_parser("band-setup",
                       help="re-skin a template scene for another band from a JSON plan")
    s.add_argument("template")
    s.add_argument("plan")
    _out(s)
    s.add_argument("--snippet", metavar="OUT.snp",
                   help="also write the plan's delta against the template as a snippet")
    _add_edits(sub, _out, _strip_arg)
    _add_live(sub, timeout_default)
    return p
