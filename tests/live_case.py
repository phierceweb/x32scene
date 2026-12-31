"""``live``, ``load`` and ``undo`` typed on a fake desk, each test with a folder of kept runs of its own."""

import json
import os
from pathlib import Path
from unittest import mock

from tests.setup_case import SetupCase
from tests.show_desk import ShowDesk
from x32scene.model import Line, Scene
from x32scene.services import osc as O

EXAMPLE = Path(__file__).parent / "fixtures" / "example.scn"
SAFE = "/-prefs/safe_masterlevels"


class DyingDesk(ShowDesk):
    """Goes silent once it has taken ``after`` root writes; ``interrupt`` is a Ctrl-C instead."""

    def __init__(self, text: str, *, after: int, **kw):
        super().__init__(text, **kw)
        self.after = after

    def handle(self, addr: str, args: list, client) -> None:
        if len(self.writes) < self.after or addr == "/caught-up":
            super().handle(addr, args, client)


class LiveCase(SetupCase):
    def setUp(self):
        super().setUp()
        self.kept = self.dir / "undo"
        patched = mock.patch.dict(os.environ, {"X32SCENE_UNDO": str(self.kept)})
        patched.start()
        self.addCleanup(patched.stop)

    def desk(self, *lines: str, kind: type[ShowDesk] = ShowDesk, safe: str = "OFF", **kw) -> ShowDesk:
        """A running desk that holds the example with ``lines`` in place of its own."""
        scene = Scene.parse(EXAMPLE.read_text(encoding="utf-8"))
        for ln in map(Line.parse, lines):
            scene.get(ln.path).take(ln)
        desk = kind(scene.dump(), **kw)
        desk.lines[SAFE] = f"{SAFE} {safe}"
        desk.start()
        self.addCleanup(desk.__exit__)
        return desk

    def on(self, desk: ShowDesk, *argv: str, timeout: str = "0.2", waiting=lambda _: None) -> tuple[int, str, str]:
        def sleep(seconds: float) -> None:
            desk.caught_up()
            waiting(seconds)
        with mock.patch.object(O, "X32_PORT", desk.port), \
             mock.patch("x32scene.services.load.time.sleep", side_effect=sleep):
            return self.run_cli(*argv, "--ip", "127.0.0.1", "--timeout", timeout)

    def moved(self, was: dict[str, str], desk: ShowDesk) -> dict[str, str]:
        """The lines of the desk that hold other values than in ``was``."""
        return {path: " ".join(raw.split()) for path, raw in desk.lines.items() if raw.split() != was[path].split()}

    def runs(self) -> list[dict]:
        """What each kept folder's ``run.json`` says, newest first."""
        found = sorted(self.kept.iterdir(), reverse=True) if self.kept.exists() else []
        return [json.loads((d / "run.json").read_text()) | {"folder": d} for d in found]


class UndoCase(LiveCase):
    def edit(self, desk, *edits: str) -> None:
        rc, out, err = self.on(desk, "live", *edits, "--careful")
        self.assertEqual((rc, err), (0, ""), out)

    def file(self, name: str, *lines: str) -> str:
        path = self.dir / name
        path.write_text("\n".join(['#4.0# "X" "" %000000000 1', *lines]) + "\n")
        return str(path)
