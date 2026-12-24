"""Generated `set-headamp` command lines, by channel and by input, each over a copy of the fixture
with head-amp link on or off and, half of the time, a linked pair unequal before the edit. A run
exits 0 having changed exactly the expected `/headamp` lines, or it exits 1 with one `x32scene:`
line that gives the reason and leaves no file. Which lines those are comes from tables of the
fixture's routing and links, never from the code that reads them."""

import os
import random
import re
import tempfile
import unittest
from collections import Counter

from tests.edit_inputs import BASE, _put, fields_of
from tests.setter_inputs_headamp import HEADS, INPUTS
from tests.test_headamp import STEP, run

CASES = 300
GAINS = (("30", "+30.0"), ("-12", "-12.0"), ("60", "+60.0"), ("0", "+0.0"), ("-0", "+0.0"),
         ("30.5", "+30.5"), ("7.3", None), ("60.5", None), ("-12.5", None), ("nan", None),
         ("inf", None))
MIRROR = {HEADS[a]: HEADS[b] for pair in ((11, 12), (15, 16), (27, 28))
          for a, b in (pair, pair[::-1])}
NO_HEAD_AMP = "has no head amp"
KINDS = ("mirrored", "one side of a pair", "alone", STEP, NO_HEAD_AMP)


def _grouped(named):
    """(name, head amp) in three lists: on a linked pair, on a head amp alone, on none."""
    return [[(n, i) for n, i in named.items() if i in MIRROR],
            [(n, i) for n, i in named.items() if i is not None and i not in MIRROR],
            [(n, i) for n, i in named.items() if i is None]]


GROUPS = {"CH": _grouped({str(ch): HEADS.get(ch) for ch in range(1, 33)}),
          "--input": _grouped({**INPUTS, "card 7": None, "aux 2": None, "off": None})}


def case(rnd):
    """(the scene's lines, the arguments after it, its lines after the edit or None when the
    command must stop, what a refusal may say, the case's kind)."""
    form = rnd.choice(list(GROUPS))
    name, idx = rnd.choice(rnd.choices(GROUPS[form], (2, 1, 1))[0])
    (typed, token), phantom = rnd.choice(GAINS), rnd.choice((None, "on", "off"))
    if phantom and rnd.random() < 0.25:
        typed = token = None    # --phantom alone
    no_link, hadly = rnd.random() < 0.25, rnd.random() >= 0.25
    lines = list(BASE)
    if not hadly:
        _put(lines, "/config/linkcfg", ["OFF", "ON", "ON", "ON"])
    if idx in MIRROR and rnd.random() < 0.5:
        other = f"/headamp/{MIRROR[idx]:03d}"
        _put(lines, other, ["+7.5", "OFF" if fields_of(lines, other)[1] == "ON" else "ON"])
    argv = [name] if form == "CH" else [form, name]
    argv += ["--gain", typed] if typed else []
    argv += ["--phantom", phantom] if phantom else []
    argv += ["--no-link"] if no_link else []
    why = ([STEP] if typed and not token else []) + ([NO_HEAD_AMP] if idx is None else [])
    if why:
        return lines, argv, None, why, (form, why[0])
    targets = [idx, MIRROR[idx]] if idx in MIRROR and hadly and not no_link else [idx]
    want = list(lines)
    for path in (f"/headamp/{i:03d}" for i in targets):
        gain, power = fields_of(lines, path)
        _put(want, path, [token or gain, phantom.upper() if phantom else power])
    kind = ("alone" if idx not in MIRROR else "mirrored" if len(targets) == 2
            else "one side of a pair")
    return lines, argv, want, why, (form, kind)


def run_cases(seed, n):
    """(problems, kinds) over ``n`` generated command lines."""
    rnd, problems, kinds = random.Random(seed), [], Counter()
    with tempfile.TemporaryDirectory() as tmp:
        scene, out = os.path.join(tmp, "in.scn"), os.path.join(tmp, "out.scn")
        for _ in range(n):
            lines, argv, want, why, kind = case(rnd)
            kinds[kind] += 1
            with open(scene, "w", encoding="utf-8", newline="") as fh:
                fh.write("\n".join(lines))
            code, text, err = run("set-headamp", scene, *argv, "-o", out)
            after = None
            if os.path.exists(out):
                with open(out, encoding="utf-8", newline="") as fh:
                    after = fh.read().split("\n")
                os.remove(out)
            if want is None:
                ok = ((code, text, after) == (1, "", None) and re.fullmatch("x32scene: .*\n", err)
                      and any(w in err for w in why))
            else:
                ok = (code, err, after) == (0, "", want)
            if not ok:
                wrote, right = ([ln for ln in side or [] if ln not in lines]
                                for side in (after, want))
                problems.append(f"{argv}: exit {code} {err.strip()!r}, wrote {wrote[:4]}, "
                                f"want {why or right}")
    return problems, kinds


class GeneratedHeadampInputsTest(unittest.TestCase):
    def test_set_headamp(self):
        problems, kinds = run_cases(1, CASES)
        self.assertEqual(problems[:10], [], f"{len(problems)} problems")
        for form in GROUPS:
            for kind in KINDS:
                self.assertGreaterEqual(kinds[form, kind], 10, f"{form}, {kind}: {dict(kinds)}")


if __name__ == "__main__":
    unittest.main()
