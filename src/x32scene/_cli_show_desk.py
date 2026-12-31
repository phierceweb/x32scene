"""CLI glue for the commands that write and fire the show a desk holds."""

from __future__ import annotations

import sys

from pw_foundation.exceptions import InvalidInputError

from . import _views_show_band as _band
from . import _views_show_desk as _view
from . import _views_waiting as _waiting
from ._cli_live_edit import mark
from ._views_night import and_list, report
from .orchestrators._night_schema import BASE
from .orchestrators._looks import look
from .orchestrators._plan_files import load_plan
from .orchestrators.show_band import Go, Save, Taken
from .orchestrators.show_desk import Push
from .orchestrators.show_night import Night, build_night, counted, source
from .services import osc as _osc
from .services.desk_show import DeskShow, NotHeld
from .services.diff import Change


def _need_pulls(night: Night, plan: str) -> None:
    if night.plan.pulls is None:
        raise InvalidInputError(f'{plan}: the plan needs "pulls", the folder the desk\'s own '
                                "state is kept in")


def _put_back(push: Push, ip: str) -> str:
    return "the desk may hold part of the show, and " + "\n".join(_view.put_back(push.found, ip))


def run_show_push(args) -> int:
    """Exit 1 when the plan or what the desk holds is in the way, a scene or a write is not held,
    or a row does not land; 2 when the desk does not answer; 130 on Ctrl-C. The last two leave
    the mix as it then is and name the file that puts it back."""
    night = build_night(load_plan(args.plan))
    if night.blocking:
        print("\n".join(report(night, lead="not pushed: ")))
        return 1
    _need_pulls(night, args.plan)
    desk = DeskShow(args.ip, port=_osc.X32_PORT, timeout=args.timeout, settle=args.settle)
    push = Push(night, desk, _view.cmd_step)
    try:
        look = push.look(others=args.replace)
        if look.stops(replace=args.replace):
            print("\n".join(_view.in_the_way(look)))
            return 1
        before = _view.replaced(look)
        if args.dry_run:
            print("\n".join([*before, *_view.would(push, look)]))
            return 0
        print("\n".join([*before, _view.CAUTION]))
        mark(args)
        pushed = push.run(look)
    except (_osc.OscError, OSError) as e:   # OSError: the mix's file, or a closed stdout
        if not push.found and isinstance(e, OSError):
            raise
        rest = ("; nothing was written" if not push.found else
                "; the mix is back as it was" if push.back else f"\n{_put_back(push, args.ip)}")
        print(f"show-push failed: {e}{rest}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"stopped: {_put_back(push, args.ip)}\nrun show-push again to finish the show"
              if push.found else "stopped before anything was written", file=sys.stderr)
        return 130
    except Exception:
        if not push.back:
            print(_put_back(push, args.ip), file=sys.stderr)
        raise
    print("\n".join(_view.closing(pushed, push.found, args.ip)))
    return 0 if pushed.ok else 1


def known(night: Night, key: str, names: list[str]) -> None:
    if key not in names:
        *first, last = names
        either = f"{', '.join(first)} or {last}" if first else last
        raise InvalidInputError(f"the plan has no band {key!r}: name {either}")


def saveable(night: Night, key: str) -> None:
    """Refuse a ``key`` no slot is saved for."""
    known(night, key, [*night.bands, BASE])
    if key != BASE and not any(row.band == key for row in night.rows):
        cut = dict.fromkeys(row.band for row in night.bands[key].rows)
        raise InvalidInputError(f"no cue is cut from {key}: its rows are {and_list(list(cut))}'s, "
                                "and are saved as theirs")


def run_show_save(args) -> int:
    """Exit 1 when it stops before the file is kept or leaves something to settle, 2 when the desk does
    not answer or the file cannot be written, 130 on Ctrl-C."""
    night, key = build_night(load_plan(args.plan)), args.band
    saveable(night, key)
    _need_pulls(night, args.plan)
    if args.bring and args.anyway:
        raise InvalidInputError("--bring writes the waiting lines and --anyway saves without them: one of the two")
    desk = DeskShow(args.ip, port=_osc.X32_PORT, timeout=args.timeout)
    save = Save(night, key, desk, _band.cmd_step)
    try:
        held = look(night, desk)
        if held.other:
            print(f"not saved: {_band.other_show(held.other)}. Run show-push first.")
            return 1
        if held.safes:
            print("\n".join(_band.safes(held.safes)))
        save.read()
        if not args.anyway and (near := save.nearer()):
            print("\n".join(_band.nearer(near, night, key, args.plan)))
            return 1
        if (waits := save.waiting()) and not _settled(args, save, waits):
            return 1
        done = save.run()
    except NotHeld as e:
        print(f"stopped: {e}; no file was written. Run show-save again.")
        return 1
    except (_osc.OscError, OSError) as e:
        if not save.begun and isinstance(e, OSError):
            raise
        print(f"show-save failed: {e}; {_part(save)}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"stopped: {_part(save)}", file=sys.stderr)
        return 130
    if not isinstance(done, Taken):
        print("\n".join(_band.moving(done, save.pull)))
        return 1
    print("\n".join(_band.taken(done, key)))
    return 1 if done.night.blocking or key == BASE and done.strays.left else 0


def _settled(args, save: Save, waits: list[Change]) -> bool:
    """Lines waiting brought or passed over, as ``args`` say; False when the save stops at them."""
    if args.anyway:
        return True
    scene = source(save.night, args.band).scene
    if not args.bring:
        print("\n".join(_waiting.stop(waits, save.dropped(waits), scene, save.pull, args.band, args.plan)))
        return False
    desk = save.pull
    done = save.bring(waits, lambda _: mark(args))
    print("\n".join(_waiting.put(waits, scene, desk, done)), flush=True)
    return done.ok


def _part(save: Save) -> str:
    if save.kept:
        return "the slots and the file above are saved; what the bands leave now was not worked out"
    return ("the slots may be saved in part and no file was written: run show-save again"
            if save.begun else
            f"{counted(len(save.wrote), 'waiting line')} went out to the desk and nothing was saved: see that "
            f"it has {', '.join(save.wrote)} before saving" if save.wrote else "nothing was saved")


def run_show_go(args) -> int:
    """Exit 1 when it stops, a row does not land or a line moved meanwhile, 2 when the desk does not
    answer, 130 on Ctrl-C."""
    night, key = build_night(load_plan(args.plan)), args.band
    if key == BASE:
        raise InvalidInputError("base is row 1: show-go PLAN BAND --reset fires it before a band's rows")
    known(night, key, list(night.bands))
    desk = DeskShow(args.ip, port=_osc.X32_PORT, timeout=args.timeout, settle=args.settle)
    go = Go(night, key, desk, reset=args.reset)
    try:
        held = look(night, desk)
        if held.other:
            print(f"not fired: {_band.other_show(held.other)}. Run show-push first.")
            return 1
        if held.safes:
            print("\n".join(_band.safes(held.safes)))
        rows = go.read()
        print("\n".join(_band.ahead(rows, go.night)))
        if args.dry_run:
            print("\n".join(_band.would_bring(go)))
            return 0
        print(_band.firing(go), flush=True)
        mark(args)
        go.fire()
        done = go.bring(go.check())
    except NotHeld as e:
        print(f"stopped: {e}; {_band.so_far(go)}")
        return 1
    except _osc.OscError as e:
        print(f"show-go failed: {e}; {_band.so_far(go)}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print(f"stopped: {_band.so_far(go)}", file=sys.stderr)
        return 130
    print("\n".join(_band.gone(done, night, key, args.plan, safes=bool(held.safes))))
    return 0 if done.ok else 1
