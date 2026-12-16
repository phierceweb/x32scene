"""All-or-nothing edits: a setter that writes more than one value works on a :class:`Draft`,
whose ``write`` is its last step, so a refusal on the way leaves the scene as it was."""

from __future__ import annotations

from dataclasses import replace

from ..model import Line, Scene


class Draft:
    """Copies of the lines an edit reaches, read and edited in place of the scene's own."""

    def __init__(self, scene: Scene | Draft):
        self._scene = scene
        self._lines: dict[int, tuple[Line, Line]] = {}

    def get(self, path: str) -> Line | None:
        """The copy standing for ``scene.get(path)``, the same one on every call."""
        line = self._scene.get(path)
        if line is None:
            return None
        return self._lines.setdefault(id(line), (line, replace(line, args=list(line.args))))[1]

    def write(self) -> list[str]:
        """Put every edited copy into the scene; returns the paths whose values changed."""
        changed = [line.path for line, copy in self._lines.values() if line.args != copy.args]
        for line, copy in self._lines.values():
            line.take(copy)
        return changed
