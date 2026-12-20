"""The user-patch subcommands, set-record and set-user-in, run on a scene or as a snippet
--edit."""

from __future__ import annotations

from ._cli_files import load_checked, refuse_overwrite
from .model import Scene
from .services import routing as _routing
from .services import routing_out as _rout
from .services import routing_userpatch as _up

USER_PATCH_COMMANDS = frozenset({"set-record", "set-user-in"})


def record_lines(row: dict) -> list[str]:
    """A ``routing_userpatch.record_row`` in words: the track's old and new source and slot, then
    every other destination that slot feeds."""
    lines = [f"track {row['track']}: {row['before']} -> {row['after']} "
             f"(user-out slot {row['slot']})"]
    if row["also_feeds"]:
        lines.append(f"  user-out slot {row['slot']} also feeds {', '.join(row['also_feeds'])}")
    return lines


def user_patch_edit(sc: Scene, args) -> str:
    """Apply one of USER_PATCH_COMMANDS to ``sc`` and say what it changed."""
    if args.cmd == "set-user-in":
        before, after = _up.set_user_in(sc, args.slot, args.source)
        readers = _rout.user_in_readers(sc, args.slot)
        return (f"user-in slot {args.slot}: {before} -> {after}\n"
                f"  user-in slot {args.slot} feeds {', '.join(readers) or 'nothing'}")
    _up.record_slot(sc, args.track)
    before = dict(_routing.record_map(sc))[args.track]
    _up.set_record(sc, args.track, args.source)
    return "\n".join(record_lines(_up.record_row(sc, args.track, before)))


def run_user_patch(args) -> int:
    """Run one of USER_PATCH_COMMANDS: exit 0 having written OUT; a refusal raises, nothing written."""
    refuse_overwrite(args.out, args.scene, force=args.force)
    sc = load_checked(args.scene)
    msg = user_patch_edit(sc, args)
    sc.save(args.out)
    print(f"{msg}\nwrote {args.out}\nLOAD-TEST on the console before a gig.")
    return 0
