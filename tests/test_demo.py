"""A demo of a small page: what the video shows is what the mouse did, when it did it."""
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pytest

from narro import demo, film
from narro.config import load
from narro.store import Refused

PAGE = str(Path(__file__).parent / "demo_page.html")
WIDE, HIGH = 1280, 800
RATE = 60
STEPS = [
    {
        "open": PAGE,
        "say": "A board of tasks",
    },
    {
        "click": "New task",
    },
    {
        "type": "Call Ada",
        "into": "Title",
        "say": "Name it",
    },
    {
        "press": "Enter",
    },
    {
        "wait": "Call Ada",
    },
    {
        "drag": "#offer",
        "to": "#done",
        "hold": 0.5,
    },
    {
        "hover": "#done #offer",
    },
]


def tool(name):
    return str(Path(load()["ffmpeg_bin"]) / name)


def pictures(video):
    command = [tool("ffmpeg"), "-v", "error", "-i", str(video), "-vf", f"scale={WIDE}:{HIGH}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(command, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, HIGH, WIDE, 3)


@pytest.fixture(scope="module")
def played(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo")
    made = demo.play(load(), STEPS, folder, "board")
    return made, pictures(folder / "board.mp4"), folder / "board.mp4"


def pointer(made, moment):
    path = np.array(made["path"])
    return np.interp(moment, path[:, 0], path[:, 1]) * WIDE, np.interp(moment, path[:, 0], path[:, 2]) * HIGH


def first_change(frames, moment, area):
    """Seconds from a moment to the first video frame that differs from the last one before it."""
    left, top, right, bottom = area
    index = math.ceil(moment * RATE - 0.05) - 1
    before = frames[index, top:bottom, left:right].astype(np.int16)
    while np.abs(frames[index, top:bottom, left:right] - before).max() < 40:
        index += 1
    return index / RATE - moment


def pink_middle(frame):
    rows, columns = np.where((frame[:, :, 0] > 180) & (frame[:, :, 1] < 60) & (frame[:, :, 2] < 180))
    return (columns.min() + columns.max() + 1) / 2, (rows.min() + rows.max() + 1) / 2


def test_the_video_is_sixty_even_frames_a_second(played):
    made, frames, video = played
    command = [tool("ffprobe"), "-v", "error", "-select_streams", "v", "-show_entries", "stream=codec_name,pix_fmt,width,height,r_frame_rate,color_range,color_space,color_primaries,color_transfer:frame=pts_time", "-of", "json", str(video)]
    told = json.loads(subprocess.run(command, capture_output=True, check=True, text=True).stdout)
    stream = told["streams"][0]
    assert (stream["codec_name"], stream["pix_fmt"], stream["width"], stream["height"], stream["r_frame_rate"]) == ("h264", "yuv420p", 2560, 1600, "60/1")
    assert (stream["color_range"], stream["color_space"], stream["color_primaries"], stream["color_transfer"]) == ("tv", "bt709", "bt709", "bt709")
    assert (made["width"], made["height"], made["src"]) == (2560, 1600, "media/board.mp4")
    for index, frame in enumerate(told["frames"]):
        assert abs(float(frame["pts_time"]) - index / RATE) < 0.001
    assert len(told["frames"]) == len(frames) == round(made["duration"] * RATE)


def test_a_click_is_on_the_buttons_middle_and_seen_at_once(played):
    made, frames, _ = played
    click = made["clicks"][0]
    button = frames[round(click["t"] * RATE) - 2, 10:62, 1000:]
    rows, columns = np.where((button[:, :, 2] > 120) & (button[:, :, 0] < 60))
    middle = 1000 + (columns.min() + columns.max() + 1) / 2, 10 + (rows.min() + rows.max() + 1) / 2
    x, y = pointer(made, click["t"])
    assert abs(x - middle[0]) / WIDE < 0.004 and abs(y - middle[1]) / HIGH < 0.004
    assert abs(click["x"] * WIDE - x) < 1 and abs(click["y"] * HIGH - y) < 1
    assert -0.002 < first_change(frames, click["t"], (1100, 10, 1270, 62)) <= 2 / RATE
    assert -0.002 < first_change(frames, click["until"], (900, 90, 1240, 200)) <= 2 / RATE


def test_the_card_follows_the_logged_path(played):
    made, frames, _ = played
    drag = made["clicks"][-1]
    off = []
    for share in (0.35, 0.5, 0.65):
        index = round((drag["t"] + (drag["until"] - drag["t"]) * share) * RATE)
        x, y = pointer(made, index / RATE)
        card = pink_middle(frames[index])
        off.append(max(abs(card[0] - x), abs(card[1] - y)))
    assert max(off) <= 4, off


def test_no_frame_of_a_drag_repeats(played):
    """In the middle of the drag every frame shows the card in a new place."""
    made, frames, _ = played
    drag = made["clicks"][-1]
    length = drag["until"] - drag["t"]
    first, last = round((drag["t"] + length * 0.35) * RATE), round((drag["t"] + length * 0.75) * RATE)
    same = 0
    for index in range(first, last):
        same += pink_middle(frames[index]) == pink_middle(frames[index - 1])
    assert same <= 1, f"{same} of {last - first} frames repeat"


def test_the_card_moved_and_the_text_arrived(played):
    """The steps that wait for the typed task and hover the card in its new column went through; the last picture agrees."""
    made, frames, _ = played
    x, y = pink_middle(frames[-1])
    assert WIDE / 2 < x and pointer(made, made["duration"]) == pytest.approx((x, y), abs=2)


def test_a_film_takes_it_as_it_is(played):
    made, _, _ = played
    assert len(film.check_path(made["path"], "demo")) == len(made["path"]) < 150
    assert len(film.check_clicks(made["clicks"], "demo", True)) == 3
    zooms = film.check_zooms(made["zooms"], "demo")
    assert len(zooms) == 1 and zooms[0]["start"] < made["clicks"][0]["t"] and zooms[0]["end"] > made["clicks"][1]["until"]
    for zoom in zooms:
        assert 1.4 <= zoom["scale"] <= 2.2
        for name in ("x", "y"):
            assert 0.5 / zoom["scale"] - 0.001 <= zoom[name] <= 1 - 0.5 / zoom["scale"] + 0.001
    assert [moment["say"] for moment in made["moments"]] == ["A board of tasks", "Name it"]


def test_movements_keep_their_speed_and_a_click_after_them_its_moment(tmp_path):
    """The page's own movement, in CSS and by script, goes at its true speed in the video, and a click after it is on the path and seen at once."""
    steps = [
        {
            "open": str(Path(__file__).parent / "moving_page.html"),
        },
        {
            "click": "#go",
            "hold": 1.2,
        },
        {
            "click": "#mark",
        },
    ]
    made = demo.play(load(), steps, tmp_path, "moving")
    frames = pictures(tmp_path / "moving.mp4")
    go, mark = made["clicks"]
    first = round((go["until"] + 0.3) * RATE)
    last = first + 30
    scripted = pink_middle(frames[last])[0] - pink_middle(frames[first])[0]
    places = []
    for index in (first, last):
        row = frames[index, 130]
        places.append(np.where((row[:, 2] > 180) & (row[:, 0] < 60))[0].mean())
    assert scripted == pytest.approx(200, abs=8)
    assert places[1] - places[0] == pytest.approx(300, abs=8)
    assert pointer(made, mark["t"]) == pytest.approx((980, 630), abs=1.5)
    assert mark["t"] - go["until"] > 1.2
    assert -0.002 < first_change(frames, mark["until"], (900, 600, 1060, 660)) <= 2 / RATE


def action(t, x, zoom=None):
    return {
        "t": t,
        "until": t + 0.1,
        "low": (x, 0.4),
        "high": (x + 0.05, 0.45),
        "zoom": zoom,
    }


def test_zooms_join_pan_part_and_keep_off():
    near = demo.make_zooms([action(2, 0.2), action(4, 0.3)], 20)
    assert len(near) == 1
    far = demo.make_zooms([action(2, 0.1), action(4, 0.9)], 20)
    assert len(far) == 2 and far[0]["end"] == far[1]["start"]
    late = demo.make_zooms([action(2, 0.1), action(12, 0.9)], 20)
    assert late[0]["end"] < late[1]["start"] - 1.5
    kept_off = demo.make_zooms([action(2, 0.2), action(4, 0.2, False), action(6, 0.2, 3)], 20)
    assert len(kept_off) == 2 and kept_off[0]["end"] <= 4 and kept_off[1]["start"] >= 4.1 and kept_off[1]["scale"] == 3


@pytest.mark.parametrize("step, words", [
    ('{"click": "New tusk"}', ["Step 2", "New tusk", "\"New task\""]),
    ('{"click": "Remove"}', ["Step 2", "\"Remove\" is 2 things", "button.remove"]),
    ('{"drag": "#offer", "to": "#dome"}', ["Step 2", "#dome", "#done"]),
])
def test_a_target_that_is_not_one_thing_is_refused(tmp_path, step, words):
    with pytest.raises(Refused) as refused:
        demo.play(load(), [STEPS[0], json.loads(step)], tmp_path, "wrong")
    for word in words:
        assert word in str(refused.value)
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def looking(tmp_path):
    """A take of the page of canvases that is not being recorded."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=load()["chrome"])
        viewport = {
            "width": WIDE,
            "height": HIGH,
        }
        page = browser.new_context(viewport=viewport).new_page()
        page.goto((Path(__file__).parent / "canvases.html").as_uri())
        take = demo.Take(page, (WIDE, HIGH), tmp_path, {})
        take.start = time.time()
        yield take
        browser.close()


def test_a_target_is_what_the_pointer_can_reach(looking):
    """Of four canvases one is off the page, one lets the pointer through and one is covered; a text in a button and one further down a list are still found."""
    for target, name in (("canvas", "real"), ("Save", ""), ("Four", "")):
        assert looking.find(target, 0).evaluate("(node) => node.id") == name
    assert looking.find("#glass", 0, pointed=False)


@pytest.mark.parametrize("target, words", [
    (".twin", "\".twin\" is 2 things on the page: div#left.twin \"Left\", 100 x 50 at 100, 600; div#right.twin \"Right\", 100 x 50 at 400, 600. Name one"),
    ("#parked", "canvas#parked, 300 x 200 at -9999, 0, is off the page"),
    ("#glass", "canvas#glass, 1280 x 800 at 0, 0, lets the pointer through"),
])
def test_a_refusal_says_where_things_are(looking, target, words):
    with pytest.raises(Refused) as refused:
        looking.find(target, 0)
    assert words in str(refused.value)


def test_a_folder_is_served_while_it_is_recorded(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text('<p>Waiting</p><script type="module">import { word } from "./word.js"; document.querySelector("p").textContent = word + " from " + location.hostname;</script>')
    (site / "word.js").write_text('export const word = "Served";')
    steps = tmp_path / "steps.json"
    steps.write_text('[{"open": "site"}, {"wait": "Served from 127.0.0.1"}]')
    before = threading.active_count()
    assert demo.play(load(), demo.read_steps(steps), tmp_path, "served")["duration"] > 0
    assert threading.active_count() == before
    (site / "index.html").unlink()
    with pytest.raises(Refused, match="Step 1: There is no index.html in the folder"):
        demo.play(load(), demo.read_steps(steps), tmp_path, "served")


def test_a_password_is_never_typed(tmp_path):
    typed = json.loads('{"type": "secret", "into": "Password"}')
    with pytest.raises(Refused, match="Step 3.*password"):
        demo.play(load(), [STEPS[0], STEPS[1], typed], tmp_path, "wrong")


def test_a_long_demo_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "LONGEST", 1)
    with pytest.raises(Refused, match="Step 2: The demo is over 1 s"):
        demo.play(load(), STEPS, tmp_path, "long")


def test_without_playwright_it_says_what_to_install(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    with pytest.raises(Refused, match="pip install"):
        demo.play(load(), STEPS, tmp_path, "none")


@pytest.mark.parametrize("steps, words", [
    ('[{"click": "New task"}]', "Step 1 has to open a page"),
    ('[{"open": "a"}, {"click": "a", "hover": "b"}]', "Step 2 needs exactly one"),
    ('[{"open": "a"}, {"tap": "a"}]', "Step 2 needs exactly one"),
    ('[{"open": "a"}, {"type": "a"}]', "Step 2 has \"type\" without \"into\""),
    ('[{"open": "a"}, {"drag": "a", "to": [1]}]', "Step 2: \"to\" is a target"),
    ('[{"open": "a"}, {"click": "a", "zoom": true}]', "Step 2: \"zoom\" is false"),
    ('{"open": "a"}', "The steps are a list"),
    ('[{', "steps.json is not JSON"),
])
def test_a_bad_step_is_refused_in_the_file(tmp_path, steps, words):
    path = tmp_path / "steps.json"
    path.write_text(steps)
    with pytest.raises(Refused) as refused:
        demo.read_steps(path)
    assert words in str(refused.value)


def test_steps_are_read_from_a_file(tmp_path):
    path = tmp_path / "steps.json"
    path.write_text('[{"open": "page.html"}, {"say": "Hello", "hold": 1}]')
    assert demo.read_steps(path)[0]["open"] == str(tmp_path.resolve() / "page.html")
    with pytest.raises(Refused, match="There is no file"):
        demo.read_steps(tmp_path / "none.json")
