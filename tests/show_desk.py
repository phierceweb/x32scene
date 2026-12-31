"""The fake desk of ``tests/load_desk.py`` with a show memory. A slot keeps what the library's own
filter cuts from the lines the desk holds when it is saved, and a fired row writes them back one by
one. A line written to one side of a channel pair the desk links goes to both, by a recall too, as on
a desk with every link preference ON. ``FIELDS`` and ``WRITES`` say here what a show may write, apart
from the source they check."""

import re
import socket
from collections.abc import Callable, Iterable

from tests.load_desk import Desk
from x32scene.model import Line, Scene
from x32scene.services import osc as O
from x32scene.services.recall import apply_snippet, written_lines
from x32scene.services.snippet_filter import filtered_snippet
from x32scene.services.snippets import SnippetHeader, field_of

ROOT = "/-show/showfile/"
FIELDS = {"scene": ["name", "notes", "safes", "hasdata"],
          "snippet": ["name", "eventtyp", "channels", "auxbuses", "maingrps", "hasdata"],
          "cue": ["numb", "name", "skip", "scene", "bit", "miditype", "midichan", "midipara1",
                  "midipara2"]}
EMPTY = {"scene": ["", "", 0, 0], "snippet": ["", 0, 0, 0, 0, 0], "cue": [0, "", 0, -1, -1, 0, 1, 0, 0]}
WRITES = re.compile(
    r"/save|/-action/gocue|/-show/showfile/(show/name|snippet/\d{3}/(eventtyp|channels|auxbuses|"
    r"maingrps)|cue/\d{3}/(numb|name|skip|scene|bit|miditype|midichan|midipara1|midipara2))")

_CHANNEL = re.compile(r"/ch/(\d\d)/(.+)")
_OWN = {"config": (0, 1, 3), "mix": (3,), "mix/pan": (0,)}   # name, icon and source; pan


