# The show plan

The JSON document `x32scene show-setup PLAN.json -o DIR` builds a night from: several bands
on one desk, each with a scene of its own, changed over by firing rows of the desk's cue
list. The build writes the show's files, and refuses to while one band would leave its
settings in another.

Do not confuse it with the [band-setup plan](band-plan.md), which writes one band's scene.
A show plan starts from scenes that are already right and decides which part of each the
desk recalls.

Start from [`config/example-show.json`](../config/example-show.json).

---

## Table of contents

- [How a night works](#how-a-night-works)
- [Top-level keys](#top-level-keys)
- [`base` and `bands`](#base-and-bands)
- [`cues`](#cues)
- [`protect` and `accept`](#protect-and-accept)
- [Which scene a band is built from](#which-scene-a-band-is-built-from)
- [What stops a build](#what-stops-a-build)
- [What a build writes](#what-a-build-writes)
- [Reading the report](#reading-the-report)
- [One change in every band](#one-change-in-every-band)
- [On the desk](#on-the-desk)
- [Failure modes](#failure-modes)

## How a night works

Row 1 of the cue list recalls a whole scene, the **base**. Every row after it recalls a
**snippet**: the part of one band's scene that a filter picks, by parameter category and by
strip. A band is a list of rows, and changing over to it fires all of them, in order.

A snippet touches what its filter names and nothing else. Whatever a band's rows do not
write stays as the last band left it: a send only the headliner's rows set still holds the
headliner's level when the opener comes back. Row 1 clears that, and puts the whole desk
back with it, every strip the engineer has moved since included.

So `show-setup` works out, from the files alone, every line each band's rows would leave in
each other band, and stops on any that nobody has accepted.

## Top-level keys

Any other key is an error. A key beginning `_` here, at the top level, is a note and is
ignored.

| Key | Shape | Meaning |
|---|---|---|
| `show` | string | the show's name: `<show>.shw`, and the start of its files' names |
| `base` | `{scene, name?}` | row 1: the full scene, and the name of its row (`base` unless given) |
| `bands` | object, key → `{scene, recall}` | each band's scene, and the cues that make it, in the order they fire |
| `cues` | list of `{name, from, filter, strips}` | the rows after row 1, in the desk's order |
| `protect` | list of `{filter, strips}` | lines no row may carry: the engineer's own |
| `accept` | list of patterns | lines a band may leave in another |
| `pulls` | string | a folder of each band's newer scenes: saved off the desk by `show-save`, or changed by `show-edit` |

`show`, `base`, `bands` and `cues` are required. Paths are relative to the plan's folder; an
absolute path is used as it is.

`show`, `base.name` and each cue's `name` are at most 16 characters, with no double quote or
line break; `show` holds no path separator either. Keep to plain ASCII letters: the desk saves no
scene or snippet under a name with an `é` in it, and `show-push` stops there.

## `base` and `bands`

```json
"base": {"scene": "base.scn", "name": "Club base"},
"bands": {
  "opener":    {"scene": "opener.scn", "recall": ["Opener stage", "Opener mixes"]},
  "headliner": {"scene": "headliner.scn", "recall": ["Headliner stage", "Headliner mixes"]}
}
```

Each `scene` is a full scene of the whole console, one `load` would take. A band's key is
letters, digits, `-` and `_`, starting with a letter or a digit; it names the band in the
report and in `<key>.state.scn`. `base` is taken, and case does not tell two keys apart.

`recall` is every row that makes the band. Two bands may share a cue: a backline row cut
from one band's scene can be in both lists.

## `cues`

```json
{"name": "Opener mixes", "from": "opener", "filter": ["Send 1-8"], "strips": ["ch17-24"]}
```

`from` is the band whose scene the row is cut from. `filter` and `strips` are the words of
[`snippet --filter`](cli.md#snippets-plans-and-shows): a category as the desk's snippet
filter names it (`"EQ"`, `"Send 9-12"`, `"Fader, Pan"`) or `strip` for all thirteen
per-strip categories, and strips as `ch1-14`, `auxin`, `bus9-10`, `main/st`. `strips` may be
left out only when no category is a per-strip one.

The order of `cues` is the order of the rows: the first cue is row 2. There can be 99.

**Bands whose cues name the same filters and strips put each other back**, as long as their
channels read the same inputs. Leftovers come from a filter or a strip that one band's rows
have and another's do not.

Name both strips of a stereo pair. The desk
[mirrors a write across a linked pair](console-behavior.md#stereo-linked-pairs-reconcile-on-recall),
so a row that carries one side alone may move the other with it.

## `protect` and `accept`

`protect` keeps the engineer's own settings out of every row, in the same words as a cue:

```json
"protect": [{"filter": ["EQ", "Gate & Comp"], "strips": ["ch17-24"]}]
```

A row that carries a line one of these selects stops the build, and the report names the row
and what it holds. There is no exception for a single row: narrow the entry instead. No entry
can single out the sends into one mix, because the desk's filters cannot: `Send 1-8` is one
category.

A preamp goes with the input, not with the channel, and the bands' scenes are expected to read
the same inputs as the base. A row with `Preamp HA` sets the preamps its own band's scene has its
channels on. Where the base has another channel on one of those inputs, that channel gets the
gain and +48V, and `protect` may not see it.

`accept` lists the lines a band may leave, as patterns over the paths a snippet is written in
(`/ch/07/mix/13` a send, `/bus/14/mix/fader` a fader), with `*`, `?` and `[1-4]` as in a file
name. The report prints the patterns to paste.

## Which scene a band is built from

For each band, and for `base`, the newest file in `pulls` with one of these names

    <key> YYYY-MM-DD HHMMSS.scn
    <key> YYYY-MM-DD HHMMSS edit.scn

is used when there is one, and the plan's `scene` when there is not.
[`show-save`](#show-save-a-band-after-its-soundcheck) writes the first kind from the desk.
[`show-edit`](#one-change-in-every-band) writes the second from the scene before it, with a change
made. A save looks in those for changes the desk does not have, so leave their names as they are.
The stamp decides, not the file's date, and any other name in the folder is ignored. The report's
`sources` lines name the file each one came from.

So an edit to the plan's own `scene` file does nothing once `pulls` holds a file of that key.
`show-edit` makes a change in the newest file and writes the next one. To go back to an older scene,
move that key's newer files out of the folder.

## What stops a build

| Finding | What clears it |
|---|---|
| A band leaves lines in another that nobody has accepted | a cue with the filter the report prints, first in the other band's `recall`; or the `accept` patterns it prints |
| A row names one side of a pair the base links | both sides in `strips`, or the pair unlinked in the base scene |
| A row names both sides, unequal, of a pair the base links and the band's scene does not | the pair linked in the band's scene, or unlinked in the base's |
| A row carries a line `protect` selects | a narrower `filter` or `strips`, or a narrower `protect` entry |

The report is printed either way. With any of these it says `not written:` and why, nothing is
written and the exit code is 1.

What a band's scene holds and its rows do not bring is not an error: the desk keeps the base's
value there, or the one a row cut from another band sets. The build counts such lines, and
`night.md` lists them, since that is where a filter that is too narrow shows. A cue added for
them goes last in the band's `recall`.

## What a build writes

| File | What it is |
|---|---|
| `<show>.shw`, `<show>.000.scn`, `<show>.NNN.snp` | the show, as X32-Edit imports one: the base scene and a snippet for each cue |
| `<band>.state.scn` | the desk once row 1 and the band's rows have fired, as a full scene |
| `night.md` | the page for the desk: the sources, what each row carries, each band's rows, what is left and what is not carried, and the night's commands |

All of them are written or none is. A file already there is refused without `--force`, and
with it a file the build reads is still refused. `night.md` is written anew by every build,
so keep notes somewhere else.

A build never deletes: a shorter show leaves the last one's extra snippets in DIR, and the
report names them.

## Reading the report

This one is of the example plan with `Opener mixes` cut to `ch17-20` and no `accept`:

```
sources   base <- base.scn             opener <- opener.scn
          headliner <- headliner.scn
rows      1 Club base (scene)   2 Opener stage   3 Opener mixes
          4 Headliner stage   5 Headliner mixes
bands     opener: rows 2, 3      headliner: rows 4, 5
protect   no row carries a protected line
pairs     no row splits a pair the base links

leaves      in opener   in headliner
opener      -           nothing
headliner   6 lines     -

headliner leaves 6 lines in opener, until row 1 is fired:
written by row 5 "Headliner mixes"; none of opener's rows carries them
  ch 21 Gtr 2 DI   in Guitar   -24.5 (base  -9.2)   in Guitar 2  -7.0 (base   0.0)
  ch 22 Gtr 2      in Guitar 2 -11.5 (base   0.0)
  a row that carries them: "filter": ["Send 1-8"], "strips": ["ch21-22"]
      cut from opener: 16 lines, none protected
  or accept them: "accept": ["/ch/21/mix/0[1256]", "/ch/22/mix/0[56]"]

not written: headliner leaves lines in 1 band that nobody has accepted
```

- Rows are numbered as the desk lists them, the base being row 1.
- The table reads across: what the band on the left leaves in the band above.
- Each strip shows the value it would be left at, and in brackets the base's, which is what
  the other band was built on.
- A linked bus pair is one mix and is told once, by what its two names share: `Guitar L` and
  `Guitar R` are `Guitar`. A send that is switched off reads `off`.
- A strip with more than four such settings is told by what they are, without the values.
- What a band leaves alike in several bands is told once. The row it suggests is then a cue for
  each of them.
- The row it suggests names both sides of any pair the base links. A head amp follows the
  channels that read it, so one that none of the band's channels reads fits no row.

## One change in every band

    x32scene show-edit plan.json --edit "set-eq 5 2 --gain 3"

A kick gain, a mix, a new input: a change meant for the whole night has to be made in the scene
behind every band and in the base, or the next changeover takes it off again. `show-edit` makes it
in all of them. It works on files alone, and nothing it does reaches the desk, unless
[`--up`](#with-a-band-up) names the band that is on it.

The change is said one way a run:

| Flags | What is done to each scene |
|---|---|
| `--from KEY` with `--bus N` or `--path GLOB`, each repeatable | lines copied out of the scene of a band, or of `base`, as [`transplant`](cli.md#carrying-between-scenes) copies them. A head amp goes by its socket, whichever channel reads it. Name both sides of a linked pair: with one changed, `show-push` can stop at the base |
| `--edit "COMMAND …"`, repeatable, in the order typed | an edit command without its scene and output, in the words of [`snippet --edit`](cli.md#snippets-plans-and-shows). A pair linked in one band's scene and not in another's gets both sides there and one here |
| `--band-plan FILE` | a [band plan](band-plan.md) applied as `band-setup` applies it: for what no edit command sets, such as a send's level, and for many settings at once. Without `title` |

Each is made on the scene [the band is built from](#which-scene-a-band-is-built-from), and on the
base, less the one named by `--from`. `--to KEY`, repeatable, names the scenes to change instead. A
row cut from one of them takes the change to every band that recalls it.
Every scene that changes is written as a new file, `pulls/<key> YYYY-MM-DD HHMMSS edit.scn`, which
is that key's scene from then on. It is the old one with only the change's lines different. All of
the files are written or none is, and a scene one of them refuses stops the run. `--dry-run`
makes the change and prints the report, and writes nothing.

This makes two faders the same for the opener and for the base:

    x32scene show-edit plan.json --edit "set-fader 3 -6" --edit "set-fader 26 -12" --to base --to opener

```
base     made on  base.scn, the plan's own; from now on base is built from the file below
                  edited 3
                  edited 26
         wrote    pulls/base 2026-05-01 120000 edit.scn   2 lines
  row 1 "Club base" brings 2, with the whole desk
    ch 03 Snare Top   fader  -6.0 (was  -4.4)
    ch 26 Vox 4       fader -12.0 (was  -6.7)

opener   made on  opener.scn, the plan's own; from now on opener is built from the file below
                  edited 3
                  edited 26
         wrote    pulls/opener 2026-05-01 120000 edit.scn   2 lines
  row 2 "Opener stage" brings 1
    ch 03 Snare Top   fader -6.0 (was -4.5)
  row 1 "Club base" brings 1, with the whole desk
    ch 26 Vox 4   fader -12.0 (was  -6.7)

nothing is on the desk yet
  x32scene show-push plan.json               PA and monitors off: the whole night into the desk's memory
  x32scene show-go plan.json BAND --reset    then, for each band: row 1 and its rows
with no push, show-go brings a band what its own rows carry of it, and saves those rows
the files show-setup wrote before this are out of date
to take it back: move the files written above out of pulls
```

Under each scene are the lines the edit command printed, then its changed lines by what brings them
to the desk:

| The report says | Meaning |
|---|---|
| `row N "name" brings K` | a row of the band writes what the change set |
| `row 1 "name" brings K, with the whole desk` | no row of the band writes the line, and the base has what the change set. For the base, every line |
| `row N "name" is cut from X's scene and brings its value` | one of the band's rows writes the line, from another band's scene, which has another value |
| `the engineer's own, in no row by design` | a [`protect`](#protect-and-accept) entry selects the line, so no row carries it. The desk gets the base's value: change the base too |
| `in the file only: K lines no row of X carries` | nothing brings the change to the desk |

A line counts as a snippet writes it: a fader and a mute are two. When the change alters which lines
a band leaves in another, the [table](#reading-the-report) follows.

Under `brings K`, a source is the input the channel then has on the desk. It can be another than the
file's when the band has a patch of its own and no row carries that. A change of what a channel
listens to also changes which head amp a row carries for it. The report tells the source, not the
gain or the +48V.

A change that adds to what [stops a build](#what-stops-a-build) is refused, exit 1, with nothing
written: a line left in another band that was not left before, a pair split, a protected line
carried. The report prints the rows and the `accept` patterns that settle it, as `show-setup` does.
What was already unsettled is named and does not stop the change.

**Then put it on the desk.** With the PA and the monitors off, `show-push plan.json` writes the
night into the desk's memory again and puts the mix it found back, so the change is not on the desk
yet. `show-go plan.json opener --reset` fires row 1 and the band's rows, and with them every line
under `brings K`.

**Or bring it band by band.** Without a push, `show-go plan.json opener` fires the band's rows, finds
the changed lines still as the files before had them, writes those to the desk, reads them back and
saves the rows that carry them again. It does this only when every line the rows left short is such a
line. `show-save` before that stops and names the lines its slots carry, since it would take the
change out of the band's newest scene again:
[`--bring`](#show-save-a-band-after-its-soundcheck) puts them on the desk first. Row 1 is not
brought: a line only it brings waits for a push. With the band already up, save before `show-go`:
its rows are fired over what was turned since the last save.

To take a change back before any other command, move the files `show-edit` wrote out of
`pulls`.

### With a band up

A push moves the whole mix, so it has to wait while a band plays or checks. `--up` makes the change
for the band that is on the desk now, on its mix as well as in the files:

    x32scene show-edit plan.json --edit "set-fader 3 -6" --up opener

The edit is made on the desk's own state, so a fader turned since the last save is edited where it
stands. Only the lines it changes are written, heard as they land, and the desk is read again; then
the files are written, as without `--up`. When the desk does not take the change, no file is written:
run the same command again.

- Nothing is written when the desk's show is not the plan's, or when its mix looks more like another
  band, or like row 1 alone, than the one named. `--anyway` makes the change on such a mix as it is.
- A head amp, a patch line, and a line that lets a muted strip be heard stop it until `--careful` is
  given. A main fader stops it for as long as the desk's *Safe Main Levels* is on. Both are as for
  [`live`](desk.md#what-stops-it-before-a-write).
- When a line it is to write is moved at the desk, or no longer answered for, before the first
  write, nothing is written, on the desk or in the files: run it again.
- No slot is saved, so what else was turned on the desk stays out of them. A band's slots get what
  its rows carry of the change at its next `show-go`, those of the band that is up also at its next
  `show-save`.
- What no row of the band carries is on the desk until row 1 is fired. Row 1 has the change from the
  next push on.
- `--edit` and `--from` go with it, `--band-plan` does not.

`--dry-run` reads the desk and prints both reports. `undo` does not take this back: the report's
last lines say what does. That fires the band's rows, so what was turned since its last save goes
too.

## On the desk

`show-setup` writes files for X32-Edit to import. With a desk connected, that import also writes
the show file's scene safes to the desk
([what was seen](console-behavior.md#getting-a-file-onto-the-desk)); a build's show has none, so
set yours again afterwards. The commands here do the desk's part over the network: the night goes
onto the desk once, and each band has its slots saved after its soundcheck and its rows fired
when it is on.

    x32scene show-push plan.json
    x32scene show-save plan.json opener
    x32scene show-go plan.json headliner

Each takes the desk's address from `--ip` or `X32SCENE_IP`. The first two need `"pulls"` in the
plan: a push keeps the mix it finds there, and a save the band's new scene.
[The running desk](desk.md) has the commands that work without a plan.

### `show-push`: the night into the desk's memory

    x32scene show-push plan.json

**Turn the PA and the monitors off first.** The whole mix moves while it runs, the desk's own
mutes and +48V with it.

1. Reads the desk's show. It stops, with nothing written, when the show has another name, or
   scene 0, a snippet slot or a row it needs holds something else, or a row past its last is
   in use. `--replace` writes over those and empties those rows; any other slot stays as it is.
   What a slot holds cannot be read over the network, so what is written over is gone.
2. Saves the mix as it is to `pulls/_found YYYY-MM-DD HHMMSS.scn`.
3. Loads the base and saves scene 0, then loads each band's scene and saves the snippet slots
   of the cues cut from it. The slots are the ones `show-setup` writes: the first cue is
   snippet 0 and row 2.
4. Names the show and writes the cue list, each row whole: a number, a skip or a MIDI message set
   on one of them at the desk is written over. The scene, the slots, the rows and the name are each
   read back.
5. Fires row 1, then each band's rows in order, and reads the whole desk after each. A row has
   landed when the desk holds what the row should leave, on every line and not only its own. A
   line that is off is read once more, and then printed with the desk's value and the show's.
6. Puts the mix back.

```
the whole mix moves until it is put back, mutes and +48V too: keep the PA and the monitors off
found     the mix as it was is in pulls/_found 2026-05-01 140000.scn
base      loaded (451 lines), saved as scene 0 "Club base"
opener    loaded (3 lines), saved as snippets 0 "Opener stage", 1 "Opener mixes"
headliner loaded (10 lines), saved as snippets 2 "Headliner stage", 3 "Headliner mixes"
show      named "Club night", rows 1 to 5 written
row 1     Club base landed
row 2     Opener stage landed
row 3     Opener mixes landed
row 4     Headliner stage landed
row 5     Headliner mixes landed
found     the mix is back as it was (454 lines)
the show is on the desk and every row landed
```

When a step fails, the mix still goes back and the exit code is 1; an error of the command's own
puts it back too. When the desk stops answering, or on Ctrl-C, it does
not go back: the command prints the `load` line that does it. Run that line first, since a push
keeps the mix it finds. `show-push` again then finishes the show, because a slot with the plan's
own name is not in its way.

A push leaves the mix it found on the desk, not the base. So the first band of the night is
`show-go plan.json opener --reset`, which fires row 1 before its rows.

A scene safe set on the desk stops a push, with `--replace` or without: a recall skips what is
safe, so row 1 could not be proven.

**The main faders.** While the desk's *Safe Main Levels* preference is on,
[nothing here moves them](console-behavior.md#scene-recall-is-scoped-and-channels-can-be-safed).
A push stops when they are not where a scene it loads has them, so turn it off for the push. With it
on during the show and the faders moved since the base was saved, `show-go --reset` names the two as
off row 1 and exits 1, with the rest on the desk. `show-save plan.json base` makes where they stand
the base's, and row 1 lands again: do it
[with no band's rows on the desk](#show-save-a-band-after-its-soundcheck).

`--dry-run` reads the desk's show and prints the steps. `--settle SECONDS` is how long the desk
is given after a row is fired, 2 unless set.

| Exit | When |
|---|---|
| 1, nothing written | the plan would not be built, the desk holds something else where the show goes, or a scene safe is set |
| 1, the mix put back | a scene or a write is not held or a row does not land, the lines told in words |
| 2 | the desk stops answering, naming the `load` that puts the mix back when anything was written |
| 130 | Ctrl-C, the same |

### `show-save`: a band after its soundcheck

    x32scene show-save plan.json opener

Saves what the desk holds into the slots of the cues cut from that band, with the filters the plan
gives them, and the whole desk as
`pulls/opener YYYY-MM-DD HHMMSS.scn`, which is that band's scene
[from then on](#which-scene-a-band-is-built-from). No row is fired, and without `--bring` the mix
is not touched.

```
row 2     Opener stage saved, 3 lines changed
row 3     Opener mixes saved, 4 lines changed
kept      the desk as it is in pulls/opener 2026-05-01 183000.scn

not saved: 4 lines none of opener's rows carries
  ch 21 Gtr 2 DI   in Vox  -6.0 (base  -8.9)
  ch 22 Gtr 2      in Vox  -6.0 (base -10.7)
  a row that carries them: "filter": ["Send 9-12"], "strips": ["ch21-22"]
      cut from opener: 8 lines, none protected
the engineer's own: 3 lines, in no row by design
  still on the desk, and in the file just kept

saved, not recalled: the next show-go to opener proves it
the files show-setup wrote before this save are out of date
```

After the rows it saved, it tells what the desk holds and the band's rows would not bring back:

- **another band's row**: lines of a row in this band's `recall` that is cut from another band.
  That row is saved with the band it is cut from.
- **no row**: with the filter of a row that would carry them.
- **left by** another band, since row 1 was last fired. The band's new scene has those values too,
  and a row cut from it for those lines carries them.
- **the engineer's own**: lines `protect` selects, which no row carries.

The file just kept has the values of all of these. On the desk, any row that writes them, row 1
included, can undo them.

Then the night is worked out again from the new scene. When a band now leaves something else in
another, the table is printed; anything nobody has accepted makes the exit code 1, with the
slots saved all the same.

Nothing is saved when the rows and slots on the desk are not the plan's, by their names, the
snippets' filters and what each row recalls. An older build of the same plan is not told apart by
that.

Nor is anything saved when the desk looks more like another band, or like row 1 alone, than like
the one named: over the lines that band's rows write, fewer are off the other's. The same goes for
a desk that looks more like the band with one of its rows never fired. The report names that row to
fire at the desk, and any of the band's rows to fire again after it, because it writes some of their
lines otherwise. A change from `show-edit` that the desk does not have counts for none of this. A
row of a few lines that was fired and then turned back by hand reads as never fired.
`--anyway` saves the desk as it is, for that or for a mix built from nothing.

Nor when the band's newest scene has a change that its rows carry and the desk does not have:
`show-edit` wrote it, nothing has brought it, and the desk still has the value from before. Each
line is named with both values. `--bring` writes the new values to the desk, heard at once, reads it
again and saves; `--anyway` saves without them. A value put back by hand to what it was before the
change reads the same way. `--bring` writes head amps, patch lines and unmutes too, with no
`--careful`: run `show-save` without it first, which names them. While the desk's *Safe Main Levels*
is on, a main fader among them is not held: nothing is saved, and the other lines stay on the desk.

What a save keeps is the desk's value. When `show-edit` changed it in the band's scene since its
last save, and a hand has moved the control or no row of the band carries it, the save goes through
and names it before the file is kept. A value typed that the scene had already is no change.

```
this save drops 1 line changed in opener's newest scene, which the desk does not have:
  ch 21 Gtr 2 DI   fader -8.0 (desk -6.0)
kept      the desk as it is in pulls/opener 2026-05-01 183000.scn
```

A change is taken for what it sets, not for the line it is on. A gain belongs to its channel: with
the channel patched to another input on the desk, `--bring` leaves the old input alone and the save
names the gain beside the one the channel has there. A setting of an effect, its feeds among them,
is not brought when another effect is in the slot, nor a source when its slot gives another input on
the desk; each is named instead. A source that gives the strip the input it has already is no
change.

Leave the desk alone while it runs. It is read before and after the saves, and when a line that
was saved moved in between, no file is written and the command says to run it again. When a line
`--bring` is about to write has moved since it was read, or the desk no longer answers for it,
nothing is written or saved.

`show-save plan.json base` saves the whole desk as row 1's scene. Do it while no band's rows are
on the desk, after row 1 and the changes meant for everyone: what a band's rows wrote becomes
the base for every band, and the command names those lines and exits 1. A change `show-edit` made in
the base's scene that the desk does not have stops it as a band's does, with the same two flags.

| Exit | When |
|---|---|
| 1, nothing saved | the desk's rows and slots are not the plan's |
| 1, nothing saved | the desk looks like another band, row 1 alone, or BAND with one of its rows never fired, more than BAND |
| 1, nothing saved | BAND's newest scene has a change its rows carry and the desk does not have, each line named |
| 1, nothing saved | the desk does not hold a line `--bring` wrote; the others stay on it |
| 1, nothing written or saved | a line `--bring` is to write moved meanwhile |
| 1, no file written | a saved line moved meanwhile |
| 1, the slots saved | the plan now has something to settle, or `base` was saved with a band's settings in it |
| 2 | the desk stops answering |
| 130 | Ctrl-C |

### `show-go`: change over to a band

    x32scene show-go plan.json headliner

Fires the band's rows in the order of its `recall`, gives the desk `--settle` seconds after
each, then reads the whole desk and says whether each row landed and what else the desk holds.

```
row 4     Headliner stage: 4 lines to move
row 5     Headliner mixes: 6 lines to move
firing    rows 4 and 5, then reading the desk back
row 4     Headliner stage landed
row 5     Headliner mixes landed
moved on the desk, in none of headliner's rows:
  ch 21 Gtr 2 DI   in Vox -6.0 (base -8.9)
the engineer's own: 3 lines, in no row by design
headliner is on the desk: every row landed
```

- **Before**: how many lines each row will move, and for row 1 how many of them are the engineer's
  own.
- **After**: a line a row should have moved and did not, a line that moved meanwhile and is in no
  row, what other bands left, what was moved on the desk and is in none of BAND's rows, and the
  engineer's own as a count.

`--dry-run` stops after the first lines, with nothing fired. `--reset` fires row 1 first, for the
first band of the night and for one that comes up wrong: the whole desk goes back to the base,
the engineer's own strips included, and the count of those is on row 1's line.

A slot can be older than its band's newest scene, after a `show-edit` with no push. When every line
the band's rows left short is one that changed since, `show-go` brings them: it writes them to the
desk, reads them back and saves the rows that carry them again.

```
row 4     Headliner stage landed
row 5     Headliner mixes landed
brought   1 line changed since its row was saved, read back:
  ch 03 Snare Top   fader -6.0 (was -4.5)
row 4     Headliner stage saved again
```

A row is not saved again when the desk holds part of it otherwise: a later row writes that part, or
the channel's source changed and no row carries it, so its head amp is another one. Its lines are
brought at each `show-go` until a push. When only some of the lines a row left short changed since,
nothing is brought, and the report counts those that did.

A line a row should have moved and did not is printed with the desk's value and the show's, and
the exit code is 1. So is a line no fired row writes that moved while the command ran, by a hand
on the desk or because the desk links a pair. Lines another band left are there until row 1 is
fired, and are named; what the plan accepts is a count.

When a row does not land a second time either, the desk may hold an older build of the plan.
`show-push` puts this one there, and moves the whole mix to do it, so not while anyone is
listening.

Nothing is fired when the rows and slots on the desk are not the plan's, told as `show-save` tells
it. Change over from the desk itself and nothing here is needed: these are the rows of its cue
list.

| Exit | When |
|---|---|
| 1, nothing fired | the desk's rows and slots are not the plan's |
| 1 | a row did not land, a line in no row moved meanwhile, or a line it was to bring moved first, was not answered for, was not held, or moved as it was saved |
| 2 | the desk stops answering, naming the rows that were fired, and the lines written and rows saved |
| 130 | Ctrl-C, the same |

## Failure modes

The whole plan is checked before any scene is opened, and a refusal names the entry.

| What you see | Why |
|---|---|
| `this is a band plan: band-setup takes this` | the file is the other kind of plan |
| `<key>'s scene FILE: …` | the file is not a full scene of the console, or is one `load` refuses |
| `its filter selects no line of <key>'s scene` | the cue's categories and strips have nothing in common, such as `Send Matrix` on channels |
| `<key>'s scene has PATH, which the base scene does not` | the base is from older firmware, or has lost a line |
| `not saved: N lines changed in X's newest scene, and the desk does not have them` | a `show-edit` the desk never got, or a value put back by hand to what it was before the change: [`--bring` or `--anyway`](#show-save-a-band-after-its-soundcheck) |
| `sources` names another scene than the plan does | `pulls` holds a file of that key, from `show-save` or `show-edit`; the newest stamp wins |
| `the desk does not hold …` or `row 1 did not land`, with only the main faders named | the desk's *Safe Main Levels* preference is on: see [`show-push`](#show-push-the-night-into-the-desks-memory) |
| `the desk did not save snippet slot …`, or `scene slot 0` | the cue's name, or the base's, has a letter past ASCII, such as `é`: respell it in the plan |
| `scene slot 0 keeps … safe, which its recall skips` | the desk's slot had safes of its own, which a save keeps: delete the slot on the desk and push again |
| `also in DIR, not of this build: …` | files named like the show's that this build did not write: an earlier build's, or a scene the plan reads. Look before deleting one |
