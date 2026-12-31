"""``show-push``: a night put into the desk's show memory, each row fired to prove it, and the mix
put back as it was."""

import contextlib
import io
import unittest
from unittest import mock

from tests.desk_case import DeskCase
from tests.night_bands import BLUE_LEAVES, PLAN, RED_LEAVES, alt, base, blue
from tests.night_inputs import desk as kept
from tests.show_desk import ROOT
from x32scene import Scene
from x32scene._views_show_desk import cmd_step
from x32scene.orchestrators.show_desk import PutBack
from x32scene.orchestrators.show_night import _newest_pull, pull_path
from x32scene.services.load import load_scene

CLEAN = {"accept": BLUE_LEAVES + RED_LEAVES}
FILTER = ("eventtyp", "channels", "auxbuses", "maingrps")
ROW = ("numb", "name", "skip", "scene", "bit", "miditype", "midichan", "midipara1", "midipara2")

PUSHED = """\
the whole mix moves until it is put back, mutes and +48V too: keep the PA and the monitors off
found     the mix as it was is in {dir}/pulls/_found <now>.scn
base      loaded (451 lines), saved as scene 0 "House"
blue      loaded (6 lines), saved as snippets 0 "Blue sends", 1 "Blue strip"
red       loaded (8 lines), saved as snippet 2 "Red strips"
show      named "Night", rows 1 to 4 written
row 1     House landed
row 3     Blue strip landed
row 2     Blue sends landed
row 4     Red strips landed
found     the mix is back as it was (454 lines)
the show is on the desk and every row landed
"""


class PushedTest(DeskCase):
    """One push, looked at from every side."""
    whole = True

    def setUp(self):
        super().setUp()
        self.file = self.plan(**CLEAN)
        self.saw = []

        def meddle(desk, addr, _args):
            if (addr == "/" or addr.startswith("/save")) and not self.saw:
                self.saw = [Scene.load(str(p)).dump() for p in self.pulls()]
        self.on = self.desk(meddle=meddle)
        self.ran = self.run_on(self.on, "show-push", self.file)

    def test_a_push(self):
        with self.subTest("what it says"):
            self.assertEqual(self.ran, (0, PUSHED.format(dir=self.dir), ""))
        with self.subTest("the mix is on disk before the desk is written to"):
            self.assertEqual([text.split("\n", 1)[1] for text in self.saw],
                             [self.sized(alt()).dump().split("\n", 1)[1]])
            self.assertRegex(self.saw[0], r'^#4\.0# "as found" ')
        with self.subTest("the desk is told this, in this order"):
            night = self.night(self.file)
            slots = [[*((f"{ROOT}snippet/{n:03d}/{field}", [getattr(row.slice.header, field)])
                        for field in FILTER), ("/save", ["snippet", n, row.name])]
                     for n, row in enumerate(night.rows)]
            rows = [[100, "House", 0, 0, -1, 0, 1, 0, 0], [200, "Blue sends", 0, -1, 0, 0, 1, 0, 0],
                    [300, "Blue strip", 0, -1, 1, 0, 1, 0, 0], [400, "Red strips", 0, -1, 2, 0, 1, 0, 0]]
            self.assertEqual(self.on.sent, [
                ("/save", ["scene", 0, "House", ""]), *slots[0], *slots[1], *slots[2],
                (f"{ROOT}show/name", ["Night"]),
                *((f"{ROOT}cue/{n:03d}/{field}", [value]) for n, row in enumerate(rows)
                  for field, value in zip(ROW, row, strict=True)),
                *(("/-action/gocue", [n]) for n in (0, 2, 1, 3))])
        with self.subTest("its memory is the show show-setup writes"):
            files = night.files()
            for line in files["Night.shw"].splitlines()[2:]:
                self.assertEqual(self.on.line(line.split()[0]).split(), (ROOT + line).split())
            for slot, name in [("scene/000", "000.scn"), *((f"snippet/{n:03d}", f"{n:03d}.snp") for n in range(3))]:
                self.assertEqual(*([(ln.path, kept(Scene([ln]))) for ln in scene.lines if ln.path != "#4.0#"]
                                   for scene in (self.on.held[slot], Scene.parse(files[f"Night.{name}"]))))
        with self.subTest("the mix is as it was"):
            self.assertEqual(self.on.scene().dump(), self.sized(alt()).dump().split("\n", 1)[1])


