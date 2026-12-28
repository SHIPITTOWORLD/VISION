#!/usr/bin/env bash
# Extract the emulator, its runtime dependencies, BIOS and license texts.
set -euo pipefail
out="$PWD/payload/vm"
mkdir -p "$out"/{share/qemu,licenses}
exe="$(command -v qemu-system-x86_64.exe)"
cp "$exe" "$out/"
# MSYS ldd reports Windows API-set forwarders as missing. Walk PE import
# tables instead and only copy files owned by the UCRT64 installation.
declare -A visited
collect() {
  local file="$1" dep
  [[ -z "${visited[$file]+present}" ]] || return 0
  visited[$file]=yes
  objdump -p "$file" > "$out/imports.txt"
  mapfile -t dependencies < <(awk '/DLL Name:/{print $3}' "$out/imports.txt" | tr -d '\r')
  for dep in "${dependencies[@]}"; do
    if [[ -f "/ucrt64/bin/$dep" ]]; then
      cp -f "/ucrt64/bin/$dep" "$out/"
      collect "/ucrt64/bin/$dep"
    fi
  done
}
collect "$exe"
# MSYS2 ships SDL2 as sdl2-compat. It opens SDL3 at runtime, so SDL3
# and its transitive imports are invisible to the executable's PE table.
cp /ucrt64/bin/SDL3.dll "$out/"
collect /ucrt64/bin/SDL3.dll
rm "$out/imports.txt"
cp -r /ucrt64/share/qemu/. "$out/share/qemu/"
cp -r /ucrt64/share/licenses/. "$out/licenses/"
pacman -Q | grep '^mingw-w64-ucrt-x86_64-' > "$out/msys2-packages.txt"
"$out/qemu-system-x86_64.exe" --version
