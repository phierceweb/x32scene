"""Generated calls of every public setter, over the fixture with its links shuffled and the
lines a call reads or writes damaged. Each maker returns the call, the paths it may write (a
regex), what else it reads, and whether every argument is in range and of the right type."""

import functools
import os
import re
from dataclasses import dataclass

from tests.edit_inputs import BASE, LINKS
from x32scene.model import Line, Scene
from x32scene.services import channelfx, groups, iem, routing_userpatch, transforms

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
BAD_TOKENS = ('a"b', '"X"0', "x", "", "%01", "%2", "٣", "-1", "ON", "1e9", '""', "UOUT9", "99")
NAN, INF = float("nan"), float("inf")


def _read(name):
    with open(os.path.join(FIX, name), encoding="utf-8", newline="") as fh:
        return fh.read().split("\n")


ALT, CHN, EFX, ROU = (_read(f"example{n}") for n in ("-alt.scn", ".chn", ".efx", ".rou"))


@dataclass
class Call:
    edit: object
    writes: str
    reads: str = "$^"
    valid: bool = True         # every argument good: an undamaged scene must take it
    typed: bool = True         # False when an argument is of a type the setter does not take
    sure: bool = True          # False when the scene's own state can refuse good arguments
    aim: tuple = ()            # (paths, damage, how many): a refusal past the call's first write
    note: str = ""


class Args:
    """Draws argument values, remembering whether any was a bad one."""

    def __init__(self, rnd):
        self.rnd, self.valid, self.typed = rnd, True, True

    def __call__(self, good, bad=(), wrong=(), p=0.88):
        r = self.rnd.random()
        if wrong and r > 0.98:
            self.valid = self.typed = False
            return self.rnd.choice(wrong)
        if bad and r > p:
            self.valid = False
            return self.rnd.choice(bad)
        return good() if callable(good) else self.rnd.choice(good)

    def num(self, lo, hi, places=1):
        return self(lambda: self.rnd.choice([lo, hi, round(self.rnd.uniform(lo, hi), places)]),
                    [lo - 1, hi + 1, NAN, INF, -INF], ["x", [1]])

    def some(self, **makers):
        """A subset of the keyword arguments, at least one."""
        keys = [k for k in makers if self.rnd.random() < 0.6] or [self.rnd.choice(list(makers))]
        return {k: makers[k]() for k in keys}

    def strip(self, fams, bad=("/xyz/01", "/ch/40", 0, 33)):
        def one():
            fam, n = self.rnd.choice([(f, n) for f, count in fams.items() for n in range(count)])
            return f"{fam}/{n + 1:02d}" if fam != "/ch" or self.rnd.random() < 0.5 else n + 1
        return self(one, bad)

    def linked(self):
        return self.rnd.choice([None, None, True, False])


def pair(strip):
    """A regex for a strip's path and its neighbour's in the stereo pair."""
    path = f"/ch/{strip:02d}" if isinstance(strip, int) else strip
    fam, _, n = path.rpartition("/")
    if not n.isdigit() or fam == "/dca":
        return re.escape(path)
    return f"{re.escape(fam)}/(?:{int(n):02d}|{int(n) + (1 if int(n) % 2 else -1):02d})"


@functools.lru_cache(maxsize=4000)
def _where(pattern):
    rx = re.compile(pattern)
    return [i for i, ln in enumerate(BASE) if ln[:1] in "/#" and ln and rx.fullmatch(ln.split(" ")[0])]


DAMAGE = ("drop", "cut", "cut", "token", "token", "open", "glue", "more", "space", "twice")


def _damage_line(rnd, raw, kinds=DAMAGE):
    """The lines standing in for ``raw``: none, one cut, lengthened or misspelt, or two."""
    path, *toks = raw.split()
    how = rnd.choice(kinds)
    if how == "drop":
        return []
    if how == "cut":
        toks = toks[:rnd.randrange(rnd.choice((len(toks), min(len(toks), 12))) + 1)]
    elif how == "glue" and len(toks) > 1:
        i = rnd.randrange(min(len(toks), 12) - 1)
        toks[i:i + 2] = [f'"Q"{toks[i + 1]}']    # a quoted value with no space after it
    elif how == "token" and toks:
        toks[rnd.randrange(len(toks))] = rnd.choice(BAD_TOKENS)
    elif how == "quote" and toks:
        toks[rnd.randrange(len(toks))] = 'a"b'
    elif how == "junk":
        toks = ["x"] * len(toks)
    elif how == "open":
        toks = [*toks[:rnd.randrange(len(toks) + 1)], '"open']
    elif how == "more":
        toks += [rnd.choice(("0", "ON", '"Y"'))] * rnd.randint(1, 3)
    elif how == "space":
        return [rnd.choice(("", " ")) + "   ".join([path, *toks]) + rnd.choice(("", "  "))]
    out = " ".join([path, *toks])
    return [out, raw] if how == "twice" else [out]


