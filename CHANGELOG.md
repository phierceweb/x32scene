# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning: [SemVer](https://semver.org/).

## [0.22.0] — 2026-12-31

### Added
- `live EDIT…` makes edits on the running desk: it reads the desk, applies edit commands
  (`"set-fader 5 -3"`), writes the lines they change and reads the whole desk again. Head-amp and
  patch lines, and lines that let a muted strip, main or DCA be heard, need `--careful`; a main
  fader is refused while the desk's Safe Main Levels is on. Nothing is written when, before the
  first write, one of the lines has moved since it was read or is no longer answered for.
  `--dry-run` writes nothing.
- `undo` puts back the lines the last `live` or `load` wrote, as the desk held them before, and run
  again, those of the one before. It stops at a line that is neither as the run wrote it nor as it
  was before, and at a show command that changed the mix since, unless `--anyway` is given. `live`
  and `load` keep what they write in `~/.x32scene/undo`, or the folder `X32SCENE_UNDO` names.
- `--desk`, in place of the scene, on `info`, `buses`, `explain`, `ports`, `console`, `inputs`,
  `record-map`, `fx`, `dca`, `iem`, `report`, `iem-matrix` and `preflight` reads the running desk.
- `pull` without a reference scene reads every line of a scene.
- `show-edit --up BAND` makes the change on the mix of the band that is on the desk, then in the
  files. No slot is saved, and no file is written when the desk does not hold the change.
- `show-save --bring` writes the values `show-edit` changed for the band's rows, or in the base's
  scene, that the desk does not have, where each still sets the same thing there, then saves.
- Library: `orchestrators.live` and `orchestrators.undo`, `services.careful`,
  `services.undo_runs`, `osc_pull.blank_scene`, `tables_steps.nearest_steps`, and `first_write` on
  `load.load_scene`.

### Changed
- A read of the desk asks for 32 lines at a time.
- `show-edit` names its files `<key> YYYY-MM-DD HHMMSS edit.scn`. Versions before this one do not
  read them.
- `load` and the show commands take a value between two of the desk's steps as held on every strip,
  faders, sends and pans included. Before, on a channel's gate, compressor, EQ and low cut.
- `show-go` brings lines changed in the bands' files since their slots were saved, as `show-edit`
  leaves them: when they are all that did not land, it writes them, reads them back, saves the
  rows that carry them again and exits 0.
- `show-save` also stops when the desk looks like the band with one of its rows never fired, and
  when the desk does not have a value `show-edit` changed for the band's rows, or in the base's
  scene. `--anyway` passes both.
- `show-save` names each value `show-edit` put in the band's scene, or the base's, since its last
  save that the file it keeps does not have.

### Fixed
- `show-push` and `show-go` fire a row again when the desk went quiet for a moment and lost it.
  The row was reported as not landed.

### Docs
- `docs/desk.md`, a page for the running desk. `docs/cli.md`, `docs/capabilities.md` and the
  README's commands are in two halves, files and the running desk.

## [0.21.0] — 2026-12-28

### Added
- `show-edit PLAN` makes one change in the scene behind every band of a show plan and in its
  base: lines copied from one band (`--from` with `--bus` or `--path`), edit commands (`--edit`)
  or a band plan (`--band-plan`). Each changed scene is written as that key's newest file in the
  plan's `pulls`, and the report says which row brings each changed line to the desk, or that
  none does. It exits 1 with nothing written when a scene refuses the change or the change adds
  something `show-setup` stops at. `--to` names the scenes, `--dry-run` writes nothing.
- Library: `orchestrators.show_change`, the change behind it.

### Changed
- `show-setup` and its `night.md`, `show-push`, `show-save` and `show-go` name the sources of a
  changed user-in slot (`AES50-B input 41`), which they told by the file's numbers.

## [0.20.0] — 2026-12-25

### Added
- `show-setup PLAN -o DIR` builds a night of several bands on one desk from a JSON show plan
  (`docs/show-plan.md`): the show with its base scene and a snippet for each cue, each band's
  finished state as a scene, and a page for the desk. It prints strip by strip what each band's
  rows leave in the others, with the filter that would carry it, and exits 1 with nothing
  written for a line left that the plan does not accept, a row that splits a pair the base
  links, or a row that carries a line the plan protects.
- `show-push PLAN` puts that show into the desk's own scene, snippet and cue slots, fires every
  row and reads the whole desk after each, then puts the mix back as it was. It writes nothing
  over another show without `--replace`; the plan's own rows are written whole, number, skip and
  MIDI included. When the desk stops answering, or on Ctrl-C, it prints the `load` that puts the
  mix back. `--dry-run` only reads.
- `show-save PLAN BAND` saves a band's slots from the desk after a soundcheck, and the whole
  desk as that band's newest scene, and prints what the desk holds that the band's rows would
  not bring back.
- `show-go PLAN BAND` fires a band's rows, reads the desk back, and exits 1 for a line that did
  not land. `--reset` fires the base scene first.
- `X32SCENE_SETTLE` is the default of `--settle`, on `show-push` and `show-go`.
- `config/example-show.json`, a show plan to start from.
- Library: `orchestrators.show_night`, `show_desk` and `show_band` behind the four commands;
  `services.recall`, what recalling a snippet does to a scene; `changeover`, what one band's rows
  leave in another; `strip_moves`, changed lines in the words of the desk's surface; `strays`,
  what a desk holds besides a band's rows; `desk_show`, the desk's show memory; and
  `snippets.field_of`, `snippet_filter.spelled`, `show.show_safes` and
  `osc_pull.pull_whole_scene`.

## [0.19.0] — 2026-12-23

### Added
- `set-headamp SCENE CH -o OUT` sets the gain (−12 to +60 dB in 0.5 dB steps) and +48V of the
  head amp a channel reads, and `set-headamp SCENE --input SOURCE -o OUT` those of a local or
  AES50 input, mirrored under `hadly`. Library: `headamp.set_channel_headamp`,
  `headamp.set_input_headamp` and `headamp.headamp_targets`.

### Changed
- A band plan's `gain_db`, `transforms.set_headamp_index` and `transforms.set_headamp` refuse a
  gain off the 0.5 dB step and write `+0.0` for a negative zero. Library:
  `transforms.headamp_gain_token` gives all three their token, and raises `ValueError` for
  anything but an int or a float, a bool included.
- Requires `pw-foundation~=1.3`.

## [0.18.0] — 2026-12-19

### Added
- `set-eq --on`/`--off` switch a strip's whole EQ, mirrored under the `eq` link preference;
  BAND is needed only with `--type`, `--freq`, `--gain` or `--q`. Library: `channelfx.set_eq_on`.
- `set-scribble SCENE STRIP -o OUT` sets a strip's scribble colour and icon (1–74). Library:
  `transforms.set_scribble`.
- `set-preamp SCENE STRIP -o OUT` sets a channel's or aux-in's trim
  (−18 to +18 dB in 0.5 dB steps) and polarity, mirrored under `hadly`. Library:
  `preamp.set_preamp`.

### Changed
- `set-user-in` names every channel, aux-in strip and AES50, card or XLR-out destination that
  reads the slot, or says nothing does. Library: `routing_out.user_in_readers`.
- Requires `pw-foundation~=1.1`.

## [0.17.0] — 2026-12-17

### Added
- `set-user-in SCENE SLOT SOURCE -o OUT` points a user-in slot (1–32) at an input source
  (`"aes50-a 13"`, `"local 5"`, `off`), for everything that reads the slot;
  `snippet --edit` carries it. Library: `routing_userpatch.set_user_in`.
