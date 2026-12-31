"""``show-save`` and lines a band's newest file has changed and the desk does not have: it stops at
them, ``--bring`` writes them first and ``--anyway`` saves without them."""

import shlex
import shutil
import unittest

from tests.live_case import DyingDesk
from tests.night_bands import PLAN, blue
from tests.test_show_waiting import FLOOR, KICK, WaitingCase
from x32scene import Scene
from x32scene.orchestrators.show_night import source
from x32scene.services.channelfx import set_eq_band
from x32scene.services.transforms import set_fader, set_mute


class SaveCase(WaitingCase):
    def save(self, desk, plan, *flags, key="blue", code=0) -> str:
        rc, out, err = self.run_on(desk, "show-save", plan, key, *flags)
        self.assertEqual((rc, err), (code, ""), out)
        return out

    def start(self, *hand):
        """Blue on the desk, worked on, and a change made in the files alone."""
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.by_hand(desk, *hand)
        self.edit(plan, *FLOOR, *KICK)
        return plan, desk

    def newest(self, key: str = "blue") -> Scene:
        return Scene.load(str(source(self.night(self.dir / "plan.json"), key).path))

    def drops(self, out: str) -> list[str]:
        """What a save says it drops, a line for each strip."""
        rows = out.splitlines()
        at = next((i for i, row in enumerate(rows) if row.startswith("this save drops ")), len(rows))
        return rows[at + 1:next((i for i, row in enumerate(rows) if row.startswith("kept ")), at + 1)]


