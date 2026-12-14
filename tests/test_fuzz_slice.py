"""A slice of the offline fuzz pass: each damaged line that has reached a raw Python message,
run through the commands that read it. No exception may leave main(), no raw message may
reach stderr, and a run that fails leaves no output behind."""

import contextlib
import io
import os
import re
import tempfile
import unittest

from x32scene import Scene
from x32scene.cli import main

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures")
EXAMPLE = os.path.join(FIX, "example.scn")
PLAN = os.path.join(ROOT, "config", "example-plan.json")
PREFLIGHT = os.path.join(ROOT, "config", "example-preflight.json")
STAGE = os.path.join(ROOT, "config", "example-stage.json")
BAD = ("²", "x", "-1")
RAW_MESSAGE = re.compile(r"invalid literal for int\(\)|could not convert string to float"
                         r"|list (assignment )?index out of range|has no attribute"
                         r"|not subscriptable|NoneType")
_OUTPUT_FLAGS = ("-o", "--regenerate", "--snippet")


def damaged(text: str, path: str, field: int, token: str | None) -> str:
    """``text`` with field ``field`` (1-based) of its first ``path`` line set to ``token``;
    ``None`` cuts the line to the fields before it."""
    lines = text.split("\n")
    for i, raw in enumerate(lines):
        ln = Scene.parse(raw + "\n").lines[0] if raw else None
        if ln is not None and ln.path == path:
            args = list(ln.args)
            args[field - 1:] = [] if token is None else [token, *args[field:]]
            lines[i] = " ".join([path, *args])
            return "\n".join(lines)
    raise AssertionError(f"no {path} line")


def _read(name: str) -> str:
    with open(os.path.join(FIX, name), encoding="utf-8") as fh:
        return fh.read()


