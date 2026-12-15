"""Generated inputs for set-dca, set-mute-group, set-assign, set-comp's and set-gate's on/off,
knee, detector and hold, and a band plan's comp and gate keys. Each case is a variant of the
fixture (stereo links and link preferences flipped, a target line cut short, damaged or
removed) and arguments drawn from valid and odd values. A run either stops with one
`x32scene:` line, argparse's usage error or band-setup's one-line refusal, and leaves no
file; or it exits 0 having changed exactly the expected fields of the expected lines. Truth
is read from the variant's text."""

import json
import os
import random
import re
import shlex
import tempfile
import unittest

from tests.edit_inputs import (
    EITHER, HOLD, OK, REFUSE, changes, check, fields_of, hold_ok, hold_value, merge, pick,
    strip_spelling, targets, variant,
)

CASES = 120


def group_case(rnd, cmd):
    """set-dca or set-mute-group: (lines, argv, verdict, expected)."""
    arg, top, width = (0, 8, 9) if cmd == "set-dca" else (1, 6, 7)
    spelled, path = strip_spelling(rnd)
    lines = variant(rnd, path, "/grp")
    g = pick(rnd, [str(n) for n in range(1, top + 1)],
              ["0", str(top + 1), "-1", "+3", "٣", "3.0", "x"])
    state = pick(rnd, ["on", "off", "ON", "Off"], ["yes"], 0.9)
    no_link = rnd.random() < 0.3
    argv = [cmd, "SCENE", spelled, g, state, "-o", "OUT", "--force"] + (
        ["--no-link"] if no_link else [])
    odd = g in ("+3", "٣")
    if not (odd or g.isascii() and g.isdigit() and 1 <= int(g) <= top) or state.lower() not in (
            "on", "off") or path is None:
        return lines, argv, REFUSE, {}
    n, bit = int(g), "1" if state.lower() == "on" else "0"
    verdicts, expected = [EITHER] if odd else [], {}
    for p in targets(lines, path, "fdrmute", no_link):
        toks = fields_of(lines, f"{p}/grp")
        mask = toks[arg] if toks and len(toks) > arg else ""
        if not re.fullmatch(r"%[01]+", mask) or len(mask) <= n:
            verdicts.append(REFUSE)
            continue
        verdicts.append(OK if len(mask) == width else EITHER)
        new = list(toks)
        new[arg] = mask[:len(mask) - n] + bit + mask[len(mask) - n + 1:]
        expected[f"{p}/grp"] = new
    return lines, argv, merge(verdicts), expected


def assign_case(rnd):
    spelled, path = strip_spelling(rnd)
    lines = variant(rnd, path, "/mix")
    lr = pick(rnd, ["on", "off", "ON", "Off"], ["x", None])
    no_link = rnd.random() < 0.3
    argv = ["set-assign", "SCENE", spelled, "-o", "OUT", "--force"] + (
        ["--lr", lr] if lr is not None else []) + (["--no-link"] if no_link else [])
    if lr is None or lr.lower() not in ("on", "off") or path is None:
        return lines, argv, REFUSE, {}
    verdicts, expected = [], {}
    for p in targets(lines, path, "fdrmute", no_link):
        toks = fields_of(lines, f"{p}/mix")
        if p.rpartition("/")[0] not in ("/ch", "/auxin", "/fxrtn", "/bus") or not toks or len(
                toks) < 6:
            verdicts.append(REFUSE)
            continue
        verdicts.append(OK if len(toks) == 6 else EITHER)
        expected[f"{p}/mix"] = [*toks[:2], lr.upper(), *toks[3:]]
    return lines, argv, merge(verdicts), expected


