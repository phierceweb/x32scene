"""The files behind each band of a generated night, with a log of what ``show-edit`` puts in them: what a
save says it stops at or drops, held to that."""

import contextlib
import functools
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from tests.live_case import SAFE
from tests.night_desk import NightDesk, NightDeskCase
from tests.night_inputs import between_steps, desk
from tests.night_things import Held, Place, missed, places
from x32scene import Scene
from x32scene.model import Line
from x32scene.orchestrators._waiting import dropped
from x32scene.orchestrators.show_night import Night as BuiltNight, source
from x32scene.services.diff import Change
from x32scene.services.recall import as_written


@functools.lru_cache(maxsize=32)
def _values(path: Path) -> dict[str, list[str]]:
    return as_written(Scene.load(str(path)))


def said_of(out: str, lead: str) -> int:
    """How many lines a save says of after ``lead``."""
    found = re.search(rf"^{lead} (\d+) lines? changed in", out, re.M)
    return int(found[1]) if found else 0


class NightFilesCase(NightDeskCase):
    seen: Counter
    typed: dict[str, dict[str, set[Place]]]   # by band, or the base: where each line was given a value since its last save
    built: tuple[tuple[str, list[str]], BuiltNight] | None = None

    def night(self, plan: str) -> BuiltNight:
        """Built anew when a file of it is."""
        if self.built is None or self.built[0] != (plan, self.files(plan)):
            self.built = (plan, self.files(plan)), super().night(plan)
        return self.built[1]

    def files(self, plan: str) -> list[str]:
        return sorted(path.name for path in Path(plan).parent.glob("pulls/*"))

    def newest(self, plan: str, key: str) -> Held:
        return desk(source(self.night(plan), key).scene)

    def pull(self, at: NightDesk) -> Scene:
        return Scene([ln for ln in at.scene().lines if ln.path != SAFE])

    def holds(self, at: NightDesk) -> Held:
        return desk(self.pull(at))

    @contextlib.contextmanager
    def logged(self, plan: str) -> Iterator[None]:
        """What an edit made inside puts in each file, whatever its command says."""
        def newest() -> dict[str, dict[str, list[str]]]:
            return {key: _values(source(self.night(plan), key).path) for key in self.typed}
        before = newest()
        yield
        for key, now in newest().items():
            for path, args in now.items():
                if args != before[key][path]:
                    self.typed[key].setdefault(path, set()).update(places(before[key][path], args))

    def lost(self, plan: str, key: str, held: Held) -> Held:
        """{line: what is held, but each value put in ``key``'s files by an edit as the newest has it}, for the
        lines where that is not what is held (``night_things.missed``)."""
        new = self.newest(plan, key)
        return dict(filter(None, (missed(new, held, path, sorted(at, key=str)) for path, at in self.typed[key].items())))

    def agreed(self, said: list[Change], truth: Held, aside: set[str]) -> Held:
        """What the code says of lines, held to the ``truth`` but for those ``aside``."""
        names = desk(Scene([Line.parse(change.after) for change in said]))
        apart = {p for p in names.keys() | truth.keys() if names.get(p) != truth.get(p)}
        self.assertLessEqual(apart, aside)
        self.seen["set aside"] += len(apart)
        return names

    def save_base(self, at: NightDesk, plan: str) -> None:
        """Past every stop: what it drops is said all the same."""
        aside = set().union(*(between_steps(Scene.load(str(path))) for path in self.kept_in(plan, "base")))
        lost = self.agreed(dropped(self.night(plan), "base", self.pull(at)), self.lost(plan, "base", self.holds(at)), aside)
        _, out, err = self.told(at, plan, "show-save", "base", "--anyway")
        self.assertEqual((err, said_of(out, "this save drops")), ("", len(lost)), out)
        self.seen["dropped of the base"] += len(lost)