- `load --dry-run` reads the desk, writes nothing and prints the lines the load's first pass
  would write, by strip, after the head-amp changes and the strips whose `mix/on` goes from
  OFF to ON.
  `--keep-bus`, `--keep` and `--json` apply. Library: `load.plan_load`.
- `load --json` gives `rounded`: the lines the desk holds with a value on its nearest step.
  Library: `LoadResult.rounded`, and `tables_steps.nearest_step` for one field.

### Changed
- `load` counts a channel's gate, compressor, EQ or low-cut value, in the fields
  `docs/format.md` lists, as held when the desk answers with its step nearest the file's
  value (an EQ band at `200.0` kept as `202.3`): it lists the line with both values, does not
  write it again, and exits 0 where it exited 1.
- Library: `set_record`, `record_slot`, `record_row` and `encode_out_source` move from
  `services.routing_edit` to `services.routing_userpatch`.

## [0.16.0] — 2026-12-15

### Added
- Library: `Line.set_args(values, resize=False)` replaces a line's values at once, and
  `Line.take(other)` adopts another line's text, spacing included. Both return whether the
  line changed, and raise ValueError with the line as it was: `set_args` for a token
  `set_arg` refuses or, without `resize`, another count of values; `take` for a line of
  another path.

### Changed
- `diff` and `live-diff` compare values, not column spacing: a line that differs only in its
  spacing is no longer listed. A value spelled differently (`0.0` and `0`, `"A"` and `A`)
  still is. So do `services.diff.diff`, the changed paths `band-setup` lists and checks
  against its plan, and the net change of `watch`.
- `routing_edit.set_routing`, `set_routswitch`, `set_output` and `apply_routing`, and
  `fx.set_fx_type` and `set_fx_source`, leave a line alone, spacing included, when it already
  holds the values. The line count `band-setup` prints can be lower.
- `apply-fx`, `apply-routing`, `port-iem`, `move-inputs` and `band-setup` refuse to copy a
  value with a stray quote (`a"b`), with nothing written. Library: `fx.apply_fx`,
  `routing_edit.apply_routing`, `transforms.port_output_routing` and
  `stagebox.move_to_stagebox`.

### Fixed
- Library: a refused edit leaves the `Scene` as it was: `transforms.set_headamp_index`,
  `set_headamp`, `set_fader` and `set_mute`; `channelfx.set_eq_band` and `set_lowcut`;
  `iem.set_iem_send`, `set_send_tap` and `copy_iem_mix`; `fx.set_fx_params` and `apply_fx`;
  `routing_edit.set_routing`, `set_input`, `set_output` and `apply_routing`;
  `presets.apply_preset`; `buslink.set_bus_link`; and `transplant.transplant`.
- `fx-types CODE --json` refuses an unknown code with exit 1, as the text form does.
- A band plan's `comp` or `gate` value out of range is refused naming its channel and
  section: `channel 1: comp: knee must be a whole number 0-5, got 6`.

## [0.15.0] — 2026-12-14

### Added
- `set-dca SCENE STRIP DCA on|off` and `set-mute-group SCENE STRIP GROUP on|off` add a
  strip to a DCA (1–8) or a mute group (1–6) or take it out, on any strip with a `/grp`
  line. `set-assign SCENE STRIP --lr on|off` assigns a channel, aux-in, FX return or bus
  to the main LR bus or takes it off; a matrix, `/main/st`, `/main/m` or a DCA is refused.
  All three mirror to a stereo-linked partner while the `fdrmute` link preference is ON,
  take `--no-link`, and are carried by `snippet --edit`. Library: `transforms.set_assign`.
- `set-comp` takes `--on`/`--off`, `--knee` (a whole number 0–5), `--det PEAK|RMS` and
  `--hold` (0.02–2000 ms); `set-gate` takes `--on`/`--off` and `--hold`. Library:
  `channelfx.set_gate` takes `on`; `set_comp` refuses a knee that is not a whole number
  (`2.0`, `True`).
- A band plan's `comp` takes `on`, `knee`, `det` and `hold`, and its `gate` takes `on` and
  `hold`. `on` is a JSON boolean and `knee` a JSON whole number; a plan that gives either
  another type, or a `det` other than `"PEAK"` or `"RMS"`, is refused with nothing written.

### Changed
- Library: `groups.set_dca` and `groups.set_mute_group` mirror to a stereo-linked partner
  while the `fdrmute` link preference is ON, unless `linked=False`, and return the strip
  paths edited. They, `channelfx.set_comp` and `channelfx.set_gate` check every target
  line before writing the first, so a refusal leaves the scene as it was. A band plan's
  `dca` stays one-sided.
- `fx-types CODE` ends the line of each parameter with a fixed set of values with `one of`
  and its tokens as the desk writes them (`P1A`'s `Lo Freq`: `one of 20 30 60 100`);
  every other line, and the listing of all types, is unchanged.
- `fx-types --json` gives every parameter a `values` key: its token list, or `null` for a
  parameter without a fixed set.

### Fixed
- Two more readers take a digit outside ASCII (`²`, `٣`, `３`) as a letter, as `x` is: an
  output's present source, read when `set-output`, `snippet --edit` with a `set-output`,
  or `band-setup` with an `output_patch` changes an output without naming a source, and an
  FX source such as `MIX٣` in `iem-matrix` and the monitor mixes of `report`. Each command
  now does for the three what it does for `x`. When an output changes without its source,
  a present source that is no number, a sign included (`-1`, `+3`), stops the edit with
  nothing written and `/outputs/main/01 field 1 holds 'x', not a number`, in place of
  Python's `invalid literal for int()`; `٣` and `３` were read as `3`, and `-1` and `+3`
  as numbers.

## [0.14.0] — 2026-12-14

### Changed
- A snippet name longer than 16 characters gets a warning on stderr, since X32-Edit lists
  the first 16: `--name` or the output file's stem in `snippet`, and the file's stem in
  `band-setup --snippet`, once the snippet is written; the file's stem in `watch --snippet`
  once the reference scene loads, before the watch starts, whether or not the watch writes
  the snippet. The refusal of a name lists all three characters it cannot hold. Library:
  `snippets.name_warning`, `tables.SNIPPET_NAME_SHOWN`.
- An FX parameter with a fixed set of values takes only one of its tokens as the desk
  writes it, from `set-fx --set` or `snippet --edit "set-fx …"`, each after trimming
  whitespace around the value, or from a plan's `fx` `params`. Anything else, a number
  included (`on`, `2.0` for `2`, `12000` for `12k`), stops the command with nothing
  written, naming the set: `set-fx` and `snippet` exit 1, `band-setup` exits 2. An effect
  preset's `par` line, from `apply-fx` or a plan's `fx` `preset`, is loaded as it is.
  Library: `tables_fx.FX_ENUM_VALUES`; `fx.set_fx_params`
  and `fx.set_fx_param` raise `ValueError`.
- `preflight` reports a user-patch line holding a slot that is no number as a `FAIL` naming
  the first such slot, and runs every other check, where it reported `carries a non-numeric
  slot` or only the line's slot count, or stopped with the slot's message. A slot pinned
  under `routing.userrout` that holds no number fails its pin as well. While the user-in
  line holds one, a channel fed through a `UIN` block reports `cannot be checked:` with the
  same words in place of its `source`, `gain` and `phantom` checks; while the user-out line
  holds one, `record` and `monitor.require_reachable` do. `preflight --regenerate
  --console` writes `require_reachable` as `false`, and no `record`, for a scene whose
  user-out line holds one, where it stopped. Library: `routing.unreadable_slot`.
- Library: `model.field_int` and `model.field_float` read one field of a line as the
  console writes a number and raise `ValueError` naming the line, the field and the token;
  `slot_number` lives in `model`, and `routing` still exports it; `routing.block_start` is
  the number the ASCII digits before a routing token's first `-` spell (`UOUT9-16` → 9,
  `P161-8` → 161), and None when there are none or too many for Python to convert.

