"""argparse construction for the commands that take a show plan."""

from __future__ import annotations

from pw_foundation.utils.env import resolve_str

from ._parsers_live import TIMEOUT_HELP, _from_env, _keeps_runs, _passes, _seconds, _timeout


def _settle(s: str) -> float:
    return _seconds(s, "settle", 60)


def _plan(s) -> None:
    s.add_argument("plan", metavar="PLAN", help="show plan JSON (start from config/example-show.json)")


def _note(how: str = "") -> str:
    return f"That this ran{how} is kept, for undo to stop at,"


def _desk(s, timeout_default: float, how: str = "") -> None:
    _keeps_runs(s, _note(how))
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default, help=TIMEOUT_HELP)


def _add_night(sub, timeout_default: float) -> None:
    settle_default = _from_env("X32SCENE_SETTLE", _settle, 2.0)

    def settle(s) -> None:
        s.add_argument("--settle", type=_settle, default=settle_default, metavar="SECONDS",
                       help="seconds the desk is given after a row is fired, before it is read "
                            "(default 2, or set X32SCENE_SETTLE)")

    s = sub.add_parser("show-setup",
                       help="build a night of several bands from a JSON show plan: the show, a "
                            "scene for each band and a sheet for the desk, unless one band "
                            "would leave its settings in another")
    _plan(s)
    s.add_argument("-o", "--dir", required=True, metavar="DIR", help="directory to write into")
    s.add_argument("--force", action="store_true",
                   help="overwrite show files that already exist in DIR")
    s = sub.add_parser("show-edit",
                       help="make one change in the scene behind every band of a show plan's night "
                            "and its base, as new files in the plan's pulls, and say which row "
                            "brings it to the desk; one of --from, --edit or --band-plan says it")
    _plan(s)
    s.add_argument("--from", dest="source", action="append", default=[], metavar="KEY",
                   help="copy from this band's scene, or from base: with --bus or --path")
    s.add_argument("--bus", type=int, action="append", default=[], metavar="N",
                   help="with --from: bus N's whole monitor mix (strip + every send), pair-aware "
                        "(repeatable)")
    s.add_argument("--path", action="append", default=[], metavar="GLOB",
                   help="with --from: paths matching a pattern, e.g. '/headamp/00[01]' (repeatable)")
    s.add_argument("--edit", action="append", default=[], metavar="COMMAND",
                   help="an edit command without its scene and output, e.g. "
                        '"set-eq 5 2 --gain 3" (repeatable, applied in order)')
    s.add_argument("--band-plan", action="append", default=[], metavar="FILE",
                   help="a band plan JSON, applied to each scene as band-setup applies one")
    s.add_argument("--to", action="append", default=[], metavar="KEY",
                   help="change only this band's scene, or base (repeatable; default: every band "
                        "and the base, less the --from one)")
    s.add_argument("--dry-run", action="store_true",
                   help="make the change and say what it would do; write nothing")
    s.add_argument("--up", metavar="BAND",
                   help="BAND is on the desk: make the change on its mix too, heard at once, and "
                        "then in the files (with --edit or --from; needs --ip)")
    s.add_argument("--careful", action="store_true",
                   help="with --up: write head amps, patch lines and what lets a muted strip be heard")
    s.add_argument("--anyway", action="store_true",
                   help="with --up: even when the desk looks like another band, or row 1 alone, more "
                        "than BAND")
    s.add_argument("--passes", type=_passes, metavar="N",
                   help="with --up: at most N rounds of writing and reading back (1-10, default 3)")
    s.add_argument("--ip", help="with --up: console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, help=f"with --up: {TIMEOUT_HELP}")
    s.set_defaults(desk_ip=resolve_str(None, "X32SCENE_IP", default=None), desk_timeout=timeout_default)
    _keeps_runs(s, _note(" with --up"))
    s = sub.add_parser("show-push",
                       help="put a show plan's night into the desk's show memory, fire every row "
                            "to prove it and put the mix back; the whole mix moves meanwhile, mutes "
                            "too, so keep the PA and the monitors off")
    _plan(s)
    _desk(s, timeout_default)
    settle(s)
    s.add_argument("--replace", action="store_true",
                   help="write over another show's slots and rows, and empty its rows past this "
                        "show's last; what a slot held cannot be brought back from here")
    s.add_argument("--dry-run", action="store_true",
                   help="read the desk's show and say what a push would do; write nothing")
    s = sub.add_parser("show-save",
                       help="save what the desk holds into the slots cut from one band, and as that "
                            "band's newest scene; without --bring the mix is not touched")
    _plan(s)
    s.add_argument("band", metavar="BAND", help="a band of the plan, or base for row 1's scene")
    _desk(s, timeout_default, " with --bring")
    s.add_argument("--anyway", action="store_true",
                   help="save even when the desk looks like another band, row 1 alone, or BAND with "
                        "one of its rows never fired, more than BAND, or does not have a change made "
                        "for BAND's rows")
    s.add_argument("--bring", action="store_true",
                   help="first write to the desk what show-edit changed for BAND's rows and it does "
                        "not have, heard at once")
    s = sub.add_parser("show-go",
                       help="fire a band's rows on the desk, bring what show-edit changed since their "
                            "slots were saved, and say whether each landed and what else the desk "
                            "still holds")
    _plan(s)
    s.add_argument("band", metavar="BAND", help="a band of the plan")
    _desk(s, timeout_default)
    settle(s)
    s.add_argument("--reset", action="store_true",
                   help="fire row 1 first, for the first band of the night or one that comes up "
                        "wrong: the whole desk goes back to the base, the engineer's own strips "
                        "included")
    s.add_argument("--dry-run", action="store_true",
                   help="read the desk and say how many lines each row would move; fire nothing")
