"""The show a desk holds in its own memory: read, written and fired over OSC. A slot takes the
desk's live state and never gives it back, only its name and its filter, so that is as far as a
saved slot can be read back.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from ..model import Line, Scene
from .headers import scene_safes
from .osc import X32_PORT, OscError, UdpTransport, node_line
from .osc_pull import GIVE_UP, pull_all, pull_lines, pull_whole_scene
from .show import Cue
from .snippets import SnippetHeader

_ROOT = "/-show/showfile/"
_FILTER = ("eventtyp", "channels", "auxbuses", "maingrps")
_CURRENT = "-show/prepos/current"   # the place in the cue list of the row fired last
_ROW = ("numb", "name", "skip", "scene", "bit", "miditype", "midichan", "midipara1", "midipara2")
_GAP = 0.05        # between two fields
_READ_BACK = 0.5   # after a write, before the desk is asked: it can answer a save it is still at
_TRIES = 3         # a write can go missing on the way


class NotHeld(OscError):
    """The desk answered, and does not hold what was written."""


@contextmanager
def over_the_link() -> Iterator[None]:
    """A send that cannot leave (no route, the network gone) is a desk that does not answer."""
    try:
        yield
    except OSError as e:
        raise OscError(f"the link to the desk failed ({e})") from e


def _written(slot: str) -> str:
    kind, _, n = slot.partition("/")
    return {"show": "the show was named", "cue": f"row {int(n or 0) + 1} was written as"}.get(
        kind, f"{kind} slot {int(n or 0)} was saved as")


def snippet_fields(header: SnippetHeader) -> list[str]:
    """What a snippet slot saved with ``header`` reads as."""
    return Line.parse(header.line()).args


def row_fields(cue: Cue) -> list[str]:
    """What a row written with ``cue`` reads as."""
    return Line.parse(cue.line(0)).args


@dataclass
class DeskShow:
    """The desk at ``ip`` and its show. A slot is named as a show file names it: ``show``,
    ``scene/000``, ``snippet/012``, ``cue/003``. A read or a write raises OscError when the desk
    does not answer, and NotHeld when it does and a write did not take."""

    ip: str
    port: int = X32_PORT
    timeout: float = 0.5
    settle: float = 2.0    # after a row is fired, before the desk holds it
    answer: float = 3.0    # the least a save is given to say it is done
    sleep: Callable[[float], None] = field(default_factory=lambda: time.sleep)

    @over_the_link()
    def read(self, slots: Iterable[str]) -> dict[str, list[str]]:
        """Each slot's fields as the desk spells them; one it does not answer is an error,
        since silence does not say the slot is empty."""
        paths = [_ROOT.lstrip("/") + slot for slot in slots]
        lines = map(Line.parse, pull_all(self.ip, paths, port=self.port, timeout=self.timeout))
        return {ln.path.removeprefix(_ROOT): ln.args for ln in lines}

    @over_the_link()
    def glance(self, slots: Iterable[str]) -> tuple[dict[str, list[str]], int]:
        """``read`` for slots nothing is written to: those the desk answers, and how many it
        does not."""
        lines, silent = pull_lines(self.ip, [_ROOT.lstrip("/") + slot for slot in slots],
                                   port=self.port, timeout=self.timeout, give_up=GIVE_UP)
        return {ln.path.removeprefix(_ROOT): ln.args for ln in map(Line.parse, lines)}, len(silent)

    @over_the_link()
    def pull(self, like: Scene) -> Scene:
        """The desk's state for every path of ``like``, or an error: half a scene is none."""
        return pull_whole_scene(like, self.ip, port=self.port, timeout=self.timeout)

    @over_the_link()
    def _write(self, fields: Iterable[tuple[str, int | str]]) -> None:
        with UdpTransport(self.ip, self.port) as link:
            for path, value in fields:
                link.send(_ROOT + path, [value])
                self.sleep(_GAP)

    def _hold(self, want: dict[str, list[str]],
              write: Callable[[list[str]], None]) -> dict[str, list[str]]:
        """``write`` the slots of ``want`` until each reads back as it, or starts as it does;
        returns each as read."""
        todo = list(want)
        for _ in range(_TRIES):
            write(todo)
            self.sleep(_READ_BACK)
            got = self.read(want)
            todo = [slot for slot in want if got[slot][:len(want[slot])] != want[slot]]
            if not todo:
                return got
        slot = todo[0]
        raise NotHeld(f"{_written(slot)} {' '.join(want[slot])} and reads "
                      f"{' '.join(got[slot][:len(want[slot])])}")

    @over_the_link()
    def _save(self, kind: str, slot: int, *names: str) -> None:
        for _ in range(2):
            with UdpTransport(self.ip, self.port) as link:
                link.send("/save", [kind, slot, *names])
                reply = link.recv(max(self.answer, self.timeout))
            if reply is None:
                continue
            if reply[1][-1:] != [1]:
                raise NotHeld(f"the desk did not save {kind} slot {slot}")
            return
        raise OscError(f"the desk did not answer the save of {kind} slot {slot}")

    def save_scene(self, slot: int, scene: Scene) -> None:
        """Save the desk's state into a scene slot, under the name and note of ``scene``'s
        header. The note is not read back."""
        name, note = (arg.strip('"') for arg in scene.lines[0].args[:2])
        at = f"scene/{slot:03d}"
        got = self._hold({at: [f'"{name}"']}, lambda _: self._save("scene", slot, name, note))
        if safes := scene_safes(got[at][2]):
            raise NotHeld(f"scene slot {slot} keeps {', '.join(safes)} safe, which its recall skips")

    def save_snippet(self, slot: int, header: SnippetHeader) -> None:
        """Save what ``header``'s filter picks of the desk's state into a snippet slot, under
        its name."""
        fields = snippet_fields(header)

        def write(_slots: list[str]) -> None:
            self._write((f"snippet/{slot:03d}/{name}", int(mask))
                        for name, mask in zip(_FILTER, fields[1:5], strict=True))
            self._save("snippet", slot, header.name)
        self._hold({f"snippet/{slot:03d}": fields}, write)

    def name_show(self, name: str) -> None:
        self._hold({"show": [f'"{name}"']}, lambda _: self._write([("show/name", name)]))

    def write_rows(self, rows: dict[int, Cue]) -> None:
        """Write each place of the cue list, from 0; ``Cue("0")`` empties one."""
        cues = {f"cue/{n:03d}": cue for n, cue in rows.items()}
        self._hold({slot: row_fields(cue) for slot, cue in cues.items()},
                   lambda slots: self._write(
                       (f"{slot}/{name}", value) for slot in slots
                       for name, value in zip(_ROW, cues[slot].fields(), strict=True)))

    @over_the_link()
    def fire(self, row: int, sent: Callable[[], object] = lambda: None) -> None:
        """Recall ``row``, counted from 1 as the desk lists it, again when a quiet desk lost it, and
        wait ``settle`` seconds. ``sent`` is called once a fire has left. Raises OscError, nothing
        fired, when the desk answers nothing."""
        with UdpTransport(self.ip, self.port) as link:
            before, _ = self._current(link)
            if before is None:
                raise OscError("the desk stopped answering")
            for attempt in range(_TRIES):
                link.drain()
                link.send("/-action/gocue", [row - 1])
                if not attempt:
                    sent()
                now, quiet = self._current(link)
                if now is None or not quiet or now == row - 1 != before:
                    break
        self.sleep(self.settle)

    def _current(self, link: UdpTransport) -> tuple[int | None, bool]:
        """The place of the row fired last, None from a desk that has gone, and whether the desk
        left the question unanswered at first."""
        quiet, until = False, time.monotonic() + max(self.answer, self.timeout)
        while time.monotonic() < until:
            link.send("/node", [_CURRENT])
            reply = link.recv(self.timeout)
            path, _, place = ((node_line(reply[1]) if reply else None) or "").partition(" ")
            if path == f"/{_CURRENT}":
                return int(place), quiet
            quiet = True
        return None, quiet
