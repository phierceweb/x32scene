"""An edit command given as text, for the commands that make one somewhere other than in a file."""

from __future__ import annotations

import shlex

from pw_foundation.exceptions import InvalidInputError

from ._cli_snippet import parse_edit


def screened_edit(text: str, *, said: str, refused: dict[str, str], instead: str, no_out: str):
    """``parse_edit``, first refusing a command of ``refused`` (its why, then ``instead``) and an
    output (``no_out``). ``said`` is what the text is called."""
    try:
        words = shlex.split(text)
    except ValueError as e:
        raise InvalidInputError(f"bad {said} {text!r}: {e}") from e
    if words and (why := refused.get(words[0])):
        raise InvalidInputError(f"{said} cannot run {words[0]}: {why}; {instead}: {text!r}")
    if any(word == "-o" or word.startswith("--out") for word in words):
        raise InvalidInputError(f"{said} takes no -o; {no_out}: {text!r}")
    if "-oo" in words:   # which argparse reads as -o
        text = shlex.join("oo" if word == "-oo" else word for word in words)
    return parse_edit(text, "scene.scn", said=said)   # set-headamp asks for a scene by name
