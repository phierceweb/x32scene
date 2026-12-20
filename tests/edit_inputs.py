"""Fixture variants, a runner and an outcome check for generated edit inputs: read the
variant's text by hand, never through the library."""

import contextlib
import io
import math
import os
import re

from x32scene.cli import main

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "example.scn")
with open(FIXTURE, encoding="utf-8", newline="") as _fh:
    BASE = _fh.read().split("\n")
FAMILIES = {"/ch": 32, "/auxin": 8, "/fxrtn": 8, "/bus": 16, "/mtx": 6}
LINKS = {"/ch": "/config/chlink", "/auxin": "/config/auxlink", "/fxrtn": "/config/fxlink",
         "/bus": "/config/buslink", "/mtx": "/config/mtxlink"}
PREF = {"hadly": 0, "eq": 1, "dyn": 2, "fdrmute": 3}
RAW = re.compile(r"invalid literal|could not convert|index out of range|NoneType|has no attr"
                 r"|not subscriptable|unsupported operand|object is not|Traceback")
REFUSE, EITHER, OK = "refuse", "either", "ok"
HOLD = object()


def pick(rnd, good, bad, p=0.8):
    return rnd.choice(good if rnd.random() < p else bad)


def _index(lines):
    return {ln.split(" ", 1)[0]: i for i, ln in enumerate(lines) if ln.startswith("/")}


def fields_of(lines, path):
    i = _index(lines).get(path)
    return None if i is None else lines[i].split()[1:]


def _put(lines, path, toks):
    lines[_index(lines)[path]] = " ".join([path, *toks])


def strip_spelling(rnd):
    """(argv spelling, canonical path or None when no strip of that name exists)."""
    if rnd.random() < 0.1:
        return rnd.choice([("0", None), ("33", None), ("/ch/00", None), ("/bus/17", None),
                           ("/xyz/01", None), ("/dca/1", "/dca/1"), ("/main/st", "/main/st"),
                           ("/main/m", "/main/m")])
    fam = rnd.choice(list(FAMILIES))
    n = rnd.randint(1, FAMILIES[fam])
    path = f"{fam}/{n:02d}"
    spelled = str(n) if fam == "/ch" and rnd.random() < 0.5 else rnd.choice([path, f"{fam}/{n}"])
    return spelled, path


def _partner(lines, path):
    fam, _, num = path.rpartition("/")
    if fam not in LINKS or not num.isdigit():
        return None
    toks = fields_of(lines, LINKS[fam]) or []
    n = int(num)
    if (n - 1) // 2 >= len(toks) or toks[(n - 1) // 2] != "ON":
        return None
    return f"{fam}/{n + 1 if n % 2 else n - 1:02d}"


def _pref_on(lines, pref):
    toks = fields_of(lines, "/config/linkcfg") or []
    return len(toks) > PREF[pref] and toks[PREF[pref]] == "ON"


def variant(rnd, path, suffix):
    """The fixture with its links shuffled and, sometimes, the target's or partner's line
    damaged. Returns the lines."""
    lines = list(BASE)
    for link in LINKS.values():
        if rnd.random() < 0.5:
            _put(lines, link, [rnd.choice(["ON", "OFF"]) for _ in fields_of(lines, link)])
    if rnd.random() < 0.6:
        _put(lines, "/config/linkcfg", [rnd.choice(["ON", "OFF"]) for _ in range(4)])
    if path and rnd.random() < 0.35:
        victim = rnd.choice([p for p in (path, _partner(lines, path)) if p]) + suffix
        if victim in _index(lines):
            toks = fields_of(lines, victim)
            how = rnd.choice(["delete", "short", "token"])
            if how == "delete":
                del lines[_index(lines)[victim]]
            elif how == "short":
                _put(lines, victim, toks[:rnd.randrange(len(toks))])
            else:
                toks[rnd.randrange(len(toks))] = rnd.choice(
                    ["x", "%0102", "%1", "%0000000000", "ON", "-1", "٣", "%00000000"])
                _put(lines, victim, toks)
    return lines


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def targets(lines, path, pref, no_link):
    partner = _partner(lines, path)
    if partner and not no_link and (pref is None or _pref_on(lines, pref)):
        return [path, partner]
    return [path]


def merge(verdicts):
    return REFUSE if REFUSE in verdicts else (EITHER if EITHER in verdicts else OK)


