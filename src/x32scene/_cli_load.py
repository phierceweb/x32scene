"""CLI glue for `load`: a scene or snippet onto the running desk, read back until it holds."""

from __future__ import annotations

import os
import sys

from pw_foundation.exceptions import InvalidInputError

from . import _json
from . import _views_desk as _vdesk
from ._cli_files import file_kind, load_checked
from .services import load as _load
from ._cli_live_edit import keeper, say_unkept
from .services.load_keep import Keep
from .services import osc as _osc


def run_load(args) -> int:
    """Exit 2 when the desk does not answer, 1 when a line is not read back as written or a
    kept line changed, 130 on Ctrl-C; after writes went out, both say the desk may hold
    part of the file. ``--dry-run`` reads the desk and exits 0, whatever a load would write."""
    kind = file_kind(args.file)
    if kind not in (None, "scn", "snp"):
        raise InvalidInputError(f"{args.file}: load takes a scene or a snippet, not a .{kind}")
    target = load_checked(args.file)
    try:
        _load.refuse_unloadable(target)
    except ValueError as e:
        raise InvalidInputError(f"{args.file}: {e}; nothing written") from None
    name = os.path.basename(args.file)
    keep = Keep(buses=args.keep_bus or [], globs=args.keep or [])
    plan, kept = None, keeper(args)
    try:
        if args.dry_run:
            plan = _load.plan_load(target, args.ip, port=_osc.X32_PORT, timeout=args.timeout,
                                   keep=keep if keep.buses or keep.globs else None)
        else:
            result = _load.load_scene(target, args.ip, port=_osc.X32_PORT, timeout=args.timeout,
                                      passes=args.passes,
                                      keep=keep if keep.buses or keep.globs else None,
                                      first_write=kept)
    except _load.Unloadable as e:
        raise InvalidInputError(f"{args.file}: {e}; nothing written") from None
    except _osc.OscError as e:
        print(f"load failed: {e}; nothing was written", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("stopped before anything was written", file=sys.stderr)
        return 130
    if plan is not None:
        if args.json:
            _json.dump(_json.load_plan_doc(args.file, plan))
        else:
            _vdesk.cmd_load_plan(plan, target, name)
        return 0
    say_unkept(kept)
    folder = str(kept.run.folder) if kept.run else None
    if args.json:
        _json.dump(_json.load_doc(args.file, result, target) | {"undo": folder})
    else:
        _vdesk.cmd_load(result, target, name, args.passes)
        if folder:
            print(f"x32scene undo puts the desk back as it was (kept in {folder})")
    partial = (f"the desk may hold part of {name}; run load again to finish"
               + (", or undo to put the desk back" if folder else ""))
    if result.interrupted:
        print(f"stopped: {partial}", file=sys.stderr)
        return 130
    if result.error:
        print(f"load failed: {result.error}; {partial}", file=sys.stderr)
        return 2
    return 0 if result.ok else 1
