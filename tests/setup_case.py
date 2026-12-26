"""``show-setup`` run on the bands of ``tests/night_bands.py`` in a folder of its own."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from tests.night_bands import PLAN, write_plan
from x32scene import cli

HEAD = """\
sources   base <- base.scn   blue <- blue.scn
          red <- red.scn
rows      1 House (scene)   2 Blue sends   3 Blue strip   4 Red strips
bands     blue: rows 3, 2      red: row 4
protect   the plan names nothing to protect
pairs     no row splits a pair the base links
"""

REFUSED = HEAD + """
leaves    in blue   in red
blue      -         4 lines
red       2 lines   -

blue leaves 4 lines in red, until row 1 is fired:
written by row 3 "Blue strip" and row 2 "Blue sends"; none of red's rows carries them
  ch 05 Rack 1    in Drums L -20.0   in Drums R -21.5 (base -9.8 each)
  ch 09 Floor 1   fader       -3.0 (base  -1.0)   head amp   +30.0 (base +27.0)
  a row that carries them: "filter": ["Preamp HA", "Fader, Pan", "Send 1-8"],
                           "strips": ["ch5", "ch9"]
      cut from red: 24 lines
  or accept them: "accept": ["/ch/09/mix/fader", "/headamp/008", "/ch/05/mix/0[34]"]

red leaves 2 lines in blue, until row 1 is fired:
written by row 4 "Red strips"; none of blue's rows carries them
  ch 02 Kick Sub   mute on (base off)
  ch 10 Floor 2    eq 3 gain +2.00 (base +3.25)
  a row that carries them: "filter": ["EQ", "Mute"], "strips": ["ch2", "ch10"]
      cut from blue: 12 lines
  or accept them: "accept": ["/ch/02/mix/on", "/ch/10/eq/3"]

not written: blue leaves lines in 1 band that nobody has accepted
             red leaves lines in 1 band that nobody has accepted
"""


class SetupCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.out = self.dir / "show"

    def setup_night(self, *flags: str, scenes=None, **keys) -> tuple[int, str, str]:
        plan = write_plan(self.dir, scenes, **keys)
        return self.run_cli("show-setup", plan, "-o", str(self.out), *flags)

    @staticmethod
    def run_cli(*argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def blocks(self, *flags: str, scenes=None, **keys) -> list[str]:
        """What a refused run prints, by the blank lines between."""
        rc, out, err = self.setup_night(*flags, scenes=scenes, **keys)
        self.assertEqual((rc, err), (1, ""))
        self.assertFalse(os.path.lexists(self.out))
        return out.rstrip("\n").split("\n\n")

    def line(self, block: str, label: str) -> str:
        """A label's lines out of the first block."""
        lines = block.split("\n")
        first = next(i for i, ln in enumerate(lines) if ln.startswith(label))
        rest = next((i for i, ln in enumerate(lines[first + 1:], first + 1)
                     if not ln.startswith(" ")), len(lines))
        return "\n".join(lines[first:rest])

    def cues(self, **first) -> list[dict]:
        return [PLAN["cues"][0] | first, *PLAN["cues"][1:]]
