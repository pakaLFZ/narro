"""Beats of made music whose tempo wanders, and of real piano music where the score says what is there."""
import json
import os
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from narro import beats
from narro import film as films
from narro.config import load
from narro.store import Refused
from narro.study import SOUND_RATE, hear


def wandering(seed, group, count=120, quickest=0.42, slowest=0.8):
    """A track of low, loud strong beats and high, soft weak ones, its tempo going up and down by nearly half; its beats, and which are strong."""
    dice = np.random.default_rng(seed)
    turn = 2 * np.pi * (1.7 * np.linspace(0, 1, count) + dice.random())
    periods = np.sqrt(quickest * slowest) * (slowest / quickest) ** (np.sin(turn) / 2) * (1 + dice.normal(0, 0.02, count))
    moments = 0.7 + np.cumsum(periods)
    samples = dice.normal(0, 0.003, int((moments[-1] + 1) * SOUND_RATE)).astype(np.float32)
    seconds = np.arange(int(0.2 * SOUND_RATE)) / SOUND_RATE
    for index, moment in enumerate(moments):
        hertz, loud = (440, 0.25) if index % group else (110, 0.5)
        at = int(moment * SOUND_RATE)
        samples[at : at + len(seconds)] += (loud * np.sin(2 * np.pi * hertz * seconds) * np.exp(-25 * seconds)).astype(np.float32)
    return samples, moments, np.arange(count) % group == 0


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("group", [2, 3, 4])
def test_every_beat_of_a_wandering_tempo_is_found(seed, group):
    samples, moments, strong = wandering(seed, group)
    found = beats.listen(samples)
    assert len(found) == len(moments)
    assert np.abs(np.array([moment for moment, _ in found]) - moments).max() < 0.05
    assert [is_strong for _, is_strong in found] == strong.tolist()


def test_what_has_no_beat_is_refused():
    with pytest.raises(Refused, match="too short or too quiet"):
        beats.listen(np.zeros(20 * SOUND_RATE, np.float32))


@pytest.mark.skipif(not os.environ.get("NARRO_PIANO"), reason="NARRO_PIANO names a recording of the slow movement of Beethoven's Pathetique that begins with its first bar")
def test_a_pianist_is_followed():
    """The theme comes back an octave higher at bar 9: its C5 sounds on a strong beat, eight bars of eight pulses after the first, give or take one."""
    _, samples = hear(load(), Path(os.environ["NARRO_PIANO"]))
    samples = samples[: 150 * SOUND_RATE]
    found = beats.listen(samples)
    loudest = 0
    for index, (moment, strong) in enumerate(found[1:100], 1):
        piece = samples[int(moment * SOUND_RATE) : int((moment + 0.35) * SOUND_RATE)]
        seconds = np.arange(len(piece)) / SOUND_RATE
        level = abs((piece * np.hanning(len(piece))) @ np.exp(-2j * np.pi * 523.25 * seconds))
        if level > 5 * loudest and index > 8:
            again, on_strong = index, strong
        loudest = max(loudest, level)
    assert abs(again - 64) <= 1 and on_strong
    gaps = np.diff([moment for moment, _ in found])
    assert gaps.max() > 1.4 * gaps.min() and np.abs(np.diff(gaps)).max() < 0.2


def write_track(path, samples):
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(SOUND_RATE)
        writer.writeframes((samples * 32767).astype("<i2").tobytes())


def test_the_command_lists_beats_and_distances(desk):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("beats", "clip")
    assert "clip has no music" in refused.value.stderr
    samples, moments, strong = wandering(1, 4)
    script = studio.folder("clip") / "script"
    (script / "music").mkdir()
    write_track(script / "music" / "track.wav", samples)
    (script / "music.json").write_text(json.dumps({"file": "music/track.wav", "start": 5}))
    said = narro("beats", "clip")
    heard = moments - 5
    nearest = min(heard[strong], key=lambda moment: abs(moment - 3))
    [line] = [line for line in said.splitlines() if line.endswith("scene Point 1")]
    start, _, distance, _, beat, *_ = line.split()
    assert float(start) == 3 and float(beat) == pytest.approx(nearest, abs=0.03) and float(distance) == pytest.approx(3 - nearest, abs=0.03)
    assert said.startswith(f"{np.count_nonzero((heard >= 0) & (heard <= 10))} beats")
    narro("music", "clip", "--style", "calm")
    assert "scene Point 1" in narro("beats", "clip")


BEATS = [(0.4, True), (1.4, False), (3.3, True), (4.4, False), (6.2, True), (7.3, False), (9.1, True), (11.0, True)]


def film_of(*layers, scenes=(("Open", 0), ("Middle", 3), ("Next", 6.5), ("Close", 10))):
    marks = []
    for name, start in scenes:
        marks.append({"name": name, "start": start})
    return films.check(dict(shape="wide", duration=13, fps=60, scenes=marks, layers=list(layers)))