class SaveTest(SaveCase):
    def test_it_stops_and_names_each(self):
        plan, desk = self.start(lambda sc: set_fader(sc, 9, -8.0))
        files = self.pulls()
        self.assertEqual(self.save(desk, plan, code=1), f"""\
not saved: 2 lines changed in blue's newest scene, and the desk does not have them:
  ch 09 Floor 1   eq 2 gain +1.00 (desk +4.00)   eq 3 gain -5.00 (desk +3.00)
show-save {shlex.quote(plan)} blue --bring puts them on the desk, heard at once, and saves;
--anyway saves the desk as it is, without them
""")
        self.assertEqual((desk.sent, desk.writes, self.pulls()), ([], [], files))

    def test_bring(self):
        plan, desk = self.start(lambda sc: set_fader(sc, 9, -8.0))
        out = self.save(desk, plan, "--bring")
        self.assertTrue(out.startswith("""\
brought   2 lines to the desk, each read back
  ch 09 Floor 1   eq 2 gain +1.00 (was +4.00)   eq 3 gain -5.00 (was +3.00)
row 2     Blue sends saved, as it was
row 3     Blue strip saved, 1 line changed
"""), out)
        self.assertEqual((self.gain(desk), self.slot(desk, 1, "/ch/09/eq/2")[2]), ("+1.00", "+1.00"))
        self.assertEqual((self.newest().get("/ch/09/eq/2").args[2], self.newest().get("/ch/09/mix").args[1]), ("+1.00", "-8.0"))
        self.assertIn("the last thing done to the desk is not one undo puts back", self.run_on(desk, "undo")[1])

    def test_anyway_names_what_it_drops(self):
        plan, desk = self.start()
        out = self.save(desk, plan, "--anyway")
        self.assertTrue(out.startswith("""\
row 2     Blue sends saved, as it was
row 3     Blue strip saved, 2 lines changed
this save drops 2 lines changed in blue's newest scene, which the desk does not have:
  ch 09 Floor 1   eq 2 gain +1.00 (desk +4.00)   eq 3 gain -5.00 (desk +3.00)
kept """), out)
        self.assertEqual((self.gain(desk), self.newest().get("/ch/09/eq/2").args[2], desk.writes), ("+4.00", "+4.00", []))

    def test_a_change_of_more_lines_than_the_band_has_of_its_own(self):
        """The desk is then nearer to the base than to the newest file, and still on blue."""
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        many = [word for band in "1234" for word in ("--edit", f"set-eq 9 {band} --gain 7 --q 5 --freq 200")]
        self.edit(plan, *many, "--edit", "set-fader 9 -20", "--edit", "set-headamp 9 --gain 3", "--to", "blue")
        self.assertIn("not saved: 6 lines changed in blue's newest scene", self.save(desk, plan, code=1))

    def test_another_stop_comes_first_and_bring_does_not_pass_it(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 4)
        self.edit(plan, *FLOOR)
        self.assertIn("not saved: the desk looks like ", self.save(desk, plan, "--bring", code=1))
        self.assertEqual((desk.sent, desk.writes), ([], []))

    def test_a_line_another_bands_row_has_the_say_on(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Red strips"]}, "red": PLAN["bands"]["red"]}
        plan = self.plan(bands=bands, accept=["*"])
        desk = self.ready(plan, 1, 3, 2, 4)
        self.edit(plan, "--edit", "set-eq 9 2 --gain -6", "--to", "blue")
        self.edit(plan, *FLOOR, "--to", "blue")   # the desk has red's, which is as blue's file before this
        self.assertNotIn("not saved: 1 line", self.save(desk, plan))
        self.assertEqual(desk.writes, [])

    def test_a_line_brought_that_the_desk_does_not_take(self):
        plan, desk = self.start()
        desk.drop["/ch/09/eq/2"] = 3
        self.assertTrue(self.save(desk, plan, "--bring", code=1).endswith(
            "not saved: the desk does not hold what was brought to it\n"))
        self.assertEqual(self.saves(desk), [])

    def test_a_desk_lost_while_it_brings(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2, kind=DyingDesk, after=2)
        self.edit(plan, *FLOOR, *KICK)
        files = self.pulls()
        rc, _, err = self.run_on(desk, "show-save", plan, "blue", "--bring", timeout="0.05")
        self.assertEqual((rc, self.pulls(), self.saves(desk)), (2, files, []))
        self.assertIn("2 waiting lines went out to the desk and nothing was saved: see that it has "
                      "/ch/09/eq/2, /ch/09/eq/3 before saving\n", err)

    def test_refused(self):
        plan = self.plan(accept=["*"])
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-save", plan, "blue", "--bring", "--anyway")
        self.assertEqual((rc, out, desk.received), (1, "", []))
        self.assertIn("one of the two", err)

    def test_an_earlier_file_that_cannot_be_read_says_nothing(self):
        plan, desk = self.start()
        (self.dir / "pulls" / "blue 2020-01-01 000000.scn").write_bytes(b"\xff\xfe\x00")
        self.assertIn("not saved: 2 lines", self.save(desk, plan, code=1))


class WhichWaitTest(SaveCase):
    """Of what the files have changed, that which the desk was never given, a value at a time."""

    def named(self, desk, plan, **kw) -> list[str]:
        """The line that says what waits, under the stop."""
        return self.save(desk, plan, code=1, **kw).splitlines()[1:-2]

    def up(self, desk, plan, *argv) -> None:
        self.assertEqual(self.run_on(desk, "show-edit", plan, *argv, "--up", "blue")[0], 0)

    def test_a_value_a_hand_has_already_given_the_desk(self):
        plan, desk = self.start(lambda sc: set_eq_band(sc, 9, 2, gain=1.0))
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 3 gain -5.00 (desk +3.00)"])

    def test_a_value_turned_by_hand_beside_one_that_waits_stays(self):
        plan, desk = self.start(lambda sc: set_eq_band(sc, 9, 2, freq=400, q=1.0))
        turned = self.eq(desk)
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 2 gain +1.00 (desk +4.00)   eq 3 gain -5.00 (desk +3.00)"])
        self.save(desk, plan, "--bring")
        self.assertEqual(self.eq(desk), [*turned[:2], "+1.00", turned[3]])
        self.assertEqual(self.newest().get("/ch/09/eq/2").args, self.eq(desk))

    def eq(self, desk) -> list[str]:
        return desk.scene().get("/ch/09/eq/2").args

    def test_a_change_the_desk_was_given(self):
        """It waits once the desk is back at the value before it, by a hand or by a row fired at the desk."""
        for back, waits in ((None, False), (3.0, False), (4.0, True), ("row 3", True)):
            with self.subTest(back=back):
                shutil.rmtree(self.dir / "pulls", ignore_errors=True)
                plan = self.plan(accept=["*"])
                desk = self.ready(plan, 1, 3, 2)
                self.up(desk, plan, *FLOOR)
                if back == "row 3":
                    desk.fire(2)
                elif back:
                    self.by_hand(desk, lambda sc, gain=back: set_eq_band(sc, 9, 2, gain=gain))
                out = self.save(desk, plan, code=int(waits))
                self.assertEqual(["not saved" in out, "eq 2 gain +1.00 (desk +4.00)" in out], [waits, waits], out)

    def test_changes_in_the_files_alone_before_and_after_one_the_desk_was_given(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *KICK)
        self.up(desk, plan, *FLOOR)
        self.edit(plan, "--edit", "set-eq 9 4 --gain -2")
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 3 gain -5.00 (desk +3.00)   eq 4 gain -2.00 (desk +0.00)"])

    def test_a_value_changed_twice(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, *FLOOR)
        self.edit(plan, "--edit", "set-eq 9 2 --gain 2")
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 2 gain +2.00 (desk +4.00)"])
        self.go(desk, plan, "blue")
        self.edit(plan, *FLOOR)
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 2 gain +1.00 (desk +2.00)"])

    def test_a_file_put_there_by_hand_is_no_change(self):
        plan, desk = self.start()
        for path in self.pulls():
            path.rename(str(path).replace(" edit", ""))
        self.assertNotIn("changed in", self.save(desk, plan))

    def test_a_change_to_a_value_the_desk_keeps_as_the_one_it_has(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 3, 2)
        self.edit(plan, "--edit", "set-eq 9 2 --freq 418")   # its step is 417.9
        self.assertNotIn("changed in", self.save(desk, plan))

    def test_a_save_ends_it(self):
        """A change made before it does not wait, not even with the value before that back by hand."""
        plan, desk = self.start()
        self.save(desk, plan, "--anyway")
        self.assertNotIn("changed in", self.save(desk, plan))
        self.edit(plan, *FLOOR)
        self.save(desk, plan, "--bring")
        self.by_hand(desk, lambda sc: set_eq_band(sc, 9, 2, gain=4.0))
        self.edit(plan, "--edit", "set-eq 9 4 --gain -2")
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   eq 4 gain -2.00 (desk +0.00)"])

    def test_the_base(self):
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1)
        self.edit(plan, *FLOOR)
        self.by_hand(desk, lambda sc: set_fader(sc, 20, -8.0))
        self.assertEqual(self.save(desk, plan, key="base", code=1), f"""\
not saved: 1 line changed in base's newest scene, and the desk does not have it:
  ch 09 Floor 1   eq 2 gain +1.00 (desk -2.75)
show-save {shlex.quote(plan)} base --bring puts it on the desk, heard at once, and saves;
--anyway saves the desk as it is, without it
""")
        self.save(desk, plan, "--bring", key="base")
        for path, i, value in (("/ch/09/eq/2", 2, "+1.00"), ("/ch/20/mix", 1, "-8.0")):
            self.assertEqual([scene.get(path).args[i] for scene in (desk.scene(), desk.held["scene/000"], self.newest("base"))],
                             [value] * 3)

    def test_in_a_row_another_band_recalls_it_is_no_row_never_fired(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends", "Red strips"]}, "red": PLAN["bands"]["red"]}
        more = [word for n in ("9 1", "9 3", "10 1", "10 2", "10 4") for word in ("--edit", f"set-eq {n} --gain 7")]
        for fired, says in (((1, 3, 2, 4), "saved, not recalled"), ((1, 3, 2), 'blue with row 4 "Red strips" never fired')):
            with self.subTest(fired=fired):
                shutil.rmtree(self.dir / "pulls", ignore_errors=True)
                plan = self.plan(bands=bands, accept=["*"])
                desk = self.ready(plan, *fired)
                self.edit(plan, *more, "--to", "red")   # more lines than the row has of its own
                self.assertIn(says, self.save(desk, plan, code=int(4 not in fired)))

    def test_beside_a_line_a_hand_put_as_the_base_has_it_the_row_was_fired(self):
        """What waits is as the band had it, which nothing but its row gives."""
        blues = blue()
        set_mute(blues, 9)
        rows = [{"name": "Blue strip", "from": "blue", "filter": ["Fader, Pan", "Mute"], "strips": ["ch9"]}]
        plan = self.plan({"blue": blues}, cues=[c for c in PLAN["cues"] if c["name"] != "Blue strip"] + rows, accept=["*"])
        desk = self.ready(plan, 1, 4, 2)
        self.edit(plan, "--edit", "set-fader 9 -8")
        self.by_hand(desk, lambda sc: set_mute(sc, 9, False))
        self.assertEqual(self.named(desk, plan), ["  ch 09 Floor 1   fader -8.0 (desk -3.0)"])
        self.save(desk, plan, "--bring")
        self.assertEqual(self.newest().get("/ch/09/mix").args[:2], ["ON", "-8.0"])

    def test_a_row_never_fired_whose_lines_are_changed_in_the_base_too(self):
        """The desk has the base's lines as they were."""
        plan = self.plan(accept=["*"])
        desk = self.ready(plan, 1, 2)
        self.edit(plan, "--edit", "set-eq 9 2 --gain 1", "--edit", "set-eq 9 1 --gain 5", "--edit", "set-fader 9 -8")
        self.assertIn('blue with row 3 "Blue strip" never fired (0 of 33 lines off)', self.save(desk, plan, code=1))

    def test_in_a_row_only_another_band_recalls(self):
        """Fired earlier that night, so what it brought is on the desk."""
        cues = [*PLAN["cues"], {"name": "Blue hats", "from": "blue", "filter": ["EQ"], "strips": ["ch12"]}]
        bands = PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Blue hats"]}}
        plan = self.plan(cues=cues, bands=bands, accept=["*"])
        desk = self.ready(plan, 1, 5, 3, 2)
        self.edit(plan, "--edit", "set-eq 12 1 --gain 6", "--to", "blue")
        self.assertRegex(self.named(desk, plan)[0], r"^  ch 12 OH R   eq 1 gain \+6\.00 \(desk ")


if __name__ == "__main__":
    unittest.main()
