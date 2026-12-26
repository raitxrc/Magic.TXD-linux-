#!/usr/bin/env bash
# Linux build of Magic.TXD using the *system* Qt 5.15 instead of
# building Qt from the vendored sources.
#
# Requirements:
#   - g++ with C++20 support (GCC >= 12 recommended; tested with GCC 16)
#   - python3 (drives the build; parses the Code::Blocks .cbp projects)
#   - Qt 5.15 development files:
#       Arch:   qt5-base
#       Debian/Ubuntu: qtbase5-dev
#   - make/ar (binutils), pkg-config (optional)
#
# Usage:
#   ./build_linux.sh
#
# Output:
#   build_manual/output/magic-txd   (with resources/, languages/,
#                                    data/, thumbnail/ copied next to it)
set -euo pipefail

cd "$(dirname "$0")"

missing=0
for tool in g++ python3 ar; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "error: '$tool' not found in PATH" >&2
        missing=1
    fi
done

# Qt5 headers (Arch installs them under /usr/include/qt, Debian under
# /usr/include/x86_64-linux-gnu/qt5 - the build script searches both).
found_qt=""
for d in /usr/include/qt /usr/include/x86_64-linux-gnu/qt5 /usr/include/qt5 /usr/lib/qt5/include; do
    if [ -f "$d/QtCore/qglobal.h" ] || [ -f "$d/QtCore/QGlobal" ]; then
        found_qt="$d"
        break
    fi
done
if [ -z "$found_qt" ]; then
    echo "error: Qt 5.15 headers not found under /usr/include (qt, qt5, x86_64-linux-gnu/qt5)." >&2
    echo "       Arch: pacman -S qt5-base   Debian/Ubuntu: apt install qtbase5-dev" >&2
    missing=1
fi

# Linking against the system Qt libraries
if ! ldconfig -p 2>/dev/null | grep -q "libQt5Widgets.so"; then
    if [ ! -f /usr/lib/libQt5Widgets.so ] && [ ! -f /usr/lib/x86_64-linux-gnu/libQt5Widgets.so ]; then
        echo "error: libQt5Widgets not found (install the qt5-base / qtbase5-dev package)" >&2
        missing=1
    fi
fi

if [ "$missing" -ne 0 ]; then
    exit 1
fi

echo "Building Magic.TXD (system Qt at: $found_qt) ..."
python3 build_manual/build_linux.py

echo
echo "Done: build_manual/output/magic-txd"
echo "Run it from that directory (resources/, languages/, data/ live next to the executable):"
echo "  cd build_manual/output && ./magic-txd"
