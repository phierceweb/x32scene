"""The public files that describe the live layer name every command that writes to the desk, none
calls it read-only, and `docs/cli.md` names every key of `load --json`."""

import os
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
WRITERS = ("load", "live", "undo", "show-push", "show-save", "show-go")
# each denies that the others write
ONE_WRITER = {
    "README.md": ("one write: `load`", "Nothing else touches the console"),
    "SECURITY.md": ("One command, `load`, writes", "Nothing else sets a parameter"),
    "docs/capabilities.md": ("is the one command that does",),
    "docs/python-api.md": ("Only `load_scene` writes", "the read-only live layer",
                           "`band_swap` is the only one"),
}


def _read(name: str) -> str:
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


def _paragraphs(name: str) -> list[str]:
    return [" ".join(block.split()) for block in _read(name).split("\n\n")]


class LoadDocsTest(unittest.TestCase):
    def test_no_public_file_calls_the_live_layer_read_only(self):
        stale = ("only reads the desk", "live layer is read-only", "never sets a parameter",
                 "and read the live desk over OSC")
        for name in ("SECURITY.md", "README.md", "pyproject.toml"):
            with self.subTest(file=name):
                text = _read(name)
                for phrase in stale:
                    self.assertNotIn(phrase, text)
                self.assertIn("load", text)

    def test_every_command_that_writes_to_the_desk_is_named_where_one_was(self):
        for name, stale in ONE_WRITER.items():
            with self.subTest(file=name):
                blocks = _paragraphs(name)
                for phrase in stale:
                    self.assertNotIn(phrase, " ".join(blocks))
                self.assertTrue([block for block in blocks
                                 if all(f"`{cmd}`" in block for cmd in WRITERS)])

    def test_a_page_that_counts_the_commands_that_write_names_them(self):
        for name in ("README.md", "docs/desk.md"):
            (block,) = [block for block in _paragraphs(name) if "seven commands" in block.lower()]
            for cmd in (*WRITERS, "show-edit --up"):
                with self.subTest(name=name, cmd=cmd):
                    self.assertIn(f"`{cmd}`", block)

    def test_env_example_scopes_the_live_variables_to_every_one_too(self):
        blocks = [block for block in _paragraphs(".env.example") if "`pull`" in block]
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            for cmd in WRITERS:
                with self.subTest(block=block, cmd=cmd):
                    self.assertIn(f"`{cmd}`", block)

    def test_cli_md_names_every_json_key(self):
        from tests.test_docs import _rows
        from x32scene._json import load_doc
        from x32scene.services.load import LoadResult
        row = _rows()["load"][0]
        for key in load_doc("a.scn", LoadResult()):
            with self.subTest(key=key):
                self.assertIn(f"`{key}`", row)

    def test_the_top_level_help_names_loading(self):
        from x32scene._parsers import DESCRIPTION
        self.assertIn("load", DESCRIPTION)


if __name__ == "__main__":
    unittest.main()
