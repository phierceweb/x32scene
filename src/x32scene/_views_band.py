"""What band-setup wrote: the summary line, then every changed path by strip."""

from __future__ import annotations

from ._cli_record import record_lines
from ._views import by_strip_lines
from .model import Scene
from .services.diff import diff


def band_setup_lines(template: Scene, edited: Scene, rep: dict, out: str) -> list[str]:
    lines = [f"applied plan: {rep['lines_changed']} line(s) over "
             f"{len(rep['changed'])} path(s); wrote {out}"]
    for ch, scopes in sorted(rep.get("preset_skipped", {}).items()):
        lines.append(f"ch{ch:02d} preset: skipped {', '.join(scopes)}: its header does not "
                     "flag them present")
    for ch, other in sorted(rep.get("preset_partners", {}).items()):
        lines.append(f"ch{ch:02d} preset: the stereo-linked ch{other:02d} is not given the "
                     "same preset, so it keeps its own processing: a load that reconciles the "
                     f"pair can end at ch{max(ch, other):02d}'s; give ch{other:02d} the same "
                     "preset in the plan")
    for row in rep.get("record", []):
        first, *rest = record_lines(row)
        lines += [f"record {first}", *rest]
    return lines + by_strip_lines(edited, diff(template, edited), frozenset(rep["mirrored"]))
