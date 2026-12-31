"""CLI glue for ``show-edit --up``: the change on the mix of the band that is up, before its files."""

from __future__ import annotations

import sys
from pathlib import Path

from pw_foundation.exceptions import InvalidInputError

from . import _views_show_band as _band
from . import _views_show_up as _view
from ._cli_live_edit import mark
from ._cli_show_desk import saveable
from .orchestrators import live as _live
from .orchestrators._looks import look, nearer
from .orchestrators._night_schema import BASE
from .orchestrators.show_change import Step
from .orchestrators.show_night import Night, Source
from .services import osc as _osc
from .services.desk_show import DeskShow

_WITH_UP = ("ip", "timeout", "passes", "careful", "anyway")


def check(args, night: Night, targets: list[str]) -> None:
    """Refuse what ``--up`` cannot do, and its flags without it, before the desk is asked."""
    if args.up is None:
        if typed := [f"--{name}" for name in _WITH_UP if getattr(args, name)]:
            raise InvalidInputError(f"{typed[0]} goes with --up BAND, the band on the desk")
        return
    if args.band_plan:
        raise InvalidInputError("--up does not go with --band-plan, which moves sources and head amps: run it "
                                "without --up, and show-push when nobody is listening")
    if args.up == BASE:
        raise InvalidInputError("--up names the band on the desk, and base is none: row 1 gets the change at the "
                                "next show-push")
    saveable(night, args.up)
    if args.up not in targets:
        raise InvalidInputError(f"--up {args.up}: the change is not made in {args.up}'s scene")
    if not (args.ip or args.desk_ip):
        raise InvalidInputError("--up needs --ip (or set X32SCENE_IP)")


def put_up(args, night: Night, step: Step) -> int | None:
    """Make ``step`` on the desk itself. None when the desk holds it, or in a dry run, and the
    files can be told of; else the exit code, with no file written."""
    key, ip = args.up, args.ip or args.desk_ip
    link = _live.Link(ip, _osc.X32_PORT, args.timeout or args.desk_timeout)
    desk = DeskShow(ip, port=link.port, timeout=link.timeout)
    try:
        held = look(night, desk)
        if held.other:
            print(f"nothing written: {_band.other_show(held.other)}. Run show-push first.")
            return 1
        pull = desk.pull(night.base.scene)
        if not args.anyway and (near := nearer(night, key, pull, unfired=False)):
            print("\n".join(_view.not_up(near, night, key, args.plan)))
            return 1
        edit = _live.edit_of(pull, lambda scene: step("the desk", Source(Path("desk"), True, scene))[1], link)
        stopped = bool(edit.ignored or edit.careful and not args.careful)
        print("\n".join(_view.on_the_desk(edit, key, careful=args.careful, dry_run=args.dry_run)), flush=True)
        if args.dry_run or not edit.changes:
            return None
        if stopped:
            return 1
        args.ip = ip   # what the run is kept under
        done = _live.write_edit(edit, link, passes=args.passes or 3, first_write=lambda _: mark(args))
    except _osc.OscError as e:
        print(f"show-edit failed: {e}; nothing was written", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped before anything was written", file=sys.stderr)
        return 130
    if done.interrupted or done.error:
        why = "stopped" if done.interrupted else f"show-edit failed: {done.error}"
        print(f"{why}; {_view.IN_PART}", file=sys.stderr)
        return 130 if done.interrupted else 2
    print("\n".join(_view.written(edit, done)), flush=True)
    return None if done.ok else 1
