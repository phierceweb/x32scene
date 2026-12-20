"""Generated inputs for set-eq with and without BAND, set-scribble and set-preamp. Each case is
a variant of the fixture (stereo links and link preferences flipped; a target or partner line
removed, cut short, lengthened or with a damaged token in a field written or one beside it) and
arguments drawn from valid and odd values. A run either stops with one `x32scene:` line or
argparse's usage error and leaves no file, or it exits 0 having changed exactly the expected
fields of the expected lines. Truth is read from the variant's text."""

import os
import random
import re
import shlex
import tempfile
import unittest
from collections import Counter

from tests.edit_inputs import (
    BASE, EITHER, LINKS, OK, REFUSE, _partner, _put, changes, check, fields_of, merge, pick,
    strip_spelling, targets, variant,
)

CASES = 120
KINDS = ("mirrored", "linked, not mirrored", "refused for a value", "refused for a line",
         "damaged beside the field written")
TOKEN = re.compile(r'"[^"]*"|\S+')
JUNK = ["x", "%0102", "-1", "٣", "ON", "99", "%1"]
COLOURS = ["OFF", "RD", "GN", "YE", "BL", "MG", "CY", "WH", "OFFi", "RDi", "GNi", "YEi", "BLi",
           "MGi", "CYi", "WHi"]
NAMES = {"off": "OFF", "red": "RD", "green": "GN", "yellow": "YE", "blue": "BL",
         "magenta": "MG", "cyan": "CY", "white": "WH"}


