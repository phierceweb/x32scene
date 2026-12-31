"""Keeps the suite on this machine: ``guard``, put on as the ``tests`` package is imported, ends a
test that sends a packet, or asks for a name, that is not this machine's."""

import atexit
import functools
import ipaddress
import os
import shutil
import socket
import tempfile


class LeftThisMachine(BaseException):
    """No code under test catches it: an ``OSError`` or an ``Exception`` would pass for a desk
    that does not answer."""


@functools.cache
def _numeric(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def _with_address(send):
    """``send``, whose last positional argument is the address it sends to."""
    def checked(sock, *args):
        if isinstance(args[-1], tuple) and (host := args[-1][0]) != "localhost":
            if (address := _numeric(host)) is None or not address.is_loopback:
                raise LeftThisMachine(f"a test sent a packet to {host}")
        return send(sock, *args)
    return checked


def _with_name(lookup):
    """``lookup``, which asks the network for a name and only reads a numeric address."""
    def checked(host, *args, **kw):
        if host not in (None, "localhost") and _numeric(host) is None:
            raise LeftThisMachine(f"a test looked up {host}")
        return lookup(host, *args, **kw)
    return checked


def guard() -> None:
    os.environ.pop("X32SCENE_IP", None)   # a child process is not guarded, so is given no address
    # kept runs go in a folder of each process's own: in a shared one they push each other out
    folder = os.environ["X32SCENE_UNDO"] = tempfile.mkdtemp(prefix="x32scene-undo-")
    atexit.register(shutil.rmtree, folder, True)
    for name in ("sendto", "sendmsg", "connect", "connect_ex"):
        setattr(socket.socket, name, _with_address(getattr(socket.socket, name)))
    for name in ("gethostbyname", "gethostbyname_ex", "getaddrinfo"):
        setattr(socket, name, _with_name(getattr(socket, name)))
