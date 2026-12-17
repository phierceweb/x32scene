"""The generated calls of ``setter_inputs`` for setters outside one strip line: names, head
amps, sends, buses, effects, routing, presets and moves between channels or scenes."""

import re

from tests.setter_inputs import (
    ALT, BASE, CHN, EFX, INF, LINK_READS, NAN, ROU, ROUTING_READS, SENDERS, SETTERS, Call,
    damaged_text, flag, pair, setter,
)
from x32scene import Scene
from x32scene.services import (
    buslink, fx, iem, presets, routing_edit, routing_userpatch, stagebox, stripmove, transforms,
    transplant,
)
from x32scene.tables import OUTPUT_BANKS, ROUTING_BLOCKS, routing_block_names, routing_vocab
from x32scene.tables_fx import FX_ENUM_VALUES, FX_TYPES

NAMES, BAD_NAMES = ("", "A", "Two words", "%1", "é"), ('a"b', "a\nb", "a\rb")
MIX_LINES = ["/mix/on ON", "/mix/fader -4.8", "/mix/st ON", "/mix/pan +0", "/mix/mono OFF", "/mix/mlevel -oo"]
CHN_SPLIT = [new for ln in CHN for new in (MIX_LINES if ln.startswith("/mix ") else [ln])]
ANY_LEVEL = [-INF, -90, 10, 0.0, -7.9]


def _name_call(fn, strip_of, writes):
    def make(a):
        strip, name = strip_of(a), a(NAMES, BAD_NAMES)
        args = () if strip is None else (strip,)
        return Call(lambda sc: fn(sc, *args, name), writes(strip), note=f"{strip} {name!r}")
    return make


SETTERS.update({
    "retitle_scene": _name_call(transforms.retitle_scene, lambda a: None, lambda s: "#4.0#"),
    "rename_strip": _name_call(transforms.rename_strip, lambda a: a.strip({**SENDERS, "/bus": 16}),
                               lambda s: pair(s) + "/config"),
    "rename_channel": _name_call(transforms.rename_channel, lambda a: a(range(1, 33), (0, 33)),
                                 lambda s: pair(s) + "/config"),
})


@setter
def set_pan(a):
    strip, pan = a.strip({**SENDERS, "/bus": 16}), a(range(-100, 101), (-101, 101, NAN), ("x",))
    return Call(lambda sc: transforms.set_pan(sc, strip, pan), pair(strip) + "/mix", note=f"{strip} {pan}")


def _headamp_args(a):
    return a.some(gain_db=lambda: a.num(-12, 60), phantom=lambda: flag(a))


@setter
def set_headamp_index(a):
    idx, kw = a(range(128), (-1, 128)), _headamp_args(a)
    return Call(lambda sc: transforms.set_headamp_index(sc, idx, **kw), f"/headamp/{idx:03d}",
                note=f"{idx} {kw}", aim=(f"/headamp/{idx:03d}", ("cut",), 1))


@setter
def set_headamp(a):
    kind, n, kw = a(("local", "aesa", "aesb"), ("aesc",)), a(range(1, 33), (0, 49)), _headamp_args(a)
    line = f"/headamp/{({'local': 0, 'aesa': 32}.get(kind, 80)) + n - 1:03d}"
    return Call(lambda sc: transforms.set_headamp(sc, kind, n, **kw), line, note=f"{kind} {n} {kw}",
                aim=(line, ("cut",), 1))


@setter
def set_output_tap(a):
    out, tap = a(range(1, 17), (0, 17)), a.rnd.randrange(77)
    return Call(lambda sc: transforms.set_output_tap(sc, out, tap), f"/outputs/main/{out:02d}")


@setter
def route_output_from_bus(a):
    out, bus = a(range(1, 17), (0, 17)), a(range(1, 17), (0, 17))
    return Call(lambda sc: transforms.route_output_from_bus(sc, out, bus), f"/outputs/main/{out:02d}")


@setter
def port_output_routing(a):
    src = Scene.parse(damaged_text(a, a.rnd.choice((ALT, BASE)), r"/outputs/(?:main|aux)/\d\d"))
    return Call(lambda sc: transforms.port_output_routing(src, sc), r"/outputs/(?:main|aux)/\d\d")


@setter
def set_iem_send(a):
    strip, bus = a.strip(SENDERS, ("/bus/01", "/ch/40", 0)), a(range(1, 17), (0, 17))
    kw = a.some(on=lambda: flag(a), level_db=lambda: a(ANY_LEVEL, (-91, 11, NAN), ("x",)))
    return Call(lambda sc: iem.set_iem_send(sc, strip, bus, **kw), f"{pair(strip)}/mix/{bus:02d}",
                note=f"{strip} {bus} {kw}", aim=(f"{pair(strip)}/mix/{bus:02d}", ("cut",), 2))


def _bus_pair(bus):
    return f"(?:{bus:02d}|{bus + (1 if bus % 2 else -1):02d})"


