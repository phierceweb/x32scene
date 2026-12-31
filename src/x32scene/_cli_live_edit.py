"""CLI glue for ``live``, an edit made on the running desk, and ``undo``, the desk as it was."""

from __future__ import annotations

import sys
from pathlib import Path

from pw_foundation.exceptions import FlowException, InvalidInputError

from . import _json
from . import _json_live
from . import _views_live as _view
from ._cli_edit_words import screened_edit
from ._cli_files import clean
from ._cli_inplace import apply_edit
from ._cli_strips import STRIP_COMMANDS
from .model import Scene
from .orchestrators import live as _live
from .orchestrators import undo as _undo
from .orchestrators.live import Link
from .services import osc as _osc
from .services.undo_runs import Keeper

_NOT_LIVE = dict.fromkeys(("set-bus-link", "move-inputs", *sorted(STRIP_COMMANDS)),
                          "it is not made on a running desk")
_IN_PART = "the desk may hold part of it, and x32scene undo puts it back"


def keeper(args) -> Keeper:
    """What keeps a run of ``args``'s command for ``undo``."""
    return Keeper(Path(args.undo_dir), args.ip, args.words)


def mark(args) -> None:
    """Keep that ``args``'s command wrote to the desk, for ``undo`` to stop at."""
    kept = keeper(args)
    kept.mark()
    say_unkept(kept)


def say_unkept(kept: Keeper) -> None:
    if kept.error:
        print(f"not kept for undo: {kept.error}", file=sys.stderr)


def _parsed(text: str):
    return screened_edit(text, said="edit", refused=_NOT_LIVE,
                         instead="run it on a pull with -o OUT.scn and load that",
                         no_out="the desk is what it changes")


def run_live(args) -> int:
    """Exit 1 when it stops before a write or a line is not held or not answered, 2 when the desk does
    not answer, 130 on Ctrl-C."""
    edits = [(text, _parsed(text)) for text in args.edits]

    def step(scene: Scene) -> list[str]:
        said = []
        for text, parsed in edits:
            try:
                said.append(apply_edit(scene, parsed))
            except (FlowException, KeyError, IndexError, ValueError, OSError) as e:
                raise InvalidInputError(f"edit {text!r}: {clean(e)}; nothing written") from e
        return said

    link = Link(args.ip, _osc.X32_PORT, args.timeout)
    kept, written = keeper(args), None
    try:
        edit = _live.edit_desk(link, step)
        stopped = bool(edit.ignored or edit.careful and not args.careful)
        if not args.json:
            print("\n".join(_view.edit_lines(edit, dry_run=args.dry_run, careful=args.careful)),
                  flush=True)
        if edit.changes and not (stopped or args.dry_run):
            written = _live.write_edit(edit, link, passes=args.passes, first_write=kept)
    except _osc.OscError as e:
        print(f"live failed: {e}; nothing was written", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped before anything was written", file=sys.stderr)
        return 130
    say_unkept(kept)
    if args.json:
        _json.dump(_json_live.live_doc(args.edits, edit, written, kept, args))
    elif written is not None:
        print("\n".join(_view.written_lines(edit, written, kept)))
    if written is None:
        return 1 if stopped and not args.dry_run else 0
    return _ended("live", written)


def _ended(command: str, done) -> int:
    after = _IN_PART if command == "live" else "the desk may hold part of it; run undo again to finish"
    if done.interrupted:
        print(f"stopped: {after}", file=sys.stderr)
        return 130
    if done.error:
        print(f"{command} failed: {done.error}; {after}", file=sys.stderr)
        return 2
    return 0 if done.ok else 1


def run_undo(args) -> int:
    """Exit 1 when it stops before a write or a line is not held, 2 when the desk does not answer,
    130 on Ctrl-C."""
    found = _undo.newest(Path(args.undo_dir), args.ip)
    if found.run is None and not found.after:
        raise InvalidInputError(f"nothing to undo: no run on {args.ip} is kept in {args.undo_dir}")
    if found.after and (found.run is None or not args.anyway):
        print("\n".join(_view.not_in_undo(found)))
        return 1
    link = Link(args.ip, _osc.X32_PORT, args.timeout)
    try:
        plan = _undo.look(found.run, link)
        stopped = bool(plan.touched) and not args.anyway
        print("\n".join(_view.undo_lines(plan, stopped=stopped, dry_run=args.dry_run)), flush=True)
        if args.dry_run or stopped:
            return 0 if args.dry_run else 1
        done = _undo.put_back(plan, link)
    except _osc.OscError as e:
        print(f"undo failed: {e}; nothing was written", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped before anything was written", file=sys.stderr)
        return 130
    print("\n".join(_view.undone_lines(plan, done, found.left)))
    return _ended("undo", done)
