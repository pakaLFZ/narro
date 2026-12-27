"""An app that is running already is filmed slowed down: its drawing takes 26 ms a picture, and the clip still has a new one in every frame."""
import json
import re
import subprocess
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from playwright.sync_api import sync_playwright

from narro import live
from narro.config import load
from narro.demo import GPU, Quiet
from narro.render import tool
from narro.store import Refused

PAGES = Path(__file__).parent
WIDE, HIGH = 1200, 800
RATE = 60
STEPS = [
    {
        "click": "#go",
        "zoom": False,
    },
    {
        "drag": "#inner",
        "to": [300, -100],
        "seconds": 1.5,
        "say": "Turn it",
    },
    {
        "wait": 0.3,
    },
]


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    """A browser with a debugging port in place of an app; the page inside its page is of another site, so in a process of its own."""
    home = tmp_path_factory.mktemp("app")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=PAGES))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    inner = f"http://localhost:{server.server_port}/app_inner.html"
    outer = f"http://127.0.0.1:{server.server_port}/app_page.html?{inner}"
    words = ["--headless=new", "--remote-debugging-port=0", f"--user-data-dir={home}", "--no-first-run", "--site-per-process", f"--window-size={WIDE},{HIGH}", "--force-device-scale-factor=1", *GPU, outer]
    process = subprocess.Popen([load()["chrome"], *words], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    told = home / "DevToolsActivePort"
    while not told.exists() or not told.read_text():
        assert process.poll() is None
        time.sleep(0.1)
    time.sleep(1.5)
    yield int(told.read_text().splitlines()[0])
    process.terminate()
    process.wait()
    server.shutdown()
    server.server_close()


def pictures(video, wide, high):
    command = [tool(load(), "ffmpeg"), "-v", "error", "-i", str(video), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, high, wide, 3)


def middle_of(row):
    return row.nonzero()[0].mean()


def held(frame):
    rows, columns = np.where((frame[:, :, 0] > 180) & (frame[:, :, 1] < 60) & (frame[:, :, 2] < 180))
    return (columns.min() + columns.max() + 1) / 2, (rows.min() + rows.max() + 1) / 2


def repeats(made, frames):
    """How many frames in the middle of the drag show the held thing where the frame before did."""
    drag = made["clicks"][-1]
    length = drag["until"] - drag["t"]
    first, last = round((drag["t"] + length * 0.3) * RATE), round((drag["t"] + length * 0.75) * RATE)
    same = 0
    for index in range(first, last):
        same += held(frames[index]) == held(frames[index - 1])
    return same / (last - first)


def inside(port, question, within=0):
    with sync_playwright() as driver:
        browser = driver.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", no_defaults=True)
        page = browser.contexts[0].pages[0]
        while len(page.frames) <= within:
            page.wait_for_timeout(50)
        answer = page.frames[within].evaluate(question)
        browser.close()
    return answer


@pytest.fixture(scope="module")
def filmed(app, tmp_path_factory):
    folder = tmp_path_factory.mktemp("filmed")
    began = time.time()
    made = live.film_app(load(), app, STEPS, folder, "slowed", slow=6)
    took = time.time() - began
    return made, pictures(folder / "slowed.mp4", made["width"], made["height"]), took


def test_every_frame_of_a_drag_is_new(app, filmed, tmp_path):
    made, frames, _ = filmed
    assert len(frames) == round(made["duration"] * RATE)
    assert repeats(made, frames) <= 0.05 and made["says"] == ""
    plain = live.film_app(load(), app, STEPS, tmp_path, "plain", slow=1)
    assert repeats(plain, pictures(tmp_path / "plain.mp4", plain["width"], plain["height"])) > 0.4


def test_the_clip_is_at_true_speed(filmed):
    """What moves in CSS, what a script moves by the clock in the page inside, and the seconds of the drag."""
    made, frames, took = filmed
    go, drag = made["clicks"]
    assert took > 6 * made["duration"]
    first = round((go["until"] + 0.2) * RATE)
    last = first + 60
    styled, turned = [], []
    for index in (first, last):
        top, inner = frames[index, 60], frames[index, 230]
        styled.append(middle_of((top[:, 2] > 180) & (top[:, 0] < 60)))
        turned.append(middle_of((inner[:, 1] > 120) & (inner[:, 0] < 60)))
    assert styled[1] - styled[0] == pytest.approx(400, abs=10)
    assert (turned[1] - turned[0]) % 1100 == pytest.approx(100, abs=4)
    assert drag["until"] - drag["t"] == pytest.approx(1.5 + 0.27, abs=0.12)


def test_the_path_is_where_the_app_showed_the_pointer(filmed):
    made, frames, _ = filmed
    drag = made["clicks"][-1]
    path = np.array(made["path"])
    off = []
    for share in np.linspace(0.3, 0.8, 11):
        index = round((drag["t"] + (drag["until"] - drag["t"]) * share) * RATE)
        x, y = held(frames[index])
        off.append(max(abs(np.interp(index / RATE, path[:, 0], path[:, 1]) * made["width"] - x), abs(np.interp(index / RATE, path[:, 0], path[:, 2]) * made["height"] - y)))
    assert max(off) <= 6, off


def test_a_heavy_app_is_told_how_slow_and_that_works(app, tmp_path):
    steps = [
        {
            "drag": "#inner",
            "to": [300, -100],
            "seconds": 0.8,
        },
    ]
    inside(app, "window.drawing = 40", 1)
    try:
        says = live.film_app(load(), app, steps, tmp_path, "fast", slow=4)["says"]
        advised = int(re.search(r"--slow (\d+)", says)[1])
        made = live.film_app(load(), app, steps, tmp_path, "slower", slow=advised)
    finally:
        inside(app, "window.drawing = 26", 1)
    assert 6 < advised <= 12
    assert repeats(made, pictures(tmp_path / "slower.mp4", made["width"], made["height"])) <= 0.07


def test_a_take_across_a_sleep_is_refused(app, tmp_path, monkeypatch):
    """The day's clock goes on through a sleep and the other one stands still."""
    readings = iter([5000.0, 4100.0])
    monkeypatch.setattr("narro.demo.time", SimpleNamespace(time=time.time, monotonic=lambda: next(readings)))
    with pytest.raises(Refused, match="slept while this was recorded"):
        live.film_app(load(), app, [{"wait": 0.5}], tmp_path, "slept", slow=1)


def test_the_app_goes_on_at_its_own_speed(app, filmed):
    """Its clock tells the right time again, and a timer it set while it was filmed ticks at its own rate."""
    asked = "async () => { const [ticks, at] = [window.ticks, performance.now()]; await new Promise((done) => setTimeout(done, 1000)); return [window.ticks - ticks, Date.now(), performance.now() - at]; }"
    ticks, day, passed = inside(app, asked)
    assert 8 <= ticks <= 11
    assert 950 < passed < 1300
    assert abs(day / 1000 - time.time()) < 1


@pytest.mark.parametrize("steps, options, says", [
    ([{"open": "https://example.com"}], {}, "Step 1 opens a page, but the app is running already"),
    ([{"wait": 1}], {"window": "Nothing"}, "No pages of the app fit \"Nothing\""),
    ([{"wait": 1}], {"slow": 40}, "--slow is from 1"),
    ([{"click": "#none"}], {}, "Step 1: nothing on the page is \"#none\""),
    ([{"drag": "#inner", "to": [1, 1], "seconds": 900}], {}, "\"seconds\" is how long the drag lasts"),
])
def test_what_cannot_be_filmed_is_refused(app, tmp_path, steps, options, says):
    with pytest.raises(Refused) as refused:
        live.film_app(load(), app, steps, tmp_path, "none", **options)
    assert says in str(refused.value) and list(tmp_path.iterdir()) == []


def test_no_app_is_refused_with_how_to_start_it(tmp_path):
    with pytest.raises(Refused, match="--remote-debugging-port=9"):
        live.film_app(load(), 9, [{"wait": 1}], tmp_path, "none")


def test_the_command_puts_it_in_the_film(app, desk, tmp_path):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip", "--shape", "wide")
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps([{"click": "#go"}]))
    for _ in range(2):
        said = narro("record", "clip", str(steps), "--page", str(app), "--slow", "2", "--at", "1")
    [layer] = [layer for layer in studio.film("clip")["layers"] if layer["type"] == "screen"]
    assert said.startswith(f"{layer['id']}: 1 to") and layer["path"] and len(layer["clicks"]) == 1
    [take] = (studio.folder("clip") / "script" / "media").glob("*.mp4")
    assert layer["src"] == f"media/{take.name}"
