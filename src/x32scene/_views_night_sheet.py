"""``night.md``, the sheet for the desk that ``show-setup`` writes beside the show. Presentation
only, like the report it shares its words with."""

from __future__ import annotations

import os
import re
import shlex

from ._views_moves import moves_by_strip
from ._views_night import alike, and_list, carrying, leaving, left_moves, named_sources
from ._views_report import table_lines
from .orchestrators._night_schema import BASE
from .orchestrators.show_night import Night, counted
from .services.changeover import Row
from .services.snippet_filter import spelled
from .services.strip_moves import mix_names, strip_moves

_SENDS = {"Send 1-8": range(1, 9), "Send 9-12": range(9, 13), "Send 13-16": range(13, 17)}
_CARRIES = {"strip": "everything", "Preamp HA": "preamp", "Config": "name, colour, source",
            "EQ": "eq", "Gate & Comp": "gate, comp", "Insert": "insert",
            "Groups": "DCA and mute groups", "Fader, Pan": "fader, pan", "Mute": "mute",
            "Send M/C, LR": "main LR and M/C", "Send Matrix": "matrix sends"}
_WHOLE = {"ch": "all channels", "auxin": "all aux ins", "fxrtn": "all FX returns",
          "bus": "all buses", "mtx": "all matrices", "dca": "all DCAs", "main/st": "main LR",
          "main/m": "main M/C"}


def _rows(night: Night) -> list[str]:
    def cells(row: Row) -> list[str]:
        filters, strips = spelled(row.slice.header)
        own = ", ".join(_CARRIES.get(name, name) for name in filters if name not in _SENDS)
        buses = [n for name in filters for n in _SENDS.get(name, ())]
        sends = f"sends into {and_list(mix_names(night.base.scene, buses))}" if buses else ""
        where = [_WHOLE.get(s) or re.sub(r"(?<=[a-z])(?=\d)", " ", s, count=1) for s in strips]
        return [str(row.number), row.name, row.band, "; ".join(filter(None, (own, sends))),
                ", ".join(where), str(len(row.lines))]

    return table_lines(["Row", "Name", "Cut from", "Carries", "On", "Lines"],
                       [["1", night.plan.base_name, BASE, "the whole desk", "", ""],
                        *map(cells, night.rows)])


def _block(lines: list[str]) -> list[str]:
    return ["```", *(line.removeprefix("  ") for line in lines), "```", ""]


def _left(night: Night) -> list[str]:
    out = [line for by, into, left in alike(night, lambda left: left.accepted)
           for line in [f"{leaving(by, left.accepted, into)}:", "",
                        *_block(left_moves(night, into[0], left.accepted))]]
    return ["The plan accepts these. They stay as that band's rows set them until row 1 is fired.",
            "", *out] if out else ["Nothing.", ""]


def _missed(night: Night) -> list[str]:
    out = []
    for key, band in night.bands.items():
        if missed := band.not_carried:
            out += [f"{key}, {counted(len(missed), 'line')}:", "", *_block([
                *moves_by_strip(strip_moves(band.reference, missed), "desk"),
                *carrying(band.carrier, [key], "them" if len(missed) > 1 else "it",
                          protects=bool(night.plan.protect))])]
    return ["Where a band's scene differs from what its rows leave on the desk; the desk's value is "
            "in brackets.", "", *out] if out else [
            "Nothing: each band's rows leave the desk as its scene has it.", ""]


def _commands(night: Night, plan: str, folder: str) -> list[str]:
    def block(lead: str, commands: list[list[str]]) -> list[str]:
        return [lead, "", *_block([shlex.join(["x32scene", *words]) for words in commands])]

    run_from = [] if os.path.isabs(plan) and os.path.isabs(folder) else [
        f"Run these from `{os.getcwd()}`.", ""]
    return [*run_from,
            *block("Fire row 1 first, for the first band of the night and for one that comes up wrong:",
                   [["show-go", plan, key, "--reset"] for key in night.bands]),
            *block("Change over to a band:", [["show-go", plan, key] for key in night.bands]),
            *block("Keep what the desk now holds, as a band's:",
                   [["show-save", plan, key] for key in night.bands]),
            *block("Keep it as the base's, after row 1 and with no band's rows fired since:",
                   [["show-save", plan, BASE]]),
            *block("Put a band on the desk without the show in its memory:",
                   [["load", os.path.join(folder, f"{key}.state.scn")] for key in night.bands]),
            "Row 1 puts the whole desk back as last saved, and `load` as of when this page was made,",
            "the engineer's own strips included."]


def sheet(night: Night, plan: str, folder: str) -> str:
    """The night on a page; ``plan`` and ``folder`` are its paths as they were typed."""
    shared, named = named_sources(night)
    return "\n".join([
        f"# {night.plan.show}", "",
        f"`{shlex.join(['x32scene', 'show-setup', plan, '-o', folder])}` wrote this page, and "
        "writes it anew on every build.", "", "## Sources", "", *([f"From `{shared}`:", ""] if shared else []),
        *(f"- {key}: `{name}`" for key, name in named), "",
        "## Rows", "", *_rows(night), "",
        "## Bands", "",
        *(f"- {key}: {', then '.join(f'{row.number} {row.name}' for row in band.rows)}"
          for key, band in night.bands.items()),
        "", "## Left behind", "", *_left(night), "## Not carried", "", *_missed(night),
        "## On the night", "", *_commands(night, plan, folder), ""])
