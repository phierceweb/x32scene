"""argparse construction for the commands that take a show plan."""

from __future__ import annotations

from pw_foundation.utils.env import resolve_str

from ._parsers_live import TIMEOUT_HELP, _from_env, _seconds, _timeout


def _settle(s: str) -> float:
    return _seconds(s, "settle", 60)


def _plan(s) -> None:
    s.add_argument("plan", metavar="PLAN", help="show plan JSON (start from config/example-show.json)")


def _desk(s, timeout_default: float) -> None:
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
                            "band's newest scene; the mix is not touched")
    _plan(s)
    s.add_argument("band", metavar="BAND", help="a band of the plan, or base for row 1's scene")
    _desk(s, timeout_default)
    s.add_argument("--anyway", action="store_true",
                   help="save even when the desk looks like another band more than BAND")
    s = sub.add_parser("show-go",
                       help="fire a band's rows on the desk, and say whether each landed and what "
                            "else the desk still holds")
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
