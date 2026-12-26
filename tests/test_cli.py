"""The commands an agent works with, in a studio of their own."""
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from narro import render as engine
from narro.clip import join_pictures
from narro.store import Refused

PAGE = Path(__file__).parent / "demo_page.html"


def test_a_film_starts_at_the_rate_asked_for(desk):
    _, studio, _, narro, _ = desk
    narro("new", "fast", "--title", "Fast", "--fps", "60")
    narro("new", "demo", "--title", "Demo", "--template", "demo-wide", "--fps", "25")
    narro("new", "plain", "--title", "Plain")
    assert [studio.film(slug)["fps"] for slug in ("fast", "demo", "plain")] == [60, 25, 30]


def test_two_looks_are_two_pictures(desk, tmp_path):
    _, _, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    for name, moment in (("first.png", "0.5"), ("second.png", "4")):
        assert narro("look", "clip", "--at", moment, "--out", str(tmp_path / name)).strip() == str(tmp_path / name)
    assert (tmp_path / "first.png").read_bytes() != (tmp_path / "second.png").read_bytes()
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("look", "clip", "--at", "0.5", "--out", str(tmp_path / "third"))
    assert "Name it with .png or .jpg" in refused.value.stderr


def draw(path, colour, size=(320, 180)):
    Image.new("RGB", size, colour).save(path)


def test_numbered_pictures_become_a_clip(desk, tmp_path):
    settings, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    folder = tmp_path / "frames"
    folder.mkdir()
    colours = {
        "f1.png": (255, 255, 255),
        "f2.png": (200, 40, 40),
        "f10.png": (20, 90, 200),
        "f11.png": (0, 0, 0),
    }
    for name, colour in colours.items():
        draw(folder / name, colour)
    clip = Path(narro("clip", "clip", str(folder), "--fps", "60", "--name", "walk").strip())
    assert clip == studio.folder("clip") / "script" / "media" / "walk.mp4"
    command = [engine.tool(settings, "ffprobe"), "-v", "error", "-show_entries", "stream=codec_name,pix_fmt,r_frame_rate,color_space,color_primaries,color_transfer,color_range", "-of", "json", str(clip)]
    [stream] = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)["streams"]
    assert stream == {
        "codec_name": "h264",
        "pix_fmt": "yuv420p",
        "r_frame_rate": "60/1",
        "color_space": "bt709",
        "color_primaries": "bt709",
        "color_transfer": "bt709",
        "color_range": "tv",
    }
    raw = subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-i", str(clip), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320, 3)
    assert len(frames) == 4 and frames[0].min() == 255
    for frame, colour in zip(frames, colours.values()):
        assert np.abs(frame.astype(int) - colour).max() <= 3


@pytest.mark.parametrize("name, size, words", [
    ("f3.png", (320, 182), "f3.png is 320 x 182, but f1.png is 320 x 180"),
    ("cover.png", (320, 180), "cover.png has no number"),
    ("g2.jpg", (320, 180), "f2.png and g2.jpg have the same number, 2"),
])
def test_pictures_that_do_not_join_are_refused_by_name(desk, tmp_path, name, size, words):
    settings, _, _, _, _ = desk
    folder = tmp_path / "frames"
    folder.mkdir()
    draw(folder / "f1.png", "white")
    draw(folder / "f2.png", "white")
    draw(folder / name, "white", size)
    with pytest.raises(Refused) as refused:
        join_pictures(settings, [folder], 60, tmp_path / "out.mp4")
    assert words in str(refused.value) and not (tmp_path / "out.mp4").exists()


def test_a_demo_done_over_takes_the_place_of_the_last(desk, tmp_path):
    settings, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip", "--shape", "wide")
    steps = tmp_path / "steps.json"
    script = [
        {
            "open": str(PAGE),
        },
        {
            "click": "New task",
        },
    ]
    steps.write_text(json.dumps(script))
    media = studio.folder("clip") / "script" / "media"
    narro("demo", "clip", str(steps), "--at", "1")
    [first] = media.iterdir()
    [made] = [layer for layer in studio.film("clip")["layers"] if layer["type"] == "screen"]
    studio.edit("clip", [{
        "do": "layer",
        "id": made["id"],
        "set": {
            "x": 700,
            "start": 2,
            "from": 0.5,
            "end": made["end"] + 0.25,
            "name": "Mine",
            "style.frame": "browser",
        },
    }])
    script[1]["hold"] = 1.3
    steps.write_text(json.dumps(script))
    narro("demo", "clip", str(steps))
    [second] = media.iterdir()
    [again] = [layer for layer in studio.film("clip")["layers"] if layer["type"] == "screen"]
    longer = engine.media_facts(settings, second)["duration"] - (made["end"] - made["start"])
    assert second != first and again["src"] == f"media/{second.name}" and longer > 0.7
    for name, value in (("id", made["id"]), ("x", 700), ("start", 2), ("from", 0.5), ("name", "Mine")):
        assert again[name] == value
    assert again["style"]["frame"] == "browser"
    assert again["end"] == pytest.approx(made["end"] + 0.25 + longer, abs=0.02)


def test_one_of_two_layers_of_a_demo_is_filled_when_named(desk, tmp_path):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip", "--shape", "wide")
    steps = tmp_path / "steps.json"
    script = [
        {
            "open": str(PAGE),
        },
    ]
    steps.write_text(json.dumps(script))
    media = studio.folder("clip") / "script" / "media"
    narro("demo", "clip", str(steps))
    [first] = media.iterdir()
    [made] = [layer for layer in studio.film("clip")["layers"] if layer["type"] == "screen"]
    copy = made | {
        "id": "copy",
    }
    studio.edit("clip", [{
        "do": "add",
        "layer": copy,
    }])
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("demo", "clip", str(steps))
    assert "Say which to fill with --into" in refused.value.stderr
    narro("demo", "clip", str(steps), "--into", "copy")
    sources = {layer["id"]: layer.get("src") for layer in studio.film("clip")["layers"]}
    assert sources[made["id"]] == f"media/{first.name}" != sources["copy"]
    assert len(list(media.iterdir())) == 2
