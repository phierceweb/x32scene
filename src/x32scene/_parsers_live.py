"""argparse construction for the commands that talk to a running desk — presentation."""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Callable

from pw_foundation.utils.env import resolve_str

from ._parsers_edit import _choice


def _seconds(s: str, what: str, limit: float) -> float:
    try:
        v = float(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{what} must be a number, got {s!r}") from None
    if not math.isfinite(v) or not 0 < v <= limit:
        raise argparse.ArgumentTypeError(
            f"{what} must be greater than 0 and at most {limit:g} seconds, got {s}")
    return v


def _timeout(s: str) -> float:
    """settimeout() raises OverflowError for inf or a huge float — an ArithmeticError the
    CLI boundary does not catch, so the value is bounded here instead."""
    return _seconds(s, "timeout", 3600)


def _from_env(name: str, check: Callable[[str], float], default: float) -> float:
    """``name`` through its flag's own check: argparse's type= validates what is typed, never a
    default."""
    raw = resolve_str(None, name, default=None)
    if raw is None:
        return default
    try:
        return check(raw.strip())
    except argparse.ArgumentTypeError as e:
        print(f"x32scene: warning: {name}: {e}; using {default:g}", file=sys.stderr)
        return default


def _timeout_default() -> float:
    return _from_env("X32SCENE_TIMEOUT", _timeout, 0.5)


def _meter_seconds(s: str) -> float:
    return _seconds(s, "seconds", 3600)


def _watch_seconds(s: str) -> float:
    return _seconds(s, "seconds", 43200)


def _passes(s: str) -> int:
    try:
        v = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"passes must be a whole number, got {s!r}") from None
    if not 1 <= v <= 10:
        raise argparse.ArgumentTypeError(f"passes must be between 1 and 10, got {s}")
    return v


def _keep_bus(s: str) -> int:
    try:
        v = int(s)
    except ValueError:
        v = 0
    if not 1 <= v <= 16:
        raise argparse.ArgumentTypeError(f"--keep-bus wants a bus 1-16, got {s}")
    return v


TIMEOUT_HELP = "seconds to wait for each path's reply (or set X32SCENE_TIMEOUT)"


def _add_live(sub, timeout_default: float) -> None:
    s = sub.add_parser("load", help="load a scene or snippet onto the running desk, reading "
                                    "it back and writing again until the desk holds it")
    s.add_argument("file", help="the .scn or .snp to load")
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default, help=TIMEOUT_HELP)
    s.add_argument("--passes", type=_passes, default=3,
                   help="write-and-read-back rounds before giving up, 1-10 (default 3)")
    s.add_argument("--keep-bus", type=_keep_bus, action="append", metavar="BUS",
                   help="leave this mix as the desk holds it: the bus strip and every send "
                        "into it, both sides of a pair the desk links (repeatable)")
    s.add_argument("--keep", action="append", metavar="GLOB",
                   help="leave the lines matching this path pattern as the desk holds "
                        "them, such as '/ch/29/*' (repeatable)")
    s.add_argument("--dry-run", action="store_true",
                   help="read the desk and print the lines a load would write, head amps and "
                        "strips whose mix/on goes ON first; nothing is written")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("pull",
                       help="pull the running desk's state via OSC (paths from a reference scene)")
    s.add_argument("reference", help="scene whose paths define what to pull")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--force", action="store_true", help="overwrite OUT if it already exists")
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default, help=TIMEOUT_HELP)
    s = sub.add_parser("desk", help="read the running desk: identity, state, preferences and "
                                    "what its memory holds (read-only)")
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default, help=TIMEOUT_HELP)
    s.add_argument("--no-library", action="store_true", help="skip the 700 slot queries")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("meters", help="what the desk is hearing: each slot's peak over a "
                                      "short window (read-only)")
    s.add_argument("what", nargs="?", default="inputs",
                   **_choice("inputs", "buses", "outputs", "sends", "fx", "monitor", "recorder"))
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--seconds", type=_meter_seconds, default=1.0,
                   help="window to watch (default 1.0)")
    s.add_argument("--scene", help="a scene to name the strips from")
    s.add_argument("--all", action="store_true", help="show silent slots too")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("watch", help="log every change made on the running desk as it happens, "
                                     "and what is different at the end (read-only)")
    s.add_argument("reference", help="scene whose paths define what to watch")
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default,
                   help="the least a read-back waits, up to four times this as the measured "
                        "round trip needs (or set X32SCENE_TIMEOUT)")
    s.add_argument("--seconds", type=_watch_seconds, default=None,
                   help="stop after this long, up to 43200 (default: until Ctrl-C)")
    s.add_argument("--snippet", metavar="OUT.snp",
                   help="write the net change as a snippet when the watch ends")
    s.add_argument("--force", action="store_true", help="overwrite OUT.snp if it already exists")
    s.add_argument("--json", action="store_true", help="JSON lines: one per change, then a summary")
    s = sub.add_parser("live-diff",
                       help="diff the running desk against a saved scene (what got twiddled)")
    s.add_argument("scene")
    s.add_argument("--json", action="store_true",
                   help="the changes and the unanswered paths; warnings stay on stderr")
    s.add_argument("--ip", default=resolve_str(None, "X32SCENE_IP", default=None),
                   help="console IP (or set X32SCENE_IP)")
    s.add_argument("--timeout", type=_timeout, default=timeout_default, help=TIMEOUT_HELP)
