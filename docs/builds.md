# Build and verify VISION

## Verify a download

Get the [installer or APK and SHA256SUMS.txt](https://github.com/SHIPITTOWORLD/VISION/releases/tag/v0.2.0) from this project. Compare the hash of the file you downloaded to its entry in the checksum list. A match confirms the bytes agree with the published release. Checksums alone do not authenticate the publisher.

Windows PowerShell

```powershell
Get-FileHash .\VISION-Setup-x64.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

Linux with both downloads in the same directory

```sh
sha256sum -c SHA256SUMS.txt
```

The Windows installer has no Authenticode signature. The Android package is `com.shipittoworld.vision`. Its release certificate has this SHA-256 fingerprint.

```text
C8:99:93:93:91:93:FD:34:1E:B8:02:D1:65:3B:DF:54:A5:52:35:74:0D:9D:BC:19:E5:75:29:5D:28:5B:D9:11
```

Use `apksigner verify --verbose --print-certs VISION-0.2.0-arm64.apk` with Android SDK Build Tools. Android updates need a compatible signing key. Keep signing material in private offline storage, outside the repository.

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

Use a clean checkout on Windows x64 with uv, Rust stable MSVC, Visual Studio C++ Build Tools, the Windows SDK and Inno Setup 6. Run `./installer/windows/build.ps1` from PowerShell 7. It builds a wheel, installs locked dependencies into a bundled CPython distribution, compiles the launcher and packages `out/VISION-Setup-x64.exe`. Use a clean checkout for each build.

The [Windows workflow](../.github/workflows/windows.yml) runs the installer in a path containing spaces, checks UI Automation imports and the authenticated API, starts the installed tray process, verifies a second launch exits, and uninstalls.

## Android APK

The [Android workflow](../.github/workflows/android.yml) uses Node 24, npm 11, JDK 21, Android SDK 37.0, Build Tools 37.0.0, NDK 27.2.12479018 and Rust's aarch64-linux-android target. Set ANDROID_HOME and NDK_HOME to your installed SDK and NDK.

```sh
rustup target add aarch64-linux-android
cd platforms/openultron/frontend
npm ci
npm test
npm run build:tauri
cd ../android
../frontend/node_modules/.bin/tauri android build --apk --target aarch64 --ci
```

CI produces an **unsigned** APK artifact. For distribution, use a private signing environment. With Android Build Tools on PATH, align before signing, then verify.

```sh
zipalign -P 16 -f 4 VISION-unsigned.apk aligned.apk
apksigner sign --ks "$KEYSTORE" --ks-key-alias vision --out VISION-0.2.0-arm64.apk aligned.apk
apksigner verify --verbose --print-certs VISION-0.2.0-arm64.apk
zipalign -c -P 16 4 VISION-0.2.0-arm64.apk
```

Use a separate application ID and signing key for an independently distributed fork. Publish the signed APK with a name ending in `-arm64.apk` and a stable version tag such as `v0.2.0`. The phone updater checks the release asset digest and Android enforces signature continuity.
