"""``field_of``: the scene line and the field each split line of a snippet stands for."""

import os
import unittest

from x32scene import Scene
from x32scene.model import Line
from x32scene.services.snippets import field_of, snippet_lines

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
SPLIT = {
    "/ch/07/mix": ["on", "fader", "st", "pan", "mono", "mlevel"],
    "/auxin/02/mix": ["on", "fader", "st", "pan", "mono", "mlevel"],
    "/fxrtn/08/mix": ["on", "fader", "st", "pan", "mono", "mlevel"],
    "/bus/16/mix": ["on", "fader", "st", "pan", "mono", "mlevel"],
    "/mtx/03/mix": ["on", "fader"],
    "/main/st/mix": ["on", "fader", "pan"],
    "/main/m/mix": ["on", "fader"],
    "/dca/4": ["on", "fader"],
    "/config/routing": ["routswitch"],
    "/config/routing/IN": ["1-8", "9-16", "17-24", "25-32", "AUX"],
    "/config/routing/AES50A": ["1-8", "9-16", "17-24", "25-32", "33-40", "41-48"],
    "/config/routing/AES50B": ["1-8", "9-16", "17-24", "25-32", "33-40", "41-48"],
    "/config/routing/CARD": ["1-8", "9-16", "17-24", "25-32"],
    "/config/routing/OUT": ["1-4", "5-8", "9-12", "13-16"],
    "/config/routing/PLAY": ["1-8", "9-16", "17-24", "25-32", "AUX"],
}


def fixture_lines():
    for name in ("example.scn", "example-alt.scn"):
        yield from (ln for ln in Scene.load(os.path.join(FIX, name)).lines[1:] if ln.path)


class FieldOfTest(unittest.TestCase):
    def test_a_sub_path_names_its_line_and_field(self):
        for line, subs in SPLIT.items():
            for i, sub in enumerate(subs):
                with self.subTest(path=f"{line}/{sub}"):
                    self.assertEqual(field_of(f"{line}/{sub}"), (line, i))

    def test_every_line_a_snippet_writes_maps_back_to_its_scene_line(self):
        seen = set()
        for ln in fixture_lines():
            marked = Line.parse(" ".join([ln.path, *(f"v{i}" for i in range(len(ln.args)))]))
            for raw, plain in zip(snippet_lines(marked), snippet_lines(ln), strict=True):
                sub = Line.parse(raw)
                if sub.path == ln.path:
                    self.assertIsNone(field_of(ln.path), ln.path)
                    continue
                path, i = field_of(sub.path)
                self.assertEqual((path, f"v{i}"), (ln.path, sub.args[0]))
                self.assertEqual(Line.parse(plain).args, [ln.args[i]])
                seen.add(ln.path)
        self.assertTrue(set(SPLIT) <= seen, set(SPLIT) - seen)

    def test_a_path_no_snippet_splits_has_no_field(self):
        for path in ("", "/", "/ch/07/mix", "/ch/07/mix/", "/ch/07/mix/05", "/ch/07/config",
                     "/ch/07/mix/on/x", "/mtx/03/mix/pan", "/main/m/mix/pan", "/main/st/mix/st",
                     "/main/x/mix/on", "/dca/4", "/dca/4/config", "/dca/4/pan", "/headamp/000",
                     "/config/routing", "/config/routing/IN", "/config/routing/OUT/1-8",
                     "/config/routing/IN/routswitch", "/config/routing/IN/1-8/9-16",
                     "/config/chlink", "/config/userrout/in",
                     "/outputs/main/01", "/fx/1/par", '#4.0#'):
            with self.subTest(path=path):
                self.assertIsNone(field_of(path))


if __name__ == "__main__":
    unittest.main()
