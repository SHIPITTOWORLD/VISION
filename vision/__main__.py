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
    parser.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--check", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--setup-noca", action="store_true", help="Set up a NOCA Lite virtual desktop"
    )
    args = parser.parse_args()
    if args.setup_noca:
        from .noca_setup import launch_setup
        from .providers import Problem

        try:
            launch_setup()
        except Problem as exc:
            parser.error(str(exc))
        return
    if args.check:
        from .tray import check

        check()
        return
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
        app = create_app(token, home, port, desktop=args.desktop)
        link = f"http://127.0.0.1:{port}/#{token}"
        print(
            f"VISION · Private launch link (keep it to yourself)\n{link}\nCtrl+C to stop.",
            flush=True,
        )
        if not args.no_open and not args.desktop:
            threading.Timer(0.65, webbrowser.open, args=(link,)).start()
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            log_level="warning",
            proxy_headers=False,
            log_config=None if args.desktop else uvicorn.config.LOGGING_CONFIG,
        )
        with suppress(KeyboardInterrupt):
            server = uvicorn.Server(config)
            if args.desktop:
                from .tray import serve

                serve(server, sock, link)
            else:
                server.run(sockets=[sock])


if __name__ == "__main__":
    main()
