#!/usr/bin/env bash
# The desktop password and NOCA vault never pass through the VISION API.
set -euo pipefail
umask 077
tag=v0.0.1
temp=
finish() {
  local status=$?
  if [[ -n $temp ]]; then rm -rf -- "$temp"; fi
  if (( status != 0 )); then
    echo "Setup stopped. Resolve the error above, then rerun setup to continue."
    echo "https://github.com/SHIPITTOWORLD/VISION/blob/main/docs/virtual-desktop.md"
  fi
  if [[ ${1:-} == --pause ]]; then read -rp "Press Enter to close." _ || true; fi
}
if [[ ${1:-} == --pause ]]; then trap 'finish --pause' EXIT; else trap finish EXIT; fi
fail() { echo "$*" >&2; exit 1; }
cd "$HOME"
export PATH="$HOME/.local/bin:$PATH"
os=$(uname -s)
arch=$(uname -m)
case "$os:$arch" in
  Linux:x86_64) build=linux_amd64; hash=7e57c619beec8db9f9f73c8cbf0ab370159bd39ad82bba43dc2b57dc4801e187 ;;
  Linux:aarch64) build=linux_arm64; hash=8c78470fe97987341f3aa5b54c583a70216168f040727c4fbc2c5f2a960a09a8 ;;
  Darwin:x86_64) build=darwin_amd64; hash=1bbc3bf888bfe2fdf5caf8ddbed8183fbeb660a084a5d7f6f72d77156950ff75 ;;
  Darwin:arm64) build=darwin_arm64; hash=d3a7ad724c7c42ec81c119da6018d295fd037b01da12898aaeca379003e60e78 ;;
  *) fail "Unsupported host. Windows users need Ubuntu on WSL2." ;;
esac
echo "VISION / NOCA Lite $tag"
echo "This sets up a gateway, a desktop target and a sandbox for VISION."
echo "Use an isolated desktop without personal accounts. Docker and VM images take several GB."
read -rp "Continue? [y/N] " consent
[[ $consent == [yY] ]] || exit 0
if [[ $os == Linux ]]; then
  export DOCKER_HOST="${DOCKER_HOST:-unix:///var/run/docker.sock}"
elif [[ -S "$HOME/.colima/default/docker.sock" ]]; then
  export DOCKER_HOST="${DOCKER_HOST:-unix://$HOME/.colima/default/docker.sock}"
fi
for tool in docker curl tar lsof; do
  command -v "$tool" >/dev/null || fail "Install $tool on the operator host first."
done
if [[ -z ${NOCA_COSIGN_BIN:-} ]]; then
  NOCA_COSIGN_BIN=$(command -v cosign) || fail "Install Cosign for image verification."
  export NOCA_COSIGN_BIN
fi
docker info >/dev/null || fail "Start the Linux Docker engine and check socket access."
if ! command -v noca >/dev/null; then
  echo "Downloading the NVIDIA CLI from GitHub Releases. Checking the pinned SHA-256."
  temp=$(mktemp -d)
  curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 \
    "https://github.com/NVIDIA/NOCA/releases/download/$tag/noca_0.0.1_$build.tar.gz" -o "$temp/cli.tar.gz"
  if [[ $os == Darwin ]]; then
    actual=$(shasum -a 256 "$temp/cli.tar.gz")
  else
    actual=$(sha256sum "$temp/cli.tar.gz")
  fi
  [[ ${actual%% *} == "$hash" ]] || fail "Checksum mismatch. CLI installation cancelled."
  tar -xzf "$temp/cli.tar.gz" -C "$temp" noca
  mkdir -p "$HOME/.local/bin"
  install -m 755 "$temp/noca" "$HOME/.local/bin/noca"
fi
version=$(noca version)
echo "$version"
[[ $version == "noca 0.0.1 "* ]] || fail "This setup expects NOCA $tag. Existing CLI left unchanged."
if [[ $os == Linux ]]; then
  read -rp "Linux key store [secret-service/systemd/existing] (secret-service): " backend
  case ${backend:-secret-service} in
    secret-service|systemd) noca credentials configure --backend "${backend:-secret-service}" ;;
    existing) ;;
    *) fail "Unknown credential backend." ;;
  esac
  noca credentials doctor
fi
if ! noca gateway status >/dev/null 2>&1; then noca gateway start; fi
noca gateway status
echo "Choose an existing NOCA target (reuse), register a separate Ubuntu X11 desktop over SSH (add),"
echo "or provision Ubuntu 24.04 with Multipass on Linux/macOS (create). WSL2 supports add and reuse."
read -rp "Target [add/reuse/create]: " action
case $action in
  create)
    [[ -z ${WSL_DISTRO_NAME:-} ]] || fail "WSL2 needs a separate desktop. Choose add."
    command -v multipass >/dev/null || fail "Install Multipass first."
    noca vm create --service-tag "$tag" ;;
  add)
    echo "Select byovm and enter the desktop SSH details in NOCA."
    noca vm add --service-tag "$tag" ;;
  reuse) ;;
  *) fail "No target selected." ;;
esac
noca vm list
read -rp "Exact VM name from the list: " target
[[ $target =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$ ]] || fail "Invalid VM name."
noca vm test "$target"
noca vm services status "$target"
read -rp "New Lite sandbox name (vision-lite): " sandbox
sandbox=${sandbox:-vision-lite}
[[ $sandbox =~ ^[a-z0-9][a-z0-9-]{0,18}$ ]] || fail "Use 1-19 lowercase letters, digits or hyphens."
read -rp "Create this sandbox? Type reuse for an existing unlinked Lite sandbox. [y/reuse] " create
case $create in
  y|Y) noca sandbox create --lite --name "$sandbox" --base-tag "$tag" --pull-policy always ;;
  reuse) ;;
  *) fail "Cancelled before linking." ;;
esac
noca sandbox link "$sandbox" "$target"
noca sandbox tools "$sandbox"
echo "Ready. In VISION, choose NOCA Lite and enter: $sandbox"