class InTheWayTest(DeskCase):
    """What stops a push before anything is written."""

    def refused(self, desk, *flags: str) -> str:
        rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN), *flags)
        self.assertEqual((rc, err), (1, ""))
        self.untouched(desk)
        return out

    def test_a_protected_line_or_half_a_pair_stops_it(self):
        for keys in ({"protect": [{"filter": ["EQ"], "strips": ["ch9"]}]},
                     {"cues": [*PLAN["cues"], {"name": "Half", "from": "red", "filter": ["Mute"], "strips": ["ch12"]}],
                      "bands": PLAN["bands"] | {"red": {"scene": "red.scn", "recall": ["Red strips", "Half"]}}}):
            with self.subTest(keys=list(keys)):
                desk = self.desk()
                rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN, **keys))
                self.assertEqual((rc, err, out.count("\nnot pushed: ")), (1, "", 1))
                self.untouched(desk)

    def test_a_plan_that_would_not_be_built(self):
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-push", self.plan())
        self.assertEqual((rc, err), (1, ""))
        self.assertIn("\nblue leaves 4 lines in red, until row 1 is fired:\n", out)
        self.assertEqual(out[out.index("not pushed"):], (
            "not pushed: blue leaves lines in 1 band that nobody has accepted\n"
            "            red leaves lines in 1 band that nobody has accepted\n"))
        self.assertEqual(desk.received, [])

    def test_a_plan_with_nowhere_to_keep_the_mix(self):
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-push", self.plan(pulls=None, **CLEAN))
        self.assertEqual((rc, out), (1, ""))
        self.assertIn('the plan needs "pulls", the folder the desk\'s own state is kept in', err)
        self.assertEqual(desk.received, [])

    def test_each_thing_of_another_show(self):
        def held(slot, name, *fields):
            return lambda desk: desk.hold(slot, name, *fields)
        for what, line in ((held("scene/000", "Soundcheck"), 'scene 0 "Soundcheck"'),
                           (held("snippet/001", "Encore", 4, 1, 0, 0), 'snippet 1 "Encore"'),
                           (held("cue/002", "Walk on", 0, -1, 7), 'row 3 "Walk on"'),
                           (held("cue/002", "", 0, -1, 7), "row 3 (no name)"),
                           (held("cue/003", "", 0, -1, -1, 1), "row 4 (no name)"),   # it sends MIDI
                           (held("cue/004", "Curtain", 0, 0, -1),
                            'row 5 "Curtain", after this show\'s last'),
                           (lambda desk: desk.memory["show"].__setitem__(0, "Tour"), 'show "Tour"')):
            with self.subTest(line):
                desk = self.desk()
                what(desk)
                self.assertEqual(self.refused(desk), (
                    "not pushed: the desk holds something else where this show goes\n"
                    f"  {line}\n"
                    "What a slot holds cannot be read over the network, so nothing here can bring it "
                    "back.\nshow-push --replace writes this show over it.\n"))

    def test_all_of_it_at_once(self):
        desk = self.desk(show="Tour")
        desk.hold("scene/000", "Soundcheck")
        for n in (0, 2):
            desk.hold(f"snippet/{n:03d}", f"Song {n}", 4, 1, 0, 0)
        for n in (0, 1, 4, 7):
            desk.hold(f"cue/{n:03d}", f"Song {n}", 0, -1, n)
        self.assertIn('  show "Tour"\n  scene 0 "Soundcheck"\n  snippets 0 "Song 0", 2 "Song 2"\n'
                      '  rows 1 "Song 0", 2 "Song 1"\n'
                      '  rows 5 "Song 4", 8 "Song 7", after this show\'s last\n', self.refused(desk))

    def test_a_slot_with_a_name_and_no_data_is_free(self):
        desk = self.desk()
        desk.hold("snippet/000", "Deleted")
        desk.memory["snippet/000"][-1] = 0
        self.assertEqual(self.run_on(desk, "show-push", self.plan(**CLEAN), "--dry-run")[0], 0)

    def test_a_scene_safe_stops_it_with_or_without_replace(self):
        for flags in ((), ("--replace",)):
            with self.subTest(flags=flags):
                desk = self.desk(safes=[2, 0, 0, 0, 64, 0, 0, 0, 0, 0])
                self.assertEqual(self.refused(desk, *flags), (
                    "not pushed: the desk keeps channel config and ch 07 safe, which a scene recall "
                    "skips, so row 1\ncannot be proven. Clear them on its Scenes screen (Parameter "
                    "Safe and Channel Safe) and push again.\n"))


