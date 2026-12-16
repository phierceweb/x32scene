"""A refused library edit leaves the scene as it was: the dump is the input, and every line's
``args`` is what its ``raw`` splits into. Most cases are refused on a value or a line that comes
after one the setter could already have written."""

import contextlib
import io
import os
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main
from x32scene.model import Line
from x32scene.services import (
    buslink, channelfx, fx, iem, presets, routing_edit, stagebox, transforms, transplant,
)

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIX, name), encoding="utf-8", newline="") as fh:
        return fh.read()


TEXT = _read("example.scn")   # channels 11/12 are linked, with every link preference ON


def _with(text, lines):
    """``text`` with each ``{path: new line, or None to drop it}`` in place."""
    out = []
    for raw in text.split("\n"):
        path = raw.split(" ")[0]
        new = lines[path] if path and path in lines else raw
        out += [] if new is None else [new]
    return "\n".join(out)


class RefusedEditTest(unittest.TestCase):
    def refused(self, edit, message, lines=None, text=TEXT):
        text = _with(text, lines or {})
        sc = Scene.parse(text)
        with self.subTest(message=message):
            with self.assertRaisesRegex((ValueError, KeyError, IndexError), message):
                edit(sc)
            self.assertEqual(sc.dump(), text)
            self.assertEqual([ln.path for ln in sc.lines
                              if ln.args != Line.parse(ln.raw).args], [])

    def test_set_headamp_index(self):
        self.refused(lambda sc: transforms.set_headamp_index(sc, 4, 30.0, True),
                     "/headamp/004 has 1", {"/headamp/004": "/headamp/004 +12.0"})

    def test_set_fader(self):
        for line in (None, "/ch/12/mix ON"):
            self.refused(lambda sc: transforms.set_fader(sc, 11, -7.5), "/ch/12",
                         {"/ch/12/mix": line})

    def test_set_mute(self):
        for line in (None, "/ch/12/mix"):
            self.refused(lambda sc: transforms.set_mute(sc, 11), "/ch/12", {"/ch/12/mix": line})

    def test_port_output_routing(self):
        src = Scene.parse(_with(TEXT, {"/outputs/main/01": "/outputs/main/01 9 PRE ON",
                                       "/outputs/main/03": '/outputs/main/03 9 P"RE ON'}))
        self.refused(lambda sc: transforms.port_output_routing(src, sc), 'P"RE')

    def test_set_eq_band(self):
        self.refused(lambda sc: channelfx.set_eq_band(sc, 11, 1, type="PEQ", freq=300, q=99),
                     "q 99 out of range")
        for line in (None, "/ch/12/eq/1 PEQ 164.4"):
            self.refused(lambda sc: channelfx.set_eq_band(sc, 11, 1, gain=4), "/ch/12/eq/1",
                         {"/ch/12/eq/1": line})

    def test_set_lowcut(self):
        self.refused(lambda sc: channelfx.set_lowcut(sc, 11, on=False, slope=24, freq=9),
                     "lowcut freq 9 out of range")
        for line in (None, "/ch/12/preamp +0.0 OFF"):
            self.refused(lambda sc: channelfx.set_lowcut(sc, 11, freq=90), "/ch/12",
                         {"/ch/12/preamp": line})

    def test_set_iem_send(self):
        self.refused(lambda sc: iem.set_iem_send(sc, 20, 1, on=False, level_db=11), "got 11",
                     {"/ch/20/mix/01": "/ch/20/mix/01 ON -14.0 +0 PRE 0"})
        self.refused(lambda sc: iem.set_iem_send(sc, 20, 1, on=False, level_db=-3),
                     "/ch/20/mix/01 has 1", {"/ch/20/mix/01": "/ch/20/mix/01 ON"})

    def test_set_send_tap(self):
        self.refused(lambda sc: iem.set_send_tap(sc, 11, 1, "POST"), "/ch/12/mix/01",
                     {"/ch/12/mix/01": '/ch/12/mix/01 ON -5.0 +0 "X"0'})

    def test_copy_iem_mix(self):
        self.refused(lambda sc: iem.copy_iem_mix(sc, 3, 13, stereo=False), "/fxrtn/08/mix/03",
                     {"/ch/01/mix/03": "/ch/01/mix/03 ON -1.5 +0 PRE 0",
                      "/fxrtn/08/mix/03": "/fxrtn/08/mix/03 ON"})

    def test_set_fx_params(self):
        self.refused(lambda sc: fx.set_fx_params(sc, 1, {"PreDelay": 77, "LoCut": 41}),
                     "/fx/1/par carries 2", {"/fx/1": "/fx/1 PLAT", "/fx/1/par": "/fx/1/par 18 1.62"})

    def test_apply_fx(self):
        efx = _read("example.efx")
        for damage, message in (({"par": 'par 18 a"b'}, 'a"b'), ({"source": "source NOPE"}, "NOPE"),
                                ({"par": 'par 18 "open'}, '"open')):
            self.refused(lambda sc, t=_with(efx, damage): fx.apply_fx(sc, 2, t, source=True),
                         message, {"/fx/2": "/fx/2 HALL"})

    def test_set_routing(self):
        self.refused(lambda sc: routing_edit.set_routing(sc, "IN", {"1-8": "B1-8", "9-16": "BAD"}),
                     "IN/9-16 takes one of")
        self.refused(lambda sc: routing_edit.set_routing(sc, "IN", {"1-8": "B1-8", "9-16": "B1-8"}),
                     "/config/routing/IN has 1", {"/config/routing/IN": "/config/routing/IN UIN1-8"})

    def test_set_input(self):
        slots = next(ln for ln in TEXT.split("\n") if ln.startswith("/config/userrout/in ")).split(" ")
        slots[7] = "x"
        self.refused(lambda sc: routing_edit.set_input(sc, 20, 7), "userrout/in slot 7 holds 'x'",
                     {"/config/userrout/in": " ".join(slots)})

    def test_set_output(self):
        self.refused(lambda sc: routing_edit.set_output(sc, "main", 1, src=5, pos="BAD"),
                     "tap point must be one of")
        self.refused(lambda sc: routing_edit.set_output(sc, "rec", 1, src=5, invert=True),
                     "rec outputs carry no polarity")

    def test_apply_routing(self):
        rou = _with(_read("example.rou"), {
            "/config/routing/IN": "/config/routing/IN B1-8 UIN9-16 A1-8 UIN25-32 AUX1-4"})
        bad = _with(rou, {"/config/routing/CARD": "/config/routing/CARD UOUT1-8 BAD"})
        self.refused(lambda sc: routing_edit.apply_routing(sc, bad), "CARD/9-16: 'BAD'")
        self.refused(lambda sc: routing_edit.apply_routing(sc, rou),
                     "scene has no /config/routing/CARD", {"/config/routing/CARD": None})

    def test_move_to_stagebox(self):
        self.refused(lambda sc: stagebox.move_to_stagebox(sc, [(1, 13), (2, 14)], port="A"),
                     'O"N', {"/headamp/001": '/headamp/001 +3.0 O"N'})

    def test_apply_preset(self):
        chn = _with(_read("example.chn"), {"/config": '/config "Snare" 2 YEi 1'})
        for damage, message in (({"/eq/2": '/eq/2 PEQ 2"6 -9.00 3.9'}, "preset line '/eq/2'"),
                                ({"/config": '/config "Snare" 2'}, "preset /config has 2")):
            self.refused(lambda sc, t=_with(chn, damage): presets.apply_preset(sc, 20, t), message)

    def test_apply_preset_after_its_head_amp(self):
        chn = _with(_read("example.chn"), {"/headamp/000": None, "/eq/2": '/eq/2 PEQ 2"6 -9.00 3.9'})
        self.refused(lambda sc: presets.apply_preset(sc, 20, "/headamp/000 +31.0 ON\n" + chn),
                     "preset line '/eq/2'")

    def test_apply_preset_after_a_mirrored_send(self):
        self.refused(lambda sc: presets.apply_preset(sc, 11, _read("example.chn"), ["sends"]),
                     "/ch/12/mix/03", {"/ch/12/mix/03": '/ch/12/mix/03 ON -5.0 +0 "X"0'})

    def test_set_bus_link(self):
        self.refused(lambda sc: buslink.set_bus_link(sc, 13, True), "/bus/14/config", {
            "/bus/13/config": '/bus/13/config "B" "1"YE', "/bus/14/config": '/bus/14/config "B" 2 RD'})

    def test_transplant(self):
        src = Scene.parse(_with(TEXT, {f"/ch/{n}/mix": f"/ch/{n}/mix OFF -9.0 ON +0 OFF -oo"
                                       for n in ("03", "04")}))
        self.refused(lambda sc: transplant.transplant(src, sc, globs=["/ch/03/mix", "/headamp/*"]),
                     "/headamp/100: not in destination", {"/headamp/100": None})
        self.refused(lambda sc: transplant.transplant(
            src, sc, globs=["/ch/03/mix"], channels=[4, 5]), "target has 2",
            {"/ch/05/config": '/ch/05/config "E" 5'})


