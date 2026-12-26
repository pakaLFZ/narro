"""A render draws only what changed: the joined picture is the whole render's, frame by frame, and what is kept is only what nothing has touched."""
import json
import subprocess

import pytest

from narro import cells
from narro import film as films
from narro import render as engine
from narro.config import load
from narro.store import Studio

FPS = 30


def make_clip(settings, path, kind):
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", f"{kind}=s=640x360:r=24:d=8", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "10", str(path)], check=True)


def words(name, text, start, end):
    return {
        "id": name,
        "type": "text",
        "text": text,
        "start": start,
        "end": end,
        "x": 960,
        "y": 900,
        "in": {
            "kind": "rise",
            "seconds": 0.4,
        },
        "out": {
            "kind": "blur",
            "seconds": 0.4,
        },
    }


def clip(name, start, end, speed):
    return {
        "id": name,
        "type": "video",
        "src": f"media/{name}.mp4",
        "start": start,
        "end": end,
        "from": 0.31,
        "speed": speed,
        "x": 960,
        "y": 400,
        "style": {
            "width": 1280,
            "height": 720,
        },
        "keys": {
            "scale": [
                {"t": 0, "v": 0.8},
                {"t": 5, "v": 1.1},
            ],
        },
    }


@pytest.fixture
def desk(tmp_path):
    settings = load() | {
        "studio": str(tmp_path / "studio"),
    }
    studio = Studio(settings["studio"])
    studio.start("clip", "Clip", "wide")
    path = studio.folder("clip") / "script" / "film.json"
    media = path.parent / "media"
    media.mkdir(exist_ok=True)
    make_clip(settings, media / "one.mp4", "testsrc2")
    make_clip(settings, media / "two.mp4", "testsrc2")
    film = {
        "shape": "wide",
        "duration": 7,
        "fps": FPS,
        "background": "#ffffff",
        "scenes": [
            {"name": "One", "start": 0},
            {"name": "Two", "start": 2.5},
            {"name": "Three", "start": 5},
        ],
        "layers": [
            words("first", "The first words", 0, 2.5),
            words("second", "The second words", 2.5, 5),
            words("third", "The third words", 5, 7),
            clip("one", 0, 5, 1.5),
            clip("two", 5, 7, 1),
            {
                "id": "mark",
                "type": "shape",
                "start": 0,
                "end": 7,
                "x": 1850,
                "y": 60,
                "style": {
                    "width": 60,
                    "height": 60,
                },
            },
        ],
    }
    path.write_text(json.dumps(film))
    return settings, studio, path, film


def closeness(settings, studio, one, other):
    """How near each frame of one version is to the same frame of another, in decibels; other frames of the same clip give under 30."""
    videos = [str(studio.version_folder("clip", number) / "video.mp4") for number in (one, other)]
    told = subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-i", videos[0], "-i", videos[1], "-lavfi", "[0:v][1:v]psnr=stats_file=-", "-f", "null", "-"], check=True, capture_output=True, text=True).stdout
    found = []
    for line in told.splitlines():
        found.append(float(line.split("psnr_y:")[1].split()[0]))
    return found