class ReplaceTest(DeskCase):
    whole = True

    def test_the_show_is_written_over_what_was_there(self):
        desk = self.desk(show="Tour", lacks=[f"{ROOT}scene/050"])
        desk.hold("scene/000", "Soundcheck")
        desk.hold("scene/007", "Encore")
        desk.hold("snippet/001", "Song 1", 4, 1, 0, 0)
        desk.hold("snippet/030", "Song 30", 4, 1, 0, 0)
        for n in (1, 4, 7):
            desk.hold(f"cue/{n:03d}", f"Song {n}", 1, -1, 30)
        rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN), "--replace")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(out.split("the whole mix moves")[0], (
            'replaces  show "Tour"; scene 0 "Soundcheck"; snippet 1 "Song 1"; row 2 "Song 1"\n'
            'empties   rows 5 "Song 4", 8 "Song 7"\n'
            'keeps     scene 7 "Encore"; snippet 30 "Song 30"; 1 slot the desk did not answer for\n'))
        self.assertIn('show      named "Night", rows 1 to 4 written, 2 emptied\n', out)
        empty = [0, "", 0, -1, -1, 0, 1, 0, 0]
        self.assertEqual([desk.memory[f"cue/{n:03d}"] for n in (4, 7)], [empty, empty])
        self.assertEqual(desk.memory["cue/001"], [200, "Blue sends", 0, -1, 0, 0, 1, 0, 0])
        self.assertEqual((desk.memory["scene/007"][0], desk.memory["snippet/030"][0]),
                         ("Encore", "Song 30"))

    def test_nothing_to_replace_is_not_told(self):
        desk = self.desk()
        rc, out, _ = self.run_on(desk, "show-push", self.plan(**CLEAN), "--replace")
        self.assertEqual((rc, out), (0, PUSHED.format(dir=self.dir)))


class DryRunTest(DeskCase):
    def test_the_desk_is_only_read_and_only_where_the_show_goes(self):
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-push", self.plan(**CLEAN), "--dry-run")
        self.untouched(desk)
        self.assertEqual({args[0] for _, args in desk.received}, {ROOT[1:] + slot for slot in (
            "show", "scene/000", *(f"snippet/{n:03d}" for n in range(3)),
            *(f"cue/{n:03d}" for n in range(100)))})
        self.assertEqual((rc, out, err), (0, f"""\
dry run: nothing written. A push would
  keep the mix as it is in {self.dir}/pulls
  load base.scn and save scene 0 "House"
  load blue.scn and save snippets 0 "Blue sends", 1 "Blue strip"
  load red.scn and save snippet 2 "Red strips"
  name the show "Night" and write rows 1 to 4
  fire rows 1, 3, 2, 4 and read the desk after each
  put the mix back
the whole mix moves until it is put back, mutes and +48V too: keep the PA and the monitors off
""", ""))

    def test_it_stops_where_a_push_would(self):
        desk = self.desk(show="Tour")
        rc, out, _ = self.run_on(desk, "show-push", self.plan(**CLEAN), "--dry-run")
        self.untouched(desk)
        self.assertEqual((rc, out.splitlines()[:2]), (
            1, ["not pushed: the desk holds something else where this show goes", '  show "Tour"']))

    def test_with_replace_it_says_what_would_go(self):
        desk = self.desk(show="Tour")
        desk.hold("cue/010", "Song", 0, -1, 7)
        rc, out, _ = self.run_on(desk, "show-push", self.plan(**CLEAN), "--dry-run", "--replace")
        self.untouched(desk)
        self.assertEqual(rc, 0)
        self.assertEqual(out.splitlines()[:3], ['replaces  show "Tour"', 'empties   row 11 "Song"',
                                                "dry run: nothing written. A push would"])
        self.assertIn('  name the show "Night", write rows 1 to 4 and empty 1\n', out)


