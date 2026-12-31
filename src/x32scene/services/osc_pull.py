"""Live X32 state over OSC/UDP — ``/node`` queries against the running desk.

A ``/node`` reply carries one line in exactly the scene-file format, so a live pull
assembles ``.scn`` text and the whole toolkit (Scene, diff, preflight, audit) applies
unchanged. Unanswered paths are reported, not raised — consoles skip /node paths their
firmware lacks, so absence is normal, not an error.
"""

from __future__ import annotations

import socket
import time
from collections.abc import Callable, Iterable, Sequence
from itertools import islice

from ..model import HEADER_RE, Line, Scene
from ..tables_lines import SCENE_PATHS
from .osc import (
    RECV_BUF, X32_PORT, OscError, decode_message, desk_address, encode_message, node_line,
)

WINDOW = 32       # questions out at once: the desk answers 64 without losing one, not 128
_BETWEEN_EVERY = 0.5
GIVE_UP = 8       # unanswered paths in a row before a scene pull checks the desk is still there
PROBE = "ch/01/config"   # a path every X32 and M32 firmware answers


def pull_lines(ip: str, paths: Sequence[str], *, port: int = X32_PORT,
               timeout: float = 0.5, retries: int = 1, fail_fast: int | None = None,
               give_up: int | None = None, asked: dict[str, float] | None = None,
               round_trips: list[float | None] | None = None,
               between: Callable[[], object] | None = None,
               confirm: bool = True) -> tuple[list[str], list[str]]:
    """Query each path via /node. Returns (scene-format lines, unanswered paths).

    Each path is asked once, up to ``WINDOW`` of them out at a time, until ``timeout`` passes twice in
    a row with no reply; what is left is asked one at a time, up to ``retries + 1`` times each, and
    only those questions count towards giving up. A reply line starts with its own path, so a late
    one lands in its slot. ``fail_fast=N`` raises once N paths have gone unanswered with nothing
    received.
    ``give_up=N`` raises after N unanswered paths in a row unless a late reply landed during
    them or the last path that answered answers again. With ``confirm``, a desk that has
    answered no path yet is asked for ``PROBE`` before either gives up, and one that answers
    is read on: its firmware lacks those paths. A device that answers no ``/node`` answers
    ``/xinfo`` or nothing, and the error says which. ``asked`` is filled with each
    ``/path``'s first send time (``time.monotonic``). With ``round_trips`` the first ``WINDOW``
    paths are asked one at a time, and it gets, in reply order, the round trip of each that
    answered, or None when it had been asked again before its reply came. ``between`` is
    called at least every half second while a reply is awaited.
    """
    if not paths:
        return [], []
    got: dict[str, str] = {}  # "/path" -> scene-format line
    first: dict[str, float] = asked if asked is not None else {}
    sends: dict[str, int] = {}
    alone = list(paths[:WINDOW]) if round_trips is not None else []
    untimed = {"/" + path for path in alone}
    peer = desk_address(ip)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        xinfo, replies = False, 0

        def listen(done: Callable[[], bool]) -> None:
            nonlocal xinfo, replies
            deadline = time.monotonic() + timeout
            while not done():
                if between is not None:
                    between()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                sock.settimeout(min(remaining, _BETWEEN_EVERY))
                try:
                    data, sender = sock.recvfrom(RECV_BUF)
                except socket.timeout:
                    continue
                if sender[0] != peer:
                    continue      # someone else on the network, not the desk
                try:
                    addr, args = decode_message(data)
                except OscError:
                    continue  # one malformed datagram must not abort the pull
                xinfo = xinfo or addr in ("/xinfo", "xinfo")
                line = node_line(args) if addr == "node" else None
                if line is not None:
                    replies += 1
                    key = line.split(" ", 1)[0]
                    if key in sends and key in untimed:
                        untimed.remove(key)
                        round_trips.append(time.monotonic() - first[key]
                                           if sends[key] == 1 else None)
                    got[key] = line

        def ask(path: str) -> None:
            sock.sendto(encode_message("/node", [path]), (ip, port))
            first.setdefault("/" + path, time.monotonic())
            sends["/" + path] = sends.get("/" + path, 0) + 1

        def through_window(todo: Iterable[str]) -> None:
            """Ask each of ``todo`` once; an answer, or a wait without one, makes room for the next."""
            out: set[str] = set()
            waiting, silent = iter(todo), False

            def heard_more(since: int) -> bool:
                listen(lambda: replies > since)
                return replies > since

            while True:
                for path in islice(waiting, WINDOW - len(out)):
                    ask(path)
                    out.add("/" + path)
                if not out:
                    return
                if heard_more(replies):
                    silent = False
                    out.difference_update(got)
                elif silent:
                    return
                else:
                    silent = True
                    out.clear()

        def query(path: str) -> bool:
            want = "/" + path
            for _ in range(retries + 1):
                if want in got:
                    break
                ask(path)
                listen(lambda: want in got)
            return want in got

        def present() -> bool:
            """The desk answers ``/node`` for ``PROBE``, or a late reply lands meanwhile.
            Replies are counted, not paths: an earlier probe's reply already holds its key."""
            heard = replies
            sock.sendto(encode_message("/node", [PROBE]), (ip, port))
            listen(lambda: replies > heard)
            return replies > heard

        def absent(queries: str) -> OscError:
            nonlocal xinfo
            xinfo = False
            sock.sendto(encode_message("/xinfo"), (ip, port))
            listen(lambda: xinfo)
            why = ("answers /xinfo but no /node — not an X32/M32, or not ready?" if xinfo
                   else "desk off or unreachable?")
            return OscError(f"no reply from {ip}:{port} {queries} — {why}")

        def still_there(since: int) -> bool:
            """A reply landed since the run of misses began, or the last path that answered
            answers again."""
            if len(got) > since:
                return True
            if answered is None:
                return confirm and present()
            kept = got.pop("/" + answered)   # or query() answers from memory
            if query(answered) or len(got) >= since:
                got.setdefault("/" + answered, kept)
                return True
            return False

        answered, misses, since, confirmed, n_tried = None, 0, 0, False, 0

        def one_by_one(todo: Iterable[str]) -> None:
            nonlocal answered, misses, since, confirmed, n_tried
            for path in todo:
                n_tried += 1
                heard = len(got)
                if query(path):
                    answered, misses = path, 0
                    continue
                since = since if misses else heard
                misses += 1
                if fail_fast is not None and not got and n_tried >= fail_fast and not confirmed:
                    if not (confirm and present()):
                        raise absent(f"after {n_tried} {'query' if n_tried == 1 else 'queries'}")
                    confirmed = True
                if give_up is not None and misses >= give_up:
                    if not still_there(since):
                        raise absent(f"to {misses} queries in a row")
                    misses = 0

        one_by_one(alone)
        rest = list(dict.fromkeys(paths[len(alone):]))
        through_window(path for path in rest if "/" + path not in got)
        answered = next((path for path in reversed(rest) if "/" + path in got), answered)
        one_by_one(path for path in rest if "/" + path not in got)
    wanted = ["/" + p for p in paths]
    lines = [got[w] for w in wanted if w in got]
    missing = [p for p, w in zip(paths, wanted, strict=True) if w not in got]
    return lines, missing


