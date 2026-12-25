"""Clips made here with known cuts, tempo and changes, and what study says of them."""
import json
import os
import subprocess

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from narro import music, sound, study
from narro.config import load
from narro.render import tool
from narro.store import Refused
from narro.synth import perform

SIZE = (360, 640)


@pytest.fixture(scope="module")
def settings():
    return load()


def ffmpeg(settings, *words, data=None):
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", *map(str, words)], input=data, check=True)


def write_clip(settings, target, pictures, fps=30, heard=None, crf=20):
    """An ordinary H.264 file, with B-frames, from pictures of one size."""
    raw = target.with_suffix(".raw")
    with open(raw, "wb") as file:
        for picture in pictures:
            file.write(np.asarray(picture, np.uint8).tobytes())
    words = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{pictures[0].width}x{pictures[0].height}", "-r", fps, "-i", raw]
    if heard is not None:
        track = target.with_suffix(".wav")
        track.write_bytes(sound.wav(heard))
        words += ["-i", track, "-c:a", "aac"]
    ffmpeg(settings, *words, "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p", target)
    raw.unlink()
    return target


def text(words, ink="white", paper="#101010", size=SIZE):
    picture = Image.new("RGB", size, paper)
    ImageDraw.Draw(picture).text((size[0] / 2, size[1] / 2), words, fill=ink, font=ImageFont.load_default(44), anchor="mm")
    return picture


def cut_frames(found):
    frames = []
    for cut in found["cuts"]:
        frames.append(cut["frame"])
    return frames


def moving_scenes(settings, target, sources, seconds, fps):
    """Moving test pictures joined by hard cuts."""
    words, labels = [], ""
    for index, (source, length) in enumerate(zip(sources, seconds)):
        words += ["-f", "lavfi", "-t", length, "-i", f"{source}=s=360x640:r={fps}"]
        labels += f"[{index}:v]"
    ffmpeg(settings, *words, "-filter_complex", f"{labels}concat=n={len(sources)}:v=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", target)
    return target


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_hard_cuts_are_found_to_the_frame(settings, tmp_path, fps):
    clip = moving_scenes(settings, tmp_path / "cuts.mp4", ["testsrc2", "mandelbrot", "smptebars", "testsrc2"], [1.5, 1, 0.5, 2], fps)
    found = study.study(settings, clip, tmp_path / "room")
    assert cut_frames(found) == [round(1.5 * fps), round(2.5 * fps), 3 * fps]
    assert found["pace"] == {
        "shots": 4,
        "median_shot": 1.25,
        "shortest_shot": 0.5,
        "first_cut": 1.5,
        "cuts_per_10s": 6,
    }
    assert found["picture"]["frames"] == 5 * fps and found["picture"]["shape"] == "9:16"


def test_text_to_text_is_a_cut(settings, tmp_path):
    pictures = [text("Three things")] * 40 + [text("I wish I knew")] * 23 + [text("before today")] * 30
    found = study.study(settings, write_clip(settings, tmp_path / "text.mp4", pictures), tmp_path / "room")
    assert cut_frames(found) == [40, 63]
    assert found["shots"][1]["still_share"] > 0.9
    assert found["palette"][0]["share"] > 0.9
    for channel in bytes.fromhex(found["palette"][0]["hex"][1:]):
        assert abs(channel - 0x10) <= 2


def test_hundreds_of_shots(settings, tmp_path):
    pictures, expected = [], []
    for index in range(260):
        if pictures:
            expected.append(len(pictures))
        pictures += [text(["Start here", "Look again", "Now stop"][index % 3])] * (5 + index % 4)
    found = study.study(settings, write_clip(settings, tmp_path / "many.mp4", pictures), tmp_path / "room")
    assert cut_frames(found) == expected
    assert len(found["sheets"]) == 11


def test_a_fade_is_no_cut(settings, tmp_path):
    clip = tmp_path / "fade.mp4"
    ffmpeg(settings, "-f", "lavfi", "-t", 2, "-i", "testsrc2=s=360x640:r=30", "-f", "lavfi", "-t", 2, "-i", "smptebars=s=360x640:r=30", "-filter_complex", "[0][1]xfade=duration=0.4:offset=1.6,fade=in:0:10,fade=out:95:12", "-pix_fmt", "yuv420p", clip)
    assert study.study(settings, clip, tmp_path / "room")["cuts"] == []


@pytest.mark.parametrize("step", [6, 25, 60])
def test_a_moving_box_is_no_cut(settings, tmp_path, step):
    """It rests, sets off at once, turns at the edges and stops at once."""
    pictures = []
    for index in range(90):
        picture = Image.new("RGB", SIZE, "#203040")
        way = min(max(0, index - 20), 45) * step % 520
        x = way if way < 260 else 520 - way
        ImageDraw.Draw(picture).rectangle([x, 200, x + 100, 420], fill="#ffcc00")
        pictures.append(picture)
    found = study.study(settings, write_clip(settings, tmp_path / "box.mp4", pictures), tmp_path / "room")
    assert found["cuts"] == []
    assert found["shots"][0]["motion_percent"] > 0


