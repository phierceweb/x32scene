"""The snippet subcommand: a delta between two scenes, edits applied to one, or one mix or
one filter's slice as it is."""

from __future__ import annotations

import contextlib
import dataclasses
import io
import os
import shlex
import sys

from pw_foundation.exceptions import InvalidInputError

from . import _views
from ._cli_files import load_checked, read_checked, refuse_overwrite
from ._cli_inplace import IN_PLACE, apply_edit
from ._cli_strips import NOT_IN_SNIPPET, STRIP_COMMANDS
from .model import Scene
from .services import buslink as _buslink
from .services import snippet_filter as _filter
from .services import snippets as _snippets
from .services import transplant as _transplant


def parse_edit(text: str, scene: str):
    """Parse one ``--edit`` string ("set-eq 5 2 --gain 3") as the matching edit command,
    with the scene and a placeholder output supplied here rather than by the user."""
    from ._parsers import _build_parser   # local: _parsers imports nothing from here
    words = shlex.split(text)
    if words[:1] == ["set-bus-link"]:
        raise InvalidInputError(
            "--edit cannot run set-bus-link: a snippet cannot carry /config/buslink, so it "
            "would load the reshaped sends and pans onto a pair whose link state has not "
            f"changed; run set-bus-link SCENE BUS on|off -o OUT.scn and load that scene: {text!r}")
    if words[:1] and words[0] in STRIP_COMMANDS:
        raise InvalidInputError(f"--edit cannot run {words[0]}: {NOT_IN_SNIPPET}; run it on "
                                f"the scene with -o OUT.scn and load that scene: {text!r}")
    if not words or words[0] not in IN_PLACE:
        raise InvalidInputError(f"--edit must start with one of {sorted(IN_PLACE)}: {text!r}")
    if "-o" in words or "--out" in words:
        raise InvalidInputError(f"--edit takes no -o; the snippet is the output: {text!r}")
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            args = _build_parser(None).parse_args([words[0], scene, *words[1:], "-o", "-"])
    except SystemExit:
        raise InvalidInputError(f"bad --edit {text!r}: {err.getvalue().strip().splitlines()[-1]}") from None
    return args


def _carried_edit(sc: Scene, text: str, parsed) -> str:
    """apply_edit, refused when it changes a line a snippet cannot carry: the snippet would
    load the edit's other lines without it."""
    before = Scene.parse(sc.dump())
    row = apply_edit(sc, parsed)
    lost = _snippets.make_snippet(before, sc, "").skipped
    if lost:
        scope = ", or leave that scope out with --scope" if parsed.cmd == "apply-preset" else ""
        raise InvalidInputError(
            f"--edit {text!r} writes {', '.join(lost)}, which a snippet cannot carry; run "
            f"{parsed.cmd} on the scene with -o OUT.scn and load that scene{scope}")
    return row


def snippet_name(out: str, name: str | None = None) -> str:
    """The name a snippet written to ``out`` carries, ``name`` or the file's stem; refused
    here, before anything is written, when its header could not carry it."""
    name = name or os.path.splitext(os.path.basename(out))[0]
    try:
        _snippets.check_name(name)
    except ValueError as e:
        raise InvalidInputError(str(e)) from e
    return name


def warn_name(name: str) -> None:
    """Warn on stderr when X32-Edit would list ``name`` cut short."""
    if (warning := _snippets.name_warning(name)) is not None:
        print(f"x32scene: warning: {warning}", file=sys.stderr)


def _typed_filter(args, name: str) -> _snippets.SnippetHeader:
    """The header --filter and --strips spell."""
    header = _filter.header_from_names(name, args.filter, args.strips)
    gated = header.eventtyp & _filter.STRIP_CATEGORIES
    if gated and not (header.channels or header.auxbuses or header.maingrps):
        first = header.describe()["filters"][0]
        raise InvalidInputError(f"{first} is recalled per strip: name the strips with "
                                "--strips, such as --strips ch1-8,bus9-10")
    return header


def _read_filter(path: str, name: str) -> _snippets.SnippetHeader:
    """The filter in the header of the snippet at ``path``, as it is, under ``name``."""
    like = _snippets.read_header(read_checked(path))
    if like is None:
        raise InvalidInputError(f"--like {path}: its first line is no snippet header")
    return dataclasses.replace(like, name=name)


def _run_filtered(args, name: str) -> int:
    """One scene's lines under a filter, typed by name or read from a snippet's header; the
    header written is that filter."""
    like = args.like is not None
    if like and (args.filter or args.strips):
        raise InvalidInputError("--like is the whole filter: not with --filter or --strips")
    if not like and not args.filter:
        raise InvalidInputError("--strips names the strips of a --filter: add the categories, "
                                'such as --filter "Send 9-12"')
    if len(args.scenes) != 1 or args.edit or args.bus or args.only:
        raise InvalidInputError(f"{'--like' if like else '--filter'} takes one scene, and "
                                "not --edit, --bus or --only")
    header = _read_filter(args.like, name) if like else _typed_filter(args, name)
    refuse_overwrite(args.out, args.scenes[0], *([args.like] if like else []), force=args.force)
    snip = _filter.filtered_snippet(load_checked(args.scenes[0]), header)
    if len(snip.scene.lines) == 1:
        raise InvalidInputError(f"the filter selects no line of {args.scenes[0]}")
    snip.scene.save(args.out)
    warn_name(name)
    _views.cmd_snippet(snip, args.out)
    return 0


def run_snippet(args) -> int:
    """Write the snippet; a refusal raises, nothing written."""
    name = snippet_name(args.out, args.name)
    if args.filter or args.strips or args.like is not None:
        return _run_filtered(args, name)
    absolute = len(args.scenes) == 1 and not args.edit and (args.bus or args.only)
    if len(args.scenes) != (1 if args.edit or absolute else 2):
        raise InvalidInputError("snippet takes two scenes (a delta), one scene with --edit, "
                                "or one scene with --bus/--only/--filter/--like (those lines "
                                "as they are)")
    # an --edit can name a preset to load: an input the arguments do not reveal, so
    # every edit is parsed before the guard runs
    edits = [parse_edit(text, args.scenes[0]) for text in args.edit]
    presets = [e.preset for e in edits if getattr(e, "preset", None)]
    refuse_overwrite(args.out, *args.scenes, *presets, force=args.force)
    base = load_checked(args.scenes[0])
    if absolute:
        base = Scene([base.lines[0]], True)   # every selected line, not just what moved
    rows = []
    if args.edit:
        edited = Scene.load(args.scenes[0])   # same file as base, already checked
        rows = [_carried_edit(edited, text, parsed)
                for text, parsed in zip(args.edit, edits, strict=True)]
    else:
        edited = load_checked(args.scenes[-1])
    only = None
    if args.bus or args.only:
        keep = set()
        for bus in args.bus:
            keep.update(_transplant.bus_mix_paths(edited, bus))
        keep.update(_transplant.glob_paths(edited, args.only))
        only = keep.__contains__
    snip = _snippets.make_snippet(base, edited, name, only)
    if len(snip.scene.lines) == 1:
        raise InvalidInputError("no changes to write")
    snip.scene.save(args.out)
    warn_name(name)
    for row in rows:
        print(row)
    _views.cmd_snippet(snip, args.out)
    _views.warn_relinked(
        _buslink.relinked_pairs(base, edited, [ln.path for ln in snip.scene.lines]))
    return 0