def dyn_case(rnd, cmd):
    """set-comp or set-gate with the on/off, knee, detector and hold flags."""
    if cmd == "set-comp":
        spelled, path = rnd.choice([(str(n), f"/ch/{n:02d}") for n in range(1, 33)]
                                   + [(f"/bus/{n}", f"/bus/{n:02d}") for n in range(1, 17)]
                                   + [("/mtx/03", "/mtx/03"), ("/main/st", "/main/st"),
                                      ("/main/m", "/main/m"), ("/auxin/01", None)])
        suffix, idx = "/dyn", {"on": 0, "det": 2, "knee": 6, "hold": 9}
    else:
        spelled, path = rnd.choice([(str(n), f"/ch/{n:02d}") for n in range(1, 33)]
                                   + [("/bus/01", None), ("/auxin/02", None)])
        suffix, idx = "/gate", {"on": 0, "hold": 5}
    lines = variant(rnd, path, suffix)
    argv, want, valid = [cmd, "SCENE", spelled, "-o", "OUT", "--force"], {}, path is not None
    for key in [k for k in idx if rnd.random() < 0.5]:
        if key == "on":
            flag = rnd.choice(["--on", "--off"])
            argv.append(flag)
            want[idx[key]] = "ON" if flag == "--on" else "OFF"
        elif key == "knee":
            s = pick(rnd, ["0", "1", "2", "3", "4", "5"], ["6", "-1", "2.5", "x"])
            argv += ["--knee", s]
            valid &= s in "012345"
            want[idx[key]] = s
        elif key == "det":
            s = pick(rnd, ["PEAK", "RMS", "peak", "Rms"], ["FAST"], 0.9)
            argv += ["--det", s]
            valid &= s.upper() in ("PEAK", "RMS")
            want[idx[key]] = s.upper()
        else:
            s, v = hold_value(rnd)
            argv += ["--hold", s]
            valid &= v is not None
            want[idx[key]] = v
    if rnd.random() < 0.3:
        argv.append("--no-link")
    if not want or not valid:
        return lines, argv, REFUSE, {}, {}
    verdicts, expected, holds = [], {}, {}
    for p in targets(lines, path, "dyn", "--no-link" in argv):
        toks = fields_of(lines, p + suffix)
        if not toks or len(toks) <= max(want):
            verdicts.append(REFUSE)
            continue
        full = (14, 15) if suffix == "/dyn" else (8,)
        verdicts.append(OK if len(toks) in full else EITHER)
        new = list(toks)
        for i, tok in want.items():
            if isinstance(tok, float):
                holds[p + suffix] = (i, tok)
                tok = None
            new[i] = tok
        expected[p + suffix] = new
    return lines, argv, merge(verdicts), expected, holds


def plan_case(rnd, tmp):
    ch = rnd.randint(1, 32)
    path = f"/ch/{ch:02d}"
    lines = variant(rnd, path, rnd.choice(["/dyn", "/gate"]))
    pool = {"on": ([True, False], [0, 1, "true", None]),
            "knee": ([0, 1, 2, 3, 4, 5], [6, -1, 2.0, 2.5, True, "2", None]),
            "det": (["PEAK", "RMS"], ["rms", "FAST", 1, None, ["PEAK"]]),
            "hold": ([0.02, 31.7, 2000, 250, 1, 9.996, 99.96, 512.3],
                     [0.01, 2001, "50", True, None, float("nan"), float("inf"), 10 ** 400, [],
                      {}])}
    spec, ok_vals = {}, True
    for section, keys, idx in (("comp", ("on", "knee", "det", "hold"), {"on": 0, "det": 2,
                                                                       "knee": 6, "hold": 9}),
                               ("gate", ("on", "hold"), {"on": 0, "hold": 5})):
        chosen = {k: pick(rnd, *pool[k], 0.9) for k in keys if rnd.random() < 0.5}
        if chosen or rnd.random() < 0.2:
            spec[section] = (chosen, idx)
    plan = {"channels": {str(ch): {s: c for s, (c, _) in spec.items()}}}
    expected, holds, verdicts = {}, {}, []
    for section, (chosen, idx) in spec.items():
        want = {}
        for k, v in chosen.items():
            if k == "on":
                ok = isinstance(v, bool)
                want[idx[k]] = "ON" if v else "OFF"
            elif k == "knee":
                ok = type(v) is int and 0 <= v <= 5
                want[idx[k]] = str(v)
            elif k == "det":
                ok = v in ("PEAK", "RMS")
                want[idx[k]] = str(v)
            else:
                ok = type(v) in (int, float) and 0.02 <= v <= 2000
                want[idx[k]] = HOLD
            ok_vals &= ok
        toks = fields_of(lines, path + "/" + section.replace("comp", "dyn"))
        line = path + "/" + section.replace("comp", "dyn")
        if want and (not toks or len(toks) <= max(want)):
            verdicts.append(REFUSE)
            continue
        if not want:
            verdicts.append(OK if toks else EITHER)
            continue
        verdicts.append(OK if len(toks) in ((15,) if section == "comp" else (8,)) else EITHER)
        new = list(toks)
        for i, tok in want.items():
            if tok is HOLD:
                holds[line] = (i, chosen["hold"])
                tok = None
            new[i] = tok
        expected[line] = new
    planfile = os.path.join(tmp, "plan.json")
    with open(planfile, "w", encoding="utf-8") as fh:
        json.dump(plan, fh)
    argv = ["band-setup", "SCENE", planfile, "-o", "OUT", "--force", "--snippet", "SNP"]
    verdict = REFUSE if not ok_vals else merge(verdicts)
    return lines, argv, verdict, expected, holds


