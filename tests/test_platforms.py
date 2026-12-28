import os
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from vision.actions import Observation, command, describe
from vision.noca_setup import SCRIPT, WSL_CLI
from vision.providers import Problem
from vision.windows import Windows


def test_shortcuts_only_in_windows():
    view = Observation("document", [], windows=True)
    assert describe(command("press ctrl+f", view), view) == "Press ctrl+f"
    with pytest.raises(Problem):
        command("press ctrl+f", Observation("", []))
    with pytest.raises(Problem):
        command("press win+r", view)


def test_switch_is_bound_to_pid_and_original_title():
    target = Windows("Desktop")
    target.driver = Mock()
    window = SimpleNamespace(
        Name="notes", ProcessId=55434, NativeWindowHandle=611, ControlTypeName="WindowControl"
    )
    auto = Mock()
    auto.ControlFromHandle.return_value = window
    with pytest.raises(Problem):
        target._switch(auto, (611, 111, "notes"))
    with pytest.raises(Problem):
        target._switch(auto, (611, 55434, "private"))
    target.driver.focus.assert_not_called()
    target._switch(auto, (611, 55434, "notes"))
    assert target.pid == 55434 and target.handle == 611
    target.driver.focus.assert_called_once_with(611)


def fake_tools(home):
    folder = home / ".local/bin"
    folder.mkdir(parents=True)
    for name in ("docker", "cosign", "lsof", "noca", "multipass"):
        tool = folder / name
        tool.write_text("""#!/bin/sh
if [ "$1" = version ]; then echo 'noca 0.0.1 (commit: fixture)'; fi
printf '%s\\n' "$*" >> "$HOME/steps"
if [ "$*" = "gateway status" ] && [ ! -f "$HOME/up" ]; then touch "$HOME/up"; exit 1; fi
""")
        tool.chmod(0o755)


@pytest.mark.parametrize(
    "mode,action",
    [("add", "add --service-tag"), ("create", "create --service-tag"), ("reuse", "test guest")],
)
def test_setup_and_link_lite_sandbox(tmp_path, mode, action):
    fake_tools(tmp_path)
    env = dict(os.environ, HOME=str(tmp_path), WSL_DISTRO_NAME="")
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        input=f"y\nexisting\n{mode}\nguest\n\ny\n",
        env=env,
        text=True,
        check=True,
        capture_output=True,
    )
    steps = (tmp_path / "steps").read_text()
    assert f"vm {action}" in steps
    assert "gateway start" in steps
    assert "sandbox create --lite --name vision-lite --base-tag v0.0.1" in steps
    assert "sandbox link vision-lite guest" in steps
    assert "vision-lite" in result.stdout


def test_wsl_uses_positional_arguments(tmp_path):
    fake_tools(tmp_path)
    data = '{"text":"$(touch sentinel)"}'
    subprocess.run(
        ["bash", "-c", WSL_CLI, "vision", "task", "send", "example", "--json", data],
        env=dict(os.environ, HOME=str(tmp_path)),
        cwd=tmp_path,
        check=True,
    )
    assert data in (tmp_path / "steps").read_text()
    assert not (tmp_path / "sentinel").exists()