class FuzzSliceTest(unittest.TestCase):
    def _sweep(self, fixture: str, damages, commands) -> None:
        """Each damage of ``fixture`` (path, field, token) under each command ``commands(v, t)``
        builds; one failure line per broken rule, all reported together."""
        text, ext = _read(fixture), os.path.splitext(fixture)[1]
        failures = []
        with tempfile.TemporaryDirectory() as t:
            v = os.path.join(t, "v" + ext)
            for path, field, token in damages:
                with open(v, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(damaged(text, path, field, token))
                for argv in commands(v, t):
                    failures += self._run(argv, f"{path} field {field} = {token!r}")
        self.assertEqual(failures, [], "\n" + "\n".join(failures))

    def _run(self, argv: list[str], what: str) -> list[str]:
        outs = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a in _OUTPUT_FLAGS
                and not (a == "--snippet" and argv[0] != "band-setup")]
        for p in outs:
            if os.path.exists(p):
                os.remove(p)
        err = io.StringIO()
        cmd = " ".join(os.path.basename(a) for a in argv)
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = main(argv)
        except BaseException as e:  # noqa: BLE001 - escaping main() is the failure under test
            return [f"{what} | {cmd} | {type(e).__name__} escaped main(): {e}"]
        bad = []
        if rc not in (0, 1, 2):
            bad.append(f"{what} | {cmd} | exit {rc!r}")
        if RAW_MESSAGE.search(err.getvalue()):
            bad.append(f"{what} | {cmd} | {err.getvalue().strip()}")
        bad += [f"{what} | {cmd} | exit {rc} left {os.path.basename(p)}"
                for p in outs if rc != 0 and os.path.exists(p)]
        return bad

    def test_input_and_card_routing_blocks(self):
        damages = [(f"/config/routing/{key}", f, tok) for key in ("AES50A", "AES50B", "CARD")
                   for f in (1, 2) for tok in BAD]
        self._sweep("example.scn", damages, lambda v, t: [
            ["explain", v], ["ports", v, "--bank", "all"], ["report", v],
            ["preflight", v, "--config", PREFLIGHT],
            ["preflight", v, "--regenerate", os.path.join(t, "r.json"), "--force"],
            ["record-map", v], ["set-record", v, "9", "Local input 5", "-o",
                                os.path.join(t, "o.scn"), "--force"]])

    def test_output_sources(self):
        damages = [(f"/outputs/{bank}/01", 1, tok) for bank in ("main", "aux", "p16", "aes", "rec")
                   for tok in BAD]
        self._sweep("example.scn", damages, lambda v, t: [
            ["diff", EXAMPLE, v, "--by-strip"], ["diff", v, EXAMPLE, "--json"], ["explain", v],
            ["ports", v, "--bank", "all"], ["preflight", v, "--config", PREFLIGHT],
            *([cmd, v, *a, "-o", os.path.join(t, "o.scn"), "--force"] for cmd, *a in (
                ("swap-strips", "1", "3"), ("move-strip", "1", "--to", "5"),
                ("reorder-strips", "1:3", "3:1"), ("set-bus-link", "1", "off")))])

    def test_oscillator_destination_and_gate_key_source(self):
        osc = [("/config/osc", 6, tok) for tok in BAD]
        self._sweep("example.scn", osc, lambda v, t: [
            ["console", v], ["console", v, "--json"], ["report", v]])
        gate = [("/ch/01/gate", 8, tok) for tok in BAD]
        self._sweep("example.scn", gate, lambda v, t: [
            [cmd, v, *a, "-o", os.path.join(t, "o.scn"), "--force"] for cmd, *a in (
                ("swap-strips", "1", "3"), ("move-strip", "1", "--to", "5"),
                ("reorder-strips", "1:3", "3:1"))])

    def test_send_levels_and_head_amp_gain(self):
        sends = [(f"{strip}/mix/01", 2, tok) for strip in ("/ch/01", "/auxin/01") for tok in BAD]
        self._sweep("example.scn", sends, lambda v, t: [["iem", v, "1"], ["iem", v, "1", "--json"]])
        gain = [("/headamp/000", 1, tok) for tok in BAD]
        self._sweep("example.scn", gain, lambda v, t: [
            ["preflight", v, "--config", PREFLIGHT],
            ["preflight", v, "--config", PREFLIGHT, "--json", "--stage", STAGE,
             "--console", "X32RACK"]])

    def test_dca_line_cut_short(self):
        damages = [("/dca/1", 2, None), ("/dca/1", 1, None)]
        self._sweep("example.scn", damages, lambda v, t: [
            ["snippet", EXAMPLE, v, "-o", os.path.join(t, "d.snp"), "--force"],
            ["snippet", v, "-o", os.path.join(t, "f.snp"), "--filter", "strip", "--strips",
             "ch1-2,bus1-2,auxin,fxrtn,mtx,dca,main/st,main/m", "--force"],
            ["snippet", v, "-o", os.path.join(t, "l.snp"), "--like",
             os.path.join(FIX, "example.snp"), "--force"]])

    def test_fx_send_source(self):
        damages = [("/fx/1/source", 1, "MIX" + tok) for tok in BAD]
        self._sweep("example.scn", damages, lambda v, t: [
            ["buses", v], ["buses", v, "--json"], ["report", v], ["explain", v],
            ["explain", v, "--json"]])

    def test_user_control_codes(self):
        damages = [(f"/config/userctrl/A/{kind}", 1, fmt.format(tok)) for tok in BAD
                   for kind, fmt in (("enc", '"F{}1"'), ("enc", '"X{}01"'), ("enc", '"MC{}1127"'),
                                     ("enc", '"MC01{}27"'), ("btn", '"O{}0"'), ("btn", '"S01{}5"'))]
        self._sweep("example.scn", damages, lambda v, t: [
            ["console", v], ["console", v, "--json"], ["report", v], ["explain", v]])

    def test_band_setup_plan_step(self):
        damages = [(path, 1, tok) for path in ("/ch/01/grp", "/config/routing/CARD",
                                               "/outputs/p16/01") for tok in BAD]
        self._sweep("example.scn", damages, lambda v, t: [
            ["band-setup", v, PLAN, "-o", os.path.join(t, "o.scn"), "--force",
             "--snippet", os.path.join(t, "bs.snp")]])

    def test_show_cue_fields(self):
        damages = [("cue/000", f, tok) for f in (1, 4, 5, 6) for tok in BAD]
        self._sweep("example.shw", damages, lambda v, t: [
            ["show", v], ["show", v, "--json"], ["show", v, "--check"]])

    def test_preset_headers(self):
        for fixture in ("example.efx", "example.rou"):
            self._sweep(fixture, [("#4.0#", 1, tok) for tok in BAD], lambda v, t: [
                ["header", v], ["header", v, "--json"]])

    def test_effect_preset_with_no_type(self):
        self._sweep("example.efx", [("type", 1, None)], lambda v, t: [
            ["apply-fx", EXAMPLE, "1", v, "-o", os.path.join(t, "o.scn"), "--force"],
            ["apply-fx", EXAMPLE, "5", v, "--source", "-o", os.path.join(t, "o.scn"),
             "--force"]])


if __name__ == "__main__":
    unittest.main()