def test_words_that_appear_are_no_cut(settings, tmp_path):
    pictures = [text("")] * 20 + [text("One")] * 20
    assert study.study(settings, write_clip(settings, tmp_path / "pop.mp4", pictures), tmp_path / "room")["cuts"] == []


@pytest.mark.parametrize("style", list(music.STYLES))
def test_tempo(settings, tmp_path, style):
    """A cut on every fourth beat; the picture is small so that the sound is what is tested."""
    score = music.check(music.plan(style, 30, [{"name": "All", "start": 0}]))
    period = 60 / score["bpm"]
    pictures = []
    for index in range(900):
        shade = "#204060" if int((index + 0.5) / 30 / period / 4) % 2 else "#e0b040"
        pictures.append(Image.new("RGB", (96, 160), shade))
    found = study.study(settings, write_clip(settings, tmp_path / "music.mp4", pictures, heard=perform(score, 30)), tmp_path / "room")
    tempo = found["sound"]["tempo"]
    assert tempo["bpm"] == pytest.approx(score["bpm"], rel=0.02)
    assert min(tempo["first_beat"], period - tempo["first_beat"]) < 0.03
    assert found["sound"]["cuts_on_beat"] == 1
    assert found["sound"]["cuts_on_beat_by_chance"] == pytest.approx(0.14 / period, abs=0.01)


def test_loudness_is_measured_as_the_mix_is(settings, tmp_path):
    heard = perform(music.check(music.plan("calm", 8, [{"name": "All", "start": 0}])), 8)
    clip = write_clip(settings, tmp_path / "loud.mp4", [text("One")] * 240, heard=heard)
    assert study.study(settings, clip, tmp_path / "room")["sound"]["lufs"] == pytest.approx(sound.loudness(heard), abs=0.3)


def test_noise_has_no_tempo(settings, tmp_path):
    heard = np.random.default_rng(1).normal(0, 0.1, (2, 10 * sound.RATE)).astype(np.float32)
    found = study.study(settings, write_clip(settings, tmp_path / "noise.mp4", [text("One")] * 300, heard=heard), tmp_path / "room")
    assert found["sound"]["heard"] and found["sound"]["tempo"] is None


def test_silence(settings, tmp_path):
    pictures = [text("One")] * 60
    without = study.study(settings, write_clip(settings, tmp_path / "without.mp4", pictures), tmp_path / "a")
    silent = study.study(settings, write_clip(settings, tmp_path / "silent.mp4", pictures, heard=np.zeros((2, 2 * sound.RATE), np.float32)), tmp_path / "b")
    assert not without["sound"]["track"] and silent["sound"]["track"]
    for found in (without, silent):
        assert not found["sound"]["heard"] and found["sound"]["lufs"] is None and found["sound"]["tempo"] is None
    assert "Sound: none" in study.tell_study(without)


def test_a_study_is_kept_until_the_file_changes(settings, tmp_path, monkeypatch):
    clip, room = write_clip(settings, tmp_path / "clip.mp4", [text("One")] * 30), tmp_path / "room"
    first = study.study(settings, clip, room)
    assert json.loads((room / "study.json").read_text()) == first
    counted = []
    measure = study.measure
    monkeypatch.setattr(study, "measure", lambda *words: counted.append(1) or measure(*words))
    assert study.study(settings, clip, room) == first and not counted
    os.utime(clip, (1, 1))
    study.study(settings, clip, room)
    assert len(counted) == 1
    monkeypatch.setattr(study, "VERSION", study.VERSION + 1)
    study.study(settings, clip, room)
    assert len(counted) == 2


def numbered(count):
    """Each frame's number is written on it as seven black or white bars."""
    pictures = []
    for index in range(count):
        picture = Image.new("RGB", (280, 480), "black")
        for bar in range(7):
            if index >> bar & 1:
                ImageDraw.Draw(picture).rectangle([bar * 40, 0, bar * 40 + 39, 479], fill="white")
        pictures.append(picture)
    return pictures


