"""Changes to a generated night (``tests/night_inputs.py``) in the words ``show-edit`` takes: lines
to copy, edit commands of every kind and band plans, aimed at strips the night has."""

import random
import re

from tests.night_bands import FIX
from tests.night_inputs import MAINS, STRIPS, Night, named

FAMILIES = ("ch", "auxin", "fxrtn", "bus", "mtx", "dca", *MAINS)


class Aim:
    """Strips to change, more often than not ones a cue of the night names."""

    def __init__(self, rnd: random.Random, night: Night):
        self.rnd = rnd
        there = {ln.path.replace("/dca/", "/dca/0") for ln in night.house.lines}
        self.there = [strip for strip in sorted(named({"strips": [*STRIPS, *MAINS]})) if any(
            path in there for path in (f"{strip}/mix", f"{strip}/eq", strip))]
        self.cued = sorted(set().union(*map(named, night.plan["cues"])).intersection(self.there))

    def strip(self, *families: str) -> str:
        return self.pick(families).replace("/dca/0", "/dca/")

    def pick(self, families: tuple[str, ...]) -> str:
        cued = [strip for strip in self.cued if strip.split("/")[1] in families or strip[1:] in families]
        if cued and self.rnd.random() < 0.7:
            return self.rnd.choice(cued)
        return self.rnd.choice([strip for strip in self.there if strip.split("/")[1] in families or strip[1:] in families]
                               or [f"/{families[0]}/01"])

    def channel(self) -> str:
        return str(int(self.strip("ch")[4:]))


def own_ways(rnd: random.Random, night: Night) -> Night:
    """``night``, its bands with what their desk has not: a patch, an effect, a setting, taps and
    icons of their own, one more group on a strip, and a send's switch or its level alone."""
    buses = rnd.sample(range(1, 17), 6)
    for band in night.bands.values():
        if rnd.random() < 0.7:
            patch = band.get("/config/userrout/in")
            a, b = rnd.sample(range(16), 2)
            was = patch.args[a]
            patch.set_arg(a, patch.args[b])
            patch.set_arg(b, rnd.choice((was, "54")))
        if rnd.random() < 0.7:
            mine, other = rnd.sample(range(1, 5), 2)
            for line in ("", "/par")[:rnd.randint(1, 2)]:
                band.get(f"/fx/{mine}{line}").set_fields(band.get(f"/fx/{other}{line}").padded_fields())
        band.get("/fx/1/par").set_arg(2, "50")
        for n in rnd.sample(range(1, 17), 4):
            output = band.get(f"/outputs/main/{n:02d}")
            output.set_arg(1, "PRE" if output.args[1] == "POST" else "POST")
        for ln in band.lines:
            if (m := re.fullmatch(r"/ch/\d\d/mix/(\d\d)", ln.path)) and int(m[1]) in buses:
                ln.set_arg(0, rnd.choice(("ON", "OFF")))
                if rnd.random() < 0.5:
                    ln.set_arg(1, "-6.0" if night.house.get(ln.path).args[1] == "-12.5" else "-12.5")
            elif re.fullmatch(r"/ch/\d\d/config", ln.path) and rnd.random() < 0.3:
                ln.set_arg(1, "74")
            elif ln.path.endswith("/grp") and rnd.random() < 0.3:
                i = rnd.randrange(len(ln.args))
                at = rnd.randrange(1, len(ln.args[i]))
                ln.set_arg(i, f"{ln.args[i][:at]}1{ln.args[i][at + 1:]}")
    return night


def some_edits(rnd: random.Random, aim: Aim) -> list[list[str]]:
    """One to four, or a user-in slot put on an input and a channel on that slot."""
    if rnd.random() < 0.2:
        source = f"aes50-b {rnd.randint(1, 48)}"
        return [["set-user-in", str(rnd.randint(1, 16)), source], ["set-input", aim.channel(), source]]
    return [an_edit(rnd, aim) for _ in range(rnd.randint(1, 4))]


def an_input(rnd: random.Random, channel: str) -> str:
    other = rnd.randint(1, 32)
    return rnd.choice((f"local {channel}", f"local {other}" if other % 2 else f"FX {1 + other // 2 % 4}L"))


