"""CLI glue for the commands that take a show plan."""

from __future__ import annotations

import os
import re

from ._cli_files import write_into
from ._views_night import report, written
from ._views_night_sheet import sheet
from .orchestrators._plan_files import load_plan
from .orchestrators.show_night import build_night


def _show_files(folder: str, show: str) -> list[str]:
    """The files in ``folder`` named as a build of ``show`` names its own."""
    if not os.path.isdir(folder):
        return []
    own = re.compile(rf"{re.escape(show)}\.(shw|\d{{3}}\..+)|.+\.state\.scn")
    return sorted(name for name in os.listdir(folder) if own.fullmatch(name))


def run_show_setup(args) -> int:
    """Print the night's report and write its files; with something still to settle, exit 1
    and write nothing."""
    night = build_night(load_plan(args.plan))
    print("\n".join(report(night)))
    held = _show_files(args.dir, night.plan.show)
    if night.blocking:
        if held:
            print(f"{args.dir} still holds an earlier build")
        return 1
    files = night.files() | {"night.md": sheet(night, args.plan, args.dir)}
    sources = [night.base.path, *(band.source.path for band in night.bands.values())]
    write_into(args.dir, [(os.path.join(args.dir, name), text.encode("utf-8"))
                          for name, text in files.items()],
               args.plan, *map(str, sources), force=args.force)
    print("\n".join(["", *written(night, args.dir, files=len(files),
                                  others=[name for name in held if name not in files])]))
    return 0
