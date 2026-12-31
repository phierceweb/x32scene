"""A stand-in desk that lets questions pile up: it answers when no more come for a moment, in an
order of its own, so how many were out at once can be counted."""

import random
import socket
import threading
import time

from x32scene.services.osc import decode_message, encode_message

_QUIET = 0.004


class PilingConsole(threading.Thread):
    """Answers ``/node`` for any path but those in ``absent``. ``lose``: path -> how many of its
    questions get no answer. ``stop_after``: answers given before it goes silent. ``quiet``:
    (n, seconds) pairs in order; from the nth question on it loses, for so long, all it is asked and
    has not yet answered. ``stray``: (n, what), one ``node`` message holding ``what`` after the nth answer.
    ``piles`` is how many questions were waiting each time it answered, ``asked`` every path in the order asked."""

    def __init__(self, *, absent=(), lose=None, stop_after: int | None = None, quiet=(), stray=None,
                 seed: int = 0):
        super().__init__(daemon=True)
        self.absent, self.lose = set(absent), dict(lose or {})
        self.left = stop_after
        self.quiet, self.until = list(quiet), 0.0
        self.stray, self.answers = stray, 0
        self.rnd = random.Random(seed)
        self.piles: list[int] = []
        self.asked: list[str] = []
        self.others: list[str] = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self._halt = threading.Event()

    def run(self):
        pile = []
        while not self._halt.is_set():
            self.sock.settimeout(_QUIET if pile else 0.05)
            try:
                data, client = self.sock.recvfrom(65536)
            except OSError:
                self._answer(pile)
                pile = []
                continue
            addr, args = decode_message(data)
            if addr == "/node":
                self.asked.append(args[0])
                if self.quiet and len(self.asked) >= self.quiet[0][0]:
                    self.until, pile = time.monotonic() + self.quiet.pop(0)[1], []
                if time.monotonic() >= self.until:
                    pile.append((args[0], client))
            else:
                self.others.append(addr)

    def _answer(self, pile) -> None:
        if pile:
            self.piles.append(len(pile))
        for path, client in self.rnd.sample(pile, len(pile)):
            if self.lose.get(path):
                self.lose[path] -= 1
            elif path not in self.absent and self.left != 0:
                self.left = None if self.left is None else self.left - 1
                self.sock.sendto(encode_message("node", [f"{line(path)}\n"]), client)
                self.answers += 1
                if self.stray and self.answers == self.stray[0]:
                    self.sock.sendto(encode_message("node", [self.stray[1]]), client)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self._halt.set()
        self.join()
        self.sock.close()


def line(path: str) -> str:
    return f"/{path} ON {sum(map(ord, path))}"
