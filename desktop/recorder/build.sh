#!/usr/bin/env bash
# Builds "narro recorder.app" into build/, or into the folder given.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="${1:-$here/build}/narro recorder.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS"
cp "$here/Info.plist" "$app/Contents/"
swiftc -O -swift-version 5 -target "$(uname -m)-apple-macosx14.0" "$here/main.swift" -o "$app/Contents/MacOS/recorder"
codesign --force --sign - "$app"
echo "$app"