def scene_of(name: str, lines: Iterable[Line]) -> Scene:
    """``lines`` under a scene header titled ``name``, nothing safe. Raises ValueError for a name
    a header cannot carry."""
    header = Line.parse('#4.0# "" "" %000000000 1')
    header.set_arg(0, f'"{name}"')
    header.rebuild()
    return Scene([header, *lines])


def blank_scene(name: str) -> Scene:
    """Every line a scene holds, without its values: what a read of the whole desk is pulled
    like. Raises as ``scene_of``."""
    return scene_of(name, (Line(path, path, []) for path in SCENE_PATHS))


def pull_scene_like(reference: Scene, ip: str, *, port: int = X32_PORT,
                    timeout: float = 0.5, retries: int = 1, fail_fast: int | None = 3,
                    give_up: int | None = GIVE_UP, asked: dict[str, float] | None = None,
                    round_trips: list[float | None] | None = None,
                    between: Callable[[], object] | None = None) -> tuple[Scene, list[str]]:
    """Pull the running desk's state for every path the reference scene has.

    The reference's header line is carried over verbatim (the desk has no
    header node), so the pulled Scene diffs cleanly against saved scenes.
    """
    paths = [ln.path.lstrip("/") for ln in reference.lines if ln.path.startswith("/")]
    lines, missing = pull_lines(ip, paths, port=port, timeout=timeout,
                                retries=retries, fail_fast=fail_fast, give_up=give_up,
                                asked=asked, round_trips=round_trips, between=between)
    return _under_header(reference, lines), missing


def _under_header(reference: Scene, lines: list[str]) -> Scene:
    header = [reference.lines[0].raw] if (
        reference.lines and HEADER_RE.match(reference.lines[0].path)) else []
    return Scene.parse("\n".join(header + lines) + "\n")


def pull_all(ip: str, paths: Sequence[str], *, port: int = X32_PORT,
             timeout: float = 0.5) -> list[str]:
    """``pull_lines`` for a caller half an answer is no use to: a path the desk does not
    answer is asked again once the rest are in, and OscError names those still silent."""
    lines, missing = pull_lines(ip, paths, port=port, timeout=timeout,
                                fail_fast=min(3, len(paths)), give_up=GIVE_UP)
    if missing:
        more, silent = pull_lines(ip, missing, port=port, timeout=timeout)
        if silent:
            raise OscError(f"the desk did not answer {len(silent)} path(s), asked twice over: "
                           f"{', '.join(silent[:8])}{', …' if len(silent) > 8 else ''}")
        got = {line.split(" ", 1)[0]: line for line in lines + more}
        lines = [got["/" + path] for path in paths]
    return lines


def pull_whole_scene(reference: Scene, ip: str, *, port: int = X32_PORT,
                     timeout: float = 0.5) -> Scene:
    """``pull_scene_like`` that raises OscError when a path stays unanswered."""
    paths = [ln.path.lstrip("/") for ln in reference.lines if ln.path.startswith("/")]
    return _under_header(reference, pull_all(ip, paths, port=port, timeout=timeout))
