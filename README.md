# <img src="https://raw.githubusercontent.com/phierceweb/x32scene/main/.github/images/icon.png" alt="" width="32" height="32" align="absmiddle"> x32scene

[![PyPI](https://img.shields.io/pypi/v/x32scene)](https://pypi.org/project/x32scene/) · [Project page](https://phierceweb.com/projects/x32scene/)

Create X32 / M32 console files on the fly. Build, update, modify, transfer settings using AI via Python.

![Eight channel faders in X32-Edit, before and after: Kick Sub and Snare Top come up, Snare Bot comes down a little, and Rack 3 goes all the way down.](https://raw.githubusercontent.com/phierceweb/x32scene/main/.github/images/in-ear-mix-before-after.jpg)

<sub>The vocal in-ear mix in X32-Edit, before and after `x32scene transplant example.scn example-alt.scn --bus 9 -o out.scn` carried it over from another scene. These are the first eight channels; the only lines that change in the scene belong to that mix.</sub>

# Why x32scene

The X32 is a wildly capable mixer. Almost anything can be routed anywhere between hardware
inputs and outputs. With that capability comes a lot of complexity and a steep learning
curve, and developing a great scene is a lot of work: the right EQs, frequency-keyed gate
settings, the aux setup for each player's in-ears, the routing to the stage boxes. Copying
any of it by hand, one control at a time, is slow and easy to get wrong. **x32scene**
exposes commands that do that work on the scene file and save a new scene that loads
onto the desk.

Some of the things it does that are hard to do any other way:

- **Move a whole set of inputs to a second stage box.** `move-inputs` re-points each
  channel's source through the routing banks and its head-amp gain and phantom travel with
  it, because the X32 stores gain by physical input, not by channel. The move is
  all-or-nothing: every move is checked first, and one that would also re-source or re-gain
  a channel it did not name is refused.
- **Carry one player's in-ear mix into the next band's scene.** A monitor mix is a bus
  strip plus every sender's send into it, both sides of a stereo pair; `transplant` moves
  exactly those lines and nothing else, and `snippet --bus` writes the same mix as a
  snippet the desk recalls mid-changeover while every other aux stays put. Loaded on a
  console, a full pull afterwards differed from the starting scene in only that pair's
  lines.
- **Set an effect by parameter name.** Every one of the 61 effect types is mapped
  parameter by parameter, so "plate in FX 4, decay 2.1, damping 8 kHz" is one command,
  written in the desk's own token format; a type change starts from the parameter line
  the desk itself writes.
- **Describe a whole night in one file.** A JSON plan — names, head amps, EQ, dynamics,
  monitor mixes, effects, routing, outputs — applied to a known-good template, every
  value checked against the console's vocabulary, and the result refused if it changed
  anything the plan did not name.
- **Know what actually changed.** `diff --by-strip` says "channel 23, send to bus 9,
  level −14.0 → −11.0", and `history` follows one parameter across every scene you have
  saved.

## What it is

An X32 stores its state as plain text, one parameter per line: input patching, head amps,
every monitor mix, effects, routing. The console and its editor edit that state one
control at a time. x32scene works on the files instead. It parses every kind the console
reads and writes, keeps each file byte for byte (`Scene.parse(text).dump() == text`), and
applies edits so that the result differs from its source by exactly the intended lines;
`x32scene diff` lists every value that changed. Edit commands never overwrite the file they
read, and will not land on a file that already exists unless you pass `--force`; the changed
file is loaded on the console by you.

The live layer: `pull` captures the running desk as a scene file so every command works
on the live console, `desk` reports its identity, status and memory slots, `meters`
reports levels, `watch` logs every change made on the desk as it happens, and `load` puts
a scene or snippet onto the desk and reads it back until the desk holds it. `live` makes an
edit on the running desk, and `undo` puts back what the last `live` or `load` wrote. For several
bands on one desk, `show-push` puts the night into the desk's own scene, snippet and cue
slots and fires every row to prove it, `show-save` saves a band's slots after its soundcheck,
and `show-go` changes over to a band and says what landed.

Most read commands have a `--json` form, the vocabularies the console accepts are listed by
commands, and the reference docs state which facts were observed on hardware and which
were read from a manual, so the tool can be driven by an AI agent as well as by hand.

## What it handles

| File | What it is | Read | Write |
|---|---|---|---|
| `.scn` | a whole console | yes | every edit command, `band-setup`, `transplant` |
| `.snp` | a snippet — lines the desk recalls *in place*, everything else untouched | yes | `snippet` |
| `.chn` | one channel strip, per section | yes | `extract-preset` / `apply-preset` |
| `.efx` | one effect slot | yes | `extract-fx` / `apply-fx` |
| `.rou` | the input routing banks | yes | `extract-routing` / `apply-routing` |
| `.shw` | a show: cues that recall scenes and snippets | yes | `show-setup`, `show-build` |

[docs/capabilities.md](https://github.com/phierceweb/x32scene/blob/main/docs/capabilities.md)
lists every command by the job it does.

## What the operations are

**Reading.** Channel sources resolved through the routing banks and user patch, every
output's feed and tap point, the mix buses and their stereo pairs, one monitor mix or all
of them as a matrix, the USB record map, the FX rack with parameters by name, DCA and
mute groups, the desk-wide settings (monitor, talkback, oscillator, recorder, user-assign
buttons) in words, and a markdown report of the whole scene.

**Comparing.** `diff` between two files, by path or grouped by strip with the moved
fields named; `history` of one parameter across a dated library; `audit` of a library's
structural invariants; `presets-diff` of a channel-preset folder against a scene;
`live-diff` of the desk against a file.

**Editing.** Strip settings (name, fader, mute, pan, EQ, low cut, compressor, gate), FX
slots by parameter name, a head amp's gain and +48V, a channel's input source, a set of
channels moved to stage-box inputs with their head amps, an output's feed, the routing banks.
Values are written in the console's own token formats and checked against its vocabularies.
Fader, mute, EQ, low cut, compressor, gate and head-amp edits are mirrored to a stereo-linked
partner unless told not to; a name and a pan stay per side, and the FX, input-source,
stage-box, output and routing edits never mirror.

**Carrying between scenes.** `transplant` copies chosen lines from one scene into another
and touches nothing else: a whole monitor mix (the bus strip and every send into it), any
path pattern, or a channel's sections with the head amp re-mapped. Presets do the same
one strip, slot or bank at a time.

**Snippets.** The delta between two scenes, edits applied in memory, or one monitor mix
whole, written with the filter masks the desk reads derived from the body. Loaded on a
console, a snippet of one bus pair changed that pair's lines and no others; the details are
in the console-behaviour doc.

**Plans and shows.** `band-setup` applies one JSON plan (names, head amps, processing,
monitor mixes, effects, routing, outputs) to a template, validates every value first, and
refuses to write if the result strays outside the paths the plan named. `show-setup` takes a
plan for several bands on one desk, where changing over by snippets leaves behind whatever the
next band's snippets do not write. It cuts each band's snippets from that band's own scene,
lists strip by strip what each band would leave in the others, and writes the show once
nothing is left that the plan has not accepted. `show-edit` makes one change in every band's
scene and says which row brings it to the desk; with `--up`, the band that is on the desk
gets it at once, and the others at their next `show-go`. `show-build` writes a show index with cues and
its companion files in the shape X32-Edit imports.

**Checks.** `preflight` compares a scene against a documented rig — outputs, monitor
skeleton, routing, stereo links, send taps, groups — and a stage sidecar recording which
jack and which person each output feeds. Exit 1 on a failure. There is no rig to check
against until you describe yours: `preflight GOOD.scn --regenerate rig.json` writes it from a
scene you trust, and `preflight tonight.scn --config rig.json` checks later scenes against it.

## What the desk does with a file

A file that round-trips can still not do what was intended once the
console loads it. The docs record what was learned by loading files on hardware and
reading the state back: the token formats a bad value silently aborts a line on, the
frequencies and effect parameters the desk snaps to its own grid, how stereo-linked pairs
reconcile on recall, and the difference between the desk's USB import and X32-Edit's Load
(which pushes a file's lines from the computer). See
[docs/console-behavior.md](https://github.com/phierceweb/x32scene/blob/main/docs/console-behavior.md)
and its load-test loop before trusting a generated file at a gig.

## Scope

- Files, a view of the running desk, and seven commands that write to it: `load` puts a
  file's lines on the desk, `live` makes an edit on it, `undo` puts back what the last `live`
  or `load` wrote, `show-push` puts a night into its show memory, `show-save` saves
  a band's slots, `show-go` fires a band's rows, and `show-edit --up` makes a change on the
  mix of the band that is on the desk. Each reads the desk back and names what
  did not take. No other command writes to the console.
- Round-trip and diff prove that only the intended values in a file changed; the console is
  the only proof it is semantically correct.
- Snippets and presets loaded from a USB stick go through the desk's own recall and
  header masks; X32-Edit's Load pushes the lines instead. Both were used in testing; the
  USB route was not observed directly.
- Pre-1.0: pin to a tagged release.

## How it relates to other tools

| Tool | What it is | How x32scene relates |
|---|---|---|
| X32-Edit, Mixing Station | Editors for the live console | They change the desk one control at a time. x32scene works on the files those editors save and load, and shows what changed between two of them |
| Patrick-Gilles Maillot's X32 utilities and protocol document | The reference for the console's OSC dialect, and command-line tools that copy, save and drive it | x32scene's OSC layer implements the part of that dialect its commands use; its enumerations were checked against a console and the document's corrections are noted where the desk disagreed |
| OSC libraries (python-osc and the like) | Generic OSC transport | x32scene carries its own small X32 dialect encoder, because the console's node queries and meter blobs are not plain OSC |
| A scene library in git | Version control of `.scn` files | x32scene adds a diff in the console's terms and edits that keep every other byte in place |

## Install

```bash
pip install x32scene
```

Python 3.12 or newer, one dependency ([pw-foundation](https://pypi.org/project/pw-foundation/)).
Releases are tagged; `main` is the development line. Release notes:
[CHANGELOG.md](https://github.com/phierceweb/x32scene/blob/main/CHANGELOG.md).

## Commands

On files:

```bash
x32scene info | inputs | ports | buses | iem | iem-matrix | record-map | fx | dca | console | report   scene.scn
x32scene header FILE                       # a file's header decoded
x32scene show show.shw                     # a show index
x32scene vocab routing|taps|sources [KEY]  # the tokens the console accepts
x32scene fx-types [CODE]                   # every effect type and its parameters
x32scene diff a.scn b.scn [--by-strip]     # what changed
x32scene history PATH… --dir DIR           # one parameter across a library
x32scene set-eq | set-comp | set-gate | set-lowcut | set-preamp | set-fader | set-mute | set-pan | set-dca | set-mute-group | set-assign | rename | set-scribble   scene.scn STRIP … -o out.scn
x32scene set-fx | set-input | set-output | set-routing   scene.scn … -o out.scn
x32scene set-headamp scene.scn 5 --gain 30 -o out.scn      # a head amp's gain and +48V, by channel or --input
x32scene move-inputs scene.scn 1:1 2:2 --to B -o out.scn   # channels onto stage-box inputs
x32scene set-bus-link scene.scn 13 on -o out.scn           # link a bus pair as the desk does
x32scene transplant src.scn dst.scn -o out.scn --bus 1 --path /headamp/000 --ch 3 --scope eq
x32scene snippet a.scn b.scn -o delta.snp | a.scn -o mix.snp --bus 9 | a.scn -o eq.snp --edit "set-eq 5 2 --gain 3"
x32scene snippet a.scn -o guest.snp --filter "Send 9-12" --strips ch,auxin,fxrtn   # what a desk slot with that filter recalls
x32scene band-setup template.scn plan.json -o out.scn [--snippet out.snp]
x32scene show-build -o DIR --name Night --scene a.scn --snippet x.snp --cue "1 Opener scene=0"
x32scene show-setup plan.json -o DIR                       # several bands on one desk, checked for what each leaves in the others
x32scene show-edit plan.json --edit "set-fader 3 -6"        # one change in every band's scene and the base
x32scene preflight scene.scn --config rig.json [--stage stage.json] | --regenerate rig.json
```

On the running desk:

```bash
x32scene pull -o live.scn | live-diff scene.scn | desk | meters             # --ip or X32SCENE_IP
x32scene fx | iem | ports | preflight | … --desk                            # a read command on the running desk
x32scene watch reference.scn [--seconds N] [--snippet rehearsal.snp]         # a timestamped change log
x32scene load scene.scn | delta.snp [--passes N]                             # onto the desk, read back until it holds
x32scene live "set-fader 5 -3" "set-eq 5 2 --gain 2" [--dry-run]              # the edit commands on the running desk
x32scene undo                                                                # what the last live or load wrote, put back
x32scene show-push plan.json                                                 # a night into the desk's show memory, every row fired to prove it
x32scene show-save plan.json opener                                          # a band's slots saved from the desk after its soundcheck
x32scene show-go plan.json headliner                                         # a band's rows fired, and whether each landed
x32scene show-edit plan.json --edit "set-fader 3 -6" --up opener             # one change in every band's scene, and on the desk now, with the opener up
```

The blocks above are a summary; all 71 commands, every flag and every environment variable
are in [docs/cli.md](https://github.com/phierceweb/x32scene/blob/main/docs/cli.md). Example
inputs: [`config/example-preflight.json`](https://github.com/phierceweb/x32scene/blob/main/config/example-preflight.json),
[`config/example-plan.json`](https://github.com/phierceweb/x32scene/blob/main/config/example-plan.json),
[`config/example-show.json`](https://github.com/phierceweb/x32scene/blob/main/config/example-show.json),
[`config/example-stage.json`](https://github.com/phierceweb/x32scene/blob/main/config/example-stage.json).

## Use it from Python

```python
from x32scene import Scene
from x32scene.services import transforms as T, transplant

sc = Scene.load("scene.scn")
T.rename_channel(sc, 1, "Kick In")
T.set_headamp(sc, "local", 1, gain_db=30.0, phantom=False)
sc.save("out.scn")

other = Scene.load("friday.scn")
transplant.transplant(sc, other, buses=[9])      # this scene's bus-9 mix into the other
```

The band-setup workflow is one call and raises rather than write anything outside the plan:

```python
from x32scene.orchestrators.band_swap import load_plan, run

report = run("template.scn", load_plan("plan.json"), "out.scn")
```

The library map is [docs/python-api.md](https://github.com/phierceweb/x32scene/blob/main/docs/python-api.md); the plan's own format is
[docs/band-plan.md](https://github.com/phierceweb/x32scene/blob/main/docs/band-plan.md).

## Working from a checkout

```bash
git clone https://github.com/phierceweb/x32scene && cd x32scene
bin/run setup          # venv, editable install
bin/run pytest -n auto # the suite, across every core
bin/run lint           # ruff + the pw-foundation structural gate
bin/run x32scene …     # the CLI, with .env loaded
```

`X32SCENE_CORPUS=~/path/to/scenes bin/run pytest tests/test_roundtrip.py` runs the
round-trip test over your own library.

## Docs

[docs/README.md](https://github.com/phierceweb/x32scene/blob/main/docs/README.md) is the
index, maintained beside the docs.

- [capabilities.md](https://github.com/phierceweb/x32scene/blob/main/docs/capabilities.md) — everything x32scene does, by job, and what it deliberately does not do
- [cli.md](https://github.com/phierceweb/x32scene/blob/main/docs/cli.md) — every command, flag and environment variable
- [desk.md](https://github.com/phierceweb/x32scene/blob/main/docs/desk.md) — the running desk: reading it, watching it, loading a file, editing it live, what stops a write, and putting it back
- [python-api.md](https://github.com/phierceweb/x32scene/blob/main/docs/python-api.md) — driving the library from a script: the layers, `Scene` and `Line`, what each service owns
- [format.md](https://github.com/phierceweb/x32scene/blob/main/docs/format.md) — every file kind and every line, field by field; the enumerations; what is verified against hardware and what is inferred
- [console-behavior.md](https://github.com/phierceweb/x32scene/blob/main/docs/console-behavior.md) — what the desk does when it loads a file, and how a file reaches the desk
- [routing.md](https://github.com/phierceweb/x32scene/blob/main/docs/routing.md) — the two-layer routing model, resolving a channel to its jack, the record map
- [band-plan.md](https://github.com/phierceweb/x32scene/blob/main/docs/band-plan.md) — the JSON plan `band-setup` applies: every section, the stage order, and what a plan may not do
- [show-plan.md](https://github.com/phierceweb/x32scene/blob/main/docs/show-plan.md) — the JSON plan `show-setup` builds a night of several bands from, how to read its report, making one change in every band's scene, and running the night on the desk
- [preflight-config.md](https://github.com/phierceweb/x32scene/blob/main/docs/preflight-config.md) — the JSON expected-config `preflight` checks against: every section and what each catches
- [stage-sidecar.md](https://github.com/phierceweb/x32scene/blob/main/docs/stage-sidecar.md) — recording which jack and which person each output feeds, and what `preflight` checks against it

## Built on pw-foundation

x32scene is built on [pw-foundation](https://github.com/phierceweb/pw-foundation)
([PyPI](https://pypi.org/project/pw-foundation/)), a dependency-light Python foundation:
logging, exceptions, configuration from the environment, pure utilities and a structural build
gate. x32scene uses its atomic-write utilities, structured logging, exception boundary and
config-from-env, and the gate, which fails the build when a file outgrows its line budget.

For other phierceweb projects, see [github.com/phierceweb](https://github.com/phierceweb).

## Contributing

[CONTRIBUTING.md](https://github.com/phierceweb/x32scene/blob/main/CONTRIBUTING.md): never
break the round-trip, run `bin/run lint` and the suite, and a real scene file that does not
round-trip is the most useful bug report — with the console model and firmware, not the file.

## Security

[SECURITY.md](https://github.com/phierceweb/x32scene/blob/main/SECURITY.md). x32scene
sends nothing off the local network and stores no credentials. It reads the desk, and only
the commands named under Scope write to it.

## License

Apache-2.0 — see [LICENSE](https://github.com/phierceweb/x32scene/blob/main/LICENSE).

Not affiliated with, endorsed by, or sponsored by Music Tribe. BEHRINGER, X32, and M32 are
trademarks of Music Tribe Global Brands Ltd. See
[TRADEMARKS.md](https://github.com/phierceweb/x32scene/blob/main/TRADEMARKS.md).
