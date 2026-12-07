"""Starts the app on this computer and opens it in the browser.

The console window that opens is the app: closing it stops the app.
"""

import argparse
import socket
import threading
import webbrowser

import uvicorn

from pce import __version__
from pce.web.app import app

# Local only: other computers on the network can never reach the app.
HOST = "127.0.0.1"
# 8080 is already used by the legacy SAP system, so we prefer another port.
PREFERRED_PORT = 8765


def find_free_port(preferred: int = PREFERRED_PORT) -> int:
    """Return the preferred port if it is free, otherwise any free port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, preferred))
            return preferred
        except OSError:
            pass  # someone else is using it
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))  # port 0 asks Windows for any free port
        return s.getsockname()[1]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Price change explainer")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="start the app without opening the browser (used when testing a build)",
    )
    args = parser.parse_args(argv)

    port = find_free_port()
    url = f"http://{HOST}:{port}"
    print(f"Price change explainer {__version__}")
    print(f"Running at {url}")
    print("Close this window to stop it.")

    if not args.no_browser:
        # Wait a moment so the server is listening before the browser asks for the page.
        threading.Timer(1.5, webbrowser.open, args=[url]).start()

    uvicorn.run(app, host=HOST, port=port, log_level="warning")


if __name__ == "__main__":
    main()