def beside(ln: Line, held: Callable[[str], Line | None]) -> Line | None:
    """What a desk that takes ``ln`` writes on the other side of its channel pair, if it links the
    two: all but that side's own name, icon, source and pans. ``held`` looks up a line it has."""
    m = _CHANNEL.fullmatch(ln.path)
    if m is None or held("/config/chlink").args[(int(m[1]) - 1) // 2] != "ON":
        return None
    ch, sub = int(m[1]), m[2]
    path, fields = f"/ch/{ch + 1 if ch % 2 else ch - 1:02d}/{sub}", ln.padded_fields()
    for i in _OWN.get(sub, (2,) if re.fullmatch(r"mix/\d\d", sub) else ()):
        fields[i:i + 1] = held(path).padded_fields()[i:i + 1]
    return Line.parse(path + "".join(fields))


class ShowDesk(Desk):
    """``memory`` is what ``/node`` answers of each slot, by its name under ``ROOT``, and ``held``
    the lines saved in it. ``meddle(desk, addr, args)`` sees each message before the desk does:
    it may change what the desk holds, and one it returns True for is lost."""

    def __init__(self, text: str, *, show: str = "", safes: Iterable[int] = (0,) * 10,
                 meddle: Callable[["ShowDesk", str, list], object] | None = None, **faults):
        super().__init__(text, **faults)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        self.memory = {"show": [show, *safes, "4.06"]} | {
            f"{kind}/{n:03d}": list(row) for kind, row in EMPTY.items() for n in range(100)}
        self.held: dict[str, Scene] = {}
        self.meddle = meddle
        self.current = 0   # the place of the cue list's row fired last
        self.received: list[tuple[str, list]] = []

    def scene(self) -> Scene:
        return Scene.parse("\n".join(self.lines.values()) + "\n")

    def hold(self, slot: str, name: str, *fields: int) -> None:
        """Someone else's slot or row, with ``fields`` for those after its name."""
        row = self.memory[slot]
        at = FIELDS[slot[:-4]].index("name")
        row[at] = name
        row[at + 1:at + 1 + len(fields)] = fields
        if slot[:-4] != "cue":
            row[-1] = 1
        elif not row[0]:
            row[0] = 100 * (int(slot[-3:]) + 1)

    def line(self, slot: str) -> str:
        def told(i: int, value: object) -> str:
            if isinstance(value, str):
                return f'"{value}"'
            return f"%{value:09b}" if slot.startswith("scene/") and i == 2 else str(value)
        return f"{ROOT}{slot} " + " ".join(told(i, v) for i, v in enumerate(self.memory[slot]))

    def handle(self, addr: str, args: list, client) -> None:
        if addr == "/caught-up":   # the tests' own, which no fault loses
            return self.reply(client, addr, [])
        self.received.append((addr, args))
        if self.meddle is not None and self.meddle(self, addr, args) is True:
            return
        if addr == "/save":
            self.reply(client, addr, [args[0], self.save(*args)])
        elif addr == "/-action/gocue":
            self.current = args[0]
            self.fire(args[0])
        elif addr == f"{ROOT}show/name":
            self.memory["show"][0] = args[0]
        elif addr.startswith(ROOT):
            slot, _, field = addr.removeprefix(ROOT).rpartition("/")
            self.memory[slot][FIELDS[slot[:-4]].index(field)] = args[0]
        elif addr == "/node" and "/" + args[0] in self.lacks:
            return
        elif addr == "/node" and args[0] == "-show/prepos/current":
            self.reply(client, "node", [f"/-show/prepos/current {self.current}\n"])
        elif addr == "/node" and (slot := f"/{args[0]}".removeprefix(ROOT)) in self.memory:
            self.reply(client, "node", [self.line(slot) + "\n"])
        elif addr == "/node" and (ln := self.one_field("/" + args[0])) is not None:
            self.reply(client, "node", [ln.raw + "\n"])
        else:
            super().handle(addr, args, client)

    def save(self, kind: str, n: int, name: str, *note: str) -> int:
        slot = f"{kind}/{n:03d}"
        if kind == "scene":
            self.held[slot] = self.scene()
            self.memory[slot] = [name, *note, 0, 1]
        else:
            masks = self.memory[slot][1:5]
            header = SnippetHeader(name, *(mask & 0xFFFFFFFF for mask in masks))
            self.held[slot] = filtered_snippet(self.scene(), header).scene
            self.memory[slot] = [name, *masks, 1]
        return 1

    def fire(self, row: int) -> None:
        _, _, _, scene, snippet, *_ = self.memory[f"cue/{row:03d}"]
        if (whole := self.held.get(f"scene/{scene:03d}")) is not None:
            self.lines = {ln.path: ln.raw for ln in whole.lines}
        if (part := self.held.get(f"snippet/{snippet:03d}")) is not None:
            state = self.scene()
            held = written_lines(state)
            for ln in written_lines(part).values():
                held[ln.path] = ln
                if other := beside(ln, held.get):
                    held[other.path] = other
            apply_snippet(state, Scene(list(held.values())))
            self.lines = {ln.path: ln.raw for ln in state.lines}

    def one_field(self, path: str) -> Line | None:
        """The line a snippet writes for one field of a line the desk holds (``/ch/01/mix/fader``)."""
        return None if path in self.lines or field_of(path) is None else written_lines(self.scene()).get(path)

    def put(self, ln: Line) -> None:
        if self.one_field(ln.path) is None:
            super().store(ln.path, ln.raw)
        else:
            state = self.scene()
            apply_snippet(state, Scene([ln]))
            self.lines = {held.path: held.raw for held in state.lines}

    def store(self, path: str, raw: str) -> None:
        def held(at: str) -> Line | None:
            return Line.parse(self.lines[at]) if at in self.lines else self.one_field(at)

        self.put(Line.parse(raw))
        if other := beside(Line.parse(raw), held):
            self.put(other)

    def caught_up(self, _seconds: float = 0) -> None:
        """Wait until the desk has handled all it was sent: a test's ``sleep``."""
        with O.UdpTransport("127.0.0.1", self.port) as ping:
            ping.send("/caught-up")
            ping.recv(2.0)

    @property
    def sent(self) -> list[tuple[str, list]]:
        """What the desk was told, apart from the lines of a load: not what it was asked."""
        return [(addr, args) for addr, args in self.received if addr not in ("/", "/node", "/xinfo")]
