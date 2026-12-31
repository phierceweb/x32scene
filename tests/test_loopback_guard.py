"""No test reaches a desk: the guard ``tests/loopback.py`` puts on every socket trips on a packet
for anywhere but this machine, whichever command sends it and whatever ``X32SCENE_IP`` holds."""

import contextlib
import io
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.load_desk import BASE, Desk
from tests.loopback import LeftThisMachine
from tests.night_bands import FIX, write_plan
from x32scene._parsers import _build_parser
from x32scene.cli import main
from x32scene.services import osc as O
from x32scene.services.diff import Change
from x32scene.services.undo_runs import Keeper

ELSEWHERE = "192.0.2.1"   # TEST-NET-1: an address for documentation, no desk's
SCENE = os.path.join(FIX, "example.scn")


class LoopbackGuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def commands(self) -> dict[str, list[str]]:
        """What to type after each command that takes ``--ip``."""
        plan = write_plan(self.dir, pulls="pulls", accept=["*"])
        Keeper(Path(self.dir, "undo"), ELSEWHERE, ["live"])([Change("/dca/1", "/dca/1 ON 0.0", "/dca/1 OFF 0.0")])
        return {"load": [SCENE], "pull": [SCENE, "-o", os.path.join(self.dir, "out.scn")],
                "desk": [], "meters": [], "watch": [SCENE], "live-diff": [SCENE],
                "show-push": [plan, "--dry-run"], "show-save": [plan, "blue"],
                "show-go": [plan, "blue", "--dry-run"],
                "show-edit": [plan, "--edit", "set-fader 9 -3", "--up", "blue"],
                **{name: ["--desk"] for name in (
                    "info", "buses", "explain", "ports", "console", "inputs", "record-map", "fx",
                    "dca", "report", "iem-matrix")},
                "live": ["set-fader 5 -3"], "undo": [],
                "iem": ["5", "--desk"], "preflight": ["--desk", "--regenerate", self.dir + "/c.json"]}

    def test_every_command_that_takes_an_address_trips_it(self):
        action = next(a for a in _build_parser(None)._actions if a.dest == "cmd")
        live = {name for name, sub in action.choices.items()
                if any("--ip" in a.option_strings for a in sub._actions)}
        commands = self.commands()
        self.assertEqual(live, set(commands))
        for name, words in commands.items():
            with self.subTest(command=name), \
                 mock.patch.dict(os.environ, {"X32SCENE_IP": ELSEWHERE, "X32SCENE_TIMEOUT": "0.05",
                                              "X32SCENE_UNDO": self.dir + "/undo"}), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(LeftThisMachine, ELSEWHERE):
                    main([name, *words])

    def test_every_way_a_socket_sends_trips_it(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            for send in (lambda: sock.sendto(b"x", (ELSEWHERE, 9)),
                         lambda: sock.sendto(b"x", 0, (ELSEWHERE, 9)),
                         lambda: sock.sendmsg([b"x"], [], 0, (ELSEWHERE, 9)),
                         lambda: sock.connect((ELSEWHERE, 9)),
                         lambda: sock.connect_ex((ELSEWHERE, 9))):
                with self.assertRaisesRegex(LeftThisMachine, ELSEWHERE):
                    send()

    def test_a_name_is_not_looked_up(self):
        for lookup in (socket.gethostbyname, lambda name: socket.getaddrinfo(name, 9), O.desk_address):
            with self.assertRaisesRegex(LeftThisMachine, "desk.example"):
                lookup("desk.example")
            self.assertTrue(lookup(ELSEWHERE))   # a numeric address asks nobody

    def test_this_machine_is_reached(self):
        for here in ("127.0.0.1", "localhost"):
            with self.subTest(address=here), Desk(BASE) as desk, O.UdpTransport(here, desk.port) as t:
                t.send("/node", ["ch/01/config"])
                self.assertEqual(t.recv(2.0)[0], "node")

    def test_a_child_process_is_given_no_desk(self):
        """The guard is this process's: what a test starts inherits the environment, so
        importing the tests takes the address out of it."""
        out = subprocess.run([sys.executable, "-c", "import os, tests; print(os.environ.get('X32SCENE_IP'))"],
                             capture_output=True, text=True, check=True, cwd=Path(__file__).parents[1],
                             env={**os.environ, "X32SCENE_IP": ELSEWHERE})
        self.assertEqual(out.stdout.strip(), "None")


if __name__ == "__main__":
    unittest.main()
