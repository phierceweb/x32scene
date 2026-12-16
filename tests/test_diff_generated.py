"""``diff`` over generated pairs of files: it lists exactly the paths whose values differ as
spelled, or that one side lacks, each with the two lines as they stand. Values are read here by
a character scan, not with the model's tokenizer."""

import random
import unittest
from collections import Counter

from x32scene import Scene
from x32scene.services.diff import Change, diff

CASES = 1500
PATHS = ("/ch/01/mix", "/ch/01/mix/01", "/ch/01", "/bus/01/config", "/-stat/x", "#4.0#", "par", '"q"')
TOKENS = ("ON", "OFF", "0", "0.0", "+0.0", "-oo", "%0001", "A", "a", "é", "\t", " ", '""',
          '"A"', '"a"', '"A B"', '"A  B"', '" A B"', '"/ch/01"', 'a"b', "/ch/01/mix", "1k02")


def scan(line):
    """The values of a line: runs between spaces, where a quote that opens one runs to the next
    quote or the end of the line and ends it there."""
    out, i = [], 0
    while i < len(line):
        if line[i] == " ":
            i += 1
            continue
        start = i
        if line[i] == '"':
            i += 1
            while i < len(line) and line[i] != '"':
                i += 1
            i += 1
        else:
            while i < len(line) and line[i] != " ":
                i += 1
        out.append(line[start:i])
    return out


def spaced(rnd, toks):
    """``toks`` on one line with a gap of one to four spaces, sometimes none after a closing
    quote, where none is needed."""
    out = " " * rnd.choice((0, 0, 0, 2))
    for i, tok in enumerate(toks):
        glued = i and toks[i - 1][0] == '"' and rnd.random() < 0.2
        out += ("" if not i or glued else " " * rnd.choice((1, 1, 1, 2, 4))) + tok
    return out + " " * rnd.choice((0, 0, 0, 3))


def a_line(rnd):
    toks = [rnd.choice(PATHS), *(rnd.choice(TOKENS) for _ in range(rnd.randrange(6)))]
    return spaced(rnd, toks) + (' "open  end ' if rnd.random() < 0.05 else "")


def another(rnd, lines):
    """``lines`` with some respaced, some respelled, and some dropped, added, moved or blank."""
    out = []
    for line in lines:
        how, toks = rnd.random(), scan(line)
        unclosed = any(t[0] == '"' and (len(t) == 1 or t[-1] != '"') for t in toks)
        if how < 0.3 and toks and not unclosed:
            line = spaced(rnd, toks)
        elif how < 0.5 and len(toks) > 1 and not unclosed:
            toks[rnd.randrange(1, len(toks))] = rnd.choice(TOKENS)
            line = spaced(rnd, toks)
        elif how < 0.55:
            line += rnd.choice((" ", " 0", "0"))
        elif how < 0.6:
            continue
        out.append(line)
    for _ in range(rnd.choice((0, 0, 1, 2))):
        out.insert(rnd.randrange(len(out) + 1), rnd.choice(("", "  ", a_line(rnd))))
    if rnd.random() < 0.2:
        rnd.shuffle(out)
    return out


def expected(a, b):
    by = [{scan(ln)[0]: ln for ln in side if scan(ln)} for side in (a, b)]
    return [Change(p, by[0].get(p), by[1].get(p)) for p in sorted(by[0].keys() | by[1].keys())
            if p not in by[0] or p not in by[1] or scan(by[0][p]) != scan(by[1][p])]


def run(seed, n):
    """(problems, how many pairs held a change, a respaced line, both or neither)."""
    rnd, problems, seen = random.Random(seed), [], Counter()
    for _ in range(n):
        a = [a_line(rnd) for _ in range(rnd.randint(0, 7))]
        b = another(rnd, a)
        scenes = [Scene.parse("\n".join(side) + "\n") for side in (a, b)]
        want = expected(a, b)
        for got, right in ((diff(*scenes), want),
                           (diff(*reversed(scenes)), [Change(c.path, c.after, c.before) for c in want])):
            if got != right:
                problems.append(f"{a} against {b}: {got}, not {right}")
        texts = [{scan(ln)[0]: ln for ln in side if scan(ln)} for side in (a, b)]
        listed = {c.path for c in want}
        seen["changed"] += bool(want)
        seen["respaced"] += any(p in texts[1] and texts[1][p] != ln and p not in listed
                                for p, ln in texts[0].items())
    return problems, seen


class GeneratedDiffTest(unittest.TestCase):
    def test_lists_exactly_the_paths_whose_values_differ(self):
        problems, seen = run(1, CASES)
        self.assertEqual(problems[:3], [], f"{len(problems)} problems")
        self.assertGreater(min(seen["changed"], seen["respaced"]), CASES // 10, seen)


if __name__ == "__main__":
    unittest.main()
