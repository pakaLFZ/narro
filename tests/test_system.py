"""What each system does in its own way comes to the same for the rest of narro."""
import os
import subprocess
import sys
import threading
import time

import pytest

from narro import media, system


def test_a_lock_lets_one_in_at_a_time(tmp_path):
    inside = []

    def enter():
        for _ in range(20):
            with system.locked(tmp_path / ".lock"):
                inside.append(1)
                assert len(inside) == 1
                time.sleep(0.001)
                inside.pop()

    threads = []
    for _ in range(4):
        threads.append(threading.Thread(target=enter))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert inside == []


def test_a_lock_holds_against_another_process(tmp_path):
    waiting = "import sys; from narro.system import locked\nwith locked(sys.argv[1]): print('in')"
    with system.locked(tmp_path / ".lock"):
        other = subprocess.Popen([sys.executable, "-c", waiting, str(tmp_path / ".lock")])
        with pytest.raises(subprocess.TimeoutExpired):
            other.wait(1)
    assert other.wait(10) == 0


def test_a_process_is_seen_alive_and_is_stopped_with_what_it_started(tmp_path):
    child = "import subprocess, sys, time; from pathlib import Path\nchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nPath(sys.argv[1]).write_text(str(child.pid))\ntime.sleep(60)"
    process = subprocess.Popen([sys.executable, "-c", child, str(tmp_path / "pid")])
    while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text():
        time.sleep(0.05)
    started = int((tmp_path / "pid").read_text())
    assert system.alive(process.pid) and system.alive(started)
    system.stop(process.pid)
    process.wait(10)
    assert not system.alive(process.pid)
    if system.WINDOWS:
        assert not system.alive(started)
    else:
        os.kill(started, 9)


def test_a_file_being_sent_can_be_thrown_away(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"picture")
    with system.open_to_send(path) as file:
        path.rename(tmp_path / "other.mp4")
        (tmp_path / "other.mp4").unlink()
        assert file.read() == b"picture"


@pytest.mark.skipif(not system.WINDOWS, reason="the names Windows does not take")
def test_names_windows_does_not_take_are_changed():
    assert media.clean_name('a<b>?"c|d*.png') == "a b c d .png"
    assert media.clean_name("con.png") == "_con.png"
    assert media.clean_name("notes. ") == "notes"
