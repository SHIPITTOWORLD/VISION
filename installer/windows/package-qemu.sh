#!/usr/bin/env bash
# Extract the emulator, its runtime dependencies, BIOS and license texts.
set -euo pipefail
out="$PWD/payload/vm"
mkdir -p "$out"/{share/qemu,licenses}
exe="$(command -v qemu-system-x86_64.exe)"
cp "$exe" "$out/"
ldd "$exe" > "$out/runtime.txt"
if grep -q 'not found' "$out/runtime.txt"; then cat "$out/runtime.txt"; exit 1; fi
awk '{for(i=1;i<=NF;i++) if ($i ~ /^\/ucrt64\/bin\/.*\.[dD][lL][lL]$/) print $i}' "$out/runtime.txt" |
  sort -u | while read -r dll; do cp "$dll" "$out/"; done
cp -r /ucrt64/share/qemu/. "$out/share/qemu/"
cp -r /ucrt64/share/licenses/. "$out/licenses/"
pacman -Q | grep '^mingw-w64-ucrt-x86_64-' > "$out/msys2-packages.txt"
"$out/qemu-system-x86_64.exe" --version
