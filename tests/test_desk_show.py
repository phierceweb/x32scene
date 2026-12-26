"""The desk's show memory: what is read of it, what is written into it, and that nothing else is."""

import time
import unittest

from tests.desk_case import DeskShowCase
from tests.night_bands import base, blue
from tests.show_desk import ROOT, ShowDesk
from x32scene.services import osc_pull as P
from x32scene.services.desk_show import NotHeld
from x32scene.services.osc import OscError
from x32scene.services.show import Cue
from x32scene.services.snippet_filter import filtered_snippet, header_from_names

EQ = header_from_names("Blue EQ", ["EQ", "Send 9-12"], ["ch9-10", "bus3", "main/st"])
FILTER = ("eventtyp", "channels", "auxbuses", "maingrps")


class ReadTest(DeskShowCase):
    def test_a_slot_is_read_as_a_show_file_has_it(self):
        desk = ShowDesk(base().dump(), show="Tour")
        desk.hold("scene/004", "Opener")
        desk.hold("snippet/007", "Encore", 64, -1, 0, 3)
        desk.hold("cue/002", "Walk on", 0, -1, 7)
        got = self.on(desk).read(["show", "scene/004", "snippet/007", "cue/002", "cue/003"])
        self.assertEqual(got, {
            "show": ['"Tour"', *["0"] * 10, '"4.06"'],
            "scene/004": ['"Opener"', '""', "%000000000", "1"],
            "snippet/007": ['"Encore"', "64", "-1", "0", "3", "1"],
            "cue/002": ["300", '"Walk on"', "0", "-1", "7", "0", "1", "0", "0"],
            "cue/003": ["0", '""', "0", "-1", "-1", "0", "1", "0", "0"]})

    def test_a_slot_the_desk_does_not_answer_is_named_and_not_taken_for_empty(self):
        desk = ShowDesk(base().dump(), lacks=[f"{ROOT}snippet/001", f"{ROOT}cue/000"])
        with self.assertRaisesRegex(OscError, r"did not answer 2 path\(s\), asked twice over: "
                                              r"-show/showfile/snippet/001, -show/showfile/cue/000$"):
            self.on(desk).read(["show", "snippet/001", "cue/000", "cue/001"])

    def test_a_slot_is_asked_again_before_it_counts_as_silent(self):
        lost = [2]

        def meddle(_desk, addr, args):
            if addr == "/node" and args == ["-show/showfile/cue/000"] and lost[0]:
                lost[0] -= 1
                return True
        desk = ShowDesk(base().dump(), meddle=meddle)
        self.assertEqual(list(self.on(desk).read(["cue/000", "cue/001"])), ["cue/000", "cue/001"])
        self.assertEqual(lost, [0])

    def test_no_desk_is_an_error(self):
        show = self.on(ShowDesk(base().dump(), meddle=lambda *_: True), timeout=0.05)
        for slots, asked in ((["show"], "1 query"), (["show", "cue/000", "cue/001", "cue/002"], "3 queries")):
            with self.assertRaisesRegex(OscError, rf"no reply from 127.0.0.1:\d+ after {asked} — desk off"):
                show.read(slots)


class PullTest(DeskShowCase):
    def test_a_pull_has_every_path_of_the_reference_in_its_order(self):
        lost = {"ch/03/eq/2": 2, "headamp/004": 1}

        def meddle(_desk, addr, args):
            if addr == "/node" and lost.get(args[0]):
                lost[args[0]] -= 1
                return True
        got = self.on(ShowDesk(blue().dump(), meddle=meddle)).pull(base())
        self.assertEqual(got.dump(), blue().dump())

    def test_a_pull_the_desk_answers_in_part_is_no_scene(self):
        desk = ShowDesk(base().dump(), lacks=["/ch/03/eq/2"])
        for pull in (self.on(desk).pull, lambda sc: P.pull_whole_scene(sc, "127.0.0.1", port=desk.port, timeout=0.2)):
            with self.assertRaisesRegex(OscError, r"did not answer 1 path\(s\), asked twice over: ch/03/eq/2"):
                pull(base())

    def test_many_silent_paths_are_counted_and_the_first_named(self):
        silent = [f"/ch/{n:02d}/{sub}" for n in range(1, 4) for sub in ("gate", "dyn", "eq", "grp")]
        desk = ShowDesk(base().dump(), lacks=silent)
        with self.assertRaisesRegex(OscError, r"12 path\(s\), asked twice over: ch/01/gate, (ch/\d\d/\w+, ){7}…$"):
            self.on(desk, timeout=0.02).pull(base())

    def test_pull_all_of_nothing_is_nothing(self):
        self.assertEqual(P.pull_all("127.0.0.1", []), [])


