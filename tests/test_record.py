"""The pointer's log becomes a calm path that is exact where it matters, and the recorder is asked for in plain words when it is missing."""
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from narro import record
from narro.render import probe
from narro.store import Refused
from narro.system import WINDOWS


def log(places, clicks=(), jitter=0.0, seconds=10):
    """A pointer going in straight lines through places, (t, x, y), at the recorder's own rate."""
    noise = np.random.default_rng(1)
    corners = np.array(places, dtype=float)
    times = np.arange(0, seconds, 1 / 120)
    samples = np.column_stack([times, np.interp(times, corners[:, 0], corners[:, 1]), np.interp(times, corners[:, 0], corners[:, 2])])
    samples[:, 1:] += noise.normal(0, jitter, (len(times), 2))
    buttons = []
    for down, up in clicks:
        for moment, is_down in ((down, True), (up, False)):
            change = {
                "t": moment,
                "x": float(np.interp(moment, samples[:, 0], samples[:, 1])),
                "y": float(np.interp(moment, samples[:, 0], samples[:, 2])),
                "down": is_down,
            }
            buttons.append(change)
    return {
        "samples": samples.tolist(),
        "buttons": buttons,
    }


def at(path, moment):
    path = np.array(path)
    return np.array([np.interp(moment, path[:, 0], path[:, 1]), np.interp(moment, path[:, 0], path[:, 2])])


def test_a_jittery_line_becomes_a_few_points_on_the_line():
    tidied = record.tidy(log([(0, 0.1, 0.2), (10, 0.9, 0.6)], jitter=0.002), 10)
    assert len(tidied["path"]) < 20
    for moment in np.arange(0.5, 9.5, 0.1):
        assert np.abs(at(tidied["path"], moment) - [0.1 + 0.08 * moment, 0.2 + 0.04 * moment]).max() < 0.005
    assert tidied["clicks"] == []
    assert tidied["zooms"] == []


def test_the_pointer_is_where_the_click_was():
    route = [(0, 0.1, 0.1), (2, 0.1, 0.1), (2.3, 0.7, 0.6), (2.4, 0.7, 0.6), (2.7, 0.2, 0.8), (10, 0.2, 0.8)]
    pointer = log(route, clicks=[(2.317, 2.391), (5, 5.08)], jitter=0.001)
    tidied = record.tidy(pointer, 10)
    for click, change in zip(tidied["clicks"], pointer["buttons"][::2]):
        assert np.abs(at(tidied["path"], click["t"]) - [change["x"], change["y"]]).max() < 0.004
    assert tidied["clicks"][0]["until"] == 2.391
    times = np.array(tidied["path"])[:, 0]
    assert (np.diff(times) > 0).all()
    assert len(tidied["path"]) < 40


def test_a_drag_is_a_click_held_while_moving():
    pointer = log([(0, 0.3, 0.5), (3, 0.3, 0.5), (4, 0.6, 0.5), (10, 0.6, 0.5)], clicks=[(2.8, 4.2)])
    tidied = record.tidy(pointer, 10)
    [click] = tidied["clicks"]
    assert (click["t"], click["x"], click["until"]) == (2.8, 0.3, 4.2)
    for moment in np.arange(2.8, 4.2, 0.05):
        assert abs(at(tidied["path"], moment)[0] - np.interp(moment, [3, 4], [0.3, 0.6])) < 0.01
    [zoom] = tidied["zooms"]
    assert zoom["x"] == pytest.approx(0.45, abs=0.001)
    assert zoom["scale"] == pytest.approx(1 / 0.6, abs=0.001)
    assert zoom["start"] < 2.8 and zoom["end"] > 4.2


def test_far_clicks_pan_when_close_in_time_and_part_when_not():
    route = [(0, 0.1, 0.1), (3, 0.1, 0.1), (4, 0.9, 0.9), (10, 0.9, 0.9)]
    first, second = record.tidy(log(route, clicks=[(2.5, 2.6), (4.5, 4.6)]), 10)["zooms"]
    assert first["end"] == second["start"]
    assert 2.6 < first["end"] < 4.5
    first, second = record.tidy(log(route, clicks=[(1, 1.1), (8, 8.1)]), 10)["zooms"]
    assert second["start"] - first["end"] > record.JOIN_SECONDS
    for quick in ((2.9, 3.0), (3.9, 4.0)), ((3.2, 3.3), (3.6, 3.7)):
        for zoom in record.tidy(log(route, clicks=quick), 10)["zooms"]:
            assert zoom["start"] < zoom["end"]


def test_near_clicks_share_a_zoom():
    route = [(0, 0.4, 0.4), (3, 0.4, 0.4), (4, 0.5, 0.45), (10, 0.5, 0.45)]
    [zoom] = record.tidy(log(route, clicks=[(2.5, 2.6), (4.5, 4.6)]), 10)["zooms"]
    assert (zoom["x"], zoom["y"], zoom["scale"]) == (0.45, 0.425, 2.2)


