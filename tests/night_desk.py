"""A generated night (``tests/night_inputs.py``) on the fake desk: one that keeps each value on its
own step, as a desk does, and can lose what it is told and what it answers."""

import functools
import json
import random
from pathlib import Path
from time import sleep   # a command's waits patch time.sleep
from unittest import mock

from tests.desk_case import DeskCase
from tests.edit_inputs import LINKS
from tests.night_inputs import Night, a_band, a_night, on_a_few_strips, on_steps
from tests.show_desk import ShowDesk, beside
from x32scene import Scene
from x32scene.model import Line
from x32scene.services.desk_show import DeskShow


class NightDesk(ShowDesk):
    """``loses``: the share of messages lost each way. ``busy``: seconds more that a save takes."""

    def __init__(self, text: str, *, seed: str = "", loses: float = 0.0, busy: float = 0.0, **faults):
        super().__init__(text, **faults)
        self.rnd, self.loses, self.busy = random.Random(seed), loses, busy
        self.lines = {path: _stepped(raw) for path, raw in self.lines.items()}

    def handle(self, addr: str, args: list, client) -> None:
        if addr == "/caught-up" or self.rnd.random() >= self.loses:
            super().handle(addr, [_stepped(args[0])] if addr == "/" else args, client)

    def reply(self, client, addr: str, args: list) -> None:
        if addr == "/caught-up" or self.rnd.random() >= self.loses:
            super().reply(client, addr, args)

    def save(self, *args) -> int:
        sleep(self.busy)
        return super().save(*args)

    def mend(self) -> None:
        self.loses, self.meddle = 0.0, None


def _stepped(raw: str) -> str:
    line = Line.parse(raw)
    on_steps(line)
    return line.raw


def unlinked(scene: Scene) -> Scene:
    """``scene`` with no pair of its strips linked."""
    for line in LINKS.values():
        for i in range(len(scene.get(line).args)):
            scene.get(line).set_arg(i, "OFF")
    return scene


def paired(scene: Scene) -> Scene:
    """``scene`` as a desk can hold it: a channel pair it links has the odd side's values on both."""
    for ln in scene.find("/ch/"):
        if int(ln.path[4:6]) % 2 and (other := beside(ln, scene.get)):
            scene.get(other.path).take(other)
    return scene


class NightDeskCase(DeskCase):
    def a_plan(self, seed: str) -> tuple[Night, str]:
        """A night with nothing to settle but what it accepts, and its plan's path: no pair of its
        house is linked, so no row can split one."""
        night = on_a_few_strips(random.Random(f"strips {seed}"), a_night(random.Random(seed)))
        unlinked(night.house)
        night.plan.update(accept=["*"], protect=[], pulls="pulls")
        folder = self.dir / seed
        folder.mkdir()
        for name, scene in (night.bands | {"house": night.house}).items():
            paired(scene).save(str(folder / f"{name}.scn"))
        path = folder / "plan.json"
        path.write_text(json.dumps(night.plan), encoding="utf-8")
        return night, str(path)

    def found(self, night: Night, seed: str, **kw) -> NightDesk:
        """A desk nobody set up for this night."""
        mix = paired(a_band(random.Random(f"found {seed}"), night.house))
        return self.desk(mix, kind=NightDesk, seed=seed, **kw)

    def told(self, desk: NightDesk, plan: str, cmd: str, *words: str, timeout: str = "0.5") -> tuple[int, str, str]:
        """``cmd`` on ``desk``, which has half a second to answer a save, however little it has for a read."""
        with mock.patch("x32scene._cli_show_desk.DeskShow", functools.partial(DeskShow, answer=0.5)):
            return self.run_on(desk, cmd, plan, *words, timeout=timeout)

    def kept_in(self, plan: str, key: str) -> list[Path]:
        return sorted(Path(plan).parent.glob(f"pulls/{key} *.scn"))


def body(scene: Scene) -> list[str]:
    """The lines of a scene, without a file's header."""
    return [ln.raw for ln in scene.lines if ln.path.startswith("/")]
