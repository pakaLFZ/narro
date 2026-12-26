"""The film's files and renders: what is refused, what is made again, and what a killed render leaves."""
import json
import subprocess
from pathlib import Path


import pytest

from narro import film as films
from narro import render as engine
from narro import sound
from narro.config import load
from narro.store import Refused, Studio


@pytest.fixture
def home(tmp_path):
    settings = load() | {"studio": str(tmp_path / "studio")}
    studio = Studio(settings["studio"])
    studio.start("clip", "Clip", "vertical")
    path = studio.folder("clip") / "script" / "film.json"
    film = json.loads(path.read_text())
    path.write_text(json.dumps(film | {"duration": 0.5, "scenes": []}))
    return settings, studio, path


def test_a_mistake_is_refused_in_words(home):
    settings, studio, path = home
    film = json.loads(path.read_text())
    path.write_text(json.dumps(film | {"scenes": None}))
    with pytest.raises(Refused, match="scenes"):
        studio.film("clip")
    assert studio.list()[0]["film"] is None
    with pytest.raises(Refused, match="hits"):
        sound.resolve({"style": "calm", "hits": None}, 5, [])


def test_only_the_sound_is_made_again(home, monkeypatch):
    settings, studio, path = home
    first = engine.render(settings, studio, "clip", "First")
    studio.set_music("clip", {"style": "calm"})

    def refuse(*_):
        raise AssertionError("the picture was rendered again")

    monkeypatch.setattr(engine, "run_engine", refuse)
    second = engine.render(settings, studio, "clip", "Music")
    assert second["reused"] == first["v"]
    assert engine.media_facts(settings, studio.version_folder("clip", 2) / "video.mp4")["sound"]
    film = json.loads(path.read_text())
    film["background"] = "#ff0000"
    path.write_text(json.dumps(film))
    with pytest.raises(AssertionError):
        engine.render(settings, studio, "clip", "Red")
    assert not studio.version_folder("clip", 3).exists()


def test_a_killed_render_does_not_block_the_next(home, monkeypatch):
    settings, studio, path = home
    gone = subprocess.Popen(["true"])
    gone.wait()
    left = studio.version_folder("clip", 1)
    left.mkdir(parents=True)
    (left / "render.pid").write_text(str(gone.pid))
    assert engine.render(settings, studio, "clip", "After it")["v"] == 1
    assert not (left / "render.pid").exists()


def test_music_kept_with_the_media_is_rendered(home):
    settings, studio, path = home
    track = path.parent / "media" / "song.wav"
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "sine=440:d=2", str(track)], check=True)
    studio.set_music("clip", {"file": "media/song.wav"})
    engine.render(settings, studio, "clip", "Song")
    assert engine.media_facts(settings, studio.version_folder("clip", 1) / "video.mp4")["sound"]


def test_every_template_that_comes_with_narro_is_a_film(home):
    settings, studio, path = home
    from narro import library
    names = []
    for template in library.templates(studio):
        names.append(template["name"])
        script = library.start_from(studio, f"try-{template['name']}", "Try", template["name"]).parent
        film = studio.film(f"try-{template['name']}")
        engine.used_media(film, script)
        sound.resolve(sound.read_score(script), film["duration"], films.scenes_of(film))
        for layer in film["layers"]:
            if layer["type"] == "screen":
                style = layer["style"]
                assert style["height"] == films.screen_height(style["frame"], style["width"], layer["ratio"])
    assert names == ["cursor-builds", "demo-phone", "demo-vertical", "demo-wide"]


def test_a_recording_fills_the_screen_of_a_template(home):
    settings, studio, path = home
    from narro import library
    script = library.start_from(studio, "demo", "Demo", "demo-vertical").parent
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x400:r=30:d=11", "-pix_fmt", "yuv420p", str(script / "media" / "take.mp4")], check=True)
    made = {
        "src": "media/take.mp4",
        "duration": 11,
        "width": 640,
        "height": 400,
        "path": [[0, 0.5, 0.9], [2, 0.2, 0.2, 1]],
        "clicks": [{"t": 2.3, "until": 2.4, "x": 0.2, "y": 0.2}],
        "zooms": [{"start": 1.5, "end": 4, "x": 0.3, "y": 0.3, "scale": 1.8}],
        "moments": [{"t": 0, "say": "First"}, {"t": 5, "say": "Second"}],
    }
    before = studio.film("demo")
    studio.fill_screen("demo", made, "screen", 0, True)
    after = studio.film("demo")
    layers = {layer["id"]: layer for layer in after["layers"]}
    assert after["duration"] == before["duration"] + 3
    assert (layers["screen"]["start"], layers["screen"]["end"]) == (2.5, 13.5)
    assert layers["close"]["start"] == 13.5 and after["scenes"][-1]["start"] == 13.5
    assert [line["text"] for line in layers["steps"]["lines"]] == ["First", "Second"]
    assert layers["screen"]["style"]["frame"] == "window"


def test_a_busy_picture_is_written_within_the_rate(tmp_path):
    settings = load()
    ffmpeg = str(Path(settings["ffmpeg_bin"]) / "ffmpeg")
    busy, calm = tmp_path / "busy.mp4", tmp_path / "calm.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=1280x720:r=60:d=3,noise=alls=80:allf=t", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", str(busy)], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(calm)], check=True)
    before = calm.read_bytes()
    assert engine.busiest_second(settings, busy) > 2 * engine.MOST_MEGABITS
    engine.ease_rate(settings, busy)
    engine.ease_rate(settings, calm)
    assert engine.busiest_second(settings, busy) <= engine.MOST_MEGABITS
    assert engine.probe(settings, busy)["frames"] == 180
    assert calm.read_bytes() == before


def test_the_editor_gets_a_light_copy_of_a_heavy_clip(tmp_path):
    settings = load()
    ffmpeg = str(Path(settings["ffmpeg_bin"]) / "ffmpeg")
    heavy, easy = tmp_path / "heavy.mp4", tmp_path / "easy.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=1920x1080:r=60:d=1,noise=alls=80:allf=t", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", str(heavy)], check=True)
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=60:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(easy)], check=True)
    before = heavy.read_bytes()
    light = engine.light_copy(settings, heavy, tmp_path / "room")
    assert light != heavy and heavy.read_bytes() == before
    assert engine.busiest_second(settings, light) <= engine.LIGHT_MEGABITS
    facts = engine.probe(settings, light)
    assert (facts["width"], facts["frames"], facts["fps"]) == (1280, 60, 60)
    assert engine.light_copy(settings, heavy, tmp_path / "room") == light
    assert engine.light_copy(settings, easy, tmp_path / "room") == easy