def damaged(rnd, lines, indices, count, kinds=DAMAGE):
    swaps = {i: _damage_line(rnd, lines[i], kinds) for i in rnd.sample(indices, min(count, len(indices)))}
    return [new for i, raw in enumerate(lines) for new in swaps.get(i, [raw])]


_read = functools.lru_cache(maxsize=None)(Line.parse)


def as_scene(text):
    """``Scene.parse`` for the texts made here, each spelling of a line read once and copied."""
    ended = text.endswith("\n")
    lines = map(_read, text[:-1 if ended else None].split("\n"))
    return Scene([Line(ln.raw, ln.path, list(ln.args)) for ln in lines], ended)


def scene_lines(rnd, call):
    """(lines, was any damaged): links and link preferences shuffled, then the lines the call
    aims at damaged, or up to three of those it reads or writes."""
    lines = list(BASE)
    for path in (*LINKS.values(), "/config/linkcfg"):
        i = _where(re.escape(path))[0]
        if rnd.random() < 0.6:
            n = len(lines[i].split()) - 1
            lines[i] = " ".join([path, *(rnd.choice(("ON", "ON", "OFF")) for _ in range(n))])
    if call.aim and rnd.random() < 0.4:
        paths, kinds, count = call.aim
        pool = _where(paths)
        return damaged(rnd, lines, pool, count, kinds), bool(pool)
    if rnd.random() < 0.35:
        return lines, False
    pool = _where(call.writes if rnd.random() < 0.7 else call.reads) or _where(call.writes)
    count = rnd.choice((1, 1, 2, 3))
    # the title line keeps its tokens: an unclosed quote there meets the header's padding
    pool = [i for i in pool if lines[i][0] == "/"]
    return (damaged(rnd, lines, pool, count), True) if pool else (lines, False)


def damaged_text(a, lines, pattern=r"\S+", p=0.5, kinds=DAMAGE):
    """A file's text, damaged with probability ``p`` (the call is then not a valid one)."""
    if a.rnd.random() > p:
        return "\n".join(lines)
    a.valid = False
    rx = re.compile(pattern)
    pool = [i for i, ln in enumerate(lines) if ln and rx.fullmatch(ln.split(" ")[0])]
    return "\n".join(damaged(a.rnd, lines, pool, a.rnd.choice((1, 1, 2)), kinds))


CH, SENDERS = {"/ch": 32}, {"/ch": 32, "/auxin": 8, "/fxrtn": 8}
MIXERS = {**SENDERS, "/bus": 16}
LINK_READS = "/config/(?:linkcfg|chlink|buslink|auxlink|fxlink|mtxlink)"
ROUTING_READS = r"/config/routing(?:/\w+)?|/config/userrout/(?:in|out)"


def partner(strip):
    """A regex for the other strip of the stereo pair: the side a mirrored edit writes last."""
    path = f"/ch/{strip:02d}" if isinstance(strip, int) else strip
    fam, _, n = path.rpartition("/")
    return f"{fam}/{int(n) + (1 if int(n) % 2 else -1):02d}" if n.isdigit() else "$^"


def _strip_call(module, name, fams, sub, args, positional=(), kinds=("drop", "cut")):
    """A setter of one strip line that mirrors across a linked pair."""
    def make(a):
        strip = a.strip(fams)
        pos = [p(a) for p in positional]
        line = sub(pos) if callable(sub) else sub
        kw = {**(a.some(**args(a)) if args else {}), "linked": a.linked()}
        return Call(lambda sc: getattr(module, name)(sc, strip, *pos, **kw),
                    pair(strip) + line, LINK_READS, note=f"{strip} {pos} {kw}",
                    aim=(partner(strip) + line, kinds, 1))
    return make


def flag(a):
    return a.rnd.random() < 0.5


def _onoff(a):
    return lambda: flag(a)


SETTERS = {}


