"""`fx-types CODE` lists each fixed-value parameter's tokens, in text and in --json; no
other parameter lists any, and neither does the listing of all types."""

import contextlib
import io
import json
import unittest

from x32scene.cli import main
from x32scene.services import fx as _fx
from x32scene.tables_fx import FX_ENUM_VALUES, FX_SIDE_RACK_TYPES, FX_TYPES, decode_fx


def _out(*argv) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = main(list(argv))
    assert rc == 0, argv
    return buf.getvalue()


def _param_lines(code: str) -> dict[str, list[str]]:
    """{parameter name: [its text lines]} for one type."""
    lines: dict[str, list[str]] = {}
    for line in _out("fx-types", code).splitlines()[1:]:
        lines.setdefault(line[6:].split(" default ")[0].rstrip(), []).append(line)
    return lines


def _json_params(code: str | None = None) -> dict[str, list[dict]]:
    doc = json.loads(_out("fx-types", *([code] if code else []), "--json"))
    return {t["code"]: t["params"] for t in doc["types"]}


class FixedValueParamsTest(unittest.TestCase):
    def test_each_fixed_value_parameter_lists_its_tokens(self):
        for code, params in FX_ENUM_VALUES.items():
            text, js = _param_lines(code), _json_params(code)[code]
            for name, tokens in params.items():
                with self.subTest(code=code, name=name):
                    self.assertEqual(len(text[name]), 1)
                    self.assertTrue(text[name][0].endswith("  one of " + " ".join(tokens)))
                    self.assertEqual([p["values"] for p in js if p["name"] == name],
                                     [list(tokens)])

    def test_every_other_parameter_lists_none(self):
        everything = _json_params()
        self.assertEqual(len(everything), len(FX_TYPES))
        for code in FX_TYPES:
            fixed = FX_ENUM_VALUES.get(code, {})
            text = _param_lines(code)
            for p in everything[code]:
                if p["name"] in fixed:
                    continue
                with self.subTest(code=code, name=p["name"]):
                    self.assertIsNone(p["values"])
                    self.assertTrue(all("one of" not in ln for ln in text[p["name"]]))

    def test_a_line_as_printed(self):
        self.assertIn("   4  Lo Freq                default 20  one of 20 30 60 100\n",
                      _out("fx-types", "P1A"))

    def test_the_listing_of_all_types_lists_no_values(self):
        want = "".join(
            f"  {c:6} {decode_fx(c):22} slots {'1-8' if c in FX_SIDE_RACK_TYPES else '1-4'}  "
            f"{len(_fx.param_names(c))} params\n" for c in FX_TYPES)
        got = _out("fx-types")
        self.assertEqual(got, want)
        self.assertNotIn("one of", got)


class UnknownCodeTest(unittest.TestCase):
    def test_text_and_json_refuse_with_one_message(self):
        for code in ("NOPE", "plat", ""):
            for form in ([], ["--json"]):
                with self.subTest(code=code, form=form):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        rc = main(["fx-types", code, *form])
                    self.assertEqual((rc, out.getvalue(), err.getvalue()),
                                     (1, "", f"x32scene: unknown FX type {code!r}\n"))


if __name__ == "__main__":
    unittest.main()