def snapped(film, most=0.6, hits=(), holds=None):
    edits, hits, told, notes = beats.snap(film, list(hits), BEATS, most, holds or {})
    made = films.change(film, edits)
    places = {}
    for layer in made["layers"]:
        places[layer["id"]] = layer["start"], layer["end"]
    return made, places, [scene["start"] for scene in made["scenes"]], told, notes, hits


def test_scenes_start_on_strong_beats_and_what_is_inside_keeps_its_place():
    """The starts go from 3, 6.5 and 10 to 3.3, 6.2 and 10: the last one's beat is 0.9 s away."""
    film = film_of(
        dict(id="all", type="shape", start=3, end=6.5),
        dict(id="early", type="text", text="In", start=3.4, end=5),
        dict(id="next", type="text", text="In", start=7, end=10, keys={"x": [{"t": 0, "v": 1}, {"t": 1, "v": 9}]}),
        dict(id="lead", type="shape", start=6.4, end=9),
        dict(id="back", type="shape", start=0, end=13, keys={"x": [{"t": 1, "v": 1}, {"t": 8, "v": 9}]}),
        dict(id="run", type="video", src="media/run.mp4", start=0, end=6.5),
        dict(id="talk", type="audio", src="media/talk.wav", voice=True, start=3.2, end=5.8),
    )
    made, places, starts, told, notes, hits = snapped(film, hits=[{"at": 3, "sound": "pop"}, {"at": 8, "sound": "pop"}, {"at": 12, "sound": "pop"}])
    assert starts == [0, 3.3, 6.2, 10] and made["duration"] == 13
    assert places == {
        "all": (3.3, 6.2),
        "early": (3.7, 5.3),
        "next": (6.7, 10),
        "lead": (6.1, 8.7),
        "back": (0, 13),
        "run": (0, 6.2),
        "talk": (3.5, 6.1),
    }
    [next_layer] = [layer for layer in made["layers"] if layer["id"] == "next"]
    [back] = [layer for layer in made["layers"] if layer["id"] == "back"]
    assert [key["t"] for key in next_layer["keys"]["x"]] == [0, 1] and [key["t"] for key in back["keys"]["x"]] == [1, 7.7]
    assert [hit["at"] for hit in hits] == [3.3, 7.7, 12]
    assert told[3][4] == ["the nearest strong beat is more than 0.6 s away"] and notes == []


def test_a_clip_is_not_shown_longer_than_it_is():
    film = film_of(dict(id="run", type="video", src="media/run.mp4", start=0, end=3), dict(id="kept", type="shape", start=8, end=9, locked=True))
    _, places, starts, _, notes, _ = snapped(film, holds={"run": 3.1})
    assert starts[1] == 3.3 and places["run"] == (0, 3.1) and places["kept"] == (8, 9)
    assert notes == ["run has no more pictures: it ends 0.20 s before Open does", "kept is locked, so it stays at 8 s"]


def test_a_start_that_would_cost_something_does_not_move():
    voice = film_of(dict(id="talk", type="audio", src="media/talk.wav", voice=True, start=2, end=4))
    _, places, starts, told, _, _ = snapped(voice)
    assert starts[1] == 3 and places["talk"] == (2, 4) and "talk speaks across it" in told[1][4][0]
    flash = film_of(dict(id="flash", type="shape", start=6.3, end=6.5))
    made, places, starts, told, _, _ = snapped(flash)
    assert starts[2] == 6.8 and places["flash"] == (6.6, 6.8) and "flash begins and ends in the" in told[2][4][0]


def test_most_bounds_every_move():
    _, _, starts, _, _, _ = snapped(film_of(), most=0.2)
    assert starts == [0, 3, 6.5, 10]


def test_snapping_is_shown_first_and_written_when_told(desk):
    _, studio, _, narro, _ = desk
    narro("new", "clip", "--title", "Clip")
    script = studio.folder("clip") / "script"
    samples, moments, strong = wandering(1, 2)
    (script / "music").mkdir()
    write_track(script / "music" / "track.wav", samples)
    (script / "music.json").write_text(json.dumps({"file": "music/track.wav", "hits": [{"at": 3, "sound": "pop"}]}))
    before = studio.film("clip")
    assert "Nothing is changed yet" in narro("beats", "clip", "--snap")
    assert studio.film("clip") == before
    narro("beats", "clip", "--snap", "--write")
    after = studio.film("clip")
    for scene, old in zip(after["scenes"][1:], before["scenes"][1:]):
        assert np.abs(moments[strong] - scene["start"]).min() < 0.03 and 0 < abs(scene["start"] - old["start"]) <= 0.6
    assert json.loads((script / "music.json").read_text())["hits"][0]["at"] == after["scenes"][1]["start"]
    (script / "music.json").write_text(json.dumps({"style": "calm"}))
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("beats", "clip", "--snap")
    assert "composed to fit the scenes" in refused.value.stderr
