"""A strip's preamp trim and polarity, the first two fields of ``<strip>/preamp``."""

from __future__ import annotations

from ..model import Scene
from .channelfx import link_targets
from .draft import Draft


def trim_token(db: float) -> str:
    """The token for a trim of ``db``: a multiple of 0.5 from -18 to +18, one decimal."""
    ok = (isinstance(db, (int, float)) and not isinstance(db, bool) and -18 <= db <= 18
          and float(2 * db).is_integer())
    if not ok:
        raise ValueError(f"trim must be a multiple of 0.5 dB from -18 to +18, got {db!r}")
    return f"{db + 0.0:+.1f}"


def set_preamp(scene: Scene, strip: int | str, *, trim: float | None = None,
               invert: bool | None = None, linked: bool | None = None) -> list[str]:
    """Set a channel's or aux-in's trim and polarity. On a stereo-linked pair with head-amp
    link on, mirrors to the partner unless ``linked=False``. Every value and line is checked
    before the first write."""
    token = None if trim is None else trim_token(trim)
    if invert is not None and not isinstance(invert, bool):
        raise ValueError(f"invert must be True or False, got {invert!r}")
    paths = link_targets(scene, strip, "hadly", linked)
    draft = Draft(scene)
    for path in paths:
        ln = draft.get(f"{path}/preamp")
        if ln is None:
            raise KeyError(f"no {path}/preamp")
        if not path.startswith(("/ch/", "/auxin/")):
            raise ValueError(f"set-preamp edits a channel or aux-in; {path}/preamp holds no trim")
        if token is not None:
            ln.set_arg(0, token)
        if invert is not None:
            ln.set_arg(1, "ON" if invert else "OFF")
    draft.write()
    return paths
