"""The scene a read-out is of: its file's, or with ``--desk`` the running desk's."""

from __future__ import annotations

from ._cli_files import load_checked
from .model import Scene
from .services import osc as _osc
from .services.desk_show import over_the_link
from .services.osc_pull import blank_scene, pull_whole_scene

DESK = "desk"


def whole_desk(ip: str, timeout: float) -> Scene:
    """Every line of the running desk, as a scene named ``desk``. Raises OscError when it does
    not answer one."""
    with over_the_link():
        return pull_whole_scene(blank_scene(DESK), ip, port=_osc.X32_PORT, timeout=timeout)


def scene_name(args) -> str:
    """How a report names the scene of ``args``."""
    return DESK if args.desk else args.scene


def load_scene_or_desk(args) -> Scene:
    return whole_desk(args.ip, args.timeout) if args.desk else load_checked(args.scene)