@setter
def copy_iem_mix(a):
    src, dst = a(range(1, 17), (0, 17)), a(range(1, 17), (0, 17))
    a.valid &= src != dst
    stereo = a.rnd.choice((None, None, True, False))
    sends = "/(?:ch|auxin|fxrtn)/[0-9]+/mix/"
    return Call(lambda sc: iem.copy_iem_mix(sc, src, dst, stereo=stereo), sends + _bus_pair(dst),
                "/config/buslink|" + sends + _bus_pair(src), note=f"{src} {dst} {stereo}")


@setter
def set_bus_link(a):
    bus, on = a(range(1, 17), (0, 17)), a.rnd.random() < 0.75
    b = _bus_pair(bus)
    return Call(lambda sc: buslink.set_bus_link(sc, bus, on),
                f"/config/buslink|/bus/{b}(?:/.*)?|/(?:ch|auxin|fxrtn)/[0-9]+/mix/{b}",
                "/config/linkcfg", sure=False, note=f"{bus} {on}",
                aim=(f"/bus/{bus - 1 + bus % 2:02d}/config", ("glue",), 1))


SLOTS = (0, 9)


def _fx_lines(slot):
    return rf"/fx/{slot}(?:/par|/source)?"


def _fx_names(slot):
    """Good values for each parameter of the effect the undamaged fixture holds in ``slot``."""
    code = next((ln.split()[1] for ln in BASE if ln.startswith(f"/fx/{slot} ")), "PLAT")
    sets = FX_ENUM_VALUES.get(code, {})
    return {n: sets.get(n) or (tok, 2, 3.5) for n, tok in
            zip(fx.param_names(code), fx.fx_defaults(code), strict=False)}


@setter
def set_fx_param(a):
    slot = a(range(1, 9), SLOTS)
    name, good = a.rnd.choice(list(_fx_names(slot).items()))
    name, tok = a((name,), ("Nope",)), a([str(v) for v in good], ("5k06", "x", 'a"b', "", "two words"), p=0.7)
    return Call(lambda sc: fx.set_fx_param(sc, slot, name, tok), _fx_lines(slot), sure=False)


@setter
def set_fx_params(a):
    slot = a(range(1, 9), SLOTS)
    names = _fx_names(slot)
    values = {n: a(names[n], ("ON", 10 ** 400, NAN, True, 'a"b'), (None, []), p=0.97)
              for n in a.rnd.sample(list(names), a.rnd.randint(2, 6))}
    return Call(lambda sc: fx.set_fx_params(sc, slot, values), _fx_lines(slot), sure=False,
                note=f"{slot} {values}", aim=(f"/fx/{slot}/par", ("cut",), 1))


@setter
def set_fx_type(a):
    slot, code = a(range(1, 9), SLOTS), a(sorted(FX_TYPES), ("NOPE", ""))
    return Call(lambda sc: fx.set_fx_type(sc, slot, code), _fx_lines(slot), sure=False)


@setter
def set_fx_source(a):
    slot, left = a(range(1, 5), (0, 5)), a(fx.FX_SOURCES, ("MIX17", ""))
    right = a((None, *fx.FX_SOURCES), ("mix1", 'a"b'))
    return Call(lambda sc: fx.set_fx_source(sc, slot, left, right), _fx_lines(slot))


@setter
def apply_fx(a):
    slot, text, source = a(range(1, 9), SLOTS), damaged_text(a, EFX), a.rnd.random() < 0.6
    if slot > 4:
        a.valid = False    # the preset's type is not a side-rack one
    if source and not re.search("(?m)^ *source +[^ ]", text):
        a.typed = False    # a `source` line with no values ends in a TypeError
    return Call(lambda sc: fx.apply_fx(sc, slot, text, source=source), _fx_lines(slot),
                note=f"{slot} {source} {text[128:190]!r}")


@setter
def set_routing(a):
    key = a(tuple(ROUTING_BLOCKS), ("in", "NOPE"))
    known = key if key in ROUTING_BLOCKS else "IN"
    labels = routing_block_names(known)
    blocks = {a(labels, ("33-40",)): None for _ in range(a.rnd.randint(1, len(labels)))}
    for label in blocks:
        blocks[label] = a(sorted(routing_vocab(known, label)) if label in labels else ("A1-8",),
                          ("BAD", "", 'a"b'))
    return Call(lambda sc: routing_edit.set_routing(sc, key, blocks), f"/config/routing/{key}",
                note=f"{key} {blocks}")


@setter
def set_routswitch(a):
    mode = a(("REC", "play"), ("OFF", ""))
    return Call(lambda sc: routing_edit.set_routswitch(sc, mode), "/config/routing")


@setter
def set_input(a):
    ch, source = a(range(1, 33), (0, 33)), a((0, 5, 64, "off", "Bus 4"), (65, "x", "", True))
    if a.rnd.random() < 0.4:
        source = a.rnd.choice(("local 5", "aes50-a 3", "card 2"))
        a.valid = False    # whether a slot reads it is the scene's routing's to say
    return Call(lambda sc: routing_edit.set_input(sc, ch, source), f"/ch/{ch:02d}/config", ROUTING_READS,
                aim=("/config/userrout/in", ("junk",), 1))


