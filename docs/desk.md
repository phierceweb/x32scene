# The running desk

What x32scene does with a console on the network: reading it, watching it, writing to it, what
stops a write, and putting it back. [cli.md](cli.md#on-the-running-desk) has each command's flags;
[console-behavior.md](console-behavior.md) has what the desk itself does with what it is sent.

---

## Table of contents

- [Which commands touch the desk](#which-commands-touch-the-desk)
- [Reaching the desk](#reaching-the-desk)
- [Reading it](#reading-it)
- [Watching it](#watching-it)
- [Loading a file](#loading-a-file)
- [Editing it](#editing-it)
- [Putting it back](#putting-it-back)
- [A night in the desk's show memory](#a-night-in-the-desks-show-memory)

## Which commands touch the desk

| Command | Reads or writes | What stops it before a write | Does `undo` put it back |
|---|---|---|---|
| `info`, `inputs`, `ports`, `buses`, `iem`, `iem-matrix`, `record-map`, `fx`, `dca`, `console`, `explain`, `report` and `preflight`, each [with `--desk`](#reading-it) | reads | | |
| [`pull`, `live-diff`, `desk`, `meters`](#reading-it) | reads | | |
| [`watch`](#watching-it) | reads | | |
| [`load`](#loading-a-file) | writes a file's lines | a file it [refuses](#what-it-refuses). A head amp, a patch line or a strip it opens does not stop it: [look first](#looking-first) | yes |
| [`live`](#editing-it) | writes the lines its edits change | a head amp, a patch line, or a muted strip let be heard, until `--careful`; the fader of a main while Safe Main Levels is on | yes |
| [`undo`](#putting-it-back) | writes the lines of the last `live` or `load`, as they were | a line neither as that run left it nor as it was before, or a show command that changed the mix since, until `--anyway`. A head amp, a patch line or a strip it opens does not stop it | no: `undo` again puts back the run before |
| [`show-edit --up`](show-plan.md#with-a-band-up) | writes a change on the mix of the band that is on the desk | what stops `live`; a mix that looks more like another band's, until `--anyway` | no: the report's last lines say how to go back to the band's last save |
| [`show-push`](show-plan.md#show-push-the-night-into-the-desks-memory) | writes the desk's show memory, moving the whole mix while it runs | another show in the slots and rows it needs, until `--replace`; a scene safe | no: it puts the mix it found back itself |
| [`show-save`](show-plan.md#show-save-a-band-after-its-soundcheck) | writes a band's slots; the mix only with `--bring` | a mix that looks more like another band's, or that lacks one of the band's rows, until `--anyway`; one that lacks a change its rows carry, until `--bring` or `--anyway` | no |
| [`show-go`](show-plan.md#show-go-change-over-to-a-band) | fires a band's rows, and writes lines changed in its files since they were saved | rows and slots on the desk that are not the plan's | no |

Seven commands write to the desk: `load`, `live`, `undo`, `show-push`, `show-save`, `show-go` and
`show-edit --up`. The others only read it. `show-edit --up` and `show-save` stop, as `show-go`
does, when the rows and slots on the desk are not the plan's.

## Reaching the desk

    x32scene desk --ip 192.0.2.10

`--ip`, or `X32SCENE_IP`, is the console's address (UDP 10023). `--timeout`, or
`X32SCENE_TIMEOUT`, is the seconds to wait for each path's reply (default 0.5); `meters` has
none. [Environment](cli.md#environment) has both variables.

### When a read gives up

`pull`, `live-diff` and the `watch` start pull give up once the first 3 paths go unanswered
with nothing received, or once 8 paths in a row go unanswered, unless a reply arrived late
during them, the last path that answered answers again, or, while no path has answered yet,
the desk answers `/node ch/01/config`, a path every X32 and M32 firmware has: a desk that
lacks some of the reference's paths, even its first ones, or answers slower than `--timeout`,
keeps being read; a desk that went away, or never answered, is not. The error says whether
the device answers `/xinfo` but no `/node` (not an X32/M32, or not ready) or nothing at all.

`desk` gives up once its first 3 status paths go unanswered; when the first 3 preference or
memory-slot paths go unanswered, it asks for `ch/01/config` the same way and reads on when the
desk answers; and it gives up on the memory slots as `pull` does, once 8 in a row go
unanswered and the last slot that answered stays silent too.

### A desk that goes quiet for a moment

The desk goes quiet for about 0.37 s now and then, and what it is sent meanwhile is lost ([what was
seen](console-behavior.md#the-desks-own-show-memory)). A read of the whole desk asks again for the
lines lost, and takes up to a second longer. `show-push` and `show-go` fire again a row lost in such
a moment.

### Exit codes at the desk

| Exit | When |
|---|---|
| 0 | the command did what it says |
| 1 | it stopped before a write, a line or a row is not on the desk as written, or a check fails (`preflight --desk`) |
| 2 | a desk read fails, with nothing written; for the seven that write, also a desk that stops answering later, said so |
| 130 | Ctrl-C ends one of the seven that write |

[Exit codes](cli.md#exit-codes) has every command's.

## Reading it

`--desk` in place of SCENE reads the running desk with a command made for files:

    x32scene fx --desk
    x32scene iem --desk 5

The whole desk is read, every line a scene file holds, and what is printed is what the command
prints of a `pull` of it. [Reading a scene](cli.md#reading-a-scene) has those commands.

    x32scene pull -o live.scn
    x32scene live-diff scene.scn
    x32scene desk
    x32scene meters inputs --scene scene.scn

- `pull [REFERENCE] -o OUT.scn` writes the desk's state: for the paths REFERENCE carries, under
  its header, or without one for every line a scene holds, under a scene header named after OUT
  with nothing safe. Paths that did not answer are left out and warned about on stderr; a reply
  holding more than one line counts as unanswered.
- `live-diff SCENE` is the desk against a file, compared as `diff` compares two files.
- `desk` tells identity, status, preferences, memory slots: a scene, snippet or preset slot with
  hasdata set, and a cue whose number, name, scene, snippet or MIDI type is set (the desk gives a
  cue no hasdata field).
- `meters` tells each slot's peak over a window.

## Watching it

    x32scene watch reference.scn --seconds 600 --snippet rehearsal.snp

`watch REFERENCE` logs every change another client or the surface makes, as it happens:
subscribes, pulls the paths REFERENCE carries, then logs one line per changed path — the local
time `HH:MM:SS.mmm` the desk reported it, the path, the strip, each moved field old -> new. Sends
only `/xremote` and `/node`, never a write.

Ends on Ctrl-C (exit 0) or after `--seconds`, spending at most two round-trip estimates reading
back the paths still waiting ([below](#when-the-watch-ends)), then prints:

- the net change against the start;
- how many paths changed and came back;
- how many pushed addresses had no watched path;
- the paths that still did not answer, whose net change is unknown and left out of the net change
  and the snippet.

Exit 2 when the desk does not answer the start pull; exit 1 when the network fails mid-watch,
after the summary and snippet.

### How a change is caught

`watch` subscribes with `/xremote` before its start pull and renews the subscription through
it, keeping what the desk reports meanwhile, so a change to a path the pull has already read
is logged at the time it was reported; a change to a path it has yet to read is part of the
start. For ten seconds after `/xremote` the desk sends one message per
parameter that changes — the leaf address with its normalized value (`/ch/05/mix/fader ,f
0.4995`, `/ch/05/mix/on ,i 0`), only the fields that moved, a whole-line write split into
the fields it changed, and the desk's own mirroring onto a linked bus as a change of its
own. `watch` renews the subscription every 8 seconds, maps each leaf to the longest path in
REFERENCE above it (`/ch/05/mix/01/level` -> `/ch/05/mix/01`), and reads that line back
with `/node` at most every 150 ms per path, so a fader sweep logs a few lines, not hundreds.

### How long a read-back waits

A read-back is asked twice; a path silent to both is reported as unanswered. How long it waits
before asking again follows the link, as TCP's retransmission timer does (RFC 6298). The
round-trip estimate is the smoothed round trip plus four times its variation, and at least a
quarter `--timeout` above the round trip. It is learned from the start pull's replies and from
each reply to a read-back that was its path's only one out. A read-back that goes unanswered
doubles the wait until the next such reply. The wait is never less than `--timeout` nor more
than four `--timeout`s, so on a link slower than `--timeout` a fader ride is logged while it
happens, about once a round trip; raise `--timeout` for a desk slower than that.

### When the watch ends

When the watch ends, a path with a change not yet asked about, or already reported as
unanswered, is asked at once and again one round-trip estimate later if still silent. A path
with a read-back still out keeps that read-back's schedule, waiting one estimate at most, so one
on its second ask is not asked again. A path still silent two estimates after the end is
reported as unanswered.

### Which replies count

A reply that holds more than one line is not believed. A reply names no query, so while an
earlier read-back of a path that has changed since could still be answering, a reply for that
path is not believed either, nor is one that contradicts the reply that already settled the
path while an earlier read-back is still out. The path is asked again once each read-back of it
still out has had a reply or is six round-trip estimates old (at least six `--timeout`s), and a
reply later than that is taken as lost. A reply for a path with no read-back out is not believed
either, but when it differs from the path's last line the path is read back again. The desk
does not acknowledge `/xremote`: a desk that goes away mid-watch looks like a desk nobody is
touching.

## Loading a file

`x32scene load FILE` writes a `.scn` or `.snp` onto the running desk and reads it back
until the desk holds it.

### What it writes

- Every line the desk does not hold (padding aside), as `/` root writes in file order.
- An FX slot's type line is given half a second before its parameters follow.
- Then every line of the file is read back, and what still differs is written again, up
  to `--passes` rounds. A write can change another line: a linked pair's mirror, an FX
  type resetting its parameters. Each pass writes slower than the last.

It prints each pass's count, then whether the desk holds the file, and names the head
amps it wrote.

### What counts as held

| The desk answers with | `load` | Exit |
|---|---|---|
| the file's value | is done with the line | 0 |
| the nearest of its own steps ([the fields that have them](format.md#the-steps-the-desk-keeps)) | counts it as held, does not write it again, and lists the line with the file's value and the desk's | 0 |
| another value after the last pass: a field with no steps there, such as an effect's parameter; a linked pair's mirror | shows the file's line and the desk's | 1 |
| nothing at the start | writes the line and reads it back once | |
| nothing, ever | names the path as not verified and does not ask again | 1 |

### What it refuses

Exit 1 with nothing written, the desk never contacted, for:

- a `.chn`, `.efx`, `.rou`, `.shw`, or a file whose header is not a scene's or a snippet's;
- a body line that is not a parameter of a scene or snippet (`/config`, `/ch`, `/auxin`,
  `/fxrtn`, `/bus`, `/mtx`, `/main`, `/dca`, `/fx`, `/outputs`, `/headamp`), since a root
  write also reaches the desk's actions and preferences (`/-action`, `/-prefs`);
- a scene whose header marks a group safe, or a snippet line outside its own masks, since
  the desk's recall skips those and a root write does not;
- a file with no parameter lines, or a last line without its newline.

### When the desk stops answering

| When | What happens | Exit |
|---|---|---|
| before any write | nothing is written. A single silent path is probed with `/node ch/01/config`, so a one-line file never writes blind | 2 |
| after writes went out | the passes and head amps written are still printed, and it says the desk may hold part of the file. A failed send ends the same way | 2 |
| Ctrl-C | it says whether anything was written | 130 |

### Leaving part of the desk alone

`--keep-bus BUS` (repeatable) leaves one mix as the desk holds it: the bus strip and every
send into it. `--keep GLOB` (repeatable) leaves the lines matching a path pattern
(`'/ch/29/*'`).

- **Linked pairs.** Either takes in the other side of every pair the desk links, where the
  desk copies a write onto it: the strip's, a send's destination's, and for a head amp the
  one feeding the linked partner channel, under the desk's routing or the file's.
- **Which lines of the partner.** A strip line or head amp is taken in only while its
  `/config/linkcfg` preference is ON on the desk or in the file (`hadly` for the preamp,
  delay and head amp, `eq`, `dyn` for dynamics, gate and insert, `fdrmute` for groups and
  the main mix); the sends, the key filters and `config` (its colour) always. A line taken
  in is kept whole, a channel's name and source with its colour.
- **Read back all the same.** Kept lines are never written and are read back with the
  rest. One that changed during the load is shown as before and after, since a copy the
  load did not foresee and a hand on the desk look the same; one the first read or the
  last missed is named as not verified. Exit 1 either way.

It prints what was kept, and says the desk holds the file outside the kept lines.

Refused with nothing written:

| Case | Exit |
|---|---|
| a pattern no line matches (the desk never contacted) | 1 |
| a `--keep-bus` mix the file has no line of | 1 |
| a file whose `/config/chlink`, `auxlink`, `fxlink`, `buslink` or `mtxlink` differs from the desk's on a pair a kept line belongs to, since a link write rewrites the pair's lines ([console-behavior.md](console-behavior.md#linking-or-unlinking-a-pair)), unless the link line is kept itself | 1 |
| a file whose `/config/linkcfg` differs from the desk's in a preference that gates a kept line on a pair the desk links, unless `/config/linkcfg` is kept itself | 1 |
| the desk does not answer one of those five link lines or `/config/linkcfg` | 2 |

A link token re-sent unchanged moves nothing, so another pair's link may change.

### Looking first

`--dry-run` reads the desk, writes nothing and prints what the first pass of the same load
would write, under the same `--keep-bus` and `--keep`:

1. each head-amp line as its gain or phantom change, and each strip it would unmute
   (`mix/on` OFF on the desk, ON in the file), one per line;
2. every line by strip as `diff --by-strip` groups them, the desk's value -> the file's
   (`not answered` -> the file's values for a line the desk did not answer);
3. the paths the desk did not answer.

What a write makes the desk change by itself (a linked pair's mirror, an FX type's
parameters) is not foreseen, nor are later passes, so `--passes` has no effect. Exit 0
with or without lines to write; exit 2 when the desk does not answer; and every refusal
above, as without it.

## Editing it

    x32scene live "set-fader 5 -3" "set-eq 5 2 --gain 2"

`live EDIT…` makes edits on the running desk. Each EDIT is one of the edit commands
`snippet --edit` takes, in quotes, without its scene and `-o`.

1. The whole desk is read, the edits are made on that copy in the order typed, and what then differs
   is printed strip by strip.
2. Those lines are written as `load` writes them, and the whole desk is read again: whether each is
   held, which values the desk keeps on its nearest step, and what else moved meanwhile.

`set-bus-link`, `move-inputs`, `swap-strips`, `move-strip` and `reorder-strips` are refused: run
them on a `pull` and `load` that, which also puts back what was turned since the pull. `--dry-run`
reads the desk and prints what would change.

### What stops it before a write

Exit 1 with nothing written for a line to be careful of without `--careful`:

- a head amp;
- the patch: `/config/routing`, `/config/userrout`, `/outputs` and a channel's or aux in's source;
- a strip, main or DCA switched on, or a strip leaving a muted DCA or an engaged mute group.

And for the fader of a main while the desk's Safe Main Levels preference is on, which makes it
ignore the write; `--careful` does not change that.

The lines to write are read once more just before the first write. When one has moved since the
desk was read, nothing is written: run it again.

### How it ends

| Exit | When |
|---|---|
| 0 | the desk holds every line, or `--dry-run` |
| 1, nothing written | what stops it, above |
| 1 | a line not held, or not answered once it was written |
| 2 | the desk stops answering, or leaves any line unanswered before the first write; it says so when the desk may hold part |
| 130 | Ctrl-C, saying so when the desk may hold part |

## Putting it back

    x32scene undo --dry-run
    x32scene undo

`undo` puts back the lines the last `live` or `load` wrote on this console, as the desk held them
before it; `undo` again puts back the run before that one. Names the run, the head amps it
writes and the strips it opens, then what moves, and reads the whole desk again. A line the desk
did not answer before it was written is named and left.

| Exit | When |
|---|---|
| 0 | every line is as it was |
| 1, nothing written | a line is neither as the run wrote it nor as it was before (each is named with all three values) |
| 1, nothing written | a show command wrote to the desk after the last kept run: `show-push`, `show-go`, `show-save --bring` or `show-edit --up` |
| 1, nothing written | a line moves between the read and the first write: run it again |
| 1, nothing written | no run is kept |
| 1 | a line not held, and the next `undo` goes on with that run |
| 2 | the desk does not answer |
| 130 | Ctrl-C |

`--anyway` goes past the first two of these stops: it puts back such a line too, and goes past a show
command to the kept run before it.

### What is kept

`live` and `load` keep each line they write, as the desk held it before the run and as they wrote
it, in a folder of its own under `X32SCENE_UNDO`: `before.scn`, `after.scn` and `run.json`. It is
written before the lines are, and the newest ten are kept. Each of the show commands above leaves a
note that it ran, one of the ten. `undo` takes the runs made at the address it is given. When the
folder cannot be written, the command says so on stderr and goes on. A line the desk moved besides
is not kept; `live` names it.

## A night in the desk's show memory

For several bands on one desk, [a show plan](show-plan.md) goes into the desk's own scenes,
snippets and cue list. `show-push` puts the night there, `show-save` saves a band's slots after its
soundcheck, `show-go` changes over to a band: [On the desk](show-plan.md#on-the-desk).
`show-edit --up` makes a change for the band that is on the desk: [With a band
up](show-plan.md#with-a-band-up).
