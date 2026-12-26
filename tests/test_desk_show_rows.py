"""The desk's cue list: its rows written and fired; a write that never takes, a send that cannot
leave, and the fake desk held to a show file's form."""

import re
import unittest
from unittest import mock

from tests.desk_case import DeskShowCase
from tests.night_bands import FIX, base, blue
from tests.show_desk import ROOT, ShowDesk
from x32scene.services.desk_show import NotHeld
from x32scene.services.osc import OscError
from x32scene.services.show import Cue
from x32scene.services.snippet_filter import header_from_names

EQ = header_from_names("Blue EQ", ["EQ", "Send 9-12"], ["ch9-10", "bus3", "main/st"])


class RowsTest(DeskShowCase):
    ROWS = {0: Cue("1", "House", scene=0), 1: Cue("2", "Blue EQ", snippet=0), 2: Cue("0")}

    def test_every_field_of_a_row_is_written_and_read_back(self):
        desk = ShowDesk(base().dump())
        desk.hold("cue/002", "Old one", 1, 4, 5, 1, 9, 8, 7)
        self.on(desk).write_rows(self.ROWS)
        self.assertEqual([desk.memory[f"cue/{n:03d}"] for n in range(3)], [
            [100, "House", 0, 0, -1, 0, 1, 0, 0], [200, "Blue EQ", 0, -1, 0, 0, 1, 0, 0],
            [0, "", 0, -1, -1, 0, 1, 0, 0]])
        self.assertEqual(len(desk.sent), 27)

    def test_only_a_row_that_lost_a_write_is_written_again(self):
        lost = [1]

        def meddle(_desk, addr, _args):
            if addr == f"{ROOT}cue/001/bit" and lost[0]:
                lost[0] -= 1
                return True
        desk = ShowDesk(base().dump(), meddle=meddle)
        self.on(desk).write_rows(self.ROWS)
        self.assertEqual(desk.memory["cue/001"], [200, "Blue EQ", 0, -1, 0, 0, 1, 0, 0])
        self.assertEqual({addr[:-len(addr.rpartition("/")[2])] for addr, _ in desk.sent[27:]},
                         {f"{ROOT}cue/001/"})

    def test_a_row_the_desk_will_not_take_is_an_error_naming_it(self):
        desk = ShowDesk(base().dump(), meddle=lambda _d, addr, _a: addr == f"{ROOT}cue/001/name")
        with self.assertRaisesRegex(NotHeld, r'row 2 was written as 200 "Blue EQ" 0 -1 0 0 1 0 0 and '
                                             r'reads 200 "" 0 -1 0 0 1 0 0'):
            self.on(desk).write_rows(self.ROWS)

    def test_the_show_is_named_and_the_name_read_back(self):
        desk = ShowDesk(base().dump(), show="Old", safes=[0, 0, 0, 0, 64, 0, 0, 0, 0, 0])
        self.on(desk).name_show("Night")
        self.assertEqual(desk.memory["show"], ["Night", 0, 0, 0, 0, 64, 0, 0, 0, 0, 0, "4.06"])
        self.assertEqual(desk.sent, [(f"{ROOT}show/name", ["Night"])])
        deaf = ShowDesk(base().dump(), show="Old", meddle=lambda _d, addr, _a: addr.endswith("/name"))
        with self.assertRaisesRegex(NotHeld, 'the show was named "Night" and reads "Old"'):
            self.on(deaf).name_show("Night")


class FireTest(DeskShowCase):
    def test_a_row_is_fired_by_its_place_in_the_list_and_waited_for(self):
        desk = ShowDesk(blue().dump())
        show = self.on(desk, settle=2.5)
        show.save_snippet(0, EQ)
        show.write_rows({0: Cue("1", "House", scene=0), 1: Cue("2", "Blue EQ", snippet=0)})
        desk.lines = {ln.path: ln.raw for ln in base().lines if ln.path.startswith("/")}
        desk.received.clear()
        self.slept.clear()
        show.fire(2)
        self.assertEqual(desk.sent, [("/-action/gocue", [1])])
        self.assertEqual(self.slept, [2.5])
        self.assertEqual(desk.lines["/ch/09/eq/2"].split(), blue().get("/ch/09/eq/2").raw.split())


class NeverTakenTest(DeskShowCase):
    def test_each_write_is_tried_three_times_and_is_then_an_error(self):
        class Deaf(ShowDesk):
            """Says it has saved, and keeps none of what it is told."""
            def save(self, *_args):
                return 1
        for sent, write in (
                ("/save", lambda d: d.save_scene(0, base())),
                ("/save", lambda d: d.save_snippet(0, EQ)),
                (f"{ROOT}show/name", lambda d: d.name_show("Night")),
                (f"{ROOT}cue/000/name", lambda d: d.write_rows({0: Cue("1", "House", scene=0)}))):
            desk = Deaf(base().dump(), meddle=lambda _d, addr, _a: addr.endswith("/name"))
            with self.subTest(sent):
                with self.assertRaises(NotHeld):
                    write(self.on(desk))
                self.assertEqual([addr for addr, _ in desk.sent].count(sent), 3)


class FailedSendTest(DeskShowCase):
    def test_a_send_that_cannot_leave_is_a_desk_that_does_not_answer(self):
        """The network has gone, or there is no way to the desk: the socket raises OSError."""
        show = self.on(ShowDesk(base().dump()))
        for name, call in {
                "read": lambda: show.read(["show"]), "glance": lambda: show.glance(["show"]),
                "pull": lambda: show.pull(base()), "save_scene": lambda: show.save_scene(0, base()),
                "save_snippet": lambda: show.save_snippet(0, EQ),
                "name_show": lambda: show.name_show("Night"),
                "write_rows": lambda: show.write_rows({0: Cue("0")}), "fire": lambda: show.fire(1)}.items():
            with self.subTest(name), \
                 mock.patch("socket.socket.sendto", side_effect=OSError(65, "No route to host")), \
                 self.assertRaisesRegex(OscError, r"the link to the desk failed \(.*No route to host\)"):
                call()


class ListsAgreeTest(unittest.TestCase):
    def test_the_fake_desk_answers_a_slot_as_a_show_file_lists_it(self):
        """A show file the desk wrote has these lines, so the fake's are held to its form."""
        with open(f"{FIX}/example.shw", encoding="utf-8") as fh:
            lines = [ln for ln in fh.read().splitlines() if re.match(r"(scene|snippet|cue)/", ln)]
        self.assertTrue(lines)
        for ln in lines:
            slot, _, fields = ln.partition(" ")
            desk = ShowDesk(base().dump())
            self.addCleanup(desk.sock.close)
            values = re.findall(r'"[^"]*"|\S+', fields)
            desk.memory[slot] = [v[1:-1] if v.startswith('"') else int(v[1:], 2) if v.startswith("%")
                                 else int(v) for v in values]
            with self.subTest(slot):
                self.assertEqual(desk.line(slot).split(), f"{ROOT}{slot} {fields}".split())


if __name__ == "__main__":
    unittest.main()