def test_a_corner_click_keeps_the_view_inside():
    [zoom] = record.tidy(log([(0, 0.99, 0.01), (10, 0.99, 0.01)], clicks=[(0.1, 0.2)]), 10)["zooms"]
    half = 0.5 / zoom["scale"]
    assert zoom["x"] + half <= 1.0001 and zoom["y"] - half >= -0.0001
    assert zoom["start"] == 0


def test_a_drag_across_everything_and_clicks_outside_get_no_zoom():
    assert record.tidy(log([(0, 0.05, 0.5), (3, 0.05, 0.5), (4, 0.95, 0.5), (10, 0.95, 0.5)], clicks=[(2.9, 4.1)]), 10)["zooms"] == []
    outside = record.tidy(log([(0, 5, 0.5), (10, 5, 0.5)], clicks=[(2, 2.1)]), 10)
    assert outside["path"][0][1] == record.FARTHEST[1]
    assert outside["clicks"] == [] and outside["zooms"] == []


def test_a_button_still_down_at_the_end_is_let_go_there():
    pointer = log([(0, 0.5, 0.5), (10, 0.5, 0.5)], clicks=[(9.5, 9.9)])
    pointer["buttons"].pop()
    [click] = record.tidy(pointer, 10)["clicks"]
    assert click["until"] == 10


def test_ten_minutes_are_tidied_fast():
    route = []
    clicks = []
    for step in range(300):
        route.append((2 * step, (step * 0.37) % 1, (step * 0.61) % 1))
        clicks.append((2 * step + 0.9, 2 * step + 1))
    pointer = log(route, clicks=clicks, jitter=0.001, seconds=600)
    began = time.monotonic()
    tidied = record.tidy(pointer, 600)
    assert time.monotonic() - began < 2
    assert len(tidied["path"]) / 600 < 6


@pytest.mark.skipif(not WINDOWS, reason="a Mac records")
def test_windows_says_that_it_does_not_record(tmp_path):
    with pytest.raises(Refused, match="does not record the screen on Windows yet"):
        record.choices({})


@pytest.mark.skipif(WINDOWS, reason="Windows does not record yet")
def test_no_recorder_is_refused_in_plain_words(tmp_path):
    settings = {
        "recorder": str(tmp_path / "narro recorder.app"),
    }
    with pytest.raises(Refused, match="Build it with"):
        record.choices(settings)
    with pytest.raises(Refused, match="Build it with"):
        record.start(settings, {"window": 1}, tmp_path / "take", False)
    with pytest.raises(Refused, match="one window or one display"):
        record.start(settings, {}, tmp_path / "take", False)
    with pytest.raises(Refused, match="Nothing is being recorded"):
        record.stop(settings, tmp_path / "take")
    assert record.state(tmp_path / "take") == {"state": "none"}


@pytest.mark.skipif(WINDOWS, reason="Windows does not record yet")
def test_a_missing_permission_and_a_dead_recorder_are_told(tmp_path):
    fake = tmp_path / "recorder"
    fake.write_text("#!/bin/sh\necho '{\"allowed\": false}' > \"$3.part\" && mv \"$3.part\" \"$3\"\n")
    fake.chmod(0o755)
    settings = {
        "recorder": str(fake),
    }
    with pytest.raises(Refused, match="turn on \"narro recorder\""):
        record.choices(settings)
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    (tmp_path / "state.json").write_text(f'{{"state": "recording", "pid": {gone.pid}}}')
    assert record.state(tmp_path)["state"] == "failed"


@pytest.mark.skipif(not os.environ.get("NARRO_RECORD"), reason="NARRO_RECORD=1 records a window of the test's own for three seconds")
def test_a_window_of_its_own_is_recorded(desk, tmp_path):
    """NARRO_RECORDER names a recorder, or the program inside it, which then uses the permission of whoever runs the test."""
    settings = desk[0]
    if os.environ.get("NARRO_RECORDER"):
        settings["recorder"] = os.environ["NARRO_RECORDER"]
    source = tmp_path / "window.swift"
    source.write_text("""
import AppKit
NSApplication.shared.setActivationPolicy(.accessory)
let window = NSWindow(contentRect: NSRect(x: 30, y: 60, width: 320, height: 180), styleMask: [.titled], backing: .buffered, defer: false)
window.title = "narro test window"
window.backgroundColor = .systemBlue
window.orderFrontRegardless()
NSApplication.shared.run()
""")
    subprocess.run(["swiftc", "-o", tmp_path / "window", source], check=True)
    shown = subprocess.Popen([tmp_path / "window"])
    try:
        time.sleep(1.5)
        for window in record.choices(settings)["windows"]:
            if window["title"] == "narro test window":
                ours = window
        take = tmp_path / "take"
        assert record.start(settings, {"window": ours["id"]}, take, False)["state"] == "recording"
        with pytest.raises(Refused, match="recording already"):
            record.start(settings, {"window": ours["id"]}, take, False)
        time.sleep(3)
        assert record.stop(settings, take)["state"] == "done"
    finally:
        shown.kill()
    facts = probe(settings, take / "screen.mp4")
    (take / "screen.mp4").unlink()
    assert facts["width"] == ours["width"] * ours["scale"]
    assert facts["fps"] == 60
    assert 2.5 < facts["duration"] < 6
