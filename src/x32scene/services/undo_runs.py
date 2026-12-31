"""What a command wrote onto the desk, kept to be put back: a folder a run with ``before.scn``,
``after.scn`` and ``run.json``, the newest ``KEPT`` of them."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..model import Line, Scene, write_file
from ..tables_lines import SCENE_PATHS
from .diff import Change
from .osc_pull import scene_of

KEPT = 10
_FILES = ("before.scn", "after.scn", "run.json")
_NAME = re.compile(r"(\d{6}) \d{4}-\d\d-\d\d \d{6}")   # numbered, so a clock set back keeps the order
_PLACE = {path: n for n, path in enumerate(SCENE_PATHS)}


@dataclass
class Run:
    folder: Path
    when: str                 # "YYYY-MM-DD HH:MM:SS"
    words: list[str]          # the command's
    ip: str                   # as given
    lines: bool = True        # False: a run whose lines were not kept
    undone: bool = False
    blind: list[str] = field(default_factory=list)   # written with nothing known of before

    def scenes(self) -> tuple[Scene, Scene]:
        """The lines it wrote, as the desk held them and as it wrote them."""
        try:
            before, after = (Scene.load(str(self.folder / name)) for name in _FILES[:2])
        except (OSError, ValueError) as e:
            raise ValueError(f"{self.folder}: this kept run cannot be read ({e})") from e
        return before, after

    def mark_undone(self) -> None:
        self.undone = True
        self.save()

    def save(self) -> None:
        doc = {"when": self.when, "command": self.words, "ip": self.ip, "lines": self.lines,
               "undone": self.undone, "no_before": self.blind}
        write_file(str(self.folder / _FILES[2]), (json.dumps(doc, indent=2) + "\n").encode("utf-8"))


def _folders(root: Path) -> list[Path]:
    """The numbered folders under ``root``, newest first."""
    if not root.is_dir():
        return []
    return sorted((d for d in root.iterdir() if _NAME.fullmatch(d.name)), reverse=True)


def runs(root: Path, ip: str) -> list[Run]:
    """The runs kept under ``root`` that wrote to ``ip`` and are not undone, newest first. Raises
    ValueError for one that cannot be read: passing over it would undo an older one."""
    out = []
    for folder in _folders(root):
        if not (folder / _FILES[2]).exists():   # cut short before anything was written
            continue
        try:
            doc = json.loads((folder / _FILES[2]).read_text(encoding="utf-8"))
            run = Run(folder, doc["when"], list(doc["command"]), doc["ip"], doc["lines"],
                      doc["undone"], list(doc["no_before"]))
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ValueError(f"{folder}: this kept run cannot be read ({e!r})") from e
        if run.ip == ip and not run.undone:
            out.append(run)
    return out


class Keeper:
    """Keeps one run of the command ``words`` under ``root``. Called with the lines about to be
    written for the first time (``load_scene``'s ``first_write``). A folder that cannot be written
    raises nothing: ``error`` says why, and nothing later is kept either."""

    def __init__(self, root: Path, ip: str, words: Sequence[str]):
        self.root, self.ip, self.words = root, ip, list(words)
        self.run: Run | None = None
        self.error: str | None = None
        self._changes: dict[str, Change] = {}

    def __call__(self, changes: Iterable[Change]) -> None:
        self._changes.update((c.path, c) for c in changes)
        self._keep(lines=True)

    def mark(self) -> None:
        """Keep the run's words and time alone: what it does cannot be put back from here."""
        self._keep(lines=False)

    def _keep(self, *, lines: bool) -> None:
        if self.error:
            return
        try:
            run = self.run or self._made(lines)
            if lines:
                kept = sorted(self._changes.values(), key=lambda c: _PLACE.get(c.path, len(_PLACE)))
                run.blind = [c.path for c in kept if c.before is None]
                for name, raws in zip(_FILES, ([c.before for c in kept if c.before is not None],
                                               [c.after for c in kept]), strict=False):
                    scene_of(name.removesuffix(".scn"), map(Line.parse, raws)).save(
                        str(run.folder / name))
            run.save()
            self.run = run
            self._drop_oldest()
        except OSError as e:
            self.error = str(e)

    def _made(self, lines: bool) -> Run:
        now = datetime.now()
        self.root.mkdir(parents=True, exist_ok=True)
        n = max((int(d.name[:6]) for d in _folders(self.root)), default=0)
        while True:
            n += 1
            folder = self.root / f"{n:06d} {now:%Y-%m-%d %H%M%S}"
            try:
                folder.mkdir()
            except FileExistsError:   # another command's, this second
                continue
            return Run(folder, f"{now:%Y-%m-%d %H:%M:%S}", self.words, self.ip, lines)

    def _drop_oldest(self) -> None:
        for folder in _folders(self.root)[KEPT:]:
            with suppress(OSError):
                for name in _FILES[::-1]:   # without its run.json it is no run
                    (folder / name).unlink(missing_ok=True)
                folder.rmdir()   # kept when it holds anything else
