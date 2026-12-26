#!/usr/bin/env bash
# Build an Arch Linux package (.pkg.tar.zst) for Magic.TXD.
#
#   ./build_arch.sh
#
# Creates a source tarball from the current git HEAD, drops it next to
# packaging/arch/PKGBUILD in a scratch directory and runs makepkg.
# The resulting magic-txd-<version>-1-x86_64.pkg.tar.zst is copied
# back into this directory. Install it with:
#
#   sudo pacman -U magic-txd-<version>-1-x86_64.pkg.tar.zst
#
# Requirements: base-devel (makepkg/fakeroot), git, qt5-base
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

ver="$(grep -oP 'MTXD_VERSION_STRING\s+"\K[^"]+' include/defs.h)"
if [ -z "$ver" ]; then
    echo "error: cannot determine version from include/defs.h" >&2
    exit 1
fi
echo "Magic.TXD version: $ver"

if ! command -v makepkg >/dev/null 2>&1; then
    echo "error: makepkg not found (install base-devel)" >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# Source tarball from the committed tree (keeps the package honest:
# it contains exactly what is in git, including packaging/).
git archive --format=tar.gz --prefix="magic-txd-$ver/" \
    -o "$work/magic-txd-$ver.tar.gz" HEAD

cp packaging/arch/PKGBUILD packaging/arch/magic-txd.desktop \
   packaging/arch/magic-txd.xml packaging/arch/icon.png "$work/"
cd "$work"
makepkg -f --noconfirm

pkg="$(ls "$work"/magic-txd-*.pkg.tar.* | head -n1)"
cp "$pkg" "$ROOT/"
echo
echo "Package built: $ROOT/$(basename "$pkg")"
echo "Install with:  sudo pacman -U $(basename "$pkg")"
