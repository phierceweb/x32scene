"""A changed user-in slot goes by its sources, whichever command of a show tells of it."""

import unittest

from tests.desk_case import DeskCase
from tests.night_bands import PLAN, base, blue
from x32scene import Scene
from x32scene.services.routing_userpatch import set_user_in


def patched(scene: Scene) -> Scene:
    set_user_in(scene, 30, "aes50-b 41")
    return scene


class UserInSlotTest(DeskCase):
    def tells(self, out: str, against: str) -> None:
        self.assertIn(f"user-in slot 30 AES50-B input 41 ({against} USB Card (DAW) 32)", out)

    def test_show_setup_for_a_slot_left_in_another_band(self):
        cues = [*PLAN["cues"], {"name": "Patch", "from": "blue", "filter": ["User In"]}]
        bands = {**PLAN["bands"], "blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Patch"]}}
        _, out, _ = self.run_cli("show-setup", self.plan({"blue": patched(blue())}, cues=cues, bands=bands), "-o", str(self.out))
        self.tells(out, "base")

    def test_night_md_for_a_slot_no_row_carries(self):
        self.run_cli("show-setup", self.plan({"blue": patched(blue())}, accept=["*"]), "-o", str(self.out))
        self.tells((self.out / "night.md").read_text(encoding="utf-8"), "desk")

    def test_show_push_for_a_slot_that_moves_under_it(self):
        moved = patched(base()).get("/config/userrout/in")

        def meddle(desk, addr, _args):
            if addr == "/-action/gocue":
                desk.lines[moved.path] = moved.raw
        _, out, err = self.run_on(self.desk(meddle=meddle), "show-push", self.plan(accept=["*"]))
        self.tells(out + err, "the show")

    def test_show_go_and_show_save_for_a_slot_moved_by_hand(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, patched)
        for command in ("show-go", "show-save"):
            with self.subTest(command):
                _, out, _ = self.run_on(desk, command, plan, "blue")
                self.tells(out, "base")


if __name__ == "__main__":
    unittest.main()
