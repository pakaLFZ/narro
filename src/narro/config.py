"""Where things are on this machine. Read from $NARRO_CONFIG, then ./narro.json, then ~/.config/narro/config.json; the package itself names no path."""
import json
import os
from pathlib import Path

REQUIRED = ["studio", "engine", "node_bin", "ffmpeg_bin", "chrome"]
DEFAULTS = {
    "port": 4340,
    "workers": 4,
    "open_command": [],
    "reveal_command": [],
    "exports": None,
}


class ConfigError(Exception):
    pass


def config_path() -> Path:
    named = os.environ.get("NARRO_CONFIG")
    if named:
        return Path(named)
    here = Path("narro.json")
    if here.exists():
        return here
    return Path.home() / ".config" / "narro" / "config.json"


def load() -> dict:
    path = config_path()
    if not path.exists():
        raise ConfigError(f"No config at {path}. Write a JSON file there with the keys {', '.join(REQUIRED)}; README.md says what each one is.")
    settings = DEFAULTS | json.loads(path.read_text())
    for key in REQUIRED:
        if key not in settings:
            raise ConfigError(f"{path} has no \"{key}\"; README.md says what it is.")
    return settings
