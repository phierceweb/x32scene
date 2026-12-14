"""The two readers the unicode-digit CHANGELOG line excepts take ``٣`` and ``３`` as ``3`` and
``²`` as ``x``."""

import json
import os
import tempfile
import unittest

from tests.test_fuzz_slice import _read, damaged
from tests.test_unicode_digits import DIGITS, X, _run

NEXT = {"x": "y", "3": "4", "²": "³", "٣": "٤", "３": "４"}


class ExceptionTest(unittest.TestCase):
    def _runs(self, edits, commands) -> tuple[dict, list]:
        """{token: [result per command]}; an edit marked second takes the token's successor."""
        with tempfile.TemporaryDirectory() as t:
            v, out = os.path.join(t, "v.scn"), os.path.join(t, "o.scn")
            runs = {}
            for tok in (X, "3", *DIGITS):
                text = _read("example.scn")
                for path, field, fmt, second in edits:
                    text = damaged(text, path, field, fmt.format(NEXT[tok] if second else tok))
                with open(v, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                runs[tok] = [_run(argv, out) for argv in commands(v, out, t)]
            return runs, [argv[0] for argv in commands(v, out, t)]

    @staticmethod
    def _back(result: tuple, tok: str, to: str) -> tuple:
        """``result`` with ``tok`` and its successor put back as ``to`` and its successor."""
        return tuple(_put(v, (tok, to), (NEXT[tok], NEXT[to])) if isinstance(v, str) else v
                     for v in result)

    def test_an_output_changed_without_its_source(self):
        def cmds(v, out, t):
            plan = os.path.join(t, "plan.json")
            with open(plan, "w", encoding="utf-8") as fh:
                json.dump({"output_patch": {bank: {"1": {"pos": "PRE"}}}}, fh)
            return [["set-output", v, bank, "1", "--pos", "PRE", "-o", out, "--force"],
                    *([["set-output", v, bank, "1", "--invert", "on", "-o", out, "--force"]]
                      if bank != "rec" else []),
                    ["band-setup", v, plan, "-o", out, "--force"]]
        for bank in ("main", "aux", "p16", "aes", "rec"):
            runs, names = self._runs([(f"/outputs/{bank}/01", 1, "{}", False)], cmds)
            for i, name in enumerate(names):
                with self.subTest(bank=bank, cmd=name):
                    self.assertNotEqual(runs["3"][i], runs[X][i])
                    self.assertEqual(self._back(runs["²"][i], "²", X), runs[X][i])
                    self.assertIn("invalid literal for int()", runs["²"][i][2])
                    for tok in ("٣", "３"):
                        self.assertEqual(self._back(runs[tok][i], tok, "3"), runs["3"][i])

    def test_an_fx_source_in_the_monitor_mixes(self):
        edits = [("/fx/1/source", 1, "MIX{}", False), ("/fx/1/source", 2, "MIX{}", True)]
        runs, names = self._runs(edits, lambda v, out, t: [
            ["iem-matrix", v], ["iem-matrix", v, "--all"], ["iem-matrix", v, "--json"],
            ["report", v]])
        for i, name in enumerate(names):
            with self.subTest(cmd=name):
                self.assertNotEqual(runs["3"][i], runs[X][i])
                self.assertEqual(self._back(runs["²"][i], "²", X), runs[X][i])
                for tok in ("٣", "３"):
                    if name == "iem-matrix":
                        self.assertEqual(self._back(runs[tok][i], tok, "3"), runs["3"][i])
                        continue
                    as3 = self._back(runs[tok][i], tok, "3")[1]
                    asx = self._back(runs[tok][i], tok, X)[1]
                    self.assertEqual(_section(as3, "## Monitor mixes")[0],
                                     _section(runs["3"][i][1], "## Monitor mixes")[0])
                    self.assertEqual(_section(asx, "## Monitor mixes")[1],
                                     _section(runs[X][i][1], "## Monitor mixes")[1])


def _put(text: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        text = text.replace(old, new).replace(json.dumps(old)[1:-1], new)
    return text


def _section(text: str, heading: str) -> tuple[str, str]:
    """(the ``heading`` section of a markdown report, the report without it)."""
    start = text.index(heading + "\n")
    end = text.find("\n## ", start + 1)
    end = len(text) if end < 0 else end + 1
    return text[start:end], text[:start] + text[end:]


if __name__ == "__main__":
    unittest.main()