class WaitsTest(DeskCase):
    def test_the_desk_has_the_settle_time_after_each_row(self):
        desk, waits = self.desk(), []

        def waiting(seconds):
            waits.extend([seconds] * any(addr == "/-action/gocue" for addr, _ in desk.received))
            desk.received.clear()
        self.assertEqual(self.run_on(desk, "show-push", self.plan(**CLEAN), "--settle", "7.5", waiting=waiting)[0], 0)
        self.assertEqual(waits, [7.5] * 4)

    def test_a_load_waits_as_long_for_a_reply_as_the_rest(self):
        with mock.patch("x32scene.orchestrators.show_desk.load_scene", wraps=load_scene) as loads:
            self.assertEqual(self.run_on(self.desk(), "show-push", self.plan(**CLEAN), timeout="0.3")[0], 0)
        self.assertEqual([call.kwargs["timeout"] for call in loads.call_args_list], [0.3] * 4)

    def test_a_step_is_told_as_it_is_done(self):
        """Into a pipe or a file too: the warning is no use once the mix has moved."""
        raw = io.BytesIO()
        with contextlib.redirect_stdout(io.TextIOWrapper(raw, encoding="utf-8")):
            cmd_step(PutBack(3))
            self.assertEqual(raw.getvalue(), b"found     the mix is back as it was (3 lines)\n")

    def test_pulls_within_a_second_of_each_other_are_all_kept(self):
        taken = []
        for _ in range(4):
            taken.append(pull_path(self.dir, "blue"))
            taken[-1].touch()
        self.assertEqual((sorted(set(taken)), _newest_pull(self.dir, "blue")[1]), (taken, taken[-1]))

    def test_an_address_is_needed(self):
        rc, out, err = self.run_cli("show-push", self.plan(**CLEAN))
        self.assertEqual((rc, out, err), (1, "", "x32scene: no console IP: pass --ip or set X32SCENE_IP\n"))


class SourcesTest(DeskCase):
    def test_a_band_whose_rows_are_all_anothers_is_not_loaded(self):
        bands = {"blue": {"scene": "blue.scn", "recall": ["Blue strip", "Blue sends"]},
                 "twin": {"scene": "red.scn", "recall": ["Blue strip"]}}
        cues = [cue for cue in self.cues() if cue["from"] == "blue"]
        desk = self.desk()
        rc, out, err = self.run_on(desk, "show-push", self.plan(bands=bands, cues=cues, accept=["*"]))
        self.assertEqual((rc, err), (0, ""))
        self.assertNotIn("\ntwin ", out)
        self.assertEqual([args[0] for addr, args in desk.sent if addr == "/-action/gocue"], [0, 2, 1, 2])

    def test_a_long_band_name_keeps_its_space(self):
        bands = {"the-late-headliner": {"scene": "blue.scn", "recall": ["Blue strip"]}}
        cues = [cue | {"from": "the-late-headliner"} for cue in PLAN["cues"] if cue["name"] == "Blue strip"]
        rc, out, _ = self.run_on(self.desk(), "show-push", self.plan(bands=bands, cues=cues))
        self.assertEqual(rc, 0)
        self.assertIn('\nthe-late-headliner loaded (6 lines), saved as snippet 0 "Blue strip"\n', out)

    def test_a_bands_newest_pull_is_loaded(self):
        file = self.plan(**CLEAN)
        (self.dir / "pulls").mkdir()
        newer = blue()
        newer.get("/ch/09/eq/2").set_arg(2, "+7.50")
        self.sized(newer).save(str(self.dir / "pulls" / "blue 2026-01-02 030405.scn"))
        desk = self.desk(self.sized(base()))
        self.assertEqual(self.run_on(desk, "show-push", file)[0], 0)
        self.assertEqual(desk.held["snippet/001"].get("/ch/09/eq/2").args[2], "+7.50")


if __name__ == "__main__":
    unittest.main()
