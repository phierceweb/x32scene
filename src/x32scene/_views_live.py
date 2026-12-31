"""What ``live`` and ``undo`` print. Presentation only."""

from __future__ import annotations

import shlex

from ._views import by_strip_lines
from ._views_moves import moves_by_strip
from .model import Scene
from .orchestrators.live import Edit, Written
from .orchestrators.show_night import counted
from .orchestrators.undo import Newest, PutBack, Undone
from .services.careful import OPENS, Careful
from .services.describe import strip_label
from .services.diff import Change
from .services.recall import moved
from .services.strip_moves import strip_moves
from .services.undo_runs import Keeper, Run

_KINDS = {OPENS: "opens audio"}


def _moves(was: Scene, now: Scene) -> list[str]:
    return moves_by_strip(strip_moves(now, moved(was, now)), "was")


def _careful(scene: Scene, lines: list[Careful]) -> list[str]:
    return [f"  {_KINDS.get(c.kind, c.kind):<11}  "
            f"{strip_label(scene, c.group) if c.kind == OPENS else c.path}" for c in lines]


def edit_lines(edit: Edit, *, dry_run: bool, careful: bool) -> list[str]:
    """What the edits say and move, and what stops them being written."""
    if not edit.changes:
        return [*edit.said, "the desk already holds this: nothing written"]
    out, stops = edit_moves(edit), edit_stops(edit, careful=careful)
    if dry_run:
        return [*out, *stops, "dry run: nothing written"]
    return [*out, *stops, "nothing written"] if stops else out


def edit_moves(edit: Edit) -> list[str]:
    out = [*edit.said, f"{counted(len(edit.changes), 'line')} of the desk:",
           *_moves(edit.before, edit.after)]
    return [*out, "to be careful of:", *_careful(edit.after, edit.careful)] if edit.careful else out


def edit_stops(edit: Edit, *, careful: bool) -> list[str]:
    """Why the lines of ``edit`` are not to be written, and what to do."""
    stops = []
    if edit.ignored:
        stops += [f"Safe Main Levels is on, and the desk ignores a write to the fader of "
                  f"{' and '.join(path.removesuffix('/mix') for path in edit.ignored)}: turn it off in "
                  "the desk's Setup, or move the fader there"]
    if edit.careful and not careful:
        stops += ["add --careful to write the lines to be careful of"]
    return stops


def _pairs(changes: list[Change]) -> list[str]:
    return [line for c in changes for line in (f"  {c.path}", f"    - {c.before}", f"    + {c.after}")]


def _besides(scene: Scene, changes: list[Change]) -> list[str]:
    if not changes:
        return []
    return [f"{counted(len(changes), 'line')} moved besides, by the desk itself or by a hand on it:",
            *by_strip_lines(scene, changes)]


def _paths(paths: list[str]) -> str:
    return ", ".join(paths[:8]) + (", …" if len(paths) > 8 else "")


def written_lines(edit: Edit, done: Written, kept: Keeper) -> list[str]:
    out = []
    if not done.result.passes and done.ok:
        out += ["the desk already holds this: nothing written"]
    elif done.ok:
        out += [f"written: {counted(len(done.paths), 'line')}, each read back"]
    elif done.paths:
        out += [f"written: {counted(len(done.paths), 'line')}"]
    out += as_held(edit.after, done)
    if kept.run is not None and not (done.error or done.interrupted):
        out += [f"x32scene undo puts it back (kept in {kept.run.folder})"]
    return out


def as_held(scene: Scene, done: Written) -> list[str]:
    """What the desk holds otherwise than it was written, or moved besides."""
    out = []
    if done.rounded:
        out += [f"{counted(len(done.rounded), 'line')} the desk keeps on its own steps, the edit's "
                "value -> the desk's:", *by_strip_lines(scene, done.rounded)]
    if done.not_held:
        out += [f"not held: {counted(len(done.not_held), 'line')}, as written and as the desk "
                "answers:", *_pairs(done.not_held)]
    if done.unanswered:
        out += [f"not answered, so not known: {_paths(done.unanswered)}"]
    return out + _besides(scene, done.besides)


def _told(run: Run) -> str:
    return f"{run.when}  {shlex.join(['x32scene', *run.words])}"


def not_in_undo(found: Newest) -> list[str]:
    """Why undo stops at a run that kept no lines, and the kept one before it."""
    out = ["the last thing done to the desk is not one undo puts back:",
           *(f"  {_told(run)}" for run in found.after)]
    if found.run is None:
        return [*out, "and no run before it is kept: nothing written"]
    return [*out, "the kept run before it:", f"  {_told(found.run)}",
            "add --anyway to put that one back: nothing written"]


def undo_lines(plan: PutBack, *, stopped: bool, dry_run: bool) -> list[str]:
    out = [f"undo of {_told(plan.run)}"]
    if plan.run.blind:
        out += [f"not known as it was, so left as it is: {_paths(plan.run.blind)}"]
    if plan.touched:
        out += [f"{counted(len(plan.touched), 'line')} the desk holds neither as that run wrote nor as before it "
                "(as it was, as written, now):"]
        for t in plan.touched:
            out += [f"  {t.path}", *(f"    {raw}" for raw in (t.kept, t.written, t.now))]
    if stopped:
        return [*out, "add --anyway to put back what was there before: nothing written"]
    if not plan.writes:
        return [*out, "the desk is as it was before it: nothing to write",
                *(["dry run: nothing written"] if dry_run else [])]
    if plan.careful:
        out += ["to be careful of:", *_careful(plan.result, plan.careful)]
    out += [f"{'would put' if dry_run else 'putting'} back {counted(len(plan.writes), 'line')}:",
            *_moves(plan.desk, plan.result)]
    return [*out, "dry run: nothing written"] if dry_run else out


def undone_lines(plan: PutBack, done: Undone, left: int) -> list[str]:
    out = []
    if done.not_held:
        out += [f"not held: {counted(len(done.not_held), 'line')}, as it was and as the desk answers:",
                *_pairs(done.not_held)]
    out += _besides(plan.result, done.besides)
    if done.ok:
        out += [f"the desk holds it; {counted(left, 'run')} before this one can be undone"]
    elif done.not_held:
        out += ["run undo again to go on with it"]
    return out
