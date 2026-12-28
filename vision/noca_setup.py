"""Run NOCA from the operator's account, including from a Windows installation."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .providers import Problem

SCRIPT = Path(__file__).with_name("setup-noca.sh")
# Parameters are positional argv. Shell syntax never contains a target name or model output.
WSL_CLI = (
    'export PATH="$HOME/.local/bin:$PATH"; '
    'export DOCKER_HOST="${DOCKER_HOST:-unix:///var/run/docker.sock}"; '
    'exec noca "$@"'
)


def wsl():
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "wsl.exe"
    if not exe.is_file():
        raise Problem("Install WSL2 with Ubuntu and finish its first launch before setup.")
    return [str(exe), "--distribution", "Ubuntu", "--cd", "~", "--exec"]


def cli():
    if sys.platform == "win32":
        return [*wsl(), "bash", "-lc", WSL_CLI, "vision"]
    installed = Path.home() / ".local" / "bin" / "noca"
    binary = str(installed) if installed.is_file() else shutil.which("noca")
    if not binary:
        raise Problem("Run vision --setup-noca and link a Lite sandbox first.")
    return [binary]


def environment():
    env = os.environ.copy()
    colima = Path.home() / ".colima/default/docker.sock"
    if sys.platform == "darwin" and colima.is_socket():
        env.setdefault("DOCKER_HOST", f"unix://{colima}")
    elif sys.platform == "linux":
        env.setdefault("DOCKER_HOST", "unix:///var/run/docker.sock")
    return env


def launch_setup(new_window=False):
    if sys.platform == "win32":
        prefix = wsl()
        try:
            path = (
                subprocess.check_output(
                    [*prefix, "wslpath", "-u", str(SCRIPT)],
                    timeout=20,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                .decode()
                .strip()
            )
        except (OSError, UnicodeError, subprocess.SubprocessError):
            raise Problem(
                "Start Ubuntu on WSL2 and finish creating your Linux user first."
            ) from None
        if not path.startswith("/") or "\n" in path:
            raise Problem("Ubuntu cannot access the installation folder.")
        command = [*prefix, "bash", path]
        if new_window:
            subprocess.Popen([*command, "--pause"], creationflags=subprocess.CREATE_NEW_CONSOLE)
            return
    else:
        command = ["bash", str(SCRIPT)]
        if new_window:
            raise Problem("Run vision --setup-noca in your terminal.")
    raise SystemExit(subprocess.call(command))
