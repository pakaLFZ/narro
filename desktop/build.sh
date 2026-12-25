#!/usr/bin/env bash
# Builds narro.app; with --install, also puts it in /Applications.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export PATH="$HOME/.bun/bin:$HOME/.cargo/bin:/usr/local/bin:$PATH"
cd "$here"
bun install
bun make-icons.ts
bunx tauri build --bundles app
app="$here/src-tauri/target/release/bundle/macos/narro.app"
"$here/recorder/build.sh" "$app/Contents/Resources"
codesign --force --sign - --preserve-metadata=entitlements,flags "$app"
if [ "${1:-}" = "--install" ]; then
  rsync -a --delete "$app/" /Applications/narro.app/
  touch /Applications/narro.app
  app=/Applications/narro.app
fi
echo "$app"
