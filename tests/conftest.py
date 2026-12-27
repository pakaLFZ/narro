"""A studio of its own for each test, with narro serving it on a free port."""
import json
import os
import socket
import subprocess
import sys

import pytest

from narro.config import load
from narro.store import Studio


@pytest.fixture
def desk(tmp_path):
    settings = load()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings |= {
        "studio": str(tmp_path / "studio"),
        "port": port,
        "reveal_command": ["/bin/sh", "-c", f'echo "shown $0" >> "{tmp_path}/finder.txt"'],
        "open_command": ["/bin/sh", "-c", f'echo "opened $0" >> "{tmp_path}/finder.txt"'],
    }
    config = tmp_path / "config.json"
    config.write_text(json.dumps(settings))
    environment = os.environ | {"NARRO_CONFIG": str(config)}
    studio = Studio(settings["studio"])
    server = subprocess.Popen([sys.executable, "-m", "narro.cli", "serve"], env=environment, stdout=subprocess.PIPE, text=True)
    url = server.stdout.readline().strip()

    def narro(*words):
        return subprocess.run([sys.executable, "-m", "narro.cli", *words], env=environment, capture_output=True, text=True, check=True, timeout=60).stdout

    def wait(slug="clip"):
        return subprocess.Popen([sys.executable, "-m", "narro.cli", "wait", slug], env=environment, stdout=subprocess.PIPE, text=True)

    yield settings, studio, url, narro, wait
    server.kill()
    server.wait()