def times(settings, video):
    command = [engine.tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,duration", "-of", "csv=p=0", str(video)]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.split()


@pytest.mark.parametrize("speed, before", [(2, 0), (1.5, 15)])
def test_a_changed_caption_draws_its_scene_and_joins_unseen(desk, speed, before):
    """At speed 1.5 the clip cannot be entered at the scene's first frame, so the drawing starts a cell earlier."""
    settings, studio, path, film = desk
    film["layers"][3]["speed"] = speed
    path.write_text(json.dumps(film))
    first = engine.render(settings, studio, "clip", "First")
    assert first["drawn"] == [75, 75, 60]
    film["layers"][1]["text"] = "Other words"
    path.write_text(json.dumps(film))
    joined = engine.render(settings, studio, "clip", "Words")
    assert joined["drawn"] == [before, 75, 0]
    whole = engine.render(settings, studio, "clip", "Whole", whole=True)
    assert whole["drawn"] == [75, 75, 60]
    near = closeness(settings, studio, 2, 3)
    assert len(near) == joined["frames"] == whole["frames"] == 7 * FPS
    assert min(near) > 42
    videos = [studio.version_folder("clip", number) / "video.mp4" for number in (2, 3)]
    assert times(settings, videos[0]) == times(settings, videos[1])
    assert cells.headers(settings, videos[0]) == cells.headers(settings, videos[1])
    assert engine.render(settings, studio, "clip", "Same")["reused"] == 3
    film["layers"][1]["text"] = "The second words"
    path.write_text(json.dumps(film))
    assert engine.render(settings, studio, "clip", "Back")["reused"] == 1


def test_a_clip_with_the_same_name_and_other_content_is_drawn(desk):
    """The second render keeps cells of a version that was itself joined."""
    settings, studio, path, film = desk
    film["layers"][3]["speed"] = 2
    path.write_text(json.dumps(film))
    engine.render(settings, studio, "clip", "First")
    film["layers"][0]["text"] = "Other words"
    path.write_text(json.dumps(film))
    assert engine.render(settings, studio, "clip", "Words")["drawn"] == [75, 0, 0]
    make_clip(settings, path.parent / "media" / "two.mp4", "smptebars")
    assert engine.render(settings, studio, "clip", "Clip")["drawn"] == [0, 0, 60]
    engine.render(settings, studio, "clip", "Whole", whole=True)
    assert min(closeness(settings, studio, 3, 4)) > 42


@pytest.mark.parametrize("later, drawn", [(1, [105, 0, 0]), (0.51, [91, 75, 60])])
def test_a_scene_that_moved_by_whole_frames_is_kept(desk, later, drawn):
    settings, studio, path, film = desk
    film["layers"][3] = clip("one", 2.5, 5, 1.5)
    path.write_text(json.dumps(film))
    engine.render(settings, studio, "clip", "First")
    film["duration"] += later
    film["layers"][0]["end"] += later
    film["layers"][5]["end"] += later
    for layer in film["layers"][1:5]:
        layer["start"] += later
        layer["end"] += later
    for scene in film["scenes"][1:]:
        scene["start"] += later
    path.write_text(json.dumps(film))
    assert engine.render(settings, studio, "clip", "Later")["drawn"] == drawn
    engine.render(settings, studio, "clip", "Whole", whole=True)
    near = closeness(settings, studio, 2, 3)
    assert len(near) == films.frame_at(film, film["duration"]) and min(near) > 42


def test_a_joined_picture_too_busy_to_play_is_drawn_whole(desk, monkeypatch):
    settings, studio, path, film = desk
    engine.render(settings, studio, "clip", "First")
    film["layers"][2]["text"] = "Other words"
    path.write_text(json.dumps(film))
    busy = [engine.MOST_MEGABITS + 1, 1]
    monkeypatch.setattr(engine, "busiest_second", lambda settings, video: busy.pop(0))
    version = engine.render(settings, studio, "clip", "Busy")
    assert version["drawn"] == [75, 75, 60] and "megabits" in version["whole"]


def test_a_layer_that_may_reach_others_keeps_nothing(desk):
    settings, studio, path, film = desk
    calm = {
        "id": "calm",
        "type": "html",
        "start": 0,
        "end": 1,
        "html": "<b id=\"a\"></b>",
        "css": "b { color: red; }",
        "motion": "const b = root.querySelector('b'); return (t) => { b.textContent = t; };",
    }
    reaching = [
        {"html": "<style>b { color: blue; }</style>"},
        {"css": "b { animation: turn 1s; }"},
        {"motion": "gsap.set('b', { x: 1 });"},
    ]
    film["layers"].append(calm)
    script = path.parent
    assert cells.why_whole(films.check(film), script) == ""
    for change in reaching:
        film["layers"][-1] = calm | change
        assert "calm" in cells.why_whole(films.check(film), script)
    film["layers"][-1] = calm
    film["layers"].append(calm | {"id": "twin"})
    assert "twin" in cells.why_whole(films.check(film), script)


def test_a_clip_at_another_speed_is_entered_where_its_frames_fall(desk):
    film = films.check(desk[3])
    assert cells.can_begin(film, 60) and not cells.can_begin(film, 61)
    kept = {
        "first": 0,
        "frames": 61,
    }
    assert cells.plan(film, [kept], 210) == ([], [[0, 210]])
    assert cells.plan(film, [kept | {"frames": 60}], 210)[1] == [[60, 210]]