@setter
def set_output(a):
    bank = a(tuple(OUTPUT_BANKS), ("out",))
    size, nfields = OUTPUT_BANKS.get(bank, (16, 3))
    n = a(range(1, size + 1), (0, size + 1))
    kw = a.some(src=lambda: a((0, 76, "Bus 9", "off"), (77, "x", "", True)),
                pos=lambda: a(("pre", "POST", "<-EQ"), ("BAD", "")),
                invert=lambda: flag(a))
    a.valid &= "invert" not in kw or nfields == 3
    return Call(lambda sc: routing_edit.set_output(sc, bank, n, **kw), f"/outputs/{bank}/{n:02d}",
                note=f"{bank} {n} {kw}")


@setter
def set_record(a):
    track, source = a(range(1, 33), (0, 33)), a((0, 208, "Output 9", "off"), (209, "x", True))
    return Call(lambda sc: routing_userpatch.set_record(sc, track, source), "/config/userrout/out",
                "/config/routing/CARD")


@setter
def apply_routing(a):
    text = damaged_text(a, ROU, "/.*", 0.7)
    banks = a.rnd.choice((None, None, ["IN"], ["CARD", "AES50A"]))
    return Call(lambda sc: routing_edit.apply_routing(sc, text, banks),
                "/config/routing/(?:IN|AES50A|AES50B|CARD)", note=f"{banks} {text[128:]!r}")


def _moves(a):
    chans = a.rnd.sample(range(1, 33), a.rnd.randint(1, 4))
    return [(a((ch,), (0, 33)), a(range(1, 49), (0, 49))) for ch in chans]


STAGEBOX = (r"/config/userrout/in|/headamp/\d+", ROUTING_READS + r"|/(?:ch|auxin)/\d+/config")
HEADAMPS = (r"/headamp/0[0-3]\d", ("quote",), 40)    # what a move carries after the slot is set


@setter
def move_to_stagebox(a):
    moves, port, gain = _moves(a), a("AB", "C"), a.rnd.random() < 0.7
    return Call(lambda sc: stagebox.move_to_stagebox(sc, moves, port=port, move_gain=gain),
                *STAGEBOX, sure=False, note=f"{moves} {port} {gain}", aim=HEADAMPS)


@setter
def move_input_to_stagebox(a):
    ((ch, n), *_), port = _moves(a), a("AB", "C")
    return Call(lambda sc: stagebox.move_input_to_stagebox(sc, ch, n, port=port), *STAGEBOX, sure=False,
                aim=HEADAMPS)


@setter
def move_inputs_to_stagebox(a):
    moves, port = dict(_moves(a)), a("AB", "C")
    return Call(lambda sc: stagebox.move_inputs_to_stagebox(sc, moves, port=port), *STAGEBOX, sure=False,
                aim=HEADAMPS)


@setter
def apply_preset(a):
    ch = a(range(1, 33), (0, 33))
    text = damaged_text(a, a.rnd.choice((CHN, CHN_SPLIT)), *a.rnd.choice((
        (r"\S+", 0.6), (r"/(?:mix|eq|dyn).*", 0.9, ("quote", "open")))))
    scopes = a.rnd.choice((None, None, ["eq"], ["config", "headamp"], ["sends"]))
    a.valid &= scopes is None
    return Call(lambda sc: presets.apply_preset(sc, ch, text, scopes),
                rf"/ch/{ch:02d}(?:/.*)?|{pair(ch)}/mix/\d\d|/headamp/\d+",
                f"{LINK_READS}|{ROUTING_READS}", note=f"{ch} {scopes}")


@setter
def permute_channels(a):
    one, two = a.rnd.sample(range(1, 33), 2)
    mapping = a.rnd.choice((stripmove.swap_mapping, stripmove.move_mapping))(one, two)
    return Call(lambda sc: stripmove.permute_channels(sc, mapping),
                r"/ch/\d\d(?:/.*)?|/outputs/.*|/config/chlink|/config/userctrl/.*", sure=False, note=f"{one} {two}")


@setter
def transplant_(a):
    what = a.rnd.choice(("buses", "globs", "channels", "both"))
    ch = a.rnd.randint(1, 31)
    kw = {"buses": {"buses": [a(range(1, 17), (0, 17))]},
          "globs": {"globs": [f"/ch/{ch:02d}/mix*", "/headamp/00*"]},
          "channels": {"globs": ["/dca/*"], "channels": [ch, a((ch + 1,), (33,))]},
          "both": {"buses": [a.rnd.randint(1, 16)], "channels": [ch, a((ch + 1,), (33,))]}}[what]
    src = Scene.parse(damaged_text(a, a.rnd.choice((ALT, BASE)), r"/(?:ch/\d\d|dca/\d)/(?:config|mix.*)|/headamp/00\d", 0.6))
    return Call(lambda sc: transplant.transplant(src, sc, **kw),
                r"/bus/.*|/(?:ch|auxin|fxrtn)/\d\d(?:/.*)?|/headamp/\d+|/dca/.*", LINK_READS,
                sure=False, note=f"{kw}")
