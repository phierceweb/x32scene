"""The generated calls of ``setter_inputs`` for a head amp's gain and +48V: by index, by input and
by the channel that reads it."""

from tests.setter_inputs import INF, LINK_READS, NAN, ROUTING_READS, Call, flag, setter
from x32scene.services import headamp, transforms

# example.scn: the head amp each channel reads (29-32 read none), and the one each input has
HEADS = dict(zip(range(1, 29), (*range(16), *range(32, 44)), strict=True))
INPUTS = {f"{kind} {n + 1}": first + n for kind, first, count in
          (("local", 0, 32), ("aes50-a", 32, 48), ("aes50-b", 80, 48)) for n in range(count)}
PARTNER = {HEADS[ch]: HEADS[ch + (1 if ch % 2 else -1)] for ch in HEADS}
READ_INPUTS = [source for source, idx in INPUTS.items() if idx in PARTNER]


def _headamp_args(a):
    return a.some(gain_db=lambda: a(lambda: a.rnd.choice([-12, 60, 0, -0.0, a.rnd.randint(-24, 120) / 2]),
                                    (7.3, 0.25, 60.5, -12.5, NAN, INF, True, "3")),
                  phantom=lambda: flag(a))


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


def _mirrored(edit, idx, note):
    """A call that sets head amp ``idx`` (None when its target has none) and mirrors across a linked
    pair, aimed at the partner's line: the one a mirrored edit writes last."""
    return Call(edit, r"/headamp/\d+", rf"{LINK_READS}|{ROUTING_READS}|/ch/\d+/config",
                sure=idx is not None, note=note,
                aim=() if idx is None else (f"/headamp/{PARTNER.get(idx, idx):03d}", ("cut",), 1))


@setter
def set_channel_headamp(a):
    ch, kw = a(range(1, 33), (0, 33), (True, "5")), _headamp_args(a)
    kw["linked"] = a.linked()
    return _mirrored(lambda sc: headamp.set_channel_headamp(sc, ch, **kw), HEADS.get(ch), f"{ch!r} {kw}")


@setter
def set_input_headamp(a):
    source = a(lambda: a.rnd.choice(a.rnd.choice((READ_INPUTS, list(INPUTS)))),
               ("card 7", "aux 2", "off", "aesc 1"))
    kw = _headamp_args(a)
    kw["linked"] = a.linked()
    return _mirrored(lambda sc: headamp.set_input_headamp(sc, source, **kw), INPUTS.get(source),
                     f"{source} {kw}")
