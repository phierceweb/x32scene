"""The show service, and the commands that use it, on the bands of ``tests/night_bands.py`` against
the fake desk."""

import re
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from tests.night_bands import alt, base, blue, red, small, write_plan
from tests.setup_case import SetupCase
from tests.show_desk import WRITES, ShowDesk
from x32scene import Scene
from x32scene.orchestrators._plan_files import load_plan
from x32scene.orchestrators.show_night import Night, build_night
from x32scene.services import osc as O
from x32scene.services.desk_show import DeskShow

STAMP = re.compile(r"\d{4}-\d\d-\d\d \d{6}")


class DeskShowCase(unittest.TestCase):
    def on(self, desk: ShowDesk, **kw) -> DeskShow:
        """The service on ``desk``, which is running and has caught up at every wait."""
        self.slept: list[float] = []

        def sleep(seconds: float) -> None:
            self.slept.append(seconds)
            desk.caught_up()
        desk.start()
        self.addCleanup(desk.__exit__)
        self.addCleanup(self.only_a_show, desk)
        return DeskShow("127.0.0.1", port=desk.port, sleep=sleep, **{"timeout": 0.2} | kw)

    def only_a_show(self, desk: ShowDesk) -> None:
        self.assertEqual([addr for addr, _ in desk.sent if not WRITES.fullmatch(addr)], [])
        self.assertEqual(desk.writes, [])


class DeskCase(SetupCase):
    whole = False   # the fixture's every line, and not those of ``small``

    def plan(self, scenes=None, *, pulls: str | None = "pulls", **keys) -> str:
        scenes = {"base": base(), "blue": blue(), "red": red()} | (scenes or {})
        scenes = {key: self.sized(scene) for key, scene in scenes.items()}
        return write_plan(self.dir, scenes, **({"pulls": pulls} if pulls else {}) | keys)

    def sized(self, scene: Scene) -> Scene:
        return scene if self.whole else small(scene)

    def night(self, plan: str) -> Night:
        return build_night(load_plan(plan))

    def desk(self, scene: Scene | None = None, kind: type[ShowDesk] = ShowDesk, **kw) -> ShowDesk:
        """A running desk whose mix is ``scene``, by default one that is no band's."""
        desk = kind((scene or self.sized(alt())).dump(), **kw)
        desk.start()
        self.addCleanup(desk.__exit__)
        return desk

    def ready(self, plan: str, *rows: int, **kw) -> ShowDesk:
        """A running desk that holds the plan's show, once ``rows`` are fired, row 1 the base."""
        night = self.night(plan)
        has = {ln.path for ln in night.base.scene.lines}
        desk = self.desk(Scene([ln for ln in alt().lines if ln.path in has]), **kw)
        files = night.files()
        for line in files[f"{night.plan.show}.shw"].splitlines()[2:]:
            slot, _, fields = line.partition(" ")
            desk.memory[slot] = [v[1:-1] if v[0] == '"' else int(v[1:], 2) if v[0] == "%" else int(v)
                                 for v in re.findall(r'"[^"]*"|\S+', fields)]
        desk.memory["show"][0] = night.plan.show
        desk.held["scene/000"] = Scene.parse(night.base.scene.dump().split("\n", 1)[1])
        for n, row in enumerate(night.rows):
            desk.held[f"snippet/{n:03d}"] = row.slice.scene
        for row in rows:
            desk.fire(row - 1)
        return desk

    def by_hand(self, desk: ShowDesk, *moves: Callable[[Scene], object]) -> None:
        """The engineer's moves on the desk."""
        mix = Scene.parse(base().lines[0].raw + "\n" + desk.scene().dump())
        for move in moves:
            move(mix)
        desk.lines = {ln.path: ln.raw for ln in mix.lines[1:]}

    def run_on(self, desk: ShowDesk, *argv: str, timeout: str = "0.2",
               waiting: Callable[[float], object] = lambda _seconds: None) -> tuple[int, str, str]:
        """The command on ``desk``; ``waiting`` is called at each of its waits, with the desk
        caught up, and what the desk was told is held to what a show may write."""
        def sleep(seconds: float) -> None:
            desk.caught_up()
            waiting(seconds)
        with mock.patch.object(O, "X32_PORT", desk.port), \
             mock.patch("x32scene.services.load.time.sleep", side_effect=sleep):
            rc, out, err = self.run_cli(*argv, "--ip", "127.0.0.1", "--timeout", timeout)
        self.assertEqual([addr for addr, _ in desk.sent if not WRITES.fullmatch(addr)], [])
        return rc, STAMP.sub("<now>", out), STAMP.sub("<now>", err)

    def pulls(self) -> list[Path]:
        return sorted((self.dir / "pulls").iterdir()) if (self.dir / "pulls").exists() else []

    def untouched(self, desk: ShowDesk) -> None:
        """Nothing was written to the desk, and no file was."""
        self.assertEqual((desk.sent, desk.writes, self.pulls()), ([], [], []))