def an_edit(rnd: random.Random, aim: Aim) -> list[str]:
    channel, on = aim.channel(), rnd.choice(("on", "off"))
    return rnd.choice([
        ["set-fader", aim.strip(*FAMILIES), rnd.choice(("-oo", "-6", "0", "-12.5"))],
        ["set-mute", aim.strip(*FAMILIES), on, *rnd.choice(([], ["--no-link"]))],
        ["set-eq", aim.strip("ch", "bus"), str(rnd.randint(1, 4)), "--gain", rnd.choice(("3", "-4.5", "0"))],
        ["set-comp", channel, "--thr", "-20", f"--{on}"],
        ["set-gate", channel, "--thr", "-40"],
        ["set-pan", channel, str(rnd.randint(-50, 50))],
        ["set-headamp", channel, "--gain", str(rnd.randint(0, 40))],
        ["set-input", channel, an_input(rnd, channel)],
        ["set-dca", channel, str(rnd.randint(1, 8)), on],
        ["set-send-tap", channel, str(rnd.randint(1, 16)), rnd.choice(("PRE", "POST"))],
        ["set-output", "main", str(rnd.randint(1, 16)), "--src", f"bus {rnd.randint(1, 16)}"],
        ["rename", aim.strip("ch", "bus", "dca"), rnd.choice(("Vox", "it's 2", "A B"))],
        ["set-lowcut", channel, "--freq", "120", f"--{on}"],
        ["set-assign", aim.strip("ch", "bus"), "--lr", on],
        ["set-mute-group", channel, str(rnd.randint(1, 6)), on],
        ["set-scribble", channel, "--colour", "RD"],
        ["set-preamp", channel, "--trim", "1.5"],
        ["set-user-in", str(rnd.randint(1, 32)), f"card {rnd.randint(1, 32)}"],
        ["set-record", str(rnd.randint(1, 32)), f"Output {rnd.randint(1, 16)}"],
        ["set-routing", "IN", f"9-16={rnd.choice(('AN9-16', 'UIN9-16', 'CARD9-16'))}"],
        ["set-fx", str(rnd.randint(1, 4)), "--type", "HALL"],
        ["set-fx", "1", "--set", "Decay=2.0"],
        ["apply-preset", channel, f"{FIX}/example.chn", "--scope", rnd.choice(("eq", "gate", "sends"))],
        ["apply-fx", str(rnd.randint(1, 4)), f"{FIX}/example.efx"],
        ["apply-routing", f"{FIX}/example.rou"],
    ])


def a_copy(rnd: random.Random, aim: Aim) -> list[str]:
    globs = [f"{aim.strip(*FAMILIES)}*", f"{aim.strip('ch')}/*", f"{aim.strip('ch')}/eq/?", "/headamp/00*",
             f"/ch/*/mix/{rnd.randint(1, 16):02d}", "/config/*link", "/outputs/main/*", "/fx/1*",
             "/config/routing/*", "*", "/fx/?/par", "/ch/*/config", "/ch/*/grp"]
    buses = [f"--bus={bus}" for bus in rnd.sample(range(1, 17), rnd.choice((0, 0, 1, 2)))]
    return buses + [f"--path={glob}" for glob in rnd.sample(globs, rnd.randint(not buses, 2))]


def a_band_plan(rnd: random.Random, aim: Aim) -> dict:
    strips = [aim.channel(), str(rnd.randint(1, 32)), int(aim.channel())]
    plan = {
        "channels": {strips[0]: {"name": "Pad", "gain_db": 12.5, "eq": {"2": {"gain": 1.5}}},
                     strips[1]: {"fader": -8.0, "mute": True}},
        "iem_sends": [{"strip": strips[2], "bus": rnd.randint(1, 16), "level": -14.0,
                       **rnd.choice(({}, {"on": True}, {"on": False}))}],
        "iem_copy": [dict(zip(("src", "dst"), rnd.sample(range(1, 17), 2), strict=True))],
        "dca": {str(rnd.randint(1, 8)): rnd.sample(range(1, 33), 3)},
        "outputs": {str(rnd.randint(1, 16)): rnd.randint(1, 16)},
        "fx": {"4": {"type": "HALL"}},
        "record": {str(rnd.randint(1, 32)): "Output 9"},
    }
    return {key: plan[key] for key in rnd.sample(list(plan), rnd.randint(1, 3))}