### Fixed
- A digit outside ASCII (`²`, `٣`, `３`) is read as a letter, as `x` is, in a scene's
  routing token, user-control code, or output, key, oscillator or FX source, a show's cue
  or a preset's header slot; in a strip typed where a name or path also fits, a source, or
  a `CH:IN` or `FROM:TO` move typed as an argument, or a `show-build` cue; and in a plan's
  `source` or EQ band key. Where one stopped a command with Python's `invalid literal for
  int()` or a usage error naming an internal function (`invalid _strip_arg value`), or was
  read as `3`, the command now does what it does for `x`. Two readers are the exception
  and still take `٣` and `３` as `3`: an output's present source when `set-output` or a
  plan's `output_patch` changes the output without naming a source, which stops with
  Python's `invalid literal for int()` on `²` as on `x`; and an FX source such as `MIX٣`
  in `iem-matrix` and the monitor mixes of `report`. A number typed where only a number
  fits is read as before, so `iem`'s BUS, `set-fx`'s SLOT and `swap-strips`'s channels
  still take `３` as `3`.
- `iem`, reading the level of a send that is not `OFF`, and `preflight`, reading the
  head-amp gain of a channel whose config declares `gain`, take only ASCII digits with an
  optional sign and an optional point followed by more digits (`-7.9`, `+22.5`, `10`); a
  send at `-oo` is left out as before. Anything else stops the command naming the line, the
  field and the token (`/ch/01/mix/01 field 2 holds 'inf', not a number`), where a word
  stopped with Python's `could not convert string to float` and `nan`, `inf`, `1e3`, `.5`
  or `٣` was read as a number. `preflight --regenerate` leaves out a head-amp gain
  `preflight` cannot read, where it wrote `٣` as `3.0`.
- `band-setup` refuses a template `/grp` mask that is not `%` and `0`/`1` digits, or is
  shorter than the DCA its plan sets, exit 2 with nothing written, naming the line; `%0102`
  was written as `%0112`.
- `apply-fx` refuses an effect preset whose `type` line names no type, exit 1.
- A `snippet` of a scene whose `/dca/N` line is short of its fields carries the fields it
  has, where it stopped.
- A combinator ratio of `1.1`–`3.5` from `set-fx`, `snippet --edit` or a plan is written as
  typed, where it was rounded to a whole number (`2.5` became `2`).

## [0.13.0] — 2026-12-04

### Added
- `snippet SCENE -o OUT.snp --like SLOT.snp`: `--filter`'s slice of one scene under the
  filter in another snippet's header, its categories and strips copied as read. Not with
  `--filter`, `--strips`, `--edit`, `--bus` or `--only`.

### Changed
- A user-patch slot (`/config/userrout/in`, `/out`) or the source slot ending a strip's
  `config` line written with a sign, an underscore or a digit outside ASCII (`+5`, `-1`,
  `1_0`, `١`, `²`) is not read as a number. Library: `routing.slot_number`.

### Fixed
- A snippet name holding a double quote, a line feed or a carriage return is refused, exit 1
  with nothing written: `--name` or the output file's stem in `snippet`, the file's stem
  in `band-setup --snippet` and `watch --snippet` (before the watch starts). Library:
  `SnippetHeader.line()` raises `ValueError`; `snippets.check_name`.
- An error that stops a command on a user-patch slot that is no number names the line and
  the slot (`/config/userrout/in slot 5 holds 'x', not a number`), not Python's
  `invalid literal for int()`.
- `move-inputs` names `/config/userrout/in` when it is missing or short of the slot a
  channel reads.
- An FX parameter that takes a number refuses anything else, where it was written into the
  scene as typed: a word, `2,1`, `-3dB`, `8k`, `7.2k`, `nan`, `inf`. `set-fx --set` and
  `snippet --edit "set-fx …"` exit 1 and `band-setup` exits 2, with nothing written,
  naming the parameter. The desk's `k` notation is read as a number and written in the
  default's format (`6k5` under a `6k50` default is `6k50`). A parameter with a fixed set
  of values (`ON`, `SER`, `1/2`) is not checked. Library: `fx.set_fx_params` raises
  `ValueError`; `tables_fx.FX_ENUM_PARAMS`.
- A `band-setup` plan whose FX parameter is an integer too large for a float exits 2 with a
  plan error naming the parameter, where it was a traceback. Library: `fx.set_fx_params`
  raises `ValueError` for one, whatever the parameter.
- An FX number parameter's value that rounds to zero is written as desk files write zero:
  `0.0` under a signed default with decimals, where it was `+0.0`, and with no minus under a
  `k` default, where it was `-0` or `-0.0`.
- `band-setup` and `set-bus-link` write nothing when the summary they print cannot read the
  scene: `band-setup`'s template holding a user-patch or source slot that is no number,
  which the plan does not read; an `/outputs` source `set-bus-link` cannot read. Exit 1 as
  before, where OUT (and `band-setup`'s `--snippet` file) had been written first.

## [0.12.0] — 2026-11-23

### Added
- `snippet SCENE -o OUT.snp --filter NAME [--strips SPEC]`: the lines of one scene a desk
  snippet slot saved through a filter recalls, as they are, under a header whose masks
  are the filter. `--filter` takes a category as `header` prints it, or `strip` for the
  per-strip categories; `--strips` takes the strips (`ch1-14,ch17`, `auxin`, `bus9-10`,
  `main/st`). A head amp is carried only when a channel in `--strips` reads it.
  Library: `services.snippet_filter` (`header_from_names`, `filtered_snippet`).

### Changed
- A user-in slot `/config/userrout/in` does not hold, the line missing or short of the
  slot's index, names no source: `inputs` and `report` read `?`, and `preflight` fails a
  `source` expected of it, `OFF` included. A slot the user patch holds as `0` reads `OFF`.
  Library: `resolve_in_slot` returns `?` for it.
- `apply-preset` and a plan `preset` refuse a head-amp line they would write that is not
  two fields, a gain from -12.0 to +60.0 written like `+19.0`, then `ON` or `OFF`;
  nothing is written. Library: `transforms.headamp_fields_ok`.

### Fixed
- `preflight --regenerate` writes the `source` of a channel on the USB player (slots 39
  and 40) under a `/config/routing/IN` line, or `PLAY` under `PLAY`, that is missing or
  short of its five blocks, as `inputs` names it.
- A `/ch/NN/config` line whose last field is no slot number is named in the error from
  `inputs`, `report`, `preflight`, `presets-diff`, `apply-preset` and `move-inputs`.
  Library: `routing.config_slot`.

### Docs
- Only a local or AES50 input has a head amp: `format.md`, `routing.md`, `band-plan.md`
  and the plan's `gain_db` refusal say so in place of a list of the sources without one.
  `preflight-config.md`: a `gain` or `phantom` expected of a channel with no head amp is
  a `FAIL`.

## [0.11.0] — 2026-11-14

### Changed
- A channel slot whose block `/config/routing/IN` does not reach (`PLAY` under `PLAY`),
  the line missing or short of its five blocks, names no source: `inputs` and `report`
  read `?`, and no head amp is found for it, so `preflight` fails a `gain` or `phantom`
  expected of it, a preset's head-amp line is skipped as for a card source, and a plan's
  `gain_db` or `phantom` is refused. `set-input` by a source name finds no such slot, its
  refusal saying when the line is missing or short. Library: `uin_in_index` is None and
  `resolve_in_slot_number` 0 for it; `routing.in_line_fault` says what a bank's line lacks.

### Fixed
- An `X32SCENE_TIMEOUT` that is not a number prints one `x32scene: warning: …` line on
  stderr and falls back to 0.5, as an out-of-range value does; the line says what the
  value must be.

### Docs
- `console-behavior.md`: a linked channel pair mirrors a write to an EQ band, the dynamics
  line, the fader and the delay under its link preference, in both directions; turning
  `eq`, `dyn` or `fdrmute` ON copied the odd channel onto the even across a pair already
  linked, and turning one OFF moved nothing. Observed on a desk, firmware 4.06.

## [0.10.0] — 2026-10-25

### Changed
- Library: the `.chn` header model of `services.presets` (`body_lines`, `preset_header`,
  `header_sections`, `header_scopes`, `preset_selects`, `unflagged_scopes`) is
  `services.preset_header`; the `/node` pull of `services.osc` (`pull_lines`,
  `pull_scene_like`, `GIVE_UP`, `PROBE`) is `services.osc_pull`.
- `inputs`, `report`, `preflight`, `preflight --regenerate`, `set-input`, `move-inputs`, a
  band plan's head amps and `load --keep`'s head-amp widening resolve a channel's source
  through the bank `/config/routing` selects: `IN`, or `PLAY` when the switch is `PLAY`.
  The `inputs` and `set-input` note under `PLAY` says the PLAY bank was read; a `set-input`
  source no block of that bank reads exits 1 naming the bank.
  Library: `routing.input_bank`; `bank=` on `unwritten_in_block`, `uin_in_index` and
  `resolve_in_slot_number` reads the other bank; `routing_switch` returns the token as
  written, and `inputs` notes one that is neither `REC` nor `PLAY`.
- CI and publish run on `ubuntu-24.04` and the Node 24 releases of the actions, SHA-pinned:
  `checkout` v7.0.1, `setup-python` v7.1.0, `upload-artifact` v7.0.2, `download-artifact`
  v8.0.2; `gh-action-pypi-publish` v1.14.3.

### Fixed
- `desk` lists cues: a cue reply carries no hasdata field. A slot is empty when its number,
  name, scene, snippet and MIDI type read as the empty slot, a reply cut short included.
- `desk --ip` and `meters --ip` say they fall back to `X32SCENE_IP`.
- `move-inputs` counts readers through both banks, naming the bank of a reading the strip's
  live slot does not cover: a user-in slot another strip reads through either, and, when
  gain travels, an input any strip still reads once the batch is applied — a channel in the
  batch included, for a reading its move does not rewrite. The "move it too" hint comes
  only when moving would end every such reading, from a channel slot no other strip shares.
  A bank with no routing line names no reader; a routing line that does not carry its five
  blocks, or a missing live-bank line, refuses the move. A move onto the input the channel
  already reads changes nothing and is reported as unchanged.
- A strip on the USB-player slots 39–40 reads no routed input under any aux token: no
  user-in slot, no source number, no head amp. Library: `uin_in_index` is None and
  `resolve_in_slot_number` 0 for 39–40.
- `load --keep` widens a kept head amp to its linked partner as the desk reads them before
  and after the write: every kept line, the other side of a kept pair included, stays the
  desk's in that model.
- `desk --no-library` says the memory slots were not read; `--json` gives `slots` as
  `null`. Library: `DeskInfo.slots` is None when `read_desk(..., library=False)`.

### Docs
- `console-behavior.md`: the desk's own show memory — `/save`, `/delete`, `/add cue`,
  `/-action/gocue`, `confirm_sceneload`, and what a snippet slot recalls (its categories for
  the strips its masks select; Send 1–8 is one category).
- Version headings link to their compare pages (0.1.0 to its release); `cli.md` says which
  variables `--help` carries.

## [0.9.0] — 2026-10-18

### Changed
- Requires `pw-foundation~=1.0` in place of `pf-core`.
- `bin/run lint` and CI run `python -m pw_foundation.guards`, configured by `.pw-guards.toml`.
- `NOTICE` credits pw-foundation.

## 0.8.0 — 2026-10-11

### Changed
- Requires `pf-core~=0.26.0`.
- `load` waits after a `/config/*link` line as it does after an FX type line
  (`services/load.py`, `SETTLE`).
- Library: the output side of `services.routing` (`output_sources`, `outputs_from_buses`,
  `output_aes_mirrors`, `output_reach`, `jack_outputs`, `user_out_readers`) is
  `services.routing_out`.

### Added
- `load --keep-bus BUS` and `--keep GLOB` leave a mix or a path pattern as the desk holds
  it, with each line the desk copies a write onto: the other side of a linked pair, as
  `/config/linkcfg` gates it, and a linked channel's head amp. Kept lines are never
  written and are read back with the rest; one that changed during the load, or that the
  first read or the last missed, exits 1. Refused before any write: a file that changes
  the link of a pair a kept line belongs to or changes a `/config/linkcfg` preference that
  gates a kept line on a linked pair, and a `--keep-bus` mix the file has no line of; exit 2
  with nothing written when the desk does not answer a link line or `/config/linkcfg`.
  Library: `load_keep.Keep`, `load.Unloadable`, `LoadResult.kept` and `.moved`,
  `transplant.bus_mix_paths(group=)`, `channelfx.link_pref_on`.
- `inputs` and `set-input` print a note when `/config/routing` is `PLAY`; `inputs --json`
  carries the switch as `switch`. Library: `routing.routing_switch`.

### Fixed
- `NOTICE` gives pf-core's license as Apache-2.0.
- A channel source slot outside 0–64 reads `?` in `inputs`, `report` and `preflight`, not
  `OFF`.

## 0.7.0 — 2026-10-03

### Changed
- `set-input` and a band plan's channel `source`: a bare number is the slot itself (0–64),
  a source name the channel's own slot when that already reads it, else the lowest slot
  whose `/config/routing/IN` block reads it, and every source `inputs` prints is taken. A
  source no slot reads exits 1 with nothing written. Prints the slot and the source it
  reads. Library: `routing_edit.set_input` returns `"slot S (SOURCE)"` and takes an int as
  the slot; `routing_edit.channel_slot` and `parse_channel_source` resolve a source.
- A band plan applies `routing` and channel `source` before every other stage, so
  `gain_db`, `phantom` and a preset's head amp land on the input the channel reads in the
  finished scene.
- Channel source slots 41–64 read as `FX 1L`–`FX 4R` and `Bus 1`–`Bus 16`, not `OFF`, in
  `inputs`, `report`, `preflight` and `preflight --regenerate`.
- Requires pf-core 0.25.0.

### Fixed
- `set-input` and a band plan's channel `source` write a value the channel's source field
  takes (0–64): `"aes50-a 3"` and `"card 7"` land on the slot that reads them.
- A partial `AUX` token on `/config/routing/IN` (`AN1-2`, `A1-4`, `UIN1-2` …) remaps only
  the aux slots it names, and the rest read Aux In: in `inputs`, `report`, `preflight` and
  `move-inputs`, in the slot `set-input` or a plan `source` picks, and in the head amp a
  plan's `gain_db` writes.

## 0.6.0 — 2026-09-30

### Added
- `load FILE`: a scene or snippet onto the running desk over OSC. Writes every line the
  desk does not hold, reads every line of the file back and writes again what still
  differs (`--passes`, default 3, each pass slower than the last), so a write the desk
  mirrors onto a linked partner or an FX type resetting its parameters is caught. Probes
  the desk before any write when a path goes unanswered at the start. Names the head amps
  it wrote. Exit 1 with the lines the desk answers with another value or never read back;
  exit 2 when the desk does not answer, before any write or after, when the passes written
  are still shown and `--json` carries `error`; 130 on Ctrl-C. Refuses, with nothing
  written, a preset or show, a file with no parameter lines, a body line that is not a
  parameter a scene or snippet carries (so never the desk's `/-action` or `/-prefs`), a
  scene whose header marks a group safe, a snippet line outside its own masks, and a last
  line without its newline. `--json`. Library: `services.load.load_scene`, which refuses
  the same files (`refuse_unloadable`).

### Changed
- Requires pf-core 0.24.

### Fixed
- A stage sidecar that fails validation names its file.

## 0.5.0 — 2026-09-24

### Added
- `ports --json` carries `physical_outputs` and a per-output `physical` flag (`explain --json`
  `outputs` carries both, null).
- `show` decodes a cue's MIDI command: `midi` (type, channel, params) in `--json`, and in
  the listing when the type is not none.

### Changed
- `presets-diff`: a preset that compares no path is `NOTHING COMPARED`, not `MATCH` (exit
  stays 0); each compared preset names the scopes its header leaves out, as `apply-preset`
  does (`skipped` in `--json`).
- `apply-preset` and a `band-setup` preset write a send to one bus of a stereo-linked pair
  onto both buses (on and level, the preset's later line winning); the summary names each
  send taken from its partner, `band-setup` marks it `(mirrored)`, and `presets-diff`
  compares the partner bus, or each send on its own bus when the scene has no
  `/config/buslink`. `apply-preset` refuses a scene without `/config/buslink` when the
  preset writes a send. Library: `services.presets.mirrored_sends`, `partner_only_sends`,
  `body_lines`.
- `apply-preset` and a `band-setup` preset on a stereo-linked channel write the preset's
  sends to the partner channel too (on, level and tap; the pan stays per side), as the desk
  mirrors a send write; processing stays on the named channel, and the summary says the
  partner keeps its own. `band-setup` says so for a preset whose partner the plan does not
  give the same preset and scopes. Library: `services.presets.writes_beyond_sends`.
- `show --check`: a `scene/NNN`, `snippet/NNN` or `cue/NNN` slot listed more than once is a
  finding, exit 1.
- `set-fx --set` and a `band-setup` plan's `fx` `params`: a `GEQ`/`GEQ2` band or master
  outside -15..15 dB is refused with nothing written, naming the parameter (exit 1; a plan
  error, exit 2). Library: `tables_fx.GEQ_GAIN_DB`.
- `snippet --edit` refuses, exit 1 with nothing written, an edit that writes a line a
  snippet cannot carry (`set-routing switch`, `set-output rec`, an `apply-preset` that
  changes `/automix`), naming the edit and the command to run on the scene.
- `band-setup --snippet` writes no snippet, and says so, when the plan changes nothing a
  snippet can carry; with `--force`, an existing one is removed rather than left stale.
- `set-record` and `band-setup` name a `/config/routing/OUT` reader `XLR-out routing N`.
- The `band-setup` record refusal for a non-UOUT CARD block points at the plan's `routing`
  key.
- The `ports` header states the jack count without claiming an AES50 path.
- `ports`, `report` and `require_reachable` read which main outputs the rear jacks carry
  from `/config/routing/OUT` (`OUT9-12` on jacks 1-4, a user-out slot naming an output), not
  from the output's number; `ports --json` rows carry `jack`. Library:
  `services.routing.jack_outputs`.
- `ports` and `report` name a main output's AES50 channels through user-out slots too
  (`AES50-B 3 via user-out 3`), as `preflight`'s reachability counts them.
- `record-map`'s text view lists a track whose CARD block the console does not write as `?`.
- `watch` waits for a read-back reply as long as the measured round trip needs (RFC 6298,
  between `--timeout` and four `--timeout`s, seeded from the start pull), so a fader ride on
  a link up to four `--timeout`s slow is logged while it happens; the end read-back and the
  lost-reply window are counted in round-trip estimates, not `--timeout`s.
- The example fixtures carry a synthetic mix and wiring. `bin/run python -m
  tests.fixture_regen` rebuilds them, `tests/test_fixture_regen.py` holds the committed files
  to its output, and opt-in `tests/test_fixture_privacy.py` (`X32SCENE_CORPUS`) fails when
  more than a fifth of a fixture's uncommon processing values, or of its wiring, equal one
  corpus scene's.
- `Scene.parse` is about twice as fast, and a scene a command loads is parsed once.

### Fixed
- `-o OUT` and `band-setup --snippet` are checked before any input is read: a directory, a
  missing folder or an unwritable folder exits 1 with nothing written; `band-setup` writes
  OUT and the snippet all or nothing, so a snippet the filesystem refuses leaves no OUT,
  and a file that appears at either path while the plan builds is neither replaced nor
  removed. Library: `orchestrators.band_swap.build`.
- `desk` gives up on a desk that goes away during the memory-slot read, as `pull` does,
  instead of waiting out every remaining slot.
- `snippet --edit` prints its edit rows only after every edit applies and the snippet is
  written.
- A batch write (`extract-preset --all`, `show-build`) interrupted mid-replace restores every
  original and removes every file it placed.
- `apply-preset` and a `band-setup` preset keep a send's last tokens when the preset's line
  is short of them, as an older desk preset's odd-bus send is (`apply-preset` wrote the
  short line; `band-setup` refused it as malformed), and `presets-diff` compares the tokens
  the line carries. A send line without on and level, or longer than its bus's line, is
  refused, exit 1 with nothing written.
- `ports`, `report` and `preflight` apply one rule to `monitor.physical_outputs`: a count
  that is not a whole number 0–16 is refused by `ports` and `report` and FAILed by
  `preflight`, with or without `--console`; `ports` and `report` refuse a `monitor` section
  that is not an object.
- `preflight --console` fills `physical_outputs` only into a `monitor` section, and the
  `checked:` line and `--json` `checked` count it; the missing-count FAIL names `--console`
  and `X32SCENE_CONSOLE`, and a malformed count is one FAIL.
- `preflight --regenerate` refuses a file whose header is a snippet's, a preset's or of no
  known shape, whatever its name.
- `set-record` and `band-setup` refuse a CARD block token the console does not write
  (`UOUT`, `UOUT0-7`), naming the block and token, and write nothing.
- `record-map`, `preflight`'s record and reachability checks, and the destinations
  `set-record` and `band-setup` print resolve only UOUT tokens the console writes; an
  unresolved block's tracks read `?`.
- `inputs` and `move-inputs` resolve only `/config/routing/IN` tokens the console writes:
  such a slot reads `?`, and `move-inputs` refuses it, naming the block and token.
- `extract-preset --all` puts a leading `_` on a channel named with a Windows device name
  (`AUX`, `CON.x`, `nul .`, `CONIN$`, `COM¹`).
- `apply-preset` and `band-setup` refuse a preset with CR line endings instead of
  normalizing it; every CR refusal names the file.
- `apply_preset` counts a line written twice once.
- A send level mirrored onto a linked bus or channel partner is padded as the desk pads one
  (right-aligned to five characters), so a mirrored line matches the desk's read-back byte
  for byte; a line the preset writes itself is single-spaced, as any edited line is.
- `set-fx` names an unknown effect type instead of printing a bare key, and the TrueEQ
  refusal points at `GEQ`/`GEQ2`.
- `pull`, `live-diff`, the `watch` start pull and `desk`'s preference and memory-slot reads
  go on when the desk lacks the first paths but answers `/node ch/01/config`; a device that
  answers `/xinfo` but no `/node` fails fast, and the error says so.
- `watch` reads a path back again when a reply that answers no read-back differs from the
  path's last line.

### Docs
- `routing.md`'s block-list example, `stage-sidecar.md`'s shape example and `format.md`'s
  main-mix example match the example files.
- `format.md`: output taps `21`–`25`, `58`–`65`, `74` and `76` written to a desk and read
  back as written; a factory routing preset exported from X32-Edit carries the four
  `/config/routing` bank lines only; `PIT`'s six parameters, their order, units and ranges,
  read off the desk; a `.shw` cue line's MIDI fields (type, channel, two parameters) and the
  `show` line's ten scene-safe bitmaps, the latter set and read back on a desk.

## 0.4.0 — 2026-09-14

### Added
- `swap-strips SCENE A B`, `move-strip SCENE FROM --to TO` and `reorder-strips SCENE
  FROM:TO…`: channel strips to new positions. Every `/ch/NN` line travels whole; channel
  direct-out taps on every output bank, `/config/chlink` and user-assign codes naming a moved
  channel (the factory `P0000` included) follow it, each rewrite printed. All-or-nothing;
  refuses a mapping that is not a permutation, a stereo-linked pair split or reversed, a key
  source 1–32 naming a moving channel, an automix group crossing channels 1–8, and an input
  that is not a `.scn`. Refused in `snippet --edit`.
  Library: `services.stripmove.permute_channels`, `swap_mapping`, `move_mapping`,
  `unexpected_changes`; `services.userctrl.strip_index`, `retarget`;
  `tables.tap_to_channel`, `channel_to_tap`; `Line.padded_fields`, `Line.set_fields`,
  `model.put_field`.
- `set-send-tap SCENE STRIP BUS TAP`: a channel, aux-in or FX-return send's tap point,
  written on the odd bus line of the pair and mirrored to a stereo-linked strip unless
  `--no-link`; an even BUS names the odd line it writes. Carried by `snippet --edit`.
  Library: `services.iem.set_send_tap`, `send_strip_group`, `tap_bus`.
- `set-record SCENE TRACK SRC`: a USB card record track's source, written into the
  `/config/userrout/out` slot its CARD block reads; SRC takes the words `record-map` prints
  or 0–208. Names every other AES50, card or XLR channel the slot feeds; refuses a track
  whose CARD block is not `UOUT…`. Carried by `snippet --edit`.
  Library: `services.routing_edit.set_record`, `record_slot`, `encode_out_source`;
  `services.routing.user_out_readers`.
- band-setup plan key `record`: card record track → source words, written through each
  track's CARD block after `routing`; a non-`UOUT` block, an unknown source or two tracks
  naming different sources for one slot is a plan error, exit 2. Each track prints as
  `set-record` prints it, with every other destination its slot feeds.
  Library: `band_swap.apply_plan` and `run` report `record`; `routing_edit.record_row`.
- `--console MODEL` and `X32SCENE_CONSOLE` on `ports`, `report` and `preflight`: the
  console's main output jack count from its model (X32 and M32: 16; X32 Producer, X32
  Compact, X32 Rack and M32R: 8; X32 Core and M32C: 0; each from its manual), by
  `/xinfo` model string or product name in any case. `preflight --regenerate` writes it as
  `monitor.physical_outputs` with `require_reachable`; `preflight` fills a config that
  declares no count; `ports` and `report` label physical and virtual outputs. A config
  declaring another count, or an unknown model, is refused. `monitor.physical_outputs`
  takes 0-16: with 0, every main output is virtual.
  Library: `services.console_models.console_model`, `main_jacks`;
  `preflight_regen.regenerate(..., console=)`.
- `set-fx --set` and a plan's `fx.params` write the `GEQ` and `GEQ2` bands by their labels
  (`20` … `20000`, `Master`; `20 A`, `20 B` on the dual), in the desk's own `3.0` form. Verified
  on a console; `TEQ` and `TEQ2` stay read-only.
- `--json` on `info`, `buses`, `explain`, `audit` and `live-diff`. `audit --json` carries
  `ok` and keeps its exit codes; `live-diff --json` carries `changes` and `unanswered`, with
  warnings on stderr. Library: `services.buses.channel_names`, `bus_names`, `bus_rows`;
  `services.audit.routing_drift`, `record_patch_drift`.
- `show FILE.shw --check`: a FAIL line for a file with no `show` line (empty, header-only
  or another kind), for each cue that is not a whole cue line (a scene or snippet field that is
  not a number included; plain `show` lists it undecoded), for each cue naming a scene or snippet slot the index
  lacks, and each slot whose `<show>.NNN.scn` / `.snp` companion beside the `.shw` is
  missing, unreadable, misshapen, of the other kind, or (a snippet) carries a header its
  `snippet/NNN` line does not; exit 1 on any. `--json` as `preflight`'s document.
  Library: `services.show_check.check_show`, `check_cues`, `companion`; `Show.has_show_line`.
- `x32scene --kind scn|snp|chn|efx|rou|shw COMMAND …`: the kind of a named file whose
  extension is none of those, for its shape warning, the `.scn`-only refusal of
  `swap-strips`, `move-strip` and `reorder-strips`, and `preflight --regenerate`'s
  needs-a-scene refusal. A file named with a kind's extension keeps its own.

### Changed
- `UdpTransport` moved from `services.watch` to `services.osc`.
- The sdist no longer carries `tests/`; the suite runs from a repository checkout.
- `x32scene --help` opens with what the tool does and where to read on (`x32scene <command>
  --help`, docs/cli.md) instead of the CLI module's internals.
- Every word from a fixed list is accepted in either case — `set-mute` and `set-output
  --invert` `on|off`, `set-routing` KEY and `switch REC|PLAY`, `set-output` BANK and `--pos`,
  `ports` and `apply-routing --bank`, `vocab`, `meters`, every `--scope` — and written in its
  canonical spelling. Library: `routing_edit.set_routswitch` and `set_output(pos=)` fold case.
- `band-setup` prints every changed path grouped by strip after its summary line, marking
  `(mirrored)` each send a stereo-linked pair wrote without the plan naming it.
  Library: `band_swap.mirrored_paths`; `verify` and `run` report `mirrored`.
- `apply-preset` without `--scope`, and a `band-setup` preset without `scopes`, apply only
  the sections a preset header flags present and name the scopes they skipped (`/delay` by
  path, under the config flag); a headerless
  preset is unchanged, and `presets-diff` compares the same scopes. The config flag selects
  `/delay` with `/config`; a header with no 16-bit flag mask selects as a headerless preset
  does, and `header` shows it with no sections. `extract-preset --header` flags the config
  section for `/config`.
  Library: `presets.header_scopes`, `unflagged_scopes`, `preset_selects`;
  `band_swap.apply_plan` and `run` report `preset_skipped`.

### Fixed
- `show-build` writes its index and companions all or none, refusing a directory at any
  target name before writing, as `extract-preset --all` does.
- `band-setup` applies a channel preset whose main mix is saved one field per line
  (`/mix/fader`, `/mix/pan` …) instead of refusing its own `/ch/NN/mix` write as out-of-plan.
- `ports` for a console whose 16 main outputs are all jacks heads the list without a
  `17-16 = virtual` range.
- `extract-preset --all --force` puts back every original it already replaced when a later
  target cannot be replaced, naming that target rather than the staging folder, and removes
  a DIR it created when nothing is written.
- `presets-diff` skips `._` AppleDouble sidecars and anything in DIR that is not a regular
  file, so a sidecar is no longer `UNREADABLE` and a pipe named `*.chn` no longer hangs it.
- A write that fails (a missing folder, a directory in OUT's place, no permission) names the
  OUT given, not the temporary file behind it, for every `-o` writer and `--regenerate`.
  Library: `Scene.save` raises the OSError against its path; `model.write_file`.
- A file that is not UTF-8 is refused in one line naming it — a scene, snippet or preset as
  not a console text file, a plan, preflight config or stage sidecar as not a JSON document —
  instead of a codec error naming nothing. Library: `Scene.load` and `model.read_file` raise
  ValueError.
- A plan, preflight config or stage sidecar that repeats a key inside one object, at any
  depth, is refused naming the key and file instead of keeping the last value: `band-setup`
  exits 2 with nothing written, `preflight` exits 1. Library: `services.jsonfile.read_json`.
- `preflight SCENE --regenerate` exits 1 with nothing written when SCENE has no channel
  strips (a JSON file, a header-only scene), instead of writing a near-empty config.
- `pull`, `live-diff` and `watch`'s start pull exit 2 once 8 paths in a row go unanswered,
  no late reply arrived during them, and the last path that answered does not answer again,
  instead of waiting out every
  remaining path. Library: `pull_lines(give_up=)`; `pull_scene_like` defaults it to
  `osc.GIVE_UP`.
- `watch` never takes a late `/node` reply to an earlier read-back for the answer to a newer
  one, so a stale line no longer reaches the log, the net change or `--snippet`, and a reply
  nothing asked for is ignored; nor does a slow reply that lands after its retry's fresher one.
  A path whose reply could answer either is asked again once
  every read-back of it still out is `watch.LATE` reply timeouts old, so one slow reply
  during a fader ride holds that path for one such window rather than until the ride stops.
- `watch` no longer dates a change from a push its start pull already held. Library:
  `pull_lines(asked=)`, `pull_scene_like(asked=)`, `Watch.run(pulled=)`.

### Docs
- console-behavior.md: the main-pan rule for linking and unlinking a bus pair; which
  channel-processing values the desk snaps on load; a write to one side of a stereo-linked
  channel pair mirrors to the other, so a one-sided file ends at the even side's values;
  X32-Edit load results for `swap-strips`, `band-setup`, routing-preset and `--header`
  channel-preset files.
- cli.md: which paths the end of a `watch` asks again, and how often.
- format.md: a Channel references section (values that point at a channel, key sources,
  look-alikes); `/ch/NN/config` field order corrected to name, icon, colour, source; the
  `keysrc` enumeration and which dyn lines carry it; automix acts on channels 1–8 only;
  user-assign `P0051` is the FX1 page; routing presets may carry output lines (published).
- format.md: how a channel preset header's section flags map to apply scopes.
- format.md: send taps `IN/LC`, `<-EQ` and `GRP` (desk-verified, not yet seen in a saved
  file); `GEQ`/`GEQ2` band order and gain form; output taps `20` and `75`; X32-Edit reads
  a preset header x32scene writes.

## 0.3.0 — 2026-09-12

### Added
- `preflight SCENE --regenerate OUT.json`: writes the expected-config SCENE satisfies instead
  of checking it — every section the scene holds, keys sorted, byte-identical for the same
  scene and date. A value the scene cannot verify is left out; `monitor.physical_outputs` and
  `require_reachable` are never written. Refuses an OUT that is a directory or sits in no
  writable directory, an existing OUT without `--force`, the scene itself, an OUT named as a
  scene, snippet, preset or show file even with `--force`, a snippet, preset or show file as
  SCENE, and `--config`, `--stage` or `--json` alongside.
  `--force` without `--regenerate` exits 1.
  Library: `services.preflight_regen.regenerate`, `dumps`.
- `move-inputs SCENE CH:IN… --to A|B`: channels onto AES50 stage-box inputs (port in either
  case), head-amp gain and phantom travelling with each (`--no-gain` leaves them).
  All-or-nothing; refuses a channel listed twice, two channels onto one input, a user-in
  slot another channel or aux-in also reads, and a gain move onto an input a channel or
  aux-in outside the batch still reads.
  Library: `services.stagebox.move_to_stagebox`, returning each move.
- `set-bus-link SCENE BUS on|off`: links or unlinks a stereo mix-bus pair with the changes
  the desk makes — on link, the even bus takes the odd bus's send on/level from every
  sender, its colour, key filter and matrix sends, and — as the scene's link preferences
  allow — its EQ, dynamics and insert, groups and mix; matrix-send pans spread and centred
  main pans spread. On unlink, matrix-send pans centre and fully spread main pans centre.
  Prints the outputs either bus feeds. Refuses a pair already in that state and a scene
  missing a line it writes. `on|off` in either case. Refused in `snippet --edit`: a snippet
  cannot carry the link.
  Library: `services.buslink.set_bus_link`, `relinked_pairs`,
  `services.routing.outputs_from_buses`.
- `presets-diff DIR SCENE`: each `.chn` in a folder against the channel it names — MATCH,
  DRIFT with each differing path, NO CHANNEL, AMBIGUOUS or UNREADABLE, and a count per
  verdict. Compares tokens over the paths the preset carries (`--scope` narrows), the head
  amp by value at the channel's current input, and a desk-written preset's `/config` and
  split main-mix lines field by field. Exit 1 when a preset drifts or is UNREADABLE; `--json`.
- `extract-preset SCENE --all -o DIR`: one `<scribble name>.chn` per named channel. Channels
  sharing a file name are all skipped and named. The rest are written in full to a staging
  folder before any target is replaced; refuses a directory in a target's place, every file name the filesystem refuses, a DIR that is not
  a directory or cannot be written and, without `--force`, any existing target.
  Library: `services.preset_library.check_library`, `extract_library`.
- `watch REFERENCE`: a timestamped log of every change made on the running desk, one line
  per changed path, dated when the desk reported it, with the moved fields named, ending
  on Ctrl-C or `--seconds` with the net change, the count of paths that changed and came
  back, ignored addresses, and the paths whose last read-back never answered, left out of the
  net change. A network failure mid-watch still prints the summary and writes the snippet,
  then exits 1. Subscribes before the
  start pull, so a change to a path already pulled is logged. `--snippet OUT.snp` writes the
  net change as a snippet, its destination checked before the watch starts; `--json` writes
  JSON lines.
  Sends only `/xremote` and `/node`.
  Library: `services.watch.Watch`, `subscribe`, `Subscription`; `services.osc.node_line`,
  and `between=` on `pull_lines` and `pull_scene_like`.

### Changed
- Licensed under Apache-2.0 (was MIT), with a `NOTICE` file.
- `snippet A B` and `watch --snippet` warn when the snippet carries a line of a bus pair whose
  link changed: a snippet cannot carry the link.
- A `.chn` read with no bare channel path, or with more than one head-amp line, prints a
  shape warning on stderr.

### Fixed
- `pull`, `live-diff`: a `/node` reply holding more than one line is reported unanswered,
  never written into the scene.
- `diff --by-strip` names a bus's or the main's send to a matrix `send -> matrix N`, not
  `send -> bus N`.
- `apply-preset` takes a desk-saved preset: its three-field `/config` (the source slot
  stays the channel's) and its per-field `/mix/fader`, `/mix/st`… lines. A preset with EQ
  bands 5-6 — a bus, matrix or main strip — is refused, in a `band-setup` plan too.
- `transforms.move_inputs_to_stagebox`: chained and swapped moves in one batch carry each
  channel's own head amp.
- A line with no values that an edit writes, or an `iem_copy` reads, is a one-line error
  naming it: exit 2 with nothing written for `band-setup`, 1 elsewhere.
- A plan, preflight config or stage sidecar nested too deeply to parse is a one-line error
  naming the file (exit 2 for `band-setup`, 1 elsewhere).
- A symlink loop as an input or `-o` path is a one-line error, not a traceback.
- `x32scene <command> --help` opens with the command's description.
- `buses` tallies an unlinked even bus's sends, taking each sender's tap from its odd-bus line.

### Docs
- `docs/band-plan.md` and `docs/preflight-config.md`: the two JSON documents that check or
  write a scene — every section, every key, and the rules that decide whether one is
  accepted.
- `docs/python-api.md`: the library map for a script — the layers, `Scene` and `Line`,
  what each service owns, and what the library leaves to the caller.
- A table of contents in every doc, and `tests/test_docs.py`, which fails the build on a
  command missing from `docs/cli.md`, a flag that appears nowhere in it, a flag a command's
  row names that the command does not take, a doc missing from the index, a
  table-of-contents entry with no heading, or a relative link to a missing file.

## 0.2.0 — 2026-09-07

### Added
- Every file named on the command line is checked for the shape of its kind, and a
  mismatch — a truncated scene, an empty file, text that is not a scene, a header-only
  snippet — warns on stderr. A warning, never a refusal: the exit code is unchanged and
  `--json` stays a clean pipe. `audit` reports the same finding as an exit-1 violation.
  Each kind is judged by its own shape, so a headerless `.chn`, an unpadded `.shw` header
  and a partial `.snp` all pass. Presets a `band-setup` plan names, and the library sweeps
  `audit` and `history`, keep their own reporting.
- `--force` on every command that writes.

### Changed
- An `-o` that already exists is refused without `--force`. An input is refused outright
  and `--force` does not unlock it — including files an argument does not name: presets a
  `band-setup` plan reads, a preset named inside `snippet --edit`, and the scenes and
  snippets `show-build` writes alongside in `-o DIR`.
- `pull`, `live-diff`, `desk` and `meters` accept a reply only from the desk's own
  address; a hostname is resolved before the comparison.
- `desk` gives up after three unanswered queries rather than sweeping every slot.
- All 47 subcommands appear in `x32scene --help`.

**Breaking:** an invocation whose output already existed used to succeed and now exits 1.
`--f` no longer abbreviates `--freq` on `set-eq` and `set-lowcut`, since `--force` now
shares the prefix.

### Fixed
- A plan that is not a JSON object is a plan error — exit 2, nothing written.
- A JSON boolean in a plan is refused rather than read as a number, for a channel
  `source`, an output `src` and an FX `params` value.
- A plan's `title`, a channel `name` and every `preset` path must be strings; a wrong type
  is a named plan error.
- A `routing.banks` entry must be one of the console's bank names.
- Two plan keys naming one FX slot or one output — `"9"` beside `"09"` — collide instead
  of applying in JSON key order, and a zero-padded key names the path the plan writes.
- A meter blob with a negative float count, or a non-finite level, is rejected; one
  unusable frame no longer discards the window.
- `--timeout` and `meters --seconds` are bounded, from the flag and from
  `X32SCENE_TIMEOUT`.
- `desk` keeps `--timeout` as an upper bound while filtering replies by sender.
- `pull` with a reference carrying no queryable paths returns empty.

## 0.1.0 — 2026-09-07

First release.

### Files
- Byte-faithful parser for every file the console reads and writes — scenes (`.scn`),
  snippets (`.snp`), channel, effect and routing presets (`.chn` `.efx` `.rou`) and shows
  (`.shw`): `Scene.parse(text).dump() == text`. CRLF files and tokens that would break a
  line are rejected; headers of every firmware revision keep their padding through an edit.
- `header` decodes any file's header: scene safes, snippet filter masks, a preset's slot,
  kind and sections. Bit orders confirmed against files a console and X32-Edit wrote.
- Every line family a full scene carries has named fields (`tables.line_fields`); every
  enumeration spelling was read back from a console, including the full send-tap and
  output tap-point lists, the FX default parameter line for all 61 effect types, and the
  routing bank vocabulary as scenes spell it.

### Reading
- `info`, `inputs`, `ports` (`--bank`, `--config`, `--stage`), `buses`, `iem`, `iem-matrix`
  (`--compare`), `record-map`, `fx`, `fx-types`, `dca`, `console`, `explain`, `report`,
  `show`, `vocab`; `diff` (`--by-strip` names the strip and the fields that moved),
  `history` across a dated library, `audit` of a library's invariants. `--json` throughout.

### Editing (always to a new file)
- Strips: `rename`, `set-fader`, `set-mute`, `set-pan`, `set-eq`, `set-lowcut`,
  `set-comp`, `set-gate`; edits mirror to a stereo-linked partner unless `--no-link`.
  Values are written in the console's own token formats, checked at the range ends.
- FX: `set-fx` by parameter name; a type change resets to the desk's default line; slots
  5–8 refuse the types the desk keeps out of its side rack.
- Routing: `set-routing`, `set-input`, `set-output`, all checked against the console's
  vocabulary.
- Between scenes: `transplant` (a whole monitor mix, path patterns, or a channel's
  sections with the head amp re-mapped); `extract-preset` / `apply-preset`,
  `extract-fx` / `apply-fx`, `extract-routing` / `apply-routing`, `port-iem`.
- `snippet`: a delta between two scenes, edits applied in memory, or one monitor mix
  whole (`--bus`, `--only`); filter masks derived from the body, split lines carry only
  the fields that moved.
- `band-setup`: one JSON plan for names, presets, head amps, faders, DCAs, monitor
  copies and trims, per-channel processing, FX, routing and output patch, validated
  whole and verified to change only the paths it named; `--snippet` writes the delta.
- `show-build`: a show index with cues and its companion files, as X32-Edit imports them.

### Checks
- `preflight` against an expected-config: outputs, monitor skeleton, routing, stereo
  links, send taps and presence, groups; a stage sidecar (`--stage`) for the jack, box,
  device and wearer each output feeds. `FAIL` exits 1; reports end with what was checked.

### Live desk (read-only)
- `pull` the running desk into a scene file, `live-diff` against a file, `desk` for
  identity, status, preferences and memory slots, `meters` for each slot's peak.

### Docs
- `docs/capabilities.md`, `format.md`, `console-behavior.md` (including how a file reaches
  the desk and what the desk snaps or rejects), `routing.md`, `stage-sidecar.md`.

[0.22.0]: https://github.com/phierceweb/x32scene/compare/v0.21.0...v0.22.0
[0.21.0]: https://github.com/phierceweb/x32scene/compare/v0.20.0...v0.21.0
[0.20.0]: https://github.com/phierceweb/x32scene/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/phierceweb/x32scene/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/phierceweb/x32scene/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/phierceweb/x32scene/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/phierceweb/x32scene/compare/v0.15.0...v0.16.0
[0.15.0]: https://github.com/phierceweb/x32scene/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/phierceweb/x32scene/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/phierceweb/x32scene/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/phierceweb/x32scene/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/phierceweb/x32scene/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/phierceweb/x32scene/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/phierceweb/x32scene/releases/tag/v0.9.0
