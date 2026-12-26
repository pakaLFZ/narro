#!/bin/sh
# The narro command inside the app, for the app itself and for an agent.
here="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
export NARRO_CONFIG="${NARRO_CONFIG:-$HOME/Library/Application Support/io.github.pakalfz.narro/config.json}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
exec "$here/python/bin/python3" -m narro.cli "$@"
