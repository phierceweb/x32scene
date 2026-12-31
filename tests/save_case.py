"""``show-save`` run on the fake desk, for the tests of what it saves and what stops it."""

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, RED_LEAVES

CLEAN = {"accept": [*BLUE_LEAVES, *RED_LEAVES, "/ch/06/mix/01"]}


class SaveCase(DeskCase):
    def save(self, desk, plan, key, *flags, **kw) -> tuple[int, str]:
        rc, out, err = self.run_on(desk, "show-save", plan, key, *flags, **kw)
        self.assertEqual(err, "")
        self.assertNotIn("/-action/gocue", [addr for addr, _ in desk.sent])
        self.assertEqual(desk.writes, [])
        return rc, out

    def kept(self, key: str) -> str:
        return f"kept      the desk as it is in {self.dir}/pulls/{key} <now>.scn\n"
