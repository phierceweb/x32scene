# Using x32scene from Python

The library behind the CLI. Every command in [cli.md](cli.md) is a thin presentation layer
over these calls, so anything the CLI does is available in a script — and a few things that
are only sensible in code, like applying one transform across a directory of scenes.

This page is the map, not an inventory. Read the module's own docstrings for exact
signatures; they are the reference, and they do not go stale.

---

## Table of contents

- [The layers](#the-layers)
- [Scene and Line](#scene-and-line)
- [The one invariant](#the-one-invariant)
- [Services](#services)
- [Orchestrators](#orchestrators)
- [What the library does not do](#what-the-library-does-not-do)
- [Worked examples](#worked-examples)
- [Adding a new operation](#adding-a-new-operation)

## The layers

| Layer | Import | What lives there |
|---|---|---|
| Model | `from x32scene import Scene, Line` | parse, address, edit and dump a file |
| Tables | `x32scene.tables`, `x32scene.tables_fx`, `x32scene.tables_steps`, `x32scene.tables_routing`, `x32scene.tables_lines` | the console's enumerations and token formats; the tokens each `/config/routing` block accepts (`routing_vocab(key, block)`, re-exported by `tables`); the steps the desk keeps a value on (`nearest_steps(path, args, i)`); the path of every line a scene holds, in the desk's order (`SCENE_PATHS`) |
| Services | `x32scene.services.<name>` | one concern each: transforms, routing, presets, fx, iem, diff, snippets, preflight, osc … |
| Orchestrators | `x32scene.orchestrators.<name>` | multi-step workflows: `band_swap` (plan → apply → verify → save), a night of several bands on one desk in `show_night`, `show_change`, `show_desk` and `show_band`, and an edit of the running desk in `live` and `undo` |

Import from the layer you need. `x32scene.cli` and the `_views*` modules are the CLI's own
presentation and exception boundary — do not import them; they print and raise for a
terminal.

**The library never logs and never prints.** It raises `ValueError` / `KeyError` for a bad
value or a missing path and leaves the decision to the caller. Logging and the pw-foundation
exception boundary are adopted at the CLI only.

## Scene and Line

```python
from x32scene import Scene

sc = Scene.load("scene.scn")        # or Scene.parse(text)
line = sc.get("/ch/01/mix")         # Line | None — the path is the index
line.args                           # ['ON', '-4.8', 'ON', '+0', 'OFF', '-oo']
line.set_arg(1, "-3.0")             # marks the line dirty; only dirty lines are rebuilt
sc.save("out.scn")                  # atomic write, LF endings; OSError names out.scn
```

`Line.set_args(values)` replaces every value at once, and `Line.take(other)` adopts another
line's text verbatim, spacing included. Both return whether the line changed and leave it
untouched when it already matches. They raise ValueError, with the line as it was:
`set_args` for a token `set_arg` refuses or a count other than the line's own
(`resize=True` takes any count), `take` for a line of another path. Never assign `args`,
`raw` or `dirty` directly: that skips the token check, and the three stop agreeing.

`Scene.find(prefix)` returns every line whose path starts with a **prefix** — `"/headamp/"`,
`"/ch/01/"`. It is not a glob; a trailing `*` matches nothing. `Line.dirty` says whether a
line has been changed — `band_swap` counts them to report how much a plan moved.

`Line.padded_fields()` gives the values with the whitespace the desk wrote in front of each;
`model.put_field` replaces one and `Line.set_fields` writes them back, leaving the rest of
the line's spacing, trailing spaces included, as it was. `set_fields` raises ValueError when
a replaced value would change how the line splits into tokens.

`model.field_int(line, n)` and `model.field_float(line, n)` read value `n` (1-based) as the
console writes a number, and raise ValueError naming the line, the field and the token for
anything else; `field_int(..., signed=True)` also takes a leading minus.
`model.slot_number(tok)` is the whole number a token of ASCII digits with no sign holds, and
None for any other token or for one too long for Python to convert.

Address a line by its **exact path**. `/outputs/main/01` and `/outputs/main/01/delay` share
a prefix, and a startswith match over `/ch/01/mix` also catches all sixteen of its sends.

## The one invariant

`Scene.parse(text).dump() == text`

Every line is stored verbatim and rebuilt only when a transform changes it. That is what
makes an edit provable: the output differs from its source by exactly the intended lines,
and `diff` lists every one whose values changed. `diff` compares tokens as they are spelled
and ignores column spacing; for a byte-level check compare `dump()` itself. Any change that
breaks round-trip on a real file is a bug regardless of what else it fixes.

Two things round-trip does **not** prove, both of which have bitten:

- **Field-count shape.** A five-field even-bus send line round-trips while being a line
  no console ever wrote. So does a three-field `rec` output. See
  [format.md](format.md#bus-sends--and-the-oddeven-field-count-invariant).
- **Semantic correctness.** Only the console proves that. See
  [console-behavior.md](console-behavior.md).

## Services

One concern per module. The ones a script reaches for first:

| Module | Does |
|---|---|
| `transforms` | names, faders, mutes, pan, LR assign, head amps (`headamp_gain_token(db)` gives the token for a multiple of 0.5 from -12 to +60), output taps; a strip's scribble colour and icon: `set_scribble(sc, strip, colour=None, icon=None, linked=None)`, the colour mirrored to a linked partner and the icon not, and `colour_token(text)`, a token or a plain name in either case to the token |
| `groups` | DCA and mute-group membership: `dca_members(sc)`, `mute_members(sc)` and `dca_names(sc)` read it; `set_dca(sc, strip, dca, on, linked=None)` and `set_mute_group(sc, strip, group, on, linked=None)` set it, mirrored to a stereo-linked partner while the `fdrmute` link preference is ON, and return the strip paths edited |
| `stagebox` | channels moved onto AES50 stage-box inputs, head amps travelling with them |
| `channelfx` | EQ bands, low cut, compressor, gate — the per-strip processing; `set_eq_on(sc, strip, on, linked=None)` switches the whole EQ |
| `preamp` | a channel's or aux-in's trim and polarity: `set_preamp(sc, strip, trim=None, invert=None, linked=None)`, mirrored under `hadly`; `trim_token(db)` gives the token for a multiple of 0.5 from -18 to +18 |
| `headamp` | a head amp's gain and +48V, mirrored under `hadly`: `set_channel_headamp(sc, ch, gain_db=None, phantom=None, linked=None)` by a channel that reads it, `set_input_headamp(sc, source, gain_db=None, phantom=None, linked=None)` by its local or AES50 input (`"aes50-b 7"`, or 1–128); both return the `/headamp` paths edited, the addressed one first. `headamp_targets(sc, idx, linked=None)` gives the indexes an edit of `/headamp/NNN` writes: `idx`, then the head amp of the linked partner of each channel that reads it. `transforms.set_headamp` writes one line and never mirrors |
| `routing`, `routing_out`, `routing_edit`, `routing_userpatch` | resolve a channel to its source through the bank `/config/routing` selects (`input_bank(sc)`, `IN` or `PLAY`; `bank=` on `unwritten_in_block`, `uin_in_index` and `resolve_in_slot_number` reads the other) and the record map; the outputs a bus feeds, the jack and the AES50 or card destination carrying a main output, every strip and destination a user-in slot feeds (`user_in_readers`), and every destination a user-out slot feeds (`user_out_readers`); set inputs, outputs and routing banks (`routing_edit`), and the user patch (`routing_userpatch`): a user-in slot's source (`set_user_in(sc, slot, source)`, which returns the source before and after in words) and a card record track's through its user-out slot (`set_record`, `record_slot`, `encode_out_source`, `record_row`) |
| `iem` | monitor mixes: one send, a whole mix copied, pair-aware targets; `set_send_tap(sc, strip, bus, tap, linked=None)` writes a send's tap point on the odd bus's line and returns every path written |
| `buses` | `channel_names(sc)` and `bus_names(sc)` by number; `bus_rows(sc) -> list[BusRow]`, each mix bus's name, its pair's link, the FX slot and type it feeds, and its sends counted by tap |
| `buslink` | link or unlink a stereo bus pair as the desk does: `set_bus_link(sc, bus, on) -> BusLinkEdit`; `relinked_pairs(a, b, paths)` for the pairs whose link differs that `paths` carry a line of |
| `stripmove` | reorder channel strips: `permute_channels(sc, {old: new}) -> StripMove` (the moves, each `RemappedRef(path, field, before, after)`, the changed paths), all-or-nothing with a ValueError naming every refusal; `swap_mapping(a, b)` and `move_mapping(frm, to)` build a mapping; `unexpected_changes(before, after, move)` is the check it runs before writing |
| `transplant` | carry chosen lines from one scene into another |
| `presets` | `.chn` extract/apply, with the head-amp index remapped; `mirrored_sends(sc, ch, text, scopes)` the sends an apply writes from a stereo-linked bus partner's line |
| `preset_header` | a `.chn` header's flag model and what it selects: `preset_header(name, present, active)` builds a header line, `header_sections(text)` what one declares, `header_scopes(text)` the scopes the flags mark present (None when headerless or the header has no flag mask), `preset_selects(text, scopes) -> Callable[[str], bool]` the predicate an apply writes a bare preset path by (`selects("/eq/1")`), `unflagged_scopes(text, scopes)` what an apply skips, `body_lines(text)` every line but the header |
| `preset_library` | a folder of `.chn` against a scene: `check_library(sc, dir) -> list[PresetCheck]`; `extract_library(sc) -> (presets, unnamed, shared)` for one preset per named channel, skipping every channel on a shared file name |
| `fx` | effect types, sources and parameters by name |
| `snippets` | build a `.snp` from a delta, with the header masks derived from the body; `read_header(text).covers(path)` says whether the desk's recall of a snippet applies a path (None for one no snippet carries); `snippet_lines(line)` is the one or more lines a snippet holds a scene line as, and `field_of(path)` the scene line and field one of those came from |
| `snippet_filter` | `header_from_names(name, filters, strips)` spells a snippet header from category and strip names, the inverse of `SnippetHeader.describe()`; `filtered_snippet(scene, header)` is every line of a scene that filter covers, head amps by the channel mask |
| `recall` | what recalling a snippet slot does: `apply_snippet(state, snippet) -> list[str]` puts its lines into a scene, or none of them with a ValueError, and returns the paths whose value moved; `differs(want, desk) -> list[Change]` is what of one scene another does not hold, a value on the desk's nearest step counted as held. Paths are in the form a snippet writes them, one per field of a strip's mix line |
| `changeover` | bands sharing a desk: `cut(base, source, number=, band=, header=) -> Row` cuts one row of the cue list from a band's own scene, `reference(base, rows)` is the desk once they are fired, `leaves(base, rows, into, accept=()) -> Leaves` the lines one band leaves in another, `split_pairs(links, source, row)` the stereo pairs a row writes one side of or unequal, `not_carried(source, state)` where a band's scene differs from what its rows reach, and `carrier(source, paths, protect, links) -> Carrier` the filter of a row that would carry given lines |
| `strays` | `strays(want, desk, rows, bands, protect, told=()) -> Strays`: where a pulled desk differs from what a band's rows make, sorted into lines one of those rows writes, lines another band left, the engineer's own, and lines moved on the desk |
| `alike` | whether a setting of a scene is the same thing on a desk: `alike(line, field, scene, desk) -> bool` (a head amp's gain is the gain of the channel that reads it, a parameter that of the effect in its slot, a source the input its slot gives) and `owners(scene, desk) -> dict[int, int]`, the channel each head amp belongs to |
| `strip_moves` | `strip_moves(scene, changes) -> list[StripMoves]`: changed lines told strip by strip as faders, mutes and mixes by name, a linked bus pair as one mix |
| `diff` | `diff(a, b) -> list[Change]` — one per path whose tokens differ as spelled, or that only one side has; spacing is not compared |
| `show`, `show_check` | `read_show(text) -> Show`, `build_show(...)` for a `.shw` and its companions; `check_show(show, stem, read) -> list[Finding]` fails a file with no `show` line (`Show.has_show_line`), checks the cues and each `companion(stem, entry)` file, with `read(name)` raising FileNotFoundError for an absent one |
| `audit` | a scene library: `load_library(dir) -> (scenes, errors)`, `check_invariants(lib)`, and each change down the chronology in `routing_drift(lib)` and `record_patch_drift(lib)` |
| `preflight`, `stage` | check a scene against a config and a sidecar |
| `preflight_regen` | the config a scene satisfies: `regenerate(sc, source, generated, console=None) -> dict`, with `monitor.physical_outputs` and `require_reachable` only when `console` names a model; `dumps(doc)` is the stable file text |
| `console_models` | `console_model(name)` for the `/xinfo` model string (`X32RACK` or `"X32 Rack"`, any case) and `main_jacks(name)` for how many `/outputs/main` have a rear jack (0 on X32 Core and M32C); ValueError for an unknown model |
| `osc`, `osc_pull`, `desk`, `meters` | the part of the live layer that reads: the wire and the `watch` socket; the `/node` pull (`pull_lines`, `pull_scene_like`, and `pull_whole_scene`, which raises OscError when a path stays unanswered; `blank_scene(name)` is the reference that asks for every line); what the desk holds; meters |
| `load`, `load_keep` | `load_scene(target, ip, port=, timeout=, passes=3, sleep=, keep=None, first_write=None) -> LoadResult`: writes each line the desk does not hold with a `/` root write, reads every line of the file back, and writes again what still differs, `passes` times at most; the result's `passes` are the paths written per pass, `stuck` the `Change`s (the file's line, the desk's) left after the last pass, `rounded` the `Change`s of lines held with a value on the desk's nearest step (`tables_steps`), `unanswered` the paths never read back, `written` the count, `error` the message when the desk stopped answering or a send failed after writes went out, `interrupted` when Ctrl-C did, and `ok` when the desk holds the file. `first_write(changes)` is called with the lines about to be written for the first time, before they are. `keep=Keep(buses=[13], globs=['/ch/29/*'])` leaves those paths as the desk holds them (`Keep.resolve` names them, widened to each line the desk copies a write onto): never written, read back with the rest, the result's `kept` as `(what, paths)` and `moved` the `Change`s (the desk's line before, after) for kept paths that changed during the load, by a copy of a write or by hand; those and kept paths the first read or the last missed, which join `unanswered`, clear `ok`. Raises `Unloadable`, a ValueError, before the desk is contacted, for a file `refuse_unloadable(target)` refuses (the CLI's list: not a scene or snippet, a line that is not a scene or snippet parameter, a group the header marks safe, a snippet line outside its masks, no parameter lines, no final newline) or a bus outside 1–16 or a pattern no line matches (`Keep.check`); before any write for what `Keep.resolve` refuses (a `--keep-bus` mix with no line in the file, a link change on a pair a kept line belongs to, a `/config/linkcfg` preference the load would change that gates a kept line on a linked pair); and OscError, before any write, when the desk does not answer the first read or, with `keep`, a line of `Keep.REQUIRED` (the five link lines and `/config/linkcfg`). `plan_load(target, ip, port=, timeout=, keep=None) -> LoadPlan` is the read and the choice of lines before the first write, which `load_scene` calls too: `writes` the `Change`s of the first pass (the desk's line, None when it did not answer, and the file's), `head_amps` those on `/headamp`, `unmutes` the strips whose `mix/on` is OFF on the desk and ON in the file, `unanswered`, `kept`, and `live` the desk's lines; it writes nothing and raises as `load_scene` does |
| `desk_show` | the show in the desk's own memory: `DeskShow(ip, port=, timeout=, settle=2.0, answer=3.0)`, with a slot named as a `.shw` names it (`"scene/000"`, `"cue/003"`). `read(slots)` gives each slot's fields and `pull(like)` the desk's state; `save_scene(slot, scene)` saves the desk's state under that scene's name, not the scene, and `save_snippet(slot, header)` what the header's filter picks of the desk's state; `name_show(name)` and `write_rows({place: Cue})` write the show's name and rows. Each is read back, and tried again when it does not read as written; `fire(row)` recalls a row of the cue list, counted from 1, and waits `settle` seconds. A slot gives back its name and its filter, never its content. A read or a write raises OscError when the desk does not answer, and its subclass NotHeld when it does and a write did not take |
| `watch` | changes on the running desk as they happen: `subscribe(transport)` before pulling `start` returns a `Subscription` to pass as `pull_scene_like(..., between=)`, which renews `/xremote` and keeps what the desk pushes meanwhile; `Watch(reference, start).run(transport, backlog=sub.backlog, pulled=asked)` yields each `Changed`, dated by the push that reported it, where `asked` is the dict `pull_scene_like(..., asked=)` filled with when it first asked for each path, so a push the start already holds dates nothing; `flush(transport)` reads back what an interrupted run left waiting; `summary()` is the net change of the paths that answered and the paths left `unanswered`; transport and clock are injectable |

Three conventions run through all of them:

- **A strip is `int | str`.** A channel number, or a path — `"/bus/01"`, `"/main/st"`,
  `"/dca/3"`. `transforms.strip_path` does the conversion.
- **`linked=` controls mirroring.** `None` (the default) mirrors to the partner of a
  stereo-linked pair when the console would; `False` edits one side only. A name and a
  pan are never mirrored and take no such argument.
- **A refused edit changes nothing.** A setter that raises leaves the scene as it was, the
  partner of a linked pair included. The promise is per call: a script that makes several
  calls and stops at the third keeps the first two, as `band_swap.apply_plan` does.

## Orchestrators

`band_swap` applies a [band plan](band-plan.md) and refuses to write anything outside it:

```python
from x32scene.orchestrators.band_swap import load_plan, run

report = run("template.scn", load_plan("plan.json"), "out.scn")
report["lines_changed"]
```

`run` validates, applies, verifies against the template and saves — raising rather than
writing a scene the plan did not describe. Its report lists the `changed` paths, and in
`mirrored` those a stereo-linked pair wrote without the plan naming them
(`mirrored_paths`), and in `record` one row per record track: its source before and
after, its user-out slot, and `also_feeds`, every other destination that slot feeds
(`routing_userpatch.record_row`). `build` does the same without saving and returns the edited
scene with the report; to inspect each step, call `apply_plan` and `verify` yourself.

`show_night` works out a night of several bands from a [show plan](show-plan.md), and writes
nothing itself:

```python
from x32scene.orchestrators.band_swap import load_plan
from x32scene.orchestrators.show_night import build_night

night = build_night(load_plan("show.json"))
night.blocking                             # what stops a build, a clause each
night.left["opener", "headliner"].lines    # what the first leaves in the second: {path: its Row}
night.bands["headliner"].reference         # the desk once that band's rows are fired
night.files()                              # {file name: text}: the show and each band's state
```

`show_change.change(night, keys, step)` makes one change in the scenes behind that night and builds
it again, and writes nothing. `step(key, source)` is given a copy of each scene as `source.scene`
and returns the changed scene with a list of what to tell of it:

```python
from x32scene.orchestrators.show_change import change, keys
from x32scene.services.transforms import set_fader

def step(key, source):
    set_fader(source.scene, 6, -9.0)
    return source.scene, []

edited = change(night, keys(night), step)
edited.added.blocking                      # what the change adds that stops a build
edited.targets[1].lands.rows               # {row: the changed lines it brings to the desk}
edited.targets[1].lands.nowhere            # lines nothing brings there
```

`show_desk.Push(night, desk, tell)` puts that night onto a `DeskShow`: `look()` reads what the
desk holds where the show goes, and `run(look)` writes the show, fires every row and puts the
mix back. `show_band.Save(night, key, desk, tell)` saves one band's slots with `read()` and then
`run()`, and `show_band.Go(night, key, desk, reset=)` fires its rows with `read()`, `fire()` and
`check()`. Two steps more deal with lines a file has changed since the slots were saved:
`Save.waiting()` names those the desk does not have and `Save.bring(lines, first_write)` writes
them before `run()`, `first_write` as for `load_scene`; `Save.dropped(lines)` names what
`show-edit` changed that the desk will not have even then; and `Go.bring(gone)`, given what
`check()` returned, writes them and saves their rows when they are all that did not land. None
of the three refuses what its command refuses: they write over, and fire, whatever is there. A
push and a save give each step to `tell` as it is done. When the desk stops answering, OscError
passes through, and `Push.found`, when set, is the file that puts the mix back.

`live.edit_desk(link, step)` reads the desk at a `Link(ip, port=, timeout=)`, makes `step(scene)` on
a copy and gives the lines that differ, those to be careful of (`services.careful`) and the main
faders Safe Main Levels keeps; `live.write_edit(edit, link, passes=3, first_write=None)` writes them
and says what the desk held afterwards. Neither refuses what the command refuses.
`services.undo_runs.Keeper(folder, ip, words)`, passed as `first_write`, keeps what is written, and
`undo.newest(folder, ip)`, `undo.look(run, link)` and `undo.put_back(plan, link)` put it back.

## What the library does not do

- **It does not refuse to overwrite.** `Scene.save(path)` writes where you point it. The
  input/output guards are the CLI's (`_cli_files.refuse_overwrite`), so a script that edits
  a real scene library must not point `save` at its source.
- **Two services write to the desk.** `load.load_scene` writes a scene's lines, and
  `desk_show.DeskShow` saves slots, writes the show's name and cue list and fires a row. The
  commands on them are `load`, `live`, `undo`, `show-edit --up`, and `show-push`, `show-save` and
  `show-go` (both services). The rest of the OSC layer reads. Neither believes a write it has not read back; the content of a slot
  cannot be, so a push proves each by firing it.
- **It does not validate a file on load.** `services.validate` computes the shape findings
  (`findings`, `kind_of`), but only the CLI's checked readers call it and print them — a
  script gets them by asking. `preflight` and `audit` are the semantic checks, and they are
  likewise services you call explicitly.

## Worked examples

Re-point a whole input set to a second stage box, gain and phantom travelling with it:

```python
from x32scene import Scene
from x32scene.services import stagebox

sc = Scene.load("scene.scn")
for m in stagebox.move_to_stagebox(sc, [(1, 1), (2, 2), (3, 3)], port="B"):
    print(m.ch, m.old_source, "->", m.new_source, m.headamp, m.carried)
sc.save("out.scn")
```

Every move is checked before a line changes: a refused move raises `ValueError`, or
`KeyError` for a channel the scene has no line for, and leaves the scene as it was.
`transforms.move_inputs_to_stagebox(sc, {1: 1}, port="A")` is the same move taking a
dict and returning the count.

Carry one player's monitor mix into the next band's scene, and prove nothing else moved:

```python
from x32scene import Scene
from x32scene.services import transplant
from x32scene.services.diff import diff

src, dst = Scene.load("friday.scn"), Scene.load("saturday.scn")
changed = transplant.transplant(src, dst, buses=[9])
assert {c.path for c in diff(Scene.load("saturday.scn"), dst)} <= set(changed)
dst.save("out.scn")
```

Sweep a library and report one parameter:

```python
import glob
from x32scene import Scene

for path in sorted(glob.glob("scenes/*.scn")):
    line = Scene.load(path).get("/headamp/003")
    print(path, line.args if line else "—")
```

## Adding a new operation

1. Put it in the `services/` module that owns that concern — a new module only for a new
   concern. Multi-step workflows go in `orchestrators/`.
2. Take and return plain values; raise `ValueError`/`KeyError`. No logging, no printing, no
   `sys.exit`. An edit of more than one value or line works on a `services.draft.Draft(sc)`:
   `get(path)` gives a copy of the line to read and edit, and `write()`, the last step, puts
   the copies into the scene.
3. Write the token in the console's own format and check it against `tables`. A value that
   is in range but wrong-format is silently rejected by the desk
   ([console-behavior.md](console-behavior.md#a-bad-token-aborts-the-rest-of-the-line)).
4. Mirror to a stereo-linked partner where the console would, and take `linked=` to opt out.
5. Add a test against `tests/fixtures/`, including round-trip.
6. Expose it in `cli.py` / `_cli_edits.py` if it should be a command, and add it to
   [cli.md](cli.md).
