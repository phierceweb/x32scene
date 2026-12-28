"""CLI glue for ``show-edit``: one change in the scene behind every band of a night."""

from __future__ import annotations

import contextlib
import shlex
from collections.abc import Iterator
from pathlib import Path

from pw_foundation.exceptions import FlowException, InvalidInputError

from . import _views_show_edit as _view
from ._cli_files import clean, write_all
from ._cli_inplace import apply_edit
from ._cli_snippet import parse_edit
from ._cli_strips import STRIP_COMMANDS
from ._views import by_strip_lines
from ._views_band import band_setup_lines
from ._views_night import and_list
from .model import Scene
from .orchestrators import band_swap as _band_swap
from .orchestrators import show_change as _change
from .orchestrators._plan_files import load_plan
from .orchestrators.show_change import Step
from .orchestrators.show_night import Night, Source, build_night, pull_path
from .services import transplant as _transplant
from .services.diff import diff

_NOT_EDITS = {
    "set-bus-link": "it changes a link line, which no row but row 1 can bring to the desk",
    "move-inputs": "it moves the inputs under the channels, and the head amps with them",
} | dict.fromkeys(STRIP_COMMANDS, "the plan's own strips would no longer name the ones it means")


@contextlib.contextmanager
def _said_of(where: str, *more: type[Exception]) -> Iterator[None]:
    """Name ``where`` in what a step is refused for."""
    try:
        yield
    except (FlowException, KeyError, IndexError, ValueError, OSError, *more) as e:
        raise InvalidInputError(f"{where}: {clean(e)}") from e


def _copying(args, night: Night) -> Step:
    """``--from`` with its ``--bus`` and ``--path``, as ``transplant`` carries them."""
    (key,) = args.source
    src = _change.source(night, key).scene
    if not (args.bus or args.path):
        raise InvalidInputError("nothing to copy: --from takes --bus or --path")
    for bus in args.bus:
        _transplant.bus_mix_paths(src, bus)
    for pattern in args.path:
        if not any(path.startswith("/") for path in _transplant.glob_paths(src, [pattern])):
            raise InvalidInputError(f"--path {pattern!r} matches no line of {key}'s scene")

    def step(to: str, source: Source) -> tuple[Scene, list[str]]:
        scene = source.scene
        with _said_of(f"{to}'s scene"):   # under its own header, which '*' matches too
            carried = _transplant.transplant(Scene([scene.lines[0], *src.lines[1:]]), scene,
                                             buses=args.bus, globs=args.path)
        return scene, [f"carried {len(carried)} line(s) from {key}'s scene"]
    return step


def _editing(args, night: Night) -> Step:
    """``--edit``, each as its command does it on one scene."""
    edits = [(text, _parsed(text)) for text in args.edit]

    def step(to: str, source: Source) -> tuple[Scene, list[str]]:
        said = []
        for text, parsed in edits:
            with _said_of(f"{to}'s scene: --edit {text!r}"):
                said += apply_edit(source.scene, parsed).split("\n")
        return source.scene, said
    return step


def _parsed(text: str):
    """``parse_edit``, with what it refuses in the words of a snippet refused here first."""
    try:
        words = shlex.split(text)
    except ValueError as e:
        raise InvalidInputError(f"bad --edit {text!r}: {e}") from e
    if words and (why := _NOT_EDITS.get(words[0])):
        raise InvalidInputError(f"--edit cannot run {words[0]}: {why}; run it on a scene file "
                                f"with -o OUT.scn: {text!r}")
    if any(word == "-o" or word.startswith("--out") for word in words):
        raise InvalidInputError(f"--edit takes no -o; the scene goes into the plan's pulls: {text!r}")
    if "-oo" in words:   # which argparse reads as -o
        text = shlex.join("oo" if word == "-oo" else word for word in words)
    return parse_edit(text, "scene.scn")   # set-headamp asks for a scene by name


def _band_planning(args, night: Night) -> Step:
    """``--band-plan``, applied to each scene as ``band-setup`` does it."""
    (path,) = args.band_plan
    plan = _band_swap.load_plan(path)
    if "title" in plan:
        raise InvalidInputError(f'{path}: "title" would name every scene alike: take it out')
    with _said_of(path, TypeError):
        _band_swap.validate_plan(plan)

    def step(to: str, source: Source) -> tuple[Scene, list[str]]:
        with _said_of(f"{to}'s scene", TypeError):
            edited, rep = _band_swap.build(source.path, plan)
            said = band_setup_lines(source.scene, edited, rep, "")
            strips = by_strip_lines(edited, diff(source.scene, edited))   # the report has its own
        said = said[:len(said) - len(strips)]
        return edited, [said[0].removesuffix("; wrote "), *said[1:]]
    return step


_WAYS = {"--from": _copying, "--edit": _editing, "--band-plan": _band_planning}


def _way(args) -> str:
    """The one way of saying the change ``args`` use."""
    said = {"--from": args.source, "--edit": args.edit, "--band-plan": args.band_plan}
    used = [flag for flag, values in said.items() if values]
    if (args.bus or args.path) and used != ["--from"]:
        raise InvalidInputError("--bus and --path go with --from KEY, the band to copy from, and "
                                "with no other change")
    if len(used) != 1:
        raise InvalidInputError("say the change one way: --from KEY with --bus or --path, "
                                "--edit, or --band-plan" + ("; one run each" if used else ""))
    if used[0] != "--edit" and len(said[used[0]]) > 1:
        raise InvalidInputError(f"one {used[0]} a run: {', '.join(said[used[0]])}")
    return used[0]


def _targets(args, night: Night) -> list[str]:
    every = _change.keys(night)
    for key in [*args.source, *args.to]:
        if key not in every:
            raise InvalidInputError(f"the plan has no band {key!r}: the keys are {and_list(every)}")
    if both := [key for key in args.source if key in args.to]:
        raise InvalidInputError(f"--to {both[0]} is the scene the change is copied --from")
    return [key for key in every if (key in args.to if args.to else key not in args.source)]


def _write(folder: Path, files: dict[Path, Scene]) -> None:
    """All of ``files`` or none, into ``folder``, made if missing and taken away again if so."""
    made = [d for d in (folder, *folder.parents) if not d.exists()]
    try:
        folder.mkdir(parents=True, exist_ok=True)
        write_all([(str(path), scene.dump().encode("utf-8")) for path, scene in files.items()])
    except BaseException as e:
        for d in made:
            with contextlib.suppress(OSError):
                d.rmdir()
        if isinstance(e, OSError):
            raise InvalidInputError(f"{folder}: {e.strerror or e}; nothing written") from None
        raise


def run_show_edit(args) -> int:
    """Exit 1, with nothing written, when a scene refuses the change or the change adds something
    that stops ``show-setup``."""
    way = _way(args)
    night = build_night(load_plan(args.plan))
    if night.plan.pulls is None:
        raise InvalidInputError(f'{args.plan}: the plan needs "pulls", the folder the changed '
                                "scenes are written to")
    targets = _targets(args, night)
    edited = _change.change(night, targets, _WAYS[way](args, night))
    if edited.added.blocking:
        print("\n".join(_view.refused(edited)))
        return 1
    files = {t.key: pull_path(night.plan.pulls, t.key) for t in edited.targets if t.changed}
    said = _view.report(edited, files, args.plan, dry_run=args.dry_run)
    if files and not args.dry_run:
        _write(night.plan.pulls, {files[t.key]: t.scene for t in edited.targets if t.changed})
    print("\n".join(said))
    return 0