def as_snippet(argv):
    """The same edit carried by `snippet --edit`."""
    words = [a for i, a in enumerate(argv) if i != 1 and a not in ("-o", "OUT", "--force")]
    return ["snippet", "SCENE", "-o", "SNP", "--force", "--edit", shlex.join(words)]


def run_surface(surface, seed, n):
    """Problems found over n generated cases of one surface."""
    rnd = random.Random(seed)
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        out, snp = os.path.join(tmp, "out.scn"), os.path.join(tmp, "out.snp")
        for _ in range(n):
            holds = {}
            if surface in ("set-dca", "set-mute-group"):
                lines, argv, verdict, expected = group_case(rnd, surface)
            elif surface == "set-assign":
                lines, argv, verdict, expected = assign_case(rnd)
            elif surface == "band-setup":
                lines, argv, verdict, expected, holds = plan_case(rnd, tmp)
            else:
                lines, argv, verdict, expected, holds = dyn_case(rnd, surface)
            if surface != "band-setup" and rnd.random() < 0.3:
                argv, verdict = as_snippet(argv), EITHER if verdict == OK and not changes(
                    lines, expected) else verdict
            argv = [a.replace("OUT", out).replace("SNP", snp) for a in argv]
            outputs = [out, snp] if surface == "band-setup" else [argv[argv.index("-o") + 1]]
            found = check(tmp, lines, argv, verdict, expected, outputs)
            if not found and holds and os.path.exists(outputs[0]):
                with open(outputs[0], encoding="utf-8") as fh:
                    after = {ln.split(" ", 1)[0]: ln.split()[1:] for ln in fh if ln[:1] == "/"}
                for line, (i, v) in holds.items():
                    if not hold_ok(after[line][i], v):
                        found.append(f"{line} hold {after[line][i]!r} for {v}")
            problems += found
    return problems


class GeneratedEditInputsTest(unittest.TestCase):
    def _surface(self, surface, seed):
        problems = run_surface(surface, seed, CASES)
        self.assertEqual(problems[:10], [], f"{len(problems)} problems")

    def test_set_dca(self):
        self._surface("set-dca", 1)

    def test_set_mute_group(self):
        self._surface("set-mute-group", 2)

    def test_set_assign(self):
        self._surface("set-assign", 3)

    def test_set_comp(self):
        self._surface("set-comp", 4)

    def test_set_gate(self):
        self._surface("set-gate", 5)

    def test_band_plan_comp_and_gate(self):
        self._surface("band-setup", 6)


if __name__ == "__main__":
    unittest.main()
