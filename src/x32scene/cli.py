"""Command-line interface for the X32 scene toolkit (argparse).

Read-only display commands live in _views.py and the file-writing commands in the _cli_*
modules; this module is dispatch plus the exception boundary. Invoked as
`x32scene <subcommand>` (or `python -m x32scene.cli`).
"""

from __future__ import annotations

import os
import sys

from pw_foundation.exceptions import FlowException, InvalidInputError
from pw_foundation.log import get_logger, setup_logging

from . import _json
from . import _json_views
from . import _views
from . import _views_ports as _ports
from . import _views_desk as _vdesk
from . import _views_report as _report
from ._cli_console import config_jacks
from ._cli_desk_scene import load_scene_or_desk
from ._cli_edits import EDIT_COMMANDS, run_edit
from ._cli_files import clean, load_checked, read_checked, start_run
from ._cli_library import run_audit, run_history
from ._cli_live_edit import run_live, run_undo
from ._cli_load import run_load
from ._cli_outputs import refuse_unwritable_outputs
from ._cli_pull import run_pull
from ._cli_snippet import run_snippet
from ._cli_live import run_watch
from ._cli_night import run_show_setup
from ._cli_strips import STRIP_COMMANDS, run_strips
from ._cli_preflight import run_preflight
from ._cli_show import run_show
from ._cli_show_edit import run_show_edit
from ._cli_show_desk import run_show_go, run_show_push, run_show_save
from ._cli_presets import run_presets_diff
from ._parsers import DESCRIPTION, _build_parser
from .services import desk as _desk
from .services import headers as _headers
from .services import matrix as _matrix
from .services import meters as _meters
from .services import osc as _osc
from .services import stage as _stage
from .services.diff import diff as _diff


_SCENE_VIEWS = {
    "info": (_views.cmd_info, _json_views.info_doc),
    "console": (_vdesk.cmd_console, _json.console_doc),
    "buses": (_views.cmd_buses, _json_views.buses_doc),
    "inputs": (_views.cmd_inputs, _json.inputs_doc),
    "record-map": (_views.cmd_record_map, _json.record_map_doc),
    "fx": (_views.cmd_fx, _json.fx_doc),
    "dca": (_views.cmd_dca, _json.groups_doc),
    "explain": (_views.cmd_explain, _json_views.explain_doc),
}


def _parse(argv: list[str]):
    if "set-fader" in argv[:3]:
        # argparse reads a positional "-oo" as "-o o"; let the documented alias through
        argv = ["oo" if a == "-oo" else a for a in argv]
    options = argv[:argv.index("--")] if "--" in argv else argv
    # argparse takes a prefix of a flag, so --des is --desk too
    desk = any(len(word) > 2 and "--desk".startswith(word) for word in options)
    args = _build_parser(DESCRIPTION, desk=desk).parse_args(argv)
    args.words = argv
    return args


