"""A head amp's gain and +48V, set by channel or by input. ``/headamp`` lines are numbered by
physical input, so a channel's is the one its routing leads to."""

from __future__ import annotations

from ..model import Scene
from ..tables import decode_source
from .channelfx import link_targets
from .draft import Draft
from .routing import channel_headamp_index, config_slot, resolve_in_slot
from .routing_edit import encode_input_source
from .transforms import headamp_gain_token


def headamp_targets(scene: Scene, idx: int, *, linked: bool | None = None) -> list[int]:
    """``idx``, then the head amps an edit of it mirrors to, ascending: the one read by the
    linked partner of each channel that reads ``idx``, when head-amp link is on or ``linked``
    is True. ``linked=False`` gives ``idx`` alone."""
    if linked is False:
        return [idx]
    heads = {ch: channel_headamp_index(scene, ch) for ch in range(1, 33)}
    partners = {heads[int(path[-2:])] for ch, head in heads.items() if head == idx
                for path in link_targets(scene, ch, "hadly", linked)[1:]}
    return [idx, *sorted(partners - {idx, None})]


def set_channel_headamp(scene: Scene, ch: int, *, gain_db: float | None = None,
                        phantom: bool | None = None, linked: bool | None = None) -> list[str]:
    """Set the gain, in 0.5 dB steps, and/or +48V of the head amp channel ``ch`` (1-32) reads,
    on every line :func:`headamp_targets` gives; a field not given stays as each line has it.
    Returns the ``/headamp`` paths edited, the channel's own first. Every value and line is
    checked before the first write."""
    if isinstance(ch, bool) or not isinstance(ch, int) or not 1 <= ch <= 32:
        raise ValueError(f"channel must be 1-32, got {ch!r}")
    tokens = _tokens(gain_db, phantom)
    cfg = scene.get(f"/ch/{ch:02d}/config")
    if cfg is None:
        raise KeyError(f"no /ch/{ch:02d}/config")
    cfg.require(1)
    idx = channel_headamp_index(scene, ch)
    if idx is None:
        raise ValueError(f"channel {ch} has no head amp: its source is "
                         f"{resolve_in_slot(scene, config_slot(cfg))}")
    return _write(scene, headamp_targets(scene, idx, linked=linked), tokens)


def set_input_headamp(scene: Scene, source: str | int, *, gain_db: float | None = None,
                      phantom: bool | None = None, linked: bool | None = None) -> list[str]:
    """As :func:`set_channel_headamp`, for the head amp of a local or AES50 input in the words
    ``encode_input_source`` takes (``"aes50-b 7"``, ``"Local input 5"``) or by number, 1-128."""
    tokens = _tokens(gain_db, phantom)
    num = encode_input_source(source)
    if not 1 <= num <= 128:
        raise ValueError(f"{decode_source(num)} has no head amp: only a local or AES50 input "
                         "has one")
    return _write(scene, headamp_targets(scene, num - 1, linked=linked), tokens)


def _tokens(gain_db: float | None, phantom: bool | None) -> dict[int, str]:
    """The fields of a ``/headamp`` line to write, by position."""
    if phantom is not None and not isinstance(phantom, bool):
        raise ValueError(f"phantom must be True or False, got {phantom!r}")
    tokens = {} if gain_db is None else {0: headamp_gain_token(gain_db)}
    if phantom is not None:
        tokens[1] = "ON" if phantom else "OFF"
    return tokens


def _write(scene: Scene, targets: list[int], tokens: dict[int, str]) -> list[str]:
    draft, paths = Draft(scene), [f"/headamp/{i:03d}" for i in targets]
    for path in paths:
        ln = draft.get(path)
        if ln is None:
            raise KeyError(f"no {path}")
        ln.require(2)
        for i, token in tokens.items():
            ln.set_arg(i, token)
    draft.write()
    return paths
