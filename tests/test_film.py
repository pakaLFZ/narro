"""The film's files and renders: what is refused, what is made again, and what a killed render leaves."""
import json
import subprocess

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
