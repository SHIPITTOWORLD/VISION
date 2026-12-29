# Build and verify VISION

## Verify a download

Download the checksum list from the same release as your file. Use [Windows 0.6.1](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.6.1) for the installer or [Android 0.6.0](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.6.0) for the signed APK. A matching hash confirms the download agrees with the published file. Checksums alone do not authenticate the publisher.

Windows PowerShell

```powershell
Get-FileHash .\VISION-Setup-x64.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

Linux with the package and its matching checksum list

```sh
sha256sum --ignore-missing -c SHA256SUMS.txt
```

The Windows installer has no Authenticode signature. The Android package is `com.shipittoworld.vision`. Its release certificate has this SHA-256 fingerprint.

```text
C8:99:93:93:91:93:FD:34:1E:B8:02:D1:65:3B:DF:54:A5:52:35:74:0D:9D:BC:19:E5:75:29:5D:28:5B:D9:11
```

Use `apksigner verify --verbose --print-certs VISION-0.6.0-x64-arm64.apk` with Android SDK Build Tools. Android updates need a compatible signing key. Keep signing material in private offline storage, outside the repository.

## Test the desktop

From the repository root, install uv and Google Chrome or Chromium. Run these commands.

```sh
uv sync --locked --python 3.12
uv run ruff check vision tests
uv run ruff format --check vision tests
uv run pytest -q
uv build --wheel
```

The tests include a browser session with mocked inference, a simulated NOCA command environment, key and endpoint isolation, and a real loopback phone listener using a test substitute for the Tailscale CLI. They require no provider accounts. Run the POSIX shell integration suite on Linux.

## Windows installer

The [Windows workflow](../.github/workflows/windows.yml) builds the guest on Linux and packages it on Windows. Running the installer requires none of these build tools.

1. From the repository root on a Linux x86-64 Docker host, run the command below. It packages the Debian cloud kernel and builds a filesystem containing the NOCA computer controller. To test a source checkout on Linux, install QEMU system x86 and run `VISION_VM_DIR="$PWD/vm" uv run --locked vision`.

   ```sh
   docker buildx build -f installer/vm/Dockerfile --output type=local,dest=vm .
   ```

2. On Windows x64, copy the resulting `vm` folder to `payload/vm` in a clean checkout of the same revision. In an MSYS2 UCRT64 shell, install `mingw-w64-ucrt-x86_64-qemu`, `mingw-w64-ucrt-x86_64-sdl3`, `mingw-w64-ucrt-x86_64-ncurses` and `mingw-w64-ucrt-x86_64-binutils`. Run `bash installer/windows/package-qemu.sh` from the repository root.
3. Install uv, Rust stable MSVC, Visual Studio C++ Build Tools, the Windows SDK and Inno Setup 6. Run `./installer/windows/build.ps1` from PowerShell 7. It bundles the locked Python runtime, Rust launcher and VM into `out/VISION-Setup-x64.exe`.

The build downloads [Vosk small English 0.15](https://alphacephei.com/vosk/models) at packaging time. [The packaging script](../installer/windows/speech.ps1) validates the pinned SHA-256 before extraction. No speech model download is needed on first launch.

The workflow installs to a path containing spaces, checks UI Automation and the authenticated API, starts the tray process, verifies that a second launch exits and clicks a Windows Forms button using both accessibility controls and window-relative screenshot coordinates. It tests Windows speech output, offline wake recognition with synthesized audio and global hotkeys. Chrome runs intercepted synthetic pages for 13 unread conversations across two pages, a multi-step job application, contact fields and a dummy résumé. It drives the installed console through setup, live VM boot, manual input, an AI task with scripted replies, screenshot retrieval, return to the same desktop and explicit shutdown, then uninstalls. The Windows runner uses simulated provider replies, a real VM and the NOCA controller. Microphone input and personal accounts are outside this test.

On a disposable Windows Actions desktop, run [the command box test](../tests/integration/shortcut.py) with the installed Python runtime. It sends the global keyboard shortcut, enters “Open my emails” in the native window and intercepts the browser handoff to verify the Gmail destination. It checks that no approval or provider request occurs.

Run these additional integration checks in an isolated test environment.

- On Windows with the installed runtime, run `tests/integration/voice_loop.py` for the synthetic microphone and spoken follow-up test. Run `tests/integration/task_window.py` to check Chrome profile selection, application steps, handoff and stopping before submission. The latter intercepts browser launch and supplies a synthetic application page.
- The [guided application test](../tests/integration/guided.py) uses an isolated Windows runner, real Chrome accessibility and Windows Forms. It verifies that VISION reads the foreground URL, requests the expected profile directory, fills the fields and clicks the final button only after review. Playwright intercepts the pages and returns a local receipt. The test uses a synthetic profile mapping and never contacts an employer. The [extended Windows check](https://github.com/SHIPITTOWORLD/VISION/actions/runs/52572964060) selects a dummy PDF from Downloads, pauses for two missing answers and resumes on synthesized “Hey Vision, continue.” To reproduce it on a disposable Windows Actions runner, set `VISION_TEST_HANDOFF=1`, run `tests/integration/job_speech.ps1` in Windows PowerShell and run `tests/integration/guided.py --speech` with the installed Python runtime. Keep Downloads empty for this test.

- With a local VM bundle and QEMU, run `VISION_VM_DIR="$PWD/vm" uv run --locked pytest -q -s tests/integration/phone_vm.py`. The test sends a request through the phone HTTP API, simulates a quota failure, verifies the phone has no approval endpoint and checks that one PC approval covers both guest inputs. It uses loopback and needs no Tailscale account.
- On an unlocked Windows test desktop, run `& "$env:LOCALAPPDATA\Programs\VISION\runtime\python.exe" -I tests/integration/windows_pilot.py`. The test opens its own Windows Forms window, identifies its button using UI Automation, clicks it and reads back the new label. Leave the keyboard and mouse idle until the test finishes.

### Bundled software and sources

The package includes separately licensed software. The [guest assembly scripts](../installer/vm/) and [Windows packaging scripts](../installer/windows/) show which files are included. See `vm/debian-sources.txt` for Debian package names and versions, [Debian Sources](https://sources.debian.org/) and [Debian Snapshot](https://snapshot.debian.org/) for source packages, and `/usr/share/doc` inside the guest for copyright files. The exact signed cloud kernel package is recorded in `vm/kernel-source.txt`. See [Debian kernel signing](https://sources.debian.org/src/linux-signed-amd64/) and [Linux source packages](https://sources.debian.org/src/linux/). Python dependencies are listed in the guest Dockerfile and [uv.lock](../uv.lock).

For QEMU and its dependencies, see `vm/msys2-packages.txt`, `vm/licenses`, the [MSYS2 packages index](https://packages.msys2.org/package/mingw-w64-ucrt-x86_64-qemu), [build recipes and patches](https://github.com/msys2/MINGW-packages/tree/master/mingw-w64-qemu) and [MSYS2 source archives](https://repo.msys2.org/mingw/sources/). Upstream [QEMU source releases](https://download.qemu.org/) are available by version.

## Android APK

The [Android workflow](../.github/workflows/android.yml) uses Node 24, npm 11, JDK 21, Android SDK 37.0, Build Tools 37.0.0, NDK 27.2.12479018 and Rust's aarch64-linux-android and x86_64-linux-android targets. Set ANDROID_HOME and NDK_HOME to your installed SDK and NDK.

```sh
rustup target add aarch64-linux-android x86_64-linux-android
cd platforms/openultron/frontend
npm ci
npm test
npm run build:tauri
cd ../android
../frontend/node_modules/.bin/tauri android build --apk --target aarch64 x86_64 --ci
```

CI produces an **unsigned** APK artifact. For distribution, use a private signing environment. With Android Build Tools on PATH, align before signing, then verify.

```sh
zipalign -P 16 -f 4 VISION-unsigned.apk aligned.apk
apksigner sign --ks "$KEYSTORE" --ks-key-alias vision --out VISION-0.6.0-x64-arm64.apk aligned.apk
apksigner verify --verbose --print-certs VISION-0.6.0-x64-arm64.apk
zipalign -c -P 16 4 VISION-0.6.0-x64-arm64.apk
```

Use a separate application ID and signing key for an independently distributed fork. Publish the signed APK with a name ending in `-arm64.apk` and a stable version tag such as `v0.6.0`. The phone updater checks the release asset digest and Android enforces signature continuity.

The release APK contains ARM64 and x86-64 native libraries. Its filename ends in `-arm64.apk` for the 0.2.0 updater. The [Android release test](../.github/workflows/android-e2e.yml) runs the signed package on Android 15. It checks provider entry with a dummy key, paid opt-out, a cold restart, the hands-free settings page, the native battery command and an upgrade from the previous signed APK.
