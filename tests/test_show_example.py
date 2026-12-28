"""``config/example-show.json`` builds, ``docs/show-plan.md`` shows what it really prints, and the
code ``docs/python-api.md`` has for a night runs on it."""

import json
import re
import shutil
import unittest
from contextlib import chdir
from pathlib import Path

from tests.night_bands import base
from tests.setup_case import SetupCase
from x32scene.orchestrators._night_schema import parse_plan
from x32scene.orchestrators._plan_files import load_plan
from x32scene.services.iem import set_iem_send
from x32scene.services.transforms import set_fader

ROOT = Path(__file__).parent.parent
PLAN = ROOT / "config" / "example-show.json"
PAGE = (ROOT / "docs" / "show-plan.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "python-api.md").read_text(encoding="utf-8")


class ExampleTest(SetupCase):
    def test_the_example_plan_validates(self):
        got = parse_plan(load_plan(PLAN))
        self.assertEqual([*got.bands], ["opener", "headliner"])
        self.assertTrue(got.protect and got.accept and got.pulls)

    def test_its_bands_leave_nothing_on_a_desk_of_their_own(self):
        """Each band changes only what its own cues carry, so the other's rows put it back."""
        shutil.copy(PLAN, self.dir / "plan.json")
        base().save(str(self.dir / "base.scn"))
        for band, level, mix in (("opener", -7.0, -30.0), ("headliner", -4.0, -12.0)):
            scene = base()
            for strip in range(1, 17):
                set_fader(scene, strip, level)
            for strip in range(17, 25):
                set_iem_send(scene, strip, 3, level_db=mix)
                set_iem_send(scene, strip, 4, level_db=mix)
            scene.save(str(self.dir / f"{band}.scn"))
        rc, out, err = self.run_cli("show-setup", str(self.dir / "plan.json"), "-o", str(self.out))
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("""
leaves      in opener   in headliner
opener      -           nothing
headliner   nothing     -
""", out)
        self.assertNotIn("not carried", out)

    def test_the_pages_report_is_a_real_one(self):
        """The example with the opener's second row cut short, and three sends of the headliner's."""
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        plan["cues"][1]["strips"] = ["ch17-20"]
        del plan["accept"]
        (self.dir / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        opener, headliner = base(), base()
        for bus in (1, 2):
            set_iem_send(headliner, 21, bus, level_db=-24.5)
        for bus in (5, 6):
            set_iem_send(headliner, 21, bus, level_db=-7.0)
            set_iem_send(headliner, 22, bus, level_db=-11.5)
        for name, scene in (("base", base()), ("opener", opener), ("headliner", headliner)):
            scene.save(str(self.dir / f"{name}.scn"))
        rc, out, err = self.run_cli("show-setup", str(self.dir / "plan.json"), "-o", str(self.out))
        self.assertEqual((rc, err), (1, ""))
        (shown,) = re.findall(r"^```\n(sources .*?)^```$", PAGE, re.S | re.M)
        self.assertEqual(shown, out)

    def test_the_pages_plan_pieces_are_the_examples(self):
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        shown = re.findall(r"^```json\n(.*?)^```$", PAGE, re.S | re.M)
        self.assertEqual(len(shown), 3)
        for piece in shown:
            if piece.startswith("{"):
                self.assertIn(json.loads(piece), plan["cues"])
            else:
                for key, value in json.loads("{" + piece + "}").items():
                    self.assertEqual(value, plan[key] if key != "protect" else plan[key][1:])

    def test_the_library_pages_code_for_a_night_runs(self):
        shutil.copy(PLAN, self.dir / "show.json")
        for name in ("base", "opener", "headliner"):
            base().save(str(self.dir / f"{name}.scn"))
        blocks = [block for block in re.findall(r"^```python\n(.*?)^```$", API, re.S | re.M) if ".show_" in block]
        self.assertEqual(len(blocks), 2)
        names = {}
        with chdir(self.dir):
            for block in blocks:
                exec(block, names)
        self.assertEqual(names["night"].blocking, [])
        lands = names["edited"].targets[1].lands
        self.assertEqual({row.name: [c.path for c in changes] for row, changes in lands.rows.items()},
                         {"Opener stage": ["/ch/06/mix/fader"]})


if __name__ == "__main__":
    unittest.main()