def shown_numbers(sheet, count):
    columns, (width, height) = study.arrange(count, 1, 280 / 480)
    picture = Image.open(sheet).convert("L")
    shown = []
    for index in range(count):
        x = (width + study.GAP) * (index % columns)
        y = (height + study.LABEL_HEIGHT) * (index // columns) + height // 2
        number = 0
        for bar in range(7):
            if picture.getpixel((x + round((bar + 0.5) * width / 7), y)) > 127:
                number += 1 << bar
        shown.append(number)
    return shown


def test_frames_are_the_ones_asked_for(settings, tmp_path):
    clip = write_clip(settings, tmp_path / "numbered.mp4", numbered(110))
    some = study.frames(settings, clip, 1, 1.5, tmp_path / "some.png")
    assert shown_numbers(some, 16) == list(range(30, 46))
    many = study.frames(settings, clip, 0, 10, tmp_path / "many.png")
    assert shown_numbers(many, 60) == np.linspace(0, 109, 60).round().astype(int).tolist()
    with pytest.raises(Refused, match="No frame lies between"):
        study.frames(settings, clip, 9, 10, tmp_path / "none.png")


def test_compare_finds_the_change(settings, tmp_path):
    before = [text("Three things")] * 50 + [text("I wish I knew")] * 50
    after = list(before)
    for index in range(37, 45):
        after[index] = before[index].copy()
        ImageDraw.Draw(after[index]).rectangle([30, 30, 70, 70], fill="#ff3030")
    one, other = write_clip(settings, tmp_path / "one.mp4", before), write_clip(settings, tmp_path / "other.mp4", after)
    found = study.compare(settings, one, other, tmp_path / "room")
    assert len(found["spans"]) == 1
    span = found["spans"][0]
    assert span["first_video_frames"] == span["second_video_frames"] == [37, 44]
    assert (span["start"], span["end"]) == (pytest.approx(37 / 30, abs=0.001), pytest.approx(45 / 30, abs=0.001))
    assert span["start"] <= span["at"] < span["end"]
    assert found["sheets"] == [str(tmp_path / "room" / "differences.jpg")]
    assert json.loads((tmp_path / "room" / "compare.json").read_text()) == found
    assert "differs in 1 span" in study.tell_compare(found)


def test_identical_files_do_not_differ(settings, tmp_path):
    clip = moving_scenes(settings, tmp_path / "clip.mp4", ["testsrc2", "mandelbrot"], [1, 1], 30)
    found = study.compare(settings, clip, clip, tmp_path / "room")
    assert found["spans"] == [] and found["sheets"] == [] and found["compared_seconds"] == 2


def test_the_same_film_at_another_size_and_rate_does_not_differ(settings, tmp_path):
    pictures = [text("Three things")] * 60 + [text("I wish I knew")] * 60
    one, other = write_clip(settings, tmp_path / "one.mp4", pictures, fps=60), tmp_path / "other.mp4"
    ffmpeg(settings, "-i", one, "-vf", "fps=30,scale=270:480", "-crf", 26, other)
    found = study.compare(settings, one, other, tmp_path / "room")
    assert found["spans"] == [] and found["same_length"]
    assert found["facts"]["fps"] == {
        "first": 60,
        "second": 30,
    }


@pytest.mark.parametrize("change", ["letter", "shade"])
def test_a_small_change_is_a_difference_and_a_poorer_copy_is_not(settings, tmp_path, change):
    """One digit of small text in a full-size picture, or a slightly lighter background."""
    kept, changed = Image.new("RGB", (1080, 1920), "#101010"), Image.new("RGB", (1080, 1920), "#101010" if change == "letter" else "#1a1a1a")
    ImageDraw.Draw(kept).text((540, 900), "Save 25% this week only", fill="white", font=ImageFont.load_default(40), anchor="mm")
    ImageDraw.Draw(changed).text((540, 900), "Save 35% this week only" if change == "letter" else "Save 25% this week only", fill="white", font=ImageFont.load_default(40), anchor="mm")
    one = write_clip(settings, tmp_path / "one.mp4", [kept] * 20)
    copy = write_clip(settings, tmp_path / "copy.mp4", [kept] * 20, crf=32)
    other = write_clip(settings, tmp_path / "other.mp4", [kept] * 8 + [changed] * 5 + [kept] * 7)
    assert study.compare(settings, one, copy, tmp_path / "a")["spans"] == []
    spans = study.compare(settings, one, other, tmp_path / "b")["spans"]
    assert len(spans) == 1 and spans[0]["first_video_frames"] == [8, 12]


def test_other_shapes_and_lengths_are_paired_by_shot(settings, tmp_path):
    tall = write_clip(settings, tmp_path / "tall.mp4", [text("One")] * 30 + [text("Another")] * 30)
    wide = write_clip(settings, tmp_path / "wide.mp4", [text("One", size=(640, 360))] * 45)
    longer = write_clip(settings, tmp_path / "longer.mp4", [text("One")] * 30 + [text("Another")] * 60)
    shapes = study.compare(settings, tall, wide, tmp_path / "shapes")
    assert not shapes["same_shape"] and shapes["spans"] is None and len(shapes["sheets"]) == 1
    assert "shapes differ" in study.tell_compare(shapes)
    lengths = study.compare(settings, tall, longer, tmp_path / "lengths")
    assert not lengths["same_length"] and lengths["spans"] == [] and lengths["compared_seconds"] == 2
    assert lengths["sheets"] == [str(tmp_path / "lengths" / "pairs-1.jpg")]


def test_what_is_not_a_video_is_refused(settings, tmp_path):
    picture = tmp_path / "picture.png"
    text("One").save(picture)
    with pytest.raises(Refused, match="single picture"):
        study.study(settings, picture, tmp_path / "room")
    with pytest.raises(Refused, match="Check the path"):
        study.study(settings, tmp_path / "missing.mp4", tmp_path / "room")
    with pytest.raises(Refused, match="not a picture, video or sound"):
        words = tmp_path / "words.mp4"
        words.write_text("no video")
        study.study(settings, words, tmp_path / "room")