def link_pair(rnd, lines, path):
    """Mostly, the target's stereo pair linked, so mirroring is in play."""
    fam, _, num = (path or "").rpartition("/")
    if fam in LINKS and num.isdigit() and rnd.random() < 0.65:
        bits = fields_of(lines, LINKS[fam])
        bits[(int(num) - 1) // 2] = "ON"
        _put(lines, LINKS[fam], bits)
    return lines


def toks(lines, path):
    """A line's fields, a quoted name as one field; None when the line is absent."""
    for ln in lines:
        if ln.split(" ", 1)[0] == path:
            return TOKEN.findall(ln[len(path):])
    return None


def damage(rnd, lines, victims, written):
    """Now and then one victim line removed, cut, lengthened or given a junk token."""
    victims = [v for v in victims if toks(lines, v) is not None]
    if not victims or rnd.random() > 0.6:
        return lines
    v = rnd.choice(victims)
    f = toks(lines, v)
    how = rnd.choice(["delete", "short", "cut one", "written", "beside", "beside", "more"])
    if how == "delete" and v.endswith("/config"):   # a scene short of a strip warns as truncated
        how = "short"
    if how == "delete":
        return [ln for ln in lines if ln.split(" ", 1)[0] != v]
    if how == "short":
        f = f[:rnd.randint(0, max(written))]
    elif how == "cut one":
        f = f[:-1]
    elif how == "written" and any(i < len(f) for i in written):
        f[rnd.choice([i for i in written if i < len(f)])] = rnd.choice(JUNK)
    elif how == "beside" and len(f) > max(written) + 1:
        f[rnd.randrange(max(written) + 1, len(f))] = rnd.choice(JUNK)
    else:
        f = f + [rnd.choice(JUNK)]
    return [" ".join([v, *f]) if ln.split(" ", 1)[0] == v else ln for ln in lines]


def expect(lines, plan):
    """(verdicts, expected, damaged beside) for ``plan``: {line path: {field: token}}."""
    verdicts, expected, beside = [], {}, False
    for line, want in plan.items():
        f = toks(lines, line)
        if f is None or len(f) <= max(want):
            verdicts.append(REFUSE)
            continue
        verdicts.append(OK)
        base = toks(BASE, line)
        beside |= any(i not in want and (i >= len(base) or f[i] != base[i]) for i in range(len(f)))
        new = list(f)
        for i, tok in want.items():
            new[i] = tok
        expected[line] = [w for tok in new for w in ([None] if tok is None else tok.split())]
    return verdicts, expected, beside


def as_snippet(argv):
    """The same edit carried by `snippet --edit`."""
    words = [a for i, a in enumerate(argv) if i != 1 and a not in ("-o", "OUT", "--force")]
    return ["snippet", "SCENE", "-o", "SNP", "--force", "--edit", shlex.join(words)]


def case(rnd, surface):
    """(lines, argv, verdict, expected, kind or None)."""
    if surface == "set-preamp":
        spelled, path = rnd.choice([(str(n), f"/ch/{n:02d}") for n in range(1, 33)] * 3
                                   + [(f"/auxin/{n}", f"/auxin/{n:02d}") for n in range(1, 9)] * 3
                                   + [("/fxrtn/02", "/fxrtn/02"), ("/bus/01", "/bus/01"), ("0", None)])
    else:
        spelled, path = strip_spelling(rnd)
    lines = link_pair(rnd, variant(rnd, path, "/~"), path)
    no_link = rnd.random() < (0.25 if surface in ("set-eq", "set-preamp") else 0.35)
    argv, want, bad, pref, suffix = [surface, "SCENE", spelled, "-o", "OUT", "--force"], {}, False, None, ""
    extra = {}
    if surface in ("set-eq", "set-eq BAND"):
        argv[0], pref = "set-eq", "eq"
        if surface == "set-eq BAND":
            band = pick(rnd, ["1", "2", "3", "4"], ["0", "7", "x"], 0.9)
            gain = pick(rnd, [f"{rnd.uniform(-15, 15):.1f}", "-15", "15", "0"], ["15.5", "-16", "nan"])
            argv[3:3] = [band]
            argv += ["--gain", gain]
            bad = not band.isdigit() or not (-15 <= float(gain) <= 15)
            suffix, want = f"/eq/{band}", {2: None}
            if rnd.random() < 0.4:
                flag = rnd.choice(["--on", "--off"])
                argv.append(flag)
                extra = {0: "ON" if flag == "--on" else "OFF"}
        else:
            r = rnd.random()
            flag = rnd.choice(["--on", "--off"])
            if r < 0.06:
                bad = True
            elif r < 0.12:
                argv += ["--gain", "3", flag]
                bad = True
            else:
                argv.append(flag)
            suffix, want = "/eq", {0: "ON" if flag == "--on" else "OFF"}
    elif surface == "set-scribble":
        suffix = "/config"
        if rnd.random() < 0.7:
            c = pick(rnd, [rnd.choice(COLOURS), rnd.choice(list(NAMES))], ["MGii", "redi", "pink", "", 'Y"E'], 0.85)
            c = "".join(ch.upper() if rnd.random() < 0.5 else ch.lower() for ch in c)
            argv += ["--colour", c]
            folded = {k.casefold(): k for k in COLOURS} | NAMES
            bad |= c.casefold() not in folded
            want[2] = folded.get(c.casefold())
        if rnd.random() < 0.6 or not want:
            icon = pick(rnd, ["1", "74", str(rnd.randint(2, 73))], ["0", "75", "x", "2.0"], 0.85) if rnd.random() < 0.95 else None
            if icon is not None:
                argv += ["--icon", icon]
                bad |= not (icon.isdigit() and 1 <= int(icon) <= 74)
                extra = {1: icon}
        bad |= not want and not extra
    else:
        pref, suffix = "hadly", "/preamp"
        if rnd.random() < 0.7:
            trim = pick(rnd, [str(rnd.randint(-36, 36) / 2), "+3", "-0", "18", "-18"],
                        ["0.25", "-0.75", "18.5", "-18.5", "nan", "inf", "x"], 0.85)
            argv += ["--trim", trim]
            ok = trim not in ("nan", "inf", "x") and -18 <= float(trim) <= 18 and (2 * float(trim)).is_integer()
            bad |= not ok
            want[0] = f"{float(trim) + 0.0:+.1f}" if ok else None
        if rnd.random() < 0.6 or not want:
            inv = pick(rnd, ["on", "off", "ON", "Off"], ["yes"], 0.9) if rnd.random() < 0.95 else None
            if inv is not None:
                argv += ["--invert", inv]
                bad |= inv.lower() not in ("on", "off")
                want[1] = "ON" if inv.lower() == "on" else "OFF"
        bad |= not want
    if no_link:
        argv.append("--no-link")
    paths = [] if path is None else targets(lines, path, pref, no_link)
    plan = {}
    for p in paths:
        if want:
            plan.setdefault(p + suffix, {}).update(want)
        if extra and surface == "set-eq BAND":
            plan.setdefault(p + "/eq", {}).update(extra)
    if extra and surface == "set-scribble" and path is not None:
        plan.setdefault(path + suffix, {}).update(extra)
    written = sorted({i for w in plan.values() for i in w}) or [0]
    lines = damage(rnd, lines, list(plan), written)
    if bad or path is None:
        return lines, argv, REFUSE, {}, "refused for a value"
    verdicts, expected, beside = expect(lines, plan)
    verdict = merge(verdicts)
    mirrored = len(paths) == 2 and bool(want)
    kind = ("refused for a line" if verdict == REFUSE else "mirrored" if mirrored
            else "linked, not mirrored" if _partner(lines, path) else None)
    if verdict == OK and beside:
        kind = "damaged beside the field written"
    return lines, argv, verdict, expected, kind


def run_surface(surface, seed, n):
    """(problems, kinds) over n generated cases of one surface."""
    rnd, problems, kinds = random.Random(seed), [], Counter()
    with tempfile.TemporaryDirectory() as tmp:
        out, snp = os.path.join(tmp, "out.scn"), os.path.join(tmp, "out.snp")
        for _ in range(n):
            lines, argv, verdict, expected, kind = case(rnd, surface)
            kinds[kind] += 1
            if rnd.random() < 0.3:
                argv, verdict = as_snippet(argv), EITHER if verdict == OK and not changes(
                    lines, expected) else verdict
            argv = [a.replace("OUT", out).replace("SNP", snp) for a in argv]
            problems += check(tmp, lines, argv, verdict, expected, [argv[argv.index("-o") + 1]])
    return problems, kinds


class GeneratedLookInputsTest(unittest.TestCase):
    def _surface(self, surface, seed):
        problems, kinds = run_surface(surface, seed, CASES)
        self.assertEqual(problems[:10], [], f"{len(problems)} problems")
        for kind in KINDS:
            self.assertGreaterEqual(kinds[kind], 10, f"{kind}: {dict(kinds)}")

    def test_set_eq_on_off(self):
        self._surface("set-eq", 11)

    def test_set_eq_band(self):
        self._surface("set-eq BAND", 12)

    def test_set_scribble(self):
        self._surface("set-scribble", 13)

    def test_set_preamp(self):
        self._surface("set-preamp", 14)


if __name__ == "__main__":
    unittest.main()