class SaveTest(DeskShowCase):
    def test_a_scene_slot_takes_the_desks_state_under_the_scenes_name_and_note(self):
        desk = ShowDesk(blue().dump())
        house = base()
        house.lines[0].set_arg(0, '"House"')
        house.lines[0].set_arg(1, '"doors 7"')
        self.on(desk).save_scene(3, house)
        self.assertEqual(desk.sent, [("/save", ["scene", 3, "House", "doors 7"])])
        self.assertEqual(desk.held["scene/003"].dump(), blue().dump().split("\n", 1)[1])

    def test_a_snippet_slot_is_given_its_filter_before_it_is_saved(self):
        desk = ShowDesk(blue().dump())
        self.on(desk).save_snippet(12, EQ)
        self.assertEqual(desk.sent, [
            *((f"{ROOT}snippet/012/{field}", [getattr(EQ, field)]) for field in FILTER),
            ("/save", ["snippet", 12, "Blue EQ"])])
        self.assertEqual(desk.held["snippet/012"].dump(), filtered_snippet(blue(), EQ).scene.dump())

    def test_a_filter_that_takes_every_channel_is_sent_as_the_desk_spells_it(self):
        desk = ShowDesk(base().dump())
        self.on(desk).save_snippet(0, header_from_names("All", ["EQ"], ["ch"]))
        self.assertIn((f"{ROOT}snippet/000/channels", [-1]), desk.sent)

    def test_a_lost_filter_field_is_sent_again(self):
        lost = [1]

        def meddle(_desk, addr, _args):
            if addr.endswith("/channels") and lost[0]:
                lost[0] -= 1
                return True
        desk = ShowDesk(blue().dump(), meddle=meddle)
        self.on(desk).save_snippet(2, EQ)
        self.assertEqual(desk.held["snippet/002"].dump(), filtered_snippet(blue(), EQ).scene.dump())
        self.assertEqual(sum(addr == "/save" for addr, _ in desk.sent), 2)

    def test_a_slot_that_keeps_another_filter_is_an_error_naming_both(self):
        def meddle(_desk, addr, _args):
            return addr.endswith("/maingrps")
        with self.assertRaisesRegex(NotHeld, 'snippet slot 2 was saved as "Blue EQ" 516 768 262144 64 1 '
                                             'and reads "Blue EQ" 516 768 262144 0 1'):
            self.on(ShowDesk(blue().dump(), meddle=meddle)).save_snippet(2, EQ)

    def test_a_scene_slot_that_reads_another_name_is_an_error(self):
        def meddle(desk, addr, args):
            if addr == "/save":
                args[2] = "Something else"
        with self.assertRaisesRegex(NotHeld, 'scene slot 0 was saved as "Example Rig" and reads "Something else"$'):
            self.on(ShowDesk(blue().dump(), meddle=meddle)).save_scene(0, base())

    def test_a_slot_that_shows_its_save_late_is_read_again(self):
        class Late(ShowDesk):
            """Answers a slot saved a moment ago as it was before."""
            before: dict[str, str] = {}

            def save(self, kind, n, *names):
                self.before[f"{kind}/{n:03d}"] = self.line(f"{kind}/{n:03d}")
                return super().save(kind, n, *names)

            def line(self, slot):
                return self.before.pop(slot, None) or super().line(slot)
        desk = Late(blue().dump())
        desk.hold("scene/003", "Old one")
        show = self.on(desk)
        show.save_scene(3, base())
        show.save_snippet(5, EQ)
        self.assertEqual(desk.held["scene/003"].dump(), blue().dump().split("\n", 1)[1])
        self.assertEqual(desk.held["snippet/005"].dump(), filtered_snippet(blue(), EQ).scene.dump())

    def test_a_save_that_takes_longer_than_a_reading_is_waited_for(self):
        class Slow(ShowDesk):
            def save(self, *args):
                time.sleep(0.2)
                return super().save(*args)
        desk = Slow(base().dump())
        self.on(desk, timeout=0.05).save_scene(0, base())
        self.assertEqual(sum(addr == "/save" for addr, _ in desk.sent), 1)

    def test_the_fields_of_a_filter_are_not_sent_on_each_others_heels(self):
        self.on(ShowDesk(base().dump())).save_snippet(0, EQ)
        self.assertEqual(self.slept, [0.05] * 4 + [0.5])

    def test_the_desk_is_given_half_a_second_before_what_was_written_is_read(self):
        show = self.on(ShowDesk(base().dump()))
        for write in (lambda: show.save_scene(0, base()), lambda: show.save_snippet(0, EQ),
                      lambda: show.name_show("Night"), lambda: show.write_rows({0: Cue("0")})):
            self.slept.clear()
            write()
            self.assertEqual(self.slept[-1], 0.5)

    def test_a_scene_slot_whose_own_safes_are_set_is_an_error(self):
        class Safed(ShowDesk):
            def save(self, *args):
                super().save(*args)
                self.memory["scene/000"][2] = 0b110000000
                return 1
        with self.assertRaisesRegex(NotHeld, "scene slot 0 keeps Output Patch, Routing I/O safe, which "
                                             "its recall skips"):
            self.on(Safed(blue().dump())).save_scene(0, base())

    def test_a_desk_that_says_it_has_not_saved_is_believed(self):
        class Full(ShowDesk):
            def save(self, *args):
                return 0
        for what, save in {"scene slot 0": lambda d: d.save_scene(0, base()),
                           "snippet slot 4": lambda d: d.save_snippet(4, EQ)}.items():
            with self.subTest(what), self.assertRaisesRegex(NotHeld, f"the desk did not save {what}"):
                save(self.on(Full(base().dump())))

    def test_a_save_nobody_answers_is_asked_again_and_then_the_desk_is_gone(self):
        lost = [1]

        def once(_desk, addr, _args):
            if addr == "/save" and lost[0]:
                lost[0] -= 1
                return True
        desk = ShowDesk(blue().dump(), meddle=once)
        show = self.on(desk)
        show.answer = 0.2
        show.save_scene(0, base())
        self.assertIn("scene/000", desk.held)
        show = self.on(ShowDesk(blue().dump(), meddle=lambda _d, addr, _a: addr == "/save"))
        show.answer = 0.2
        with self.assertRaisesRegex(OscError, "did not answer the save of scene slot 0") as e:
            show.save_scene(0, base())
        self.assertNotIsInstance(e.exception, NotHeld)


if __name__ == "__main__":
    unittest.main()
