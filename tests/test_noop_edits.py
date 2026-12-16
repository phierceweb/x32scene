"""An edit that writes the values a line already holds leaves the line's text alone, column
spacing included. `fx.apply_fx` is not among them: it sets the type's defaults
before the preset's values, so a padded ``par`` line comes out with single spaces."""

import os
import unittest

from x32scene import Scene
from x32scene.orchestrators import band_swap
from x32scene.services import fx, routing_edit

EXAMPLE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")


def _padded(*paths):
    """The fixture with every gap between values of ``paths`` two spaces wide."""
    sc = Scene.load(EXAMPLE)
    lines = {p: "  ".join([p, *sc.get(p).args]) for p in paths}
    return "\n".join(lines.get(raw.split(" ")[0], raw) for raw in sc.dump().split("\n"))


class NoOpEditTest(unittest.TestCase):
    def left_alone(self, edit, *paths):
        text = _padded(*paths)
        sc = Scene.parse(text)
        edit(sc)
        self.assertEqual(sc.dump(), text)
        self.assertEqual([ln.path for ln in sc.lines if ln.dirty], [])

    def test_set_routing(self):
        self.left_alone(lambda sc: routing_edit.set_routing(sc, "IN", {"1-8": "UIN1-8"}),
                        "/config/routing/IN")

    def test_set_routswitch(self):
        self.left_alone(lambda sc: routing_edit.set_routswitch(sc, "REC"), "/config/routing")

    def test_set_output(self):
        self.left_alone(lambda sc: routing_edit.set_output(sc, "main", 2, src=2, pos="POST"),
                        "/outputs/main/02")

    def test_apply_routing(self):
        rou = routing_edit.extract_routing(Scene.load(EXAMPLE), "same")
        self.left_alone(lambda sc: routing_edit.apply_routing(sc, rou),
                        "/config/routing/IN", "/config/routing/CARD")

    def test_set_fx_type(self):
        sc = Scene.parse(_padded("/fx/1", "/fx/1/par"))
        line = sc.get("/fx/1/par")
        line.set_fields([f"  {tok}" for tok in fx.fx_defaults("PLAT")])
        before = Scene.parse(sc.dump())
        fx.set_fx_type(before, 1, "PLAT")
        self.assertEqual(before.dump(), sc.dump())
        self.assertEqual([ln.path for ln in before.lines if ln.dirty], [])

    def test_set_fx_source(self):
        self.left_alone(lambda sc: fx.set_fx_source(sc, 1, "MIX13"), "/fx/1/source")

    def test_a_band_plan_does_not_count_the_line(self):
        sc = Scene.parse(_padded("/fx/1/source"))
        self.assertEqual(band_swap.apply_plan(
            sc, {"fx": {"1": {"source": ["MIX13", "MIX13"]}}})["lines_changed"], 0)


if __name__ == "__main__":
    unittest.main()
