#!/usr/bin/env bash
# Puts all that narro runs on into the folder given, so that the app needs nothing else on the Mac: Python with narro, Node, ffmpeg, the engine, the narro command, the skill for Claude, and the licences of what is not narro's own.
# The engine and ffmpeg come from toolchain/, which README.md says how to fill.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
to="$1"
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV
# Never the .venv of this folder, which runs on a Python that others use too.
python="$(uv python find --managed-python --system --no-project 3.12)"
node="$(command -v node)"

rm -rf "$to"
mkdir -p "$to/bin" "$to/node/bin" "$to/licences"
ditto "$(dirname "$(dirname "$(readlink -f "$python")")")" "$to/python"
rm -rf "$to"/python/{include,share} "$to"/python/lib/{tcl*,tk*,itcl*,thread*,libtcl*,pkgconfig} "$to"/python/lib/python3.12/{site-packages,idlelib,ensurepip,lib2to3,tkinter,turtledemo,test,lib-dynload/_tkinter*}
mkdir "$to/python/lib/python3.12/site-packages"
find "$to/python/bin" -mindepth 1 ! -name 'python3*' -delete
rm -f "$to"/python/bin/*-config
made="$(mktemp -d)"
trap 'rm -rf "$made"' EXIT
ditto "$root/src/narro" "$made/src/narro"
cp "$root/pyproject.toml" "$made/"
prefix="$("$to/python/bin/python3" -I -c "import sys; print(sys.prefix)")"
[ "$prefix" -ef "$to/python" ] || { echo "The copied Python belongs to $prefix, not to $to/python. Nothing was installed."; exit 1; }
uv pip install --quiet --python "$to/python/bin/python3" --break-system-packages --link-mode copy "$made"
rm "$to"/python/bin/{narro,f2py,numpy-config} "$to"/python/lib/python3.12/site-packages/narro-*.dist-info/direct_url.json
find "$to/python" -name __pycache__ -prune -exec rm -rf {} +
sed -i '' "s#$HOME[^' :\"]*#/#g" "$to"/python/lib/python3.12/_sysconfigdata*.py
"$to/python/bin/python3" -m compileall -q --invalidation-mode unchecked-hash "$to/python/lib/python3.12"

lipo "$node" -thin arm64 -output "$to/node/bin/node" 2>/dev/null || cp "$node" "$to/node/bin/node"
mkdir "$to/ffmpeg" "$to/engine"
cp "$root"/toolchain/ffmpeg/{ffmpeg,ffprobe} "$to/ffmpeg/"
ditto "$root/toolchain/engine" "$to/engine"
ditto "$root/skills/narro" "$to/skill"
cp "$here/narro.sh" "$to/bin/narro"
chmod +x "$to/bin/narro"

cp "$here/licences/README.txt" "$to/licences/"
cp "$root/LICENSE" "$to/licences/narro.txt"
cp "$here/licences/GPL-3.0.txt" "$to/licences/"
cp "$to/python/lib/python3.12/LICENSE.txt" "$to/licences/Python.txt"
cp "$here/licences/Node.txt" "$to/licences/"
"$to/ffmpeg/ffmpeg" -version > "$to/licences/ffmpeg-build.txt"
cd "$to"
{ printf '%s\n' licences/README.txt; find licences -type f ! -name README.txt | sort; find engine/node_modules python/lib/python3.12/site-packages -type f \( -iname 'license*' -o -iname 'licence*' -o -iname 'copying*' -o -iname 'notice*' \) | sort; } | while IFS= read -r text; do
  printf '==== %s\n' "$text"
  cat "$text"
  printf '\n\n'
done > NOTICES.txt