def _run(args) -> int:
    start_run(args.kind)
    if args.cmd == "audit" and not args.dir:
        raise InvalidInputError("no scene directory: pass DIR or set X32SCENE_CORPUS")
    needs_ip = args.cmd in ("pull", "live-diff", "desk", "meters", "watch", "load",
                            "show-push", "show-save", "show-go", "live", "undo") or getattr(args, "desk", False)
    if needs_ip and not args.ip:
        raise InvalidInputError("no console IP: pass --ip or set X32SCENE_IP")
    refuse_unwritable_outputs(args)
    if args.cmd in EDIT_COMMANDS:
        return run_edit(args)
    if args.cmd in STRIP_COMMANDS:
        return run_strips(args)
    if args.cmd == "watch":
        return run_watch(args)
    if args.cmd == "load":
        return run_load(args)
    if args.cmd == "live":
        return run_live(args)
    if args.cmd == "undo":
        return run_undo(args)

    if args.cmd == "audit":
        return run_audit(args)
    if args.cmd == "presets-diff":
        return run_presets_diff(args)
    if args.cmd == "preflight":
        return run_preflight(args)
    if args.cmd == "meters":
        try:
            peaks = _meters.read_meters(args.ip, _meters.WHAT[args.what], seconds=args.seconds)
        except _osc.OscError as e:
            print(f"meters failed: {e}", file=sys.stderr)
            return 2
        sc = load_checked(args.scene) if args.scene else None
        if args.json:
            _json.dump(_json.meters_doc(peaks, sc))
        else:
            _vdesk.cmd_meters(peaks, sc, show_all=args.all)
        return 0
    if args.cmd == "desk":
        try:
            info = _desk.read_desk(args.ip, timeout=args.timeout, library=not args.no_library)
        except _osc.OscError as e:
            print(f"desk read failed: {e}", file=sys.stderr)
            return 2
        if args.json:
            _json.dump(_json.desk_doc(info))
        else:
            _vdesk.cmd_desk(info)
        return 0
    if args.cmd in ("pull", "live-diff"):
        return run_pull(args)
    if args.cmd == "ports":
        physical = config_jacks(args)
        sc = load_scene_or_desk(args)
        stage = _stage.load_stage(args.stage) if args.stage else None
        if args.json:
            _json.dump(_json.ports_doc(sc, args.bank, stage, physical=physical))
        else:
            _ports.cmd_ports(sc, physical, bank=args.bank, stage=stage)
        return 0
    if args.cmd == "iem":
        sc = load_scene_or_desk(args)
        if args.json:
            _json.dump(_json.iem_doc(sc, args.bus))
        else:
            _views.cmd_iem(sc, args.bus)
        return 0
    if args.cmd == "diff":
        a, b = load_checked(args.a), load_checked(args.b)
        if args.json:
            _json.dump(_json.diff_doc(_diff(a, b), b))
        elif args.by_strip:
            _views.cmd_diff_by_strip(a, b)
        else:
            _views.cmd_diff(a, b)
        return 0
    if args.cmd == "report":
        physical = config_jacks(args)
        stage = _stage.load_stage(args.stage) if args.stage else None
        _report.cmd_report(load_scene_or_desk(args), physical, stage)
        return 0
    if args.cmd == "iem-matrix":
        sc = load_scene_or_desk(args)
        if args.compare:
            m = _matrix.compare(sc, load_checked(args.compare), args.buses)
        else:
            m = _matrix.iem_matrix(sc, args.buses, all_rows=args.all)
        if args.json:
            _json.dump(_json.iem_matrix_doc(m))
        else:
            _report.cmd_iem_matrix(m)
        return 0
    if args.cmd == "history":
        return run_history(args)
    if args.cmd == "snippet":
        return run_snippet(args)
    if args.cmd == "vocab":
        if args.json:
            _json.dump(_json.vocab_doc(args.what, args.key))
        else:
            _vdesk.cmd_vocab(args.what, args.key)
        return 0
    if args.cmd == "fx-types":
        if args.json:
            _json.dump(_json.fx_types_doc(args.code))
        else:
            _vdesk.cmd_fx_types(args.code)
        return 0
    if args.cmd == "header":
        doc = _headers.decode_header(read_checked(args.file))
        if doc is None:
            raise InvalidInputError(f"{args.file}: no header line")
        if args.json:
            _json.dump(doc)
        else:
            _views.cmd_header(doc)
        return 0
    if args.cmd == "show":
        return run_show(args)
    if args.cmd == "show-setup":
        return run_show_setup(args)
    if args.cmd == "show-edit":
        return run_show_edit(args)
    if args.cmd == "show-push":
        return run_show_push(args)
    if args.cmd == "show-save":
        return run_show_save(args)
    if args.cmd == "show-go":
        return run_show_go(args)
    view, doc = _SCENE_VIEWS[args.cmd]
    sc = load_scene_or_desk(args)
    if args.json:
        _json.dump(doc(sc))
    else:
        view(sc)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: pw-foundation logging + exception boundary. Console stays quiet
    (runs log at debug); set ``LOG_FILE=path`` for a JSON-lines audit trail."""
    setup_logging(app_logger_name="x32scene")
    start_run()
    log = get_logger("x32scene")
    argv = list(sys.argv[1:] if argv is None else argv)
    log.debug("invoke", argv=argv)
    try:
        args = _parse(argv)
        rc = _run(args)
        sys.stdout.flush()  # surface a closed pipe here, not at interpreter shutdown
    except BrokenPipeError:
        # reader closed early (`| head`): drop the shutdown flush so it can't tail
        # a traceback onto otherwise clean output
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except _osc.OscError as e:
        log.debug("error", error=str(e), exc_info=True)
        print(f"x32scene: {args.cmd} failed: {clean(e)}", file=sys.stderr)
        return 2
    except (FlowException, OSError, ValueError, KeyError, IndexError) as e:
        log.debug("error", error=str(e), exc_info=True)
        print(f"x32scene: {clean(e)}", file=sys.stderr)
        return 1
    log.debug("done", rc=rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
