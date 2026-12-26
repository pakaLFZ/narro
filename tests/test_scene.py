"""A scene gets longer or shorter and everything after it moves along, by the editor's own rules."""
import json
import subprocess

import pytest
from playwright.sync_api import sync_playwright

from narro import film as films
from narro.retime import resize, retime
from narro.store import Refused

FPS = 60


def shape(name, start, end, **more):
    return dict(id=name, type="shape", start=start, end=end, **more)


def film_of(*layers):
    scenes = [
        {"name": "Open", "start": 0},
        {"name": "Middle", "start": 3},
        {"name": "Close", "start": 7.5},
    ]
    return films.check(dict(shape="wide", duration=10, fps=FPS, scenes=scenes, layers=list(layers)))


def everything():
    """A layer of each kind on each side of the moments below, and across them."""
    line = [
        {"start": 0, "end": 2, "text": "One"},
        {"start": 2, "end": 6, "text": "Two"},
        {"start": 6, "end": 6.4, "text": "Three"},
    ]
    keys = {
        "x": [{"t": 0, "v": 100}, {"t": 4, "v": 300, "ease": "out"}, {"t": 6.5, "v": 500}, {"t": 7, "v": 600}],
        "opacity": [{"t": 6, "v": 0.5}],
    }
    return film_of(
        shape("before", 0, 3),
        shape("until", 3, 7.5, out=dict(kind="fade", seconds=0.2)),
        shape("inside", 6.2, 7, keys=keys),
        shape("late", 6.6, 9),
        shape("after", 7.5, 10, keys=keys),
        shape("across", 0, 10, keys=keys),
        shape("fixed", 8, 9, locked=True),
        dict(id="words", type="captions", start=1, end=9, lines=line),
        dict(id="hand", type="cursor", start=2, end=9, clicks=[{"t": 1, "until": 1.2}, {"t": 4.5, "until": 6}]),
        dict(id="song-4", type="audio", src="media/song.wav", start=0, end=10, **{"from": 2, "speed": 2}),
        dict(id="talk", type="audio", src="media/talk.wav", start=3, end=7.5),
    )


HITS = [
    {"at": 1, "sound": "pop"},
    {"at": 7, "sound": "click"},
    {"at": 7.5, "sound": "whoosh", "level": -3},
]
MOMENTS = [(7.5, 1.25), (5, 2), (6.5, -1), (3, -4.5), (6, -0.7), (0, 1)]


def layer_in(film, name):
    [layer] = [layer for layer in film["layers"] if layer["id"] == name]
    return layer


def test_a_longer_scene_moves_what_follows():
    film = everything()
    edits, hits, met = resize(film, HITS, "Middle", 6)
    longer = films.change(film, edits)
    assert longer["duration"] == 11.5
    assert [(scene["start"], scene["duration"]) for scene in films.scenes_of(longer)] == [(0, 3), (3, 6), (9, 2.5)]
    for name, start, end in (("before", 0, 3), ("until", 3, 9), ("inside", 6.2, 7), ("after", 9, 11.5), ("across", 0, 11.5), ("fixed", 8, 9), ("talk", 3, 7.5)):
        layer = layer_in(longer, name)
        assert (name, layer["start"], layer["end"]) == (name, start, end)
    assert layer_in(longer, "after")["keys"] == layer_in(film, "after")["keys"]
    assert layer_in(longer, "until")["out"] == {"kind": "fade", "seconds": 0.2}
    first, second = layer_in(longer, "song-4"), layer_in(longer, "song")
    assert (first["end"], second["start"], second["end"], second["from"]) == (7.5, 9, 11.5, 17)
    assert [hit["at"] for hit in hits] == [1, 7, 9]
    assert met == dict(stretched=["hand", "words", "across", "late"], cut=["song-4"], removed=[], locked=["fixed"], longer=["until"])


def test_a_shorter_scene_loses_its_end():
    film = everything()
    edits, hits, met = resize(film, HITS, "Middle", 3)
    shorter = films.change(film, edits)
    assert shorter["duration"] == 8.5
    assert [(scene["start"], scene["duration"]) for scene in films.scenes_of(shorter)] == [(0, 3), (3, 3), (6, 2.5)]
    assert met["removed"] == ["inside"]
    assert (layer_in(shorter, "until")["end"], layer_in(shorter, "after")["start"]) == (6, 6)
    assert [hit["at"] for hit in hits] == [1, 6]


def test_longer_and_back_is_the_film_as_it_was():
    film = film_of(shape("until", 3, 7.5), shape("after", 7.5, 10), shape("across", 1, 9, keys={"x": [{"t": 0, "v": 1}, {"t": 8, "v": 2}]}))
    longer = films.change(film, resize(film, [], "Middle", 7)[0])
    assert longer != film
    assert films.change(longer, resize(longer, [], "Middle", 4.5)[0]) == film


def test_the_last_scene_and_whole_frames():
    film = film_of(shape("until", 7.5, 10))
    longer = films.change(film, resize(film, [], "Close", 3.004)[0])
    assert longer["duration"] == 10.5 and layer_in(longer, "until")["end"] == 10.5


@pytest.mark.parametrize("name, length, says", [
    ("Hop", 3, "No scenes are named \"Hop\". The scenes are Open, Middle, Close"),
    ("Middle", 0, "A scene lasts at least"),
    ("Middle", 700, "it lasts 0.5 to 600"),
])
def test_what_cannot_be_is_refused(name, length, says):
    with pytest.raises(Refused) as refused:
        resize(everything(), [], name, length)
    assert says in str(refused.value)


def test_the_command_changes_film_and_music(desk):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    narro("music", "clip", "--style", "calm")
    path = studio.folder("clip") / "script" / "music.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"hits": [{"at": 5.5, "sound": "whoosh"}]}))
    said = narro("scene", "clip", "Point 1", "--length", "4")
    assert "  3.00 s  Point 1, 4 s" in said and "  7.00 s  Point 2, 2.5 s" in said and "shown until the scene's new end: point-1" in said
    assert studio.film("clip")["duration"] == 11.5
    assert json.loads(path.read_text())["hits"] == [{"at": 7, "sound": "whoosh"}]
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("scene", "clip", "Point 9", "--length", "4")
    assert "The scenes are Hook, Point 1" in refused.value.stderr


def test_the_editor_does_the_same(desk):
    """retime() here and in web/edit.js, on one film and the same moments."""
    settings, studio, url, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    film = everything()
    media = studio.folder("clip") / "script" / "media"
    media.mkdir(exist_ok=True)
    for name in ("song", "talk"):
        subprocess.run([f"{settings['ffmpeg_bin']}/ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=24", str(media / f"{name}.wav")], check=True)
    score = {"style": "calm", "hits": HITS}
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for at, by in MOMENTS:
            (media.parent / "film.json").write_text(json.dumps(film))
            (media.parent / "music.json").write_text(json.dumps(score))
            page.goto(f"{url}v/clip")
            page.wait_for_selector(".track[data-id='across']")
            page.wait_for_function("window.idle?.() ?? true")
            module = page.evaluate("performance.getEntriesByType('resource').map((each) => each.name).find((name) => /edit\\.js/.test(name))")
            page.evaluate("async ([module, at, by]) => (await import(module)).retime(at, by)", [module, at, by])
            page.wait_for_timeout(300)
            page.wait_for_function("window.idle?.() ?? true")
            edits, hits, _ = retime(film, HITS, at, by)
            assert studio.film("clip") == films.change(film, edits), (at, by)
            assert json.loads((media.parent / "music.json").read_text())["hits"] == hits, (at, by)
        browser.close()