def _same(got, want):
    return len(got) == len(want) and all(w is None or g == w
                                         for g, w in zip(got, want, strict=True))


def snippet_lines(lines, expected):
    """What a snippet of the edit carries: {path: (tokens before, tokens after)}. A main-mix
    line travels as its LR field alone, under /mix/st."""
    out = {}
    for path, want in expected.items():
        before = fields_of(lines, path)
        if path.endswith("/mix"):
            out[path + "/st"] = ([before[2]], [want[2]])
        else:
            out[path] = (before, want)
    return out


def changes(lines, expected):
    """Whether the edit surely changes a token; a hold (None) may round to the one there."""
    return any(not _same(before, after) for before, after in snippet_lines(lines, expected).values())


def _scene_problems(lines, after, expected, said):
    if len(after) != len(lines):
        return [f"line count moved: {said}"]
    problems = []
    for old, new in zip(lines, after, strict=True):
        path = old.split(" ", 1)[0]
        if path in expected:
            if not _same(new.split()[1:], expected[path]):
                problems.append(f"{path} is {new.split()[1:]}, want {expected[path]}: {said}")
        elif old != new:
            problems.append(f"{path} changed: {said}")
    return problems


def _snippet_problems(lines, after, expected, said):
    body = {ln.split(" ", 1)[0]: ln.split()[1:] for ln in after if ln.startswith("/")}
    want = snippet_lines(lines, expected)
    problems = [f"snippet carries {p}: {said}" for p in body if p not in want]
    for path, (before, new) in want.items():
        if path in body and not _same(body[path], new):
            problems.append(f"snippet {path} is {body[path]}, want {new}: {said}")
        elif path not in body and not _same(before, new):
            problems.append(f"snippet lacks {path}: {said}")
    return problems


def check(tmp, lines, argv, verdict, expected, outputs):
    """Run argv over `lines` and hold it to `verdict`; `expected` maps a path to its tokens
    after the edit, None where any token will do. Returns a list of problems."""
    scene = os.path.join(tmp, "in.scn")
    with open(scene, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines))
    for p in outputs:
        if os.path.exists(p):
            os.remove(p)
    argv = [a.replace("SCENE", scene) for a in argv]
    try:
        code, _, err = _run(argv)
    except Exception as e:  # noqa: BLE001 - an escape from main() is the finding
        return [f"{argv[0]}: {type(e).__name__}: {e}"]
    said = f"{' '.join(argv[2:])} -> {code} {err.strip()[:160]!r}"
    if RAW.search(err):
        return [f"raw message: {said}"]
    if code != 0:
        problems = [f"wrote after refusing: {said}"] if any(map(os.path.exists, outputs)) else []
        one_line = err.count("\n") == 1
        clean = (code == 1 and err.startswith("x32scene: ") and one_line) or (
            code == 2 and (err.startswith("usage:") and "error:" in err
                           or one_line and "nothing written" in err))
        if not clean:
            problems.append(f"unclean refusal: {said}")
        if verdict == OK:
            problems.append(f"refused a valid input: {said}")
        return problems
    if verdict == REFUSE:
        return [f"completed an input that should stop: {said}"]
    with open(outputs[0], encoding="utf-8", newline="") as fh:
        after = fh.read().split("\n")
    if argv[0] == "snippet":
        return _snippet_problems(lines, after, expected, said)
    return _scene_problems(lines, after, expected, said)


def hold_value(rnd):
    """(spelling, value or None when it must be refused)."""
    if rnd.random() < 0.75:
        v = round(10 ** rnd.uniform(math.log10(0.02), math.log10(2000)), rnd.choice([0, 1, 2, 3]))
        return str(v), v if 0.02 <= v <= 2000 else None
    s = rnd.choice(["0.02", "2000", "1", "9.996", "99.96", "0.01", "2001", "-5", "nan", "inf",
                    "x", "1e3"])
    v = float(s) if s != "x" else None
    return s, v if v is not None and 0.02 <= v <= 2000 else None


def hold_ok(tok, v):
    if not re.fullmatch(r"\d\.\d\d|\d\d\.\d|\d{3,4}", tok):
        return False
    places = len(tok.partition(".")[2])
    return abs(float(tok) - v) <= 0.5 * 10 ** -places + 1e-9
