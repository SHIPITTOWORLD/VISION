$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Set-Location "$PSScriptRoot\..\.."
$root = (Get-Location).Path
New-Item -ItemType Directory -Force payload, out | Out-Null
foreach ($component in 'kernel', 'desktop.zst', 'SDL3.dll', 'qemu-system-x86_64.exe', 'kernel-source.txt', 'debian-sources.txt', 'msys2-packages.txt') {
    if (-not (Test-Path "payload/vm/$component")) {
        throw "VM component missing ($component). Follow docs/builds.md before packaging."
    }
}
# Check without the MSYS2 shell's DLL search path. Missing dynamic plugins
# can otherwise hide a modal startup error when the installer runs headless.
$emulator = Start-Process "$root\payload\vm\qemu-system-x86_64.exe" -ArgumentList "--version" -NoNewWindow -PassThru
if (-not $emulator.WaitForExit(30000)) {
    $emulator.Kill()
    throw "Bundled QEMU failed to start. Check the packaged runtime libraries."
}
if ($emulator.ExitCode) { throw "QEMU exited with code $($emulator.ExitCode)" }
& "$PSScriptRoot\speech.ps1"
uv python install 3.12 --no-bin
$python = uv python find --managed-python --no-project 3.12
$homeDir = Split-Path $python
Copy-Item -Recurse -Force $homeDir "$root\payload\runtime"
uv build --wheel --out-dir out
uv export --locked --no-dev --no-emit-project -o out\deps.txt
$wheel = (Get-ChildItem out\*.whl | Select-Object -First 1).FullName
$lib = "$root\payload\runtime\Lib\site-packages"
uv pip install --python $python --no-deps --require-hashes --target $lib --link-mode copy -r out\deps.txt
uv pip install --python $python --no-deps --target $lib --link-mode copy $wheel
Copy-Item LICENSE,NOTICE,SECURITY.md payload
$rc = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\rc.exe" | Sort-Object FullName -Descending | Select-Object -First 1
'1 ICON "vision/static/vision.ico"' | Set-Content out\app.rc -Encoding ascii
& $rc.FullName /fo out\app.res out\app.rc
rustc --edition=2021 -O installer\windows\launcher.rs -C "link-arg=$root\out\app.res" -o payload\VISION.exe
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" installer\windows\vision.iss