def setter(fn):
    SETTERS[fn.__name__.lstrip("_")] = fn
    return fn


@setter
def set_fader(a):
    strip = a.strip({**MIXERS, "/mtx": 6, "/main/st": 0})
    if a.rnd.random() < 0.1:
        strip = a.rnd.choice(["/dca/3", "/main/st", "/main/m"])
    level, linked = a(lambda: a.rnd.choice([-INF, -90, 10, 0, round(a.rnd.uniform(-90, 10), 1)]),
                      [-91, 10.5, NAN, INF], ["x", []]), a.linked()
    return Call(lambda sc: transforms.set_fader(sc, strip, level, linked=linked),
                pair(strip) + "(?:/mix)?", LINK_READS, note=f"{strip} {level} {linked}",
                aim=(partner(strip) + "/mix", ("drop", "cut"), 1))


@setter
def set_user_in(a):
    slot = a(range(1, 33), (0, 33, -1, True, "3", 2.0))
    source = a((0, 168, 53, "local 5", "aes50-a 21", "AES50-B 48", "card 7", "aux 2", "off"),
               (-1, 169, "local 33", "aes50-c 1", "x", "", True, None))
    return Call(lambda sc: routing_userpatch.set_user_in(sc, slot, source),
                "/config/userrout/in", note=f"{slot!r} {source!r}")


SETTERS.update({
    "set_mute": _strip_call(transforms, "set_mute", {**MIXERS, "/mtx": 6}, "/mix", None,
                            [flag]),
    "set_assign": _strip_call(transforms, "set_assign", MIXERS, "/mix", lambda a: {"lr": _onoff(a)}),
    "set_dca": _strip_call(groups, "set_dca", {**MIXERS, "/mtx": 6}, "/grp", None,
                           [lambda a: a(range(1, 9), (0, 9, -1)), flag]),
    "set_mute_group": _strip_call(groups, "set_mute_group", {**MIXERS, "/mtx": 6}, "/grp", None,
                                  [lambda a: a(range(1, 7), (0, 7, -1)), flag]),
    "set_eq_band": _strip_call(
        channelfx, "set_eq_band", MIXERS, lambda pos: f"/eq/{pos[0]}",
        lambda a: {"type": lambda: a(channelfx.EQ_TYPES, ["peq", "", 'P"Q']),
                   "freq": lambda: a.num(20, 20000), "gain": lambda: a.num(-15, 15, 2),
                   "q": lambda: a.num(0.3, 10)}, [lambda a: a(range(1, 5), (0, 7))]),
    "set_lowcut": _strip_call(
        channelfx, "set_lowcut", CH, "/preamp",
        lambda a: {"on": _onoff(a), "freq": lambda: a.num(20, 400),
                   "slope": lambda: a((12, 18, 24), (13, 0), ("x", [12]))}),
    "set_comp": _strip_call(
        channelfx, "set_comp", {**CH, "/bus": 16, "/mtx": 6}, "/dyn",
        lambda a: {"on": _onoff(a), "thr": lambda: a.num(-60, 0),
                   "ratio": lambda: a([*channelfx.COMP_RATIOS, "4"], ["6", "", "4.00"]),
                   "knee": lambda: a(range(6), (6, -1, 2.5, "2")), "makeup": lambda: a.num(0, 24),
                   "attack": lambda: a.num(0, 120), "hold": lambda: a.num(0.02, 2000, 2),
                   "release": lambda: a.num(5, 4000), "mix": lambda: a(range(101), (-1, 101)),
                   "det": lambda: a(("PEAK", "RMS"), ("rms", ""))}),
    "set_gate": _strip_call(
        channelfx, "set_gate", CH, "/gate",
        lambda a: {"on": _onoff(a), "mode": lambda: a(channelfx.GATE_MODES, ("gate", "")),
                   "thr": lambda: a.num(-80, 0), "rng": lambda: a.num(3, 60),
                   "attack": lambda: a.num(0, 120), "hold": lambda: a.num(0.02, 2000, 2),
                   "release": lambda: a.num(5, 4000)}),
    "set_send_tap": _strip_call(
        iem, "set_send_tap", SENDERS, lambda pos: rf"/mix/{pos[0] - 1 + pos[0] % 2:02d}", None,
        [lambda a: a(range(1, 17), (0, 17)),
         lambda a: a(("pre", "POST", "<-EQ", "IN/LC"), ("PR", ""))], ("drop", "glue")),
})
