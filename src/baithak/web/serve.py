"""Serves the web app on this computer, and to nobody else."""

import socket
from collections.abc import Callable
from contextlib import suppress
from decimal import Decimal

import uvicorn

from baithak.errors import BaithakError
from baithak.web.app import create_app

ONLY_HERE = "127.0.0.1"  # there is no login, so never change this to an address others can reach


def serve(port: int, cap: Decimal, ready: Callable[[str], None]) -> None:
    """Runs until somebody presses Ctrl+C. Calls ready with the address once it can be opened."""
    address = f"http://{ONLY_HERE}:{port}"
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((ONLY_HERE, port))
        except OSError:
            raise BaithakError(
                f"Port {port} is in use. Maybe Baithak is already running, so try {address} in "
                f"your browser. Otherwise choose another port with --port."
            ) from None
        listener.listen()
        ready(address)
        server = uvicorn.Server(uvicorn.Config(create_app(cap), log_level="warning"))
        with suppress(KeyboardInterrupt):
            server.run(sockets=[listener])
