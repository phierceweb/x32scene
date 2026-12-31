"""``services.careful``: the changed lines of a running desk to be careful of, a line of each family."""

import unittest
from pathlib import Path

from x32scene.model import Scene
from x32scene.services.careful import HEAD_AMP, OPENS, PATCH, careful

EXAMPLE = str(Path(__file__).parent / "fixtures" / "example.scn")
STRIPS = ("/ch/01", "/ch/32", "/auxin/08", "/fxrtn/05", "/bus/16", "/mtx/06", "/main/st", "/main/m")
PATCHED = ("/config/routing/IN", "/config/routing/AES50B", "/config/routing/OUT", "/config/routing/PLAY",
           "/config/userrout/in", "/config/userrout/out", "/outputs/main/01", "/outputs/aux/06", "/outputs/p16/16",
           "/outputs/aes/02", "/outputs/rec/01")


class EachFamily(unittest.TestCase):
    def of(self, path: str, i: int, was: str, now: str) -> list[tuple[str, str, str]]:
        """What the line at ``path`` going from ``was`` to ``now`` in value ``i`` is to be careful of."""
        before, after = Scene.load(EXAMPLE), Scene.load(EXAMPLE)
        before.get(path).set_arg(i, was)
        after.get(path).set_arg(i, now)
        return [(c.kind, c.path, c.group) for c in careful(before, after)]

    def test_a_switch(self):
        for path, group in [(f"{strip}/mix", strip) for strip in STRIPS] + [("/dca/1", "/dca/1"), ("/dca/8", "/dca/8")]:
            with self.subTest(path=path):
                self.assertEqual(self.of(path, 0, "OFF", "ON"), [(OPENS, path, group)])
                self.assertEqual(self.of(path, 0, "ON", "OFF"), [])
                self.assertEqual(self.of(path, 1, "-20.0", "-10.0"), [])

    def test_the_patch(self):
        for path in PATCHED:
            with self.subTest(path=path):
                self.assertEqual(self.of(path, 0, "1", "2"), [(PATCH, path, path)])

    def test_a_source_and_what_stands_beside_it(self):
        for path in ("/ch/05/config", "/auxin/05/config"):
            for i, want in enumerate(([], [], [], [(PATCH, path, path)])):
                with self.subTest(path=path, i=i):
                    self.assertEqual(self.of(path, i, "1", "2"), want)

    def test_a_head_amp(self):
        for path in ("/headamp/000", "/headamp/127"):
            for i, was, now in ((0, "+0.0", "+1.0"), (1, "ON", "OFF")):
                self.assertEqual(self.of(path, i, was, now), [(HEAD_AMP, path, path)])

    def test_nothing_else(self):
        for path in ("/config/solo", "/ch/05/eq/2", "/bus/05/config", "/ch/05/mix/03", "/fx/1/par"):
            self.assertEqual(self.of(path, 0, "1", "2"), [])


if __name__ == "__main__":
    unittest.main()
