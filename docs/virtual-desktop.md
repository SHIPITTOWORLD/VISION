# Connect a NOCA virtual desktop

Use this mode for an isolated Linux workspace. **Windows** in VISION already controls local Windows applications. It requires no VM, WSL or Docker.

VISION uses the [NOCA Lite protocol](../platforms/noca/agent/docs/guides/lite.md). The desktop router chooses the model. A linked Lite sandbox provides the view and accepts one approved input at a time. Use an image-capable API or local model. DeepSeek's configured text model is skipped for this mode.

## Prepare the operator

| Host | Where to run NOCA | Target |
| --- | --- | --- |
| Windows x64 | Ubuntu on WSL2, distribution named `Ubuntu` | Register a separate Ubuntu desktop or reuse an existing registration |
| Linux x64 or ARM64 | Local shell | Create an Ubuntu 24.04 VM with Multipass, register a desktop or reuse one |
| macOS Intel or Apple Silicon | Local shell with a Linux Docker engine such as Colima | Create with Multipass, register or reuse |

Follow the [NOCA platform prerequisites](../platforms/noca/hosted_docs/docs/quickstart/index.mdx) for your host. The wizard checks for Docker, Cosign, curl, tar and lsof. It needs a working Linux Docker socket, storage for images, network access to GitHub and the image registry, and access to the host's credential store. For a new local VM, install Multipass as well.

On Windows, run `wsl --install -d Ubuntu` in an administrator terminal if needed. Restart when prompted, open Ubuntu, create the Linux user and confirm `wsl --list --verbose` reports version 2. Check these commands in Ubuntu before starting the wizard.

```sh
docker info
cosign version
systemctl --user status
```

Run Docker inside Ubuntu or enable your Docker engine's Ubuntu integration. The default socket is `/var/run/docker.sock`. Use an unlocked Secret Service keyring or configure a supported systemd user credential backend. Keep custom socket and tool paths in your login profile so later requests can find them.

For **add**, prepare a separate Ubuntu machine with an active X11 desktop session. NOCA needs SSH password authentication and sudo for the account that owns the session. Keep the host private. Both the operator and sandbox must be able to reach the target's controller ports 8000–8002. Keep the display or a remote desktop connection available for review.

## Run the wizard

1. In VISION on Windows, select **NOCA Lite → Set up VM**. From a source checkout on any supported host, run `uv run --locked vision --setup-noca`.
2. Review the download and storage prompt. If the CLI is missing, the wizard checks the SHA-256 of the NVIDIA [v0.0.1 release](https://github.com/NVIDIA/NOCA/releases/tag/v0.0.1) before installing it to `~/.local/bin/noca`. It leaves an existing CLI in place and checks its version.
3. Choose a Linux credential backend or enter `existing` for a configured store. NOCA checks credentials, starts its OpenShell gateway if necessary and reports status. If verification fails, resolve that error on the host first.
4. Choose `add`, `create` or `reuse`. For registration choose `byovm` at NOCA's prompt. Enter credentials only in NOCA. For a new Multipass desktop use the **View desktop** link from NOCA.
5. Enter the exact VM name. The wizard tests the connection and checks the services. Choose a new Lite sandbox name, such as `vision-lite`. Confirm creation or enter `reuse` for an existing unlinked Lite sandbox.
6. Wait for the link and tools checks. Return to **NOCA Lite** and enter the sandbox name. Try “Which window is open?” before requesting any inputs.

If setup is interrupted, completed steps may still be present. Check `noca vm list` and `noca sandbox list` before retrying. Keep the gateway running while using VISION. Signing into a registry, approving system changes, and paying for compute or model usage remain under your control.

## End a session

VISION requests session termination on task completion. If a process exits unexpectedly, inspect `noca task session status vision-lite` before terminating a stale session with `noca task session terminate vision-lite --status interrupted`. Quitting VISION leaves the VM and sandbox available for later use. See the [NOCA cleanup guide](../platforms/noca/hosted_docs/docs/quickstart/index.mdx) before removing resources. VM deletion can destroy files.
