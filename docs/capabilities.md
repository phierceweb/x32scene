# What x32scene can do

The whole toolkit on one page, organized by the job in front of you. Every command is
`x32scene <name>`; most take `--json` for machine output. Edit commands **always write a
new file**, refuse to overwrite an input, and refuse an output that already exists unless
you pass `--force`, so your saved scenes are never touched — the way to change a real scene
is to write a copy, load-test it, and adopt it. Reading a file whose shape does not match
its kind warns on stderr without refusing the file; `x32scene --kind scn …` names the kind
of a file whose extension does not.

The file kinds it handles, all byte-faithful (`Scene.parse(text).dump() == text`):

| Kind | What | Read | Write |
|---|---|---|---|
| `.scn` | a whole console | yes | yes — every edit command, `band-setup`, `transplant` |
| `.snp` | a snippet: lines the desk recalls *in place*, everything else untouched | yes | yes — `snippet`, `band-setup --snippet` |
| `.chn` | one channel strip, per section | yes | yes — `extract-preset` / `apply-preset` |
| `.efx` | one effect slot | yes | yes — `extract-fx` / `apply-fx` |
| `.rou` | the input routing banks | yes | yes — `extract-routing` / `apply-routing` |
| `.shw` | a show: cues that recall scenes and snippets | yes | yes — `show-setup`, `show-build` |

[format.md](format.md) documents every line of every kind; [console-behavior.md](console-behavior.md)
what the desk does with them.

---

## Table of contents

