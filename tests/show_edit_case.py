"""``show-edit`` run on the bands of ``tests/night_bands.py``, in a folder of its own."""

import hashlib
import re
from pathlib import Path

from tests.night_bands import BLUE_LEAVES, RED_LEAVES, write_plan
from tests.setup_case import SetupCase
from x32scene.orchestrators._plan_files import load_plan
from x32scene.orchestrators.show_night import Night, build_night

SETTLED = {"accept": [*BLUE_LEAVES, *RED_LEAVES]}
STAMP = re.compile(r"\d{4}-\d\d-\d\d \d{6}")


class ShowEditCase(SetupCase):
    def plan(self, scenes=None, *, settled: bool = True, **keys) -> str:
        return write_plan(self.dir, scenes, **{"pulls": "pulls"} | (SETTLED if settled else {}) | keys)

    def night(self, plan: str) -> Night:
        return build_night(load_plan(plan))

    def held(self) -> dict[Path, str]:
        """Every file under the test's folder, by a digest of what it holds."""
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.dir.rglob("*") if p.is_file()}

    def edit(self, plan: str, *argv: str) -> tuple[int, str, dict[str, Path]]:
        """The exit code, what it says with the folder and the time left out, and the files it
        wrote, by key: nothing else in the folder may move."""
        before = self.held()
        rc, out, err = self.run_cli("show-edit", plan, *argv)
        self.assertEqual(err, "")
        after = self.held()
        self.assertEqual({p: after.get(p) for p in before}, before)
        new = [p for p in after if p not in before]
        for path in new:
            self.assertRegex(str(path), rf"^{re.escape(str(self.dir / 'pulls'))}/\S+ {STAMP.pattern} edit\.scn$")
        self.assertEqual(len({p.name.split(" ")[0] for p in new}), len(new))
        return rc, STAMP.sub("<now>", out.replace(f"{self.dir}/", "")), {p.name.split(" ")[0]: p for p in new}

    def refused(self, plan: str, *argv: str) -> str:
        """The one line a refusal prints, with nothing written, the folder left out."""
        before = self.held()
        rc, out, err = self.run_cli("show-edit", plan, *argv)
        self.assertEqual((rc, out, len(err.splitlines())), (1, "", 1), err)
        self.assertEqual(self.held(), before)
        self.assertFalse((self.dir / "pulls").exists() and not any((self.dir / "pulls").iterdir()))
        return err.removeprefix("x32scene: ").rstrip("\n").replace(f"{self.dir}/", "")
