"""The file in which the server says where it is: read by others at any moment, and left behind in any state."""
import json
import threading

from narro.cli import address, kept_server
from narro.server import keep_secret, server_file


def test_a_reader_never_meets_a_half_written_file(tmp_path):
    settings = {"studio": str(tmp_path)}
    secret = keep_secret(tmp_path, 4340)
    done = threading.Event()
    wrong = []

    def read():
        while not done.is_set():
            try:
                kept = json.loads(server_file(tmp_path).read_text())
            except OSError:
                continue
            except ValueError as reason:
                wrong.append(str(reason))
                continue
            if kept["secret"] != secret:
                wrong.append(kept["secret"])
            address(settings)

    reader = threading.Thread(target=read)
    reader.start()
    try:
        for _ in range(40):
            assert keep_secret(tmp_path, 4340) == secret
    finally:
        done.set()
        reader.join()
    assert wrong == []
    assert [one.name for one in tmp_path.iterdir()] == [".server.json"]


def test_a_file_left_empty_or_half_written_does_not_stop_narro(tmp_path):
    settings = {"studio": str(tmp_path)}
    for left in ("", '{"secret": "ab'):
        server_file(tmp_path).write_text(left)
        assert kept_server(settings) == {} and address(settings) is None
        secret = keep_secret(tmp_path, 4340)
        assert kept_server(settings)["secret"] == secret