- [On files](#on-files)
  - [Read a scene](#read-a-scene)
  - [Compare and track](#compare-and-track)
  - [Edit one thing](#edit-one-thing)
  - [Carry things between scenes](#carry-things-between-scenes)
  - [Change the desk without loading a whole scene](#change-the-desk-without-loading-a-whole-scene)
  - [Describe a whole night](#describe-a-whole-night)
  - [Several bands on one desk](#several-bands-on-one-desk)
  - [Check a scene before a gig](#check-a-scene-before-a-gig)
- [On the running desk](#on-the-running-desk)
  - [Read the running desk](#read-the-running-desk)
  - [Getting a file onto the desk](#getting-a-file-onto-the-desk)
  - [Changing the running desk](#changing-the-running-desk)
  - [A night in the desk's show memory](#a-night-in-the-desks-show-memory)
- [What it does not do](#what-it-does-not-do)

## On files

### Read a scene

| Command | Answers |
|---|---|
| `info` | title, channel and bus names |
| `inputs` | each channel's physical source, resolved through the routing banks and user patch |
| `ports` | every output bank: what feeds each jack, its tap point, mirrors; `--config` or `--console MODEL` marks physical vs virtual outputs, `--stage` adds the jack, device and wearer |
| `buses` | the 16 mix buses: stereo pairs, which feed an FX slot, PRE/POST tallies |
| `iem BUS` | one monitor mix: who is in it and at what level |
| `iem-matrix` | every monitor mix at once, senders down, buses across; `--compare` shows before>after against another scene |
| `record-map` | the USB card tracks a DAW receives, in order |
| `fx` | the FX rack: type, source, every parameter by name |
| `fx-types [CODE]` | every effect type the desk offers, where it may go, its parameters and default values, and the tokens of each parameter with a fixed set of values |
| `dca` | DCA and mute-group membership |
| `console` | the desk-wide settings in words: monitor and solo modes, talkback and its destinations, oscillator, USB recorder, automix, DP48, output delays, iQ speakers, the three user-assign layers decoded |
| `explain` | all of the above in one readout, for troubleshooting |
| `report` | the scene as a markdown snapshot — the document a rig keeps by hand |
| `header FILE` | a file's header decoded: scene safes, snippet filters, a preset's slot, kind and sections. A `.chn` header is optional, and a file without one exits 1 |
| `show FILE.shw` | a show index: each cue and what it recalls, each scene's safes, each snippet's filters |
| `vocab routing\|taps\|sources` | the words the console accepts, for typing edits |

### Compare and track

| Command | Answers |
|---|---|
| `diff A B` | what changed, path by path; `--by-strip` groups by strip and names the fields that moved |
| `history PATH…` | one path's timeline across a dated scene library |
| `audit DIR` | structural invariants across a whole library, and where the record patch changed |
| `presets-diff DIR SCENE` | which channel presets in a folder no longer match the channel they are named for, path by path; exit 1 when one drifts or cannot be read |

`live-diff` compares with the desk itself: [below](#read-the-running-desk).

### Edit one thing

Every edit writes a new file and reports exactly what it wrote. The strip editors take a
strip — a channel number or a path like `/bus/01` — and mirror to the partner of a
stereo-linked pair unless told `--no-link`. `rename` and `set-pan` are the exceptions
among them: a linked pair's names and pans are individually meaningful, so they never
mirror and take no `--no-link`. The rest address a slot, a channel, an input, an output, a
bank or a second scene.

| Command | Sets |
|---|---|
| `rename`, `set-fader`, `set-mute`, `set-pan` | a strip's name, fader, mute, pan |
| `set-dca STRIP DCA on\|off`, `set-mute-group STRIP GROUP on\|off` | a strip's membership of a DCA (1–8) or a mute group (1–6) |
| `set-assign STRIP --lr on\|off` | whether a channel, aux-in, FX return or bus is assigned to the main LR bus |
| `set-eq STRIP [BAND]`, `set-lowcut`, `set-comp`, `set-gate` | one EQ band or the whole EQ on or off, the low cut, the compressor, the gate, by parameter |
| `set-scribble STRIP`, `set-preamp STRIP` | a strip's scribble colour, mirrored to a linked partner, and its icon, never mirrored; a channel's or aux-in's trim (0.5 dB steps) and polarity |
| `set-headamp CH`, `set-headamp --input SOURCE` | a head amp's gain (0.5 dB steps) and +48V, by a channel that reads it or by its local or AES50 input (`"local 5"`, `"aes50-b 7"`), mirrored to a linked partner's head amp; takes `--no-link` |
| `set-fx SLOT` | an effect's type (parameters reset to the desk's own defaults), source, and parameters by name, formatted like the desk's token |
| `set-input CH` | a channel's input source by name (`"aes50-a 3"`, `"card 7"`), through the slot the scene's input routing reads it on, or a slot number |
| `set-user-in SLOT SOURCE` | a user-in slot's input source by name (`"aes50-a 21"`, `"card 7"`), for everything that reads the slot, which it names; head amps stay where they are |
| `move-inputs CH:IN… --to A\|B` | a set of channels onto stage-box inputs, each one's head-amp gain and phantom travelling with it (`--no-gain` leaves them); all-or-nothing, and refused when it would also re-source or re-gain a channel it did not name |
| `set-output BANK N` | an output's source (`"bus 12"`, `"direct out ch 5"`), tap point and polarity |
| `set-record TRACK SRC` | a USB card record track's source (`"Output 9"`, `"P16 5"`, `"Local input 5"`), written into the user-out slot its card block reads, naming every other destination that slot feeds; refused for a track whose card block is not user-out |
| `set-send-tap STRIP BUS TAP` | where a strip's send to a mix-bus pair taps the signal (`IN/LC`, `<-EQ`, `EQ->`, `PRE`, `POST`, `GRP`), on the odd bus's line the pair shares, mirrored to a stereo-linked strip |
| `set-routing KEY` | a routing bank's blocks by label, checked against the console's vocabulary; `switch REC\|PLAY` |
| `set-bus-link BUS on\|off` | links or unlinks a stereo mix-bus pair the way the desk's link key does — on link the even bus takes the odd bus's sends and strip settings (not its name) and the matrix-send pans spread; on unlink only the link and pans move — and names the outputs either bus feeds |
| `swap-strips A B`, `move-strip FROM --to TO`, `reorder-strips FROM:TO…` | channel strips to new positions: every line of a strip travels, and the direct-out taps, channel links and user-assign controls that name a moved channel follow it, each rewrite listed. All-or-nothing, and refused when a linked pair would split or reverse, a key source names a moving channel (not yet desk-verified as a channel), or an automix group would cross channels 1–8; scenes only, not snippets or shows |
| `port-iem` | one scene's output routing onto another |

### Carry things between scenes

| Command | Does |
|---|---|
| `transplant SRC DST` | copies chosen lines from one scene into another and touches nothing else: `--bus N` a whole monitor mix (the bus strip and every send into it, both sides of a pair), `--path GLOB` any lines, `--ch N --scope S` a channel's sections with the head amp re-mapped |
| `extract-preset` / `apply-preset` | a channel's sections as a `.chn`, loaded onto any channel of any scene, in the scopes a preset header flags present unless `--scope` names them; `extract-preset --all` writes one per named channel, regenerating a preset folder from a scene |
| `extract-fx` / `apply-fx` | an effect slot as a `.efx`, loaded into any slot |
| `extract-routing` / `apply-routing` | the routing banks as a `.rou`, loaded whole or per bank |

### Change the desk without loading a whole scene

A **snippet** is recalled in place: only the lines it carries change. `snippet` writes one
three ways:

- `snippet A B -o OUT.snp` — the delta between two scenes. One that links or unlinks a bus
  pair warns when it carries that pair's lines: a snippet cannot carry the link.
- `snippet A -o OUT.snp --edit "set-eq 5 2 --gain 3" --edit "set-fader 5 -3"` — edits
  applied in memory; only what moved is written, one filter per family touched.
- `snippet A -o OUT.snp --bus 9` — one monitor mix, whole, as it is in the scene. `--only
  GLOB` does the same for any path pattern; with two scenes both keep the delta. This is
  the "swap one band's aux for another's mid-changeover" move, and it was load-tested on a
  console: only that bus pair moved, every other aux stayed
  ([console-behavior.md](console-behavior.md#getting-a-file-onto-the-desk)).

The header's filter masks are derived from the body, so a fader edit is one line under one
filter, and a bus mix is the bus and its sends and nothing else.

### Describe a whole night

`band-setup TEMPLATE PLAN.json -o OUT.scn [--snippet OUT.snp]` applies one JSON plan:
title, channel names, presets, head amps, faders and mutes, per-channel low cut / EQ /
compressor / gate / pan / source, DCA membership, monitor-mix copies and send trims, FX
slots, routing banks, every output bank, USB card record tracks by source. Every value is validated against the console's
vocabulary before a line is written, and the result is verified to differ from the
template only in the paths the plan named and the sends a stereo-linked pair mirrors
them to; every changed path is printed by strip, a mirror marked `(mirrored)`. `--snippet`
writes the same change as a snippet. Every section, and the rules a plan must satisfy, are in
[band-plan.md](band-plan.md); start from [`config/example-plan.json`](../config/example-plan.json).

`show-build -o DIR --name NAME --scene … --snippet … --cue "1 Opener scene=0 snippet=1"`
writes a show — the index plus its companion files — in the shape X32-Edit imports.

### Several bands on one desk

A changeover by snippets leaves on the desk whatever the next band's snippets do not write: a
fader, a mute, a send the last band set. One [show plan](show-plan.md) names a base scene, each
band's own scene, and the cues with the filter each is cut by; these work from it.

| Command | Does |
|---|---|
| `show-setup PLAN -o DIR` | cuts each band's cues from its own scene and writes the show X32-Edit imports, each band's finished state as a scene, and a page for the desk. Nothing is written while one band would leave a line in another that the plan does not accept, a cue splits a pair the base links, or a cue carries a line the plan protects: the report says which, strip by strip, with the filter that would carry it |
| `show-edit PLAN` | makes one change in the scene behind every band and in the base: lines copied from one band, edit commands, or a band plan. Each scene is written as a new file, and the report says which row brings each changed line to the desk, or that none does. |

The night then goes onto the desk itself, and `show-edit` can change the band that is on it:
[below](#a-night-in-the-desks-show-memory).

### Check a scene before a gig

| Command | Checks |
|---|---|
| `preflight SCENE --config rig.json [--stage stage.json]` | the scene against the documented rig: outputs, monitor skeleton, routing, links, send taps and presence, groups; `FAIL` exits 1. The config's sections are in [preflight-config.md](preflight-config.md) |
| `preflight SCENE --regenerate rig.json` | nothing: writes the config SCENE satisfies — every section the scene holds, stable enough that `git diff` on a tracked copy shows what moved on the desk. The console's jack count is not in a scene, so `monitor.physical_outputs` and `require_reachable` are written only when `--console MODEL` names the console ([generating one](preflight-config.md#generating-one)) |
| `ports --stage` | the jack, device and wearer each output feeds, from the [stage sidecar](stage-sidecar.md) |
| `audit DIR` | a library's structural invariants |
| `show FILE.shw --check` | a show's cue list: every cue's scene and snippet slot is in the index, and every slot's companion file is beside the `.shw`, has its kind's shape and, for a snippet, the header the index copies; `FAIL` exits 1 |

## On the running desk

[desk.md](desk.md) tells what each of these does, what stops a write and how to put it back.

### Read the running desk

| Command | Reads |
|---|---|
| `pull -o OUT.scn` | the running desk's state into a scene file, so every command above works on the live desk |
| `live-diff SCENE` | the running desk against a file |
| a read-out or `preflight` with `--desk` | the same command on the running desk, with no file between |
| `desk` | who the desk is, what it is doing (selected strip, solo, USB recorder, expansion card), the preferences that matter for a show, and every occupied scene, snippet, cue and preset slot with its header decoded |
| `meters [inputs\|buses\|outputs\|sends\|fx\|monitor\|recorder]` | each slot's peak over a short window, in dBFS, named from a scene |
| `watch REFERENCE` | a timestamped log of every change made on the desk while it runs — by the surface or another client — each moved field named, then the net change against the start; `--snippet` saves that net change as a snippet |

Nothing here writes to the desk; `watch` only subscribes to its change reports
(`/xremote`). Seven commands do: `load` writes a file's lines ([below](#getting-a-file-onto-the-desk)),
`live` an edit's and `undo` puts back either's ([below](#changing-the-running-desk)),
and `show-push`, `show-save`, `show-go` and `show-edit --up` write a night into the desk's show
memory, save a band's slots, fire its rows and make a change on its mix ([below](#a-night-in-the-desks-show-memory)).

### Getting a file onto the desk

- A `.scn`, `.snp`, `.chn`, `.efx` or `.rou` on a USB stick loads from the desk's own
  Scenes, Library and Utility pages. That is the path that honours a snippet's header
  masks and a preset's recall scope on the desk itself.
- X32-Edit imports the same files and its **Load** buttons push them from the computer:
  see [console-behavior.md](console-behavior.md#getting-a-file-onto-the-desk).
- `load FILE` writes a `.scn` or `.snp` from here, line by line over OSC, then reads those paths
  back and writes again what still differs, three passes by default. A line can go missing on the
  way — over Wi-Fi, X32-Edit's Load left a few sends unwritten per pass — so nothing is believed
  until it is read back; exit 1 names the lines the desk answers with another value. A value the
  desk keeps on its nearest step (`200.0` as `202.3`) counts as held and is listed
  ([format.md](format.md#the-steps-the-desk-keeps) names the fields). It writes only what a scene or
  snippet carries, and refuses a file whose own header marks a group safe or leaves a line outside
  its masks, since a recall would skip those.
- `load --dry-run` reads the desk, writes nothing and prints what a load would write, with
  the head-amp changes and the strips whose `mix/on` goes from OFF to ON first.
- `load --keep-bus N` loads a file but leaves one mix as the desk holds it, both sides of
  a linked pair; `--keep GLOB` does the same for any path pattern. One scene then serves
  either running order of a night, and a mix tweaked live survives the changeover.
- Either way: load-test, save the desk's state back, and `diff`. The desk snaps some
  values to its own grid; the diff shows exactly what it kept.

### Changing the running desk

- `live "set-fader 5 -3"` makes any edit command that `snippet --edit` takes on the desk as it is:
  it reads the whole desk, makes the edit on that copy, link rules included, writes the lines that
  differ and reads the desk again, so what else moved is told.
- It stops before writing a head amp, a patch line or one that lets a muted strip be heard, until
  `--careful` is given, and when a line it is to write moves meanwhile. `--dry-run` shows what would
  change.
- `undo` puts back the lines the last `live` or `load` wrote, as the desk held them before, and
  again those of the run before. It stops at a line that is neither as that run wrote it nor as it
  was before.

### A night in the desk's show memory

These take the show plan of [several bands on one desk](#several-bands-on-one-desk);
[show-plan.md](show-plan.md#on-the-desk) has the steps of each.

| Command | Does |
|---|---|
| `show-push PLAN` | puts that show into the desk's own scene, snippet and cue slots, fires every row and reads the whole desk after each to prove it, then puts the mix back as it was |
| `show-save PLAN BAND` | after a soundcheck, saves the band's slots from the desk and the whole desk as that band's newest scene, and tells what the desk holds that its rows would not bring back. Stops when the desk looks like another band, a row was never fired, or a change in the band's files has not reached the desk, which `--bring` puts there |
| `show-go PLAN BAND` | fires the band's rows, reads the desk back, brings what `show-edit` changed since the slots were saved, and names what did not land, what another band left and what was moved by hand |
| `show-edit PLAN --up BAND` | makes the change on the desk too, for the band whose mix is on it |

## What it does not do

- Write DP48 personal-monitor presets, or the MIDI fields of a cue (written as none, in a
  `.shw` and in the desk's own cue list).
- Write the TrueEQ graphic EQs (`TEQ`, `TEQ2`): they decode for reading only. `GEQ` and
  `GEQ2` bands write, verified on a console.
