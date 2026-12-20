"""The generated calls of ``setter_inputs`` for the look of a strip: EQ on/off, scribble
colour and icon, preamp trim and polarity."""

from tests.setter_inputs import INF, LINK_READS, MIXERS, NAN, Call, pair, partner, setter
from x32scene.services import channelfx, preamp, transforms
from x32scene.tables import COLOUR_NAMES, SCRIBBLE_COLOURS

MAINS = ["/main/st", "/main/m"]


def _strip(a, fams, extra, without):
    """A strip of ``fams`` or ``extra``, or now and then one with no such line."""
    r = a.rnd.random()
    if extra and r < 0.12:
        return a.rnd.choice(extra)
    if r > 0.92:
        a.valid = False
        return a.rnd.choice(without)
    return a.strip(fams)


def _cased(a, words):
    return "".join(c.upper() if a.rnd.random() < 0.5 else c.lower() for c in a.rnd.choice(words))


@setter
def set_eq_on(a):
    strip = _strip(a, {**MIXERS, "/mtx": 6}, MAINS, ["/dca/2", "/xyz/01"])
    on, linked = a((True, False), ("ON", 1, None)), a.linked()
    return Call(lambda sc: channelfx.set_eq_on(sc, strip, on, linked=linked),
                pair(strip) + "/eq", LINK_READS, note=f"{strip} {on!r} {linked}",
                aim=(partner(strip) + "/eq", ("drop", "cut"), 1))


@setter
def set_scribble(a):
    strip = _strip(a, {**MIXERS, "/mtx": 6}, [*MAINS, "/dca/1", "/dca/8"], ["/xyz/01", "/ch/40"])
    kw = a.some(colour=lambda: a(lambda: _cased(a, [*SCRIBBLE_COLOURS, *COLOUR_NAMES]),
                                 ("MGii", "pink", "", 'Y"E', 3)),
                icon=lambda: a(lambda: a.rnd.choice([1, 74, a.rnd.randint(2, 73)]),
                               (0, 75, True, "3", 2.0)))
    kw["linked"] = a.linked()
    return Call(lambda sc: transforms.set_scribble(sc, strip, **kw), pair(strip) + "/config",
                LINK_READS, note=f"{strip} {kw}",
                aim=(partner(strip) + "/config", ("drop", "cut"), 1))


@setter
def set_preamp(a):
    strip = _strip(a, {"/ch": 32, "/auxin": 8}, [], ["/fxrtn/02", "/bus/01", "/main/st", "/dca/2"])
    kw = a.some(trim=lambda: a(lambda: a.rnd.choice([-18, 18, 0, -0.0, a.rnd.randint(-36, 36) / 2]),
                               (0.25, -0.75, 18.5, -18.5, NAN, INF, True, "3")),
                invert=lambda: a((True, False), ("ON", 1)))
    kw["linked"] = a.linked()
    return Call(lambda sc: preamp.set_preamp(sc, strip, **kw), pair(strip) + "/preamp",
                LINK_READS, note=f"{strip} {kw}",
                aim=(partner(strip) + "/preamp", ("drop", "cut"), 1))