class StrayQuoteCommandTest(unittest.TestCase):
    """A copied value with a stray quote stops the command with nothing written."""

    def refused(self, token, *argv, scene=None, efx=None, rou=None, code=1):
        with tempfile.TemporaryDirectory() as d:
            files = {"q.scn": _with(TEXT, scene or {}), "q.efx": _with(_read("example.efx"), efx or {}),
                     "q.rou": _with(_read("example.rou"), rou or {}),
                     "plan.json": '{"fx": {"2": {"preset": "q.efx"}}}'}
            for name, text in files.items():
                with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            out, err = os.path.join(d, "out.scn"), io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = main([os.path.join(d, a) if a in files else a for a in argv] + ["-o", out])
            self.assertEqual(rc, code)
            self.assertIn(repr(token), err.getvalue())
            self.assertFalse(os.path.exists(out))

    def test_apply_fx(self):
        self.refused('a"b', "apply-fx", "q.scn", "2", "q.efx", efx={"par": 'par 18 a"b'})

    def test_apply_routing(self):
        self.refused('a"b', "apply-routing", "q.scn", "q.rou", rou={
            "/config/routing/CARD": '/config/routing/CARD UOUT1-8 UOUT9-16 UOUT17-24 UOUT33-40 a"b'})

    def test_band_setup(self):
        self.refused('a"b', "band-setup", "q.scn", "plan.json", efx={"par": 'par 18 a"b'}, code=2)

    def test_port_iem(self):
        self.refused('P"RE', "port-iem", "q.scn", os.path.join(FIX, "example.scn"),
                     scene={"/outputs/main/03": '/outputs/main/03 9 P"RE ON'})

    def test_move_inputs(self):
        self.refused('O"N', "move-inputs", "q.scn", "1:13", "2:14", "--to", "A",
                     scene={"/headamp/001": '/headamp/001 +3.0 O"N'})


class LaterReadTest(unittest.TestCase):
    def test_a_presets_head_amp_follows_the_config_line_the_same_apply_wrote(self):
        chn = _with(_read("example.chn"), {"/config": '/config "Snare" 2 YEi 9',
                                           "/headamp/000": "/headamp/000 +31.0 ON"})
        sc = Scene.parse(_with(TEXT, {"/ch/20/config": "/ch/20/config"}))
        presets.apply_preset(sc, 20, chn)
        self.assertEqual(sc.get("/ch/20/config").args, ['"Snare"', "2", "YEi", "9"])
        self.assertEqual(sc.get("/headamp/008").args, ["+31.0", "ON"])


if __name__ == "__main__":
    unittest.main()
