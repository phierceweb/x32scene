"""The ``--json`` document of ``live``."""

from __future__ import annotations

from ._json import diff_doc
from .orchestrators.live import Edit, Written
from .services.diff import Change
from .services.undo_runs import Keeper


def _changes(changes: list[Change]) -> list[dict]:
    return diff_doc(changes)["changes"]


def live_doc(texts: list[str], edit: Edit, done: Written | None, kept: Keeper, args) -> dict:
    """``changes`` is what the edits move, ``written`` those of them that went out: none for a
    dry run, or when ``careful`` or ``ignored`` stopped it."""
    out = set(done.paths) if done else set()
    stopped = bool(edit.ignored or edit.careful and not args.careful)
    return {"edits": [{"edit": text, "said": said} for text, said in zip(texts, edit.said, strict=True)],
            "ok": done.ok if done else not stopped, "dry_run": args.dry_run,
            "changes": _changes(edit.changes),
            "careful": [{"kind": c.kind, "path": c.path, "strip": c.group} for c in edit.careful],
            "ignored": edit.ignored,
            "written": _changes([c for c in edit.changes if c.path in out]),
            "rounded": _changes(done.rounded if done else []),
            "not_held": _changes(done.not_held if done else []),
            "unanswered": done.unanswered if done else [],
            "moved_besides": _changes(done.besides if done else []),
            "undo": str(kept.run.folder) if kept.run else None,
            "error": done.error if done else None,
            "interrupted": done.interrupted if done else False}
