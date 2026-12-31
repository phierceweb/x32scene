"""`load` and a value the desk keeps on its own step: held and listed, never stuck."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from tests.load_desk import BASE, GAIN_UP, Desk, edited
from x32scene.cli import main
from x32scene.model import Scene
from x32scene.services import osc as O
from x32scene.services.load import load_scene, plan_load
from x32scene.services.load_keep import Keep

EQ = "/ch/01/eq/1"
TYPED = f"{EQ} PEQ 200.0 +0.00 2.7"
STEPPED = f"{EQ} PEQ 202.3 +0.00 2.6"
HOLD = "/ch/01/dyn ON COMP PEAK LOG -20.0 3.0 1 2.00 10 {} 101 POST 0 100 OFF"


def triples(changes) -> list[tuple]:
    return [(c.path, c.before, c.after) for c in changes]


class RoundedTest(unittest.TestCase):
    def load(self, desk: Desk, text: str, **kw):
        return load_scene(Scene.parse(text), "127.0.0.1", port=desk.port, timeout=0.2,
                          sleep=lambda s: None, **kw)

    def test_a_value_kept_as_its_nearest_step_is_held_after_one_pass(self):
        with Desk(snap={EQ: STEPPED}) as desk:
            r = self.load(desk, edited(ch_01_eq_1=TYPED, headamp_000=GAIN_UP))
        self.assertEqual((r.passes, r.ok, r.stuck), ([[EQ, "/headamp/000"]], True, []))
        self.assertEqual(triples(r.rounded), [(EQ, TYPED, STEPPED)])

    def test_a_desk_already_on_the_step_gets_no_write(self):
        with Desk(edited(ch_01_eq_1=STEPPED)) as desk:
            r = self.load(desk, edited(ch_01_eq_1=TYPED))
            plan = plan_load(Scene.parse(edited(ch_01_eq_1=TYPED)), "127.0.0.1", port=desk.port,
                             timeout=0.2)
        self.assertEqual((r.passes, r.ok, desk.writes, plan.writes), ([], True, [], []))
        self.assertEqual(triples(r.rounded), [(EQ, TYPED, STEPPED)])

    def test_a_compressor_hold_is_held_on_its_step(self):
        with Desk(BASE + HOLD.format("10.0") + "\n", snap={"/ch/01/dyn": HOLD.format("50.2")}) as desk:
            r = self.load(desk, BASE + HOLD.format("50.0") + "\n")
        self.assertEqual((len(r.passes), r.ok), (1, True))
        self.assertEqual(triples(r.rounded), [("/ch/01/dyn", HOLD.format("50.0"), HOLD.format("50.2"))])

    def test_a_file_held_to_the_token_lists_nothing(self):
        with Desk() as desk:
            r = self.load(desk, edited(headamp_000=GAIN_UP))
        self.assertEqual((r.ok, r.rounded), (True, []))

    def test_what_is_not_the_nearest_step_is_stuck(self):
        for why, held in (("a step further", f"{EQ} PEQ 209.4 +0.00 2.7"),
                          ("no step", f"{EQ} PEQ 201.0 +0.00 2.7"),
                          ("one field on its step, the type refused", f"{EQ} VEQ 202.3 +0.00 2.6"),
                          ("a field lost", f"{EQ} PEQ 202.3 +0.00")):
            with self.subTest(why), Desk(snap={EQ: held}) as desk:
                r = self.load(desk, edited(ch_01_eq_1=TYPED), passes=2)
                self.assertEqual((len(r.passes), r.ok, r.rounded), (2, False, []))
                self.assertEqual(triples(r.stuck), [(EQ, TYPED, held)])

    def test_a_number_x32scene_has_no_steps_for_is_stuck(self):
        typed, held = "/fx/1/par 0.61 0.5 0.5 0.5", "/fx/1/par 0.6 0.5 0.5 0.5"
        with Desk(snap={"/fx/1/par": held}) as desk:
            r = self.load(desk, edited(fx_1_par=typed), passes=1)
        self.assertEqual((triples(r.stuck), r.rounded), ([("/fx/1/par", typed, held)], []))

    def test_a_fader_a_send_and_an_odd_pan_are_held_on_their_steps(self):
        mix, send = "/ch/01/mix ON {} ON {} OFF -oo", "/ch/01/mix/01 ON {} {} PRE 0"
        for pan, sent in (("+32", "-6"), ("+34", "-8")):
            snap = {"/ch/01/mix": mix.format("-32.9", pan), "/ch/01/mix/01": send.format("-9.0", sent)}
            with self.subTest(pan=pan), Desk(snap=snap) as desk:
                r = self.load(desk, edited(ch_01_mix=mix.format("-33.0", "+33"), ch_01_mix_01=send.format("-9.1", "-7")))
                self.assertEqual((len(r.passes), r.ok, r.stuck, len(r.rounded)), (1, True, [], 2))

    def keeping(self, desk_eq: str, **kw):
        """A load of the head amp that keeps the EQ, on a desk holding ``desk_eq``."""
        links = ("/config/chlink " + " ".join(["OFF"] * 16) + "\n/config/buslink "
                 + " ".join(["OFF"] * 8) + "\n/config/auxlink OFF OFF OFF OFF\n"
                 "/config/fxlink OFF OFF OFF OFF\n/config/mtxlink OFF OFF OFF\n"
                 "/config/linkcfg ON ON ON ON\n")
        with Desk(edited(ch_01_eq_1=desk_eq) + links, **kw) as desk:
            return self.load(desk, edited(ch_01_eq_1=TYPED, headamp_000=GAIN_UP) + links,
                             keep=Keep(buses=[], globs=["/ch/01/eq/*"]))

    def test_a_kept_line_is_never_listed_as_rounded(self):
        r = self.keeping(STEPPED)
        self.assertEqual((r.ok, r.rounded, r.moved), (True, [], []))

    def test_a_kept_line_that_moved_to_the_nearest_step_still_moved(self):
        was, now = f"{EQ} PEQ 200.0 +0.00 2.0", f"{EQ} PEQ 202.3 +0.00 2.0"
        r = self.keeping(was, effects={"/headamp/000": {EQ: now}})
        self.assertEqual((r.ok, triples(r.moved)), (False, [(EQ, was, now)]))

    def run_cli(self, desk: Desk, text: str, *argv):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.scn")
            with open(path, "w") as fh:
                fh.write(text)
            with desk, mock.patch.object(O, "X32_PORT", desk.port), \
                 mock.patch("x32scene.services.load.time.sleep", lambda s: None), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                rc = main(["load", path, "--ip", "127.0.0.1", "--timeout", "0.2", *argv])
        return rc, out.getvalue()

    def test_the_command_names_both_values_and_exits_0(self):
        rc, out = self.run_cli(Desk(snap={EQ: STEPPED}), edited(ch_01_eq_1=TYPED))
        self.assertEqual(rc, 0)
        self.assertIn("the desk holds a.scn: 1 line(s) written in 1 pass(es)", out)
        self.assertIn("1 line(s) the desk keeps on its own steps, the file's value -> the desk's:", out)
        self.assertIn("freq 200.0 -> 202.3, q 2.7 -> 2.6", out)
        self.assertNotIn("another value", out)

    def test_json_lists_the_rounded_fields(self):
        rc, out = self.run_cli(Desk(snap={EQ: STEPPED}), edited(ch_01_eq_1=TYPED), "--json")
        doc = json.loads(out)
        self.assertEqual((rc, doc["ok"], doc["stuck"]), (0, True, []))
        [got] = doc["rounded"]
        self.assertEqual((got["path"], got["before"], got["after"]), (EQ, TYPED, STEPPED))
        self.assertEqual(got["fields"], [{"name": "freq", "before": "200.0", "after": "202.3"},
                                         {"name": "q", "before": "2.7", "after": "2.6"}])


if __name__ == "__main__":
    unittest.main()
