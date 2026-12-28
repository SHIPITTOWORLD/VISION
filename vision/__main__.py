import argparse
import os
import secrets
import socket
import threading
import webbrowser
from contextlib import suppress
from pathlib import Path

import uvicorn

from .server import create_app


def main():
    parser = argparse.ArgumentParser(description="Start the local VISION console")
    parser.add_argument("--port", type=int, default=7864)
    parser.add_argument(
        "--no-open", action="store_true", help="print the local link without launching a browser"
    )
    args = parser.parse_args()
    if os.name == "posix":
        os.umask(0o077)
    token = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", args.port))
        except OSError:
            parser.error("Local port in use. Close any other copy of VISION first.")
        port = sock.getsockname()[1]
        home = Path(os.environ.get("VISION_HOME", Path.home() / ".vision"))
        app = create_app(token, home, port)
        link = f"http://127.0.0.1:{port}/#{token}"
        print(
            f"VISION · Private launch link (keep it to yourself)\n{link}\nCtrl+C to stop.",
            flush=True,
        )
        if not args.no_open:
            threading.Timer(0.65, webbrowser.open, args=(link,)).start()
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            log_level="warning",
            proxy_headers=False,
        )
        with suppress(KeyboardInterrupt):
            uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
