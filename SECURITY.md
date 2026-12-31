# Security Policy

## Supported versions

The latest released version receives fixes. This is a small tool; older versions are not
back-patched.

## Reporting a vulnerability

Email **oss@phierceweb.com** with a description and, where possible, steps to reproduce.
Please do not open a public issue for a security report.

Expect an acknowledgement within a week. Once a fix ships, the release notes credit the
reporter unless anonymity is requested.

## Scope notes

x32scene parses and writes console files (`.scn` `.snp` `.chn` `.efx` `.rou` `.shw` and
JSON plans) and speaks OSC over UDP to a mixing console on the local network. Relevant
classes of issue include:

- A crafted file that causes the parser or a transform to write a file differing from
  the intended edit, or to escape the round-trip guarantee.
- A malformed OSC datagram or meter blob that causes the live layer to misattribute or
  corrupt captured console state.
- A crafted file that gets `load` to write anything but the parameters a scene or snippet
  carries, or a group the file's own header leaves out of its recall.
- A crafted file that gets `live` to write anything but the lines its edits change, or `undo`
  anything but the lines a kept run wrote.
- A crafted show plan that gets `show-setup` to write outside the folder it was given, or
  `show-push`, `show-save`, `show-go` or `show-edit` to write to the desk anything but the show it
  describes and the change it is given.

The live layer reads the desk: it queries its state, memory index and meters, and `watch`
subscribes to the desk's change reports with `/xremote`. Seven commands write to it, over the
local network. `load` puts the parameter lines of a scene or snippet you name onto the desk,
and refuses a file that carries anything else, such as the desk's actions or preferences
(`/-action`, `/-prefs`). `live` puts the lines an edit command changes onto the desk, and `undo`
puts back the lines the last `live` or `load` wrote, which those two keep in `.x32scene/undo` in
your home folder, or where `X32SCENE_UNDO` says. `show-push` loads the scenes of a show plan the
same way, saves them into scene and snippet slots, writes the show's name and cue list, fires
each row, and puts back the mix it found. `show-save` saves what the desk holds into a band's
snippet slots, with the plan's filters, or into scene slot 0. `show-go` fires a band's rows, and can
then write lines changed in the band's files since its slots were saved, and save those slots again.
`show-save --bring` writes such lines before it saves. `show-edit --up` puts the lines its change
moves onto the desk. No other command sets or recalls anything.

The tool sends nothing off the local network and stores no credentials. Scene files may
contain venue and personnel names — treat them as private data when attaching one to a
report, and prefer an anonymized reproduction.
