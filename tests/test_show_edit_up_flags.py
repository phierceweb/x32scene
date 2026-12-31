"""``show-edit --up``: the desk it is pointed at, its flags, and which of its closing lines are said."""

import os
import re
import shlex
import shutil
import unittest
from unittest import mock

from tests.night_bands import base
from tests.show_desk import ShowDesk
from tests.test_show_edit_up import UpCase
from tests.test_show_waiting import FLOOR, KICK
from x32scene.services import osc as O
from x32scene.services.channelfx import set_eq_band
from x32scene.services.desk_show import DeskShow
from x32scene.services.osc import OscError


class FlagsTest(UpCase):
    def setUp(self):
        super().setUp()
        patched = mock.patch.dict(os.environ, {"X32SCENE_UNDO": str(self.dir / "undo")})
        patched.start()
        self.addCleanup(patched.stop)

    def test_the_address_typed_goes_before_the_one_set(self):
        plan, desk, was = self.ready_on()
        with mock.patch.dict(os.environ, {"X32SCENE_IP": "127.0.0.9"}):
            self.up(desk, plan, *FLOOR)
        self.assertEqual(set(self.moved(was, desk)), {"/ch/09/eq/2"})

    def test_the_address_set_is_the_one_undo_knows_it_by(self):
        plan, desk, was = self.ready_on()
        with mock.patch.dict(os.environ, {"X32SCENE_IP": "127.0.0.1"}), mock.patch.object(O, "X32_PORT", desk.port):
            rc, out, err = self.run_cli("show-edit", plan, *FLOOR, "--up", "blue")
        self.assertEqual((rc, err, set(self.moved(was, desk))), (0, "", {"/ch/09/eq/2"}), out)
        rc, out, _ = self.run_on(desk, "undo")
        self.assertEqual(rc, 1)
        self.assertIn("not one undo puts back", out)

    def test_passes(self):
        plan, desk, _ = self.ready_on(drop_writes=["/ch/09/eq/2"])
        out = self.up(desk, plan, *FLOOR, "--passes", "1", code=1)
        self.assertIn("no file was written: run the same command again to finish", out)
        self.assertEqual(self.pulls(), [])
        desk.drop["/ch/09/eq/2"] = 1
        self.up(desk, plan, *FLOOR)

    def test_the_timeout(self):
        plan, desk, _ = self.ready_on()
        with mock.patch("x32scene._cli_show_up.DeskShow", wraps=DeskShow) as made:
            self.up(desk, plan, *FLOOR, timeout="0.31")
        self.assertEqual(made.call_args.kwargs["timeout"], 0.31)
        with mock.patch.dict(os.environ, {"X32SCENE_TIMEOUT": "0.42"}), \
             mock.patch("x32scene._cli_show_up.DeskShow", side_effect=OscError("asked")) as made:
            self.run_cli("show-edit", plan, *KICK, "--up", "blue", "--ip", "127.0.0.1")
        self.assertEqual(made.call_args.kwargs["timeout"], 0.42)

    def test_row_1_gets_it_only_from_the_base(self):
        for to, said in (([], True), (["--to", "blue", "--to", "base"], True), (["--to", "blue"], False)):
            shutil.rmtree(self.dir / "pulls", ignore_errors=True)
            plan, desk, _ = self.ready_on()
            self.assertEqual("row 1 gets it at the next show-push" in self.up(desk, plan, *FLOOR, *to), said, to)

    def test_row_1_has_it_already(self):
        house = base()
        set_eq_band(house, 9, 2, gain=1)
        plan = self.plan({"base": house}, accept=["*"])
        self.assertNotIn("row 1 gets it", self.up(self.ready(plan, 1, 3, 2), plan, *FLOOR))

    def test_a_plan_in_a_folder_with_a_space(self):
        self.dir /= "our show"
        self.dir.mkdir()
        plan, desk, _ = self.ready_on()
        out = self.up(desk, plan, *FLOOR)
        self.assertEqual(re.findall(r"show-go (\S.*?) (?:red|blue)\b", out), [shlex.quote(plan)] * 2, out)

    def test_a_band_that_had_it_already_is_not_named_again(self):
        for first, said in (([], True), (["red"], False)):
            shutil.rmtree(self.dir / "pulls", ignore_errors=True)
            plan, desk, _ = self.ready_on()
            for key in first:
                self.edit(plan, *FLOOR, "--to", key)
            self.assertEqual("brings red what its rows carry" in self.up(desk, plan, *FLOOR), said, first)

    def test_a_change_the_files_have_already(self):
        plan, desk, was = self.ready_on()
        self.edit(plan, *FLOOR)
        files = self.pulls()
        out = self.up(desk, plan, *FLOOR)
        self.assertTrue(out.endswith("no file written: no scene changes\n"), out)
        self.assertEqual((self.pulls(), set(self.moved(was, desk))), (files, {"/ch/09/eq/2"}))


class KeptTest(UpCase):
    """What a show command leaves for ``undo`` to stop at."""

    def each(self, plan: str) -> list[tuple[str, ...]]:
        return [("show-push", plan), ("show-go", plan, "blue"), ("show-edit", plan, *FLOOR, "--up", "blue")]

    def test_before_the_desk_is_told_anything(self):
        plan = self.plan(accept=["*"])
        for argv in self.each(plan):
            told, kept = [], self.dir / f"undo {argv[0]}"

            def meddle(desk: ShowDesk, addr: str, _, told=told, kept=kept) -> None:
                if addr not in ("/node", "/xinfo"):
                    told.append(len(list(kept.iterdir())) if kept.exists() else 0)
            desk = self.ready(plan, 1, 3, 2)
            desk.meddle = meddle
            with self.subTest(argv=argv), mock.patch.dict(os.environ, {"X32SCENE_UNDO": str(kept)}):
                self.assertEqual(self.run_on(desk, *argv)[0], 0)
                self.assertEqual(set(told), {1})

    def test_one_that_cannot_be_kept_is_said_and_goes_on(self):
        plan = self.plan(accept=["*"])
        (self.dir / "undo").write_text("a file")
        for argv in self.each(plan):
            with self.subTest(argv=argv), mock.patch.dict(os.environ, {"X32SCENE_UNDO": str(self.dir / "undo")}):
                rc, _, err = self.run_on(self.ready(plan, 1, 3, 2), *argv)
                self.assertEqual(rc, 0)
                self.assertRegex(err, "^not kept for undo: .*\n$")


if __name__ == "__main__":
    unittest.main()
