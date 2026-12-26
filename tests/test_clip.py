"""Clips made from numbered pictures: the bar in each picture stands where its number says, so the clip itself tells the speed."""
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from narro import render as engine
from narro.clip import plan, steady
from narro.store import Refused

WIDE, HIGH = 640, 120
FPS = 60


def draw_bar(path, place, back=(0, 0, 0)):
    picture = np.full((HIGH, WIDE, 3), back, np.uint8)
    edges = np.arange(WIDE)
    middle = 40 + place * 560
    picture[:, :, 1] = np.maximum(picture[:, :, 1], (255 * np.clip(10.5 - np.abs(edges - middle), 0, 1)).astype(np.uint8))
    Image.fromarray(picture).save(path, compress_level=1)


def uneven(count):
    """Pictures close together in the middle of the way and far apart at its ends, as points saved along a path often are."""
    share = np.linspace(-1, 1, count)
    return 0.5 + 0.5 * (0.15 * share + 0.85 * share ** 3)


def movement(folder, count, back=(0, 0, 0)):
    folder.mkdir()
    places = uneven(count)
    for index, place in enumerate(places):
        draw_bar(folder / f"p{index}.png", place, back)
    numbers = folder.with_suffix(".json")
    numbers.write_text(json.dumps((places * 3 - 1).tolist()))
    return numbers


def frames_of(settings, clip, wide=WIDE, high=HIGH):
    raw = subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-i", str(clip), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, high, wide, 3).astype(float)


def bars(frames):
    """Where the bar is in each frame, from 0 to 1."""
    light = frames[:, HIGH // 2, :, 1].clip(60) - 60
    return ((light * np.arange(WIDE)).sum(1) / light.sum(1) - 40) / 560


def test_the_movement_has_a_steady_speed(desk, tmp_path):
    settings, _, _, narro, _ = desk
    narro("new", "film", "--title", "Film")
    numbers = movement(tmp_path / "way", 900)
    once = narro("clip", "film", str(tmp_path / "way"), "--fps", "60", "--name", "once").strip()
    before = np.diff(bars(frames_of(settings, once)))
    assert before.max() > 5 * before[430:470].mean()
    said = narro("clip", "film", str(tmp_path / "way"), "--fps", "60", "--name", "way", "--along", str(numbers), "--seconds", "2", "--soft", "0.3")
    places = bars(frames_of(settings, said.splitlines()[0]))
    assert len(places) == 120 and abs(places[0]) < 0.002 and abs(places[-1] - 1) < 0.002
    steps = np.diff(places)
    middle = steps[18:-18]
    widest = np.diff(uneven(900)).max()
    assert np.abs(middle - middle.mean()).max() <= widest + 0.0003
    assert steps[0] < 0.1 * middle.mean() and steps[-1] < 0.1 * middle.mean()
    assert steps.min() > -0.0005
    for index in range(17):
        assert steps[index] < steps[index + 1] + 2 * widest and steps[-1 - index] < steps[-2 - index] + 2 * widest


def test_with_many_pictures_every_step_is_the_same():
    along = uneven(60000)
    steps = np.diff(along[steady(along, 120, 18)])
    assert np.abs(steps[18:-18] / steps[18:-18].mean() - 1).max() < 0.01
    assert (np.diff(steps[:19]) > 0).all() and (np.diff(steps[-19:]) < 0).all()


def test_the_picked_numbers_grow_by_one_step(tmp_path):
    numbers = movement(tmp_path / "way", 900)
    frames, says = plan([tmp_path / "way"], FPS, [numbers], seconds=2, soft=0.3)
    along = json.loads(numbers.read_text())
    picked = []
    for picture, before, _ in frames:
        assert before is None
        picked.append(along[int(picture.stem[1:])])
    steps = np.diff(picked)[18:-18]
    nearest = np.diff(along).max()
    assert np.abs(steps - steps.mean()).max() <= nearest
    assert "are uneven at full speed" in says[0] and "repeat" not in says[0] and "--seconds" not in says[0]


def test_pictures_that_divide_evenly_give_one_step_and_others_are_told_how(tmp_path):
    """661 pictures over 361 frames with half a second at each end are exactly 2 a frame."""
    folder = tmp_path / "way"
    folder.mkdir()
    for index in range(661):
        (folder / f"p{index}.png").touch()

    def picked(seconds):
        frames, says = plan([folder], FPS, seconds=seconds, soft=0.5)
        numbers = []
        for picture, _, _ in frames:
            numbers.append(int(picture.stem[1:]))
        return np.diff(numbers), says

    steps, [says] = picked(5)
    assert set(steps[30:-30]) == {2, 3} and "from 2 to 3 a frame" in says
    advised = float(re.search(r"--seconds (\d+\.\d+)", says)[1])
    steps, says = picked(advised)
    assert len(steps) == 360 and set(steps[30:-30]) == {2} and says == []


@pytest.mark.parametrize("each", [1, 2, 3])
@pytest.mark.parametrize("soft", [0, 7, 24])
def test_a_tie_between_two_pictures_always_falls_the_same_way(each, soft):
    along = np.arange((120 - soft) * each + 1) * 0.1 - 3
    steps = np.diff(steady(along, 121, soft))
    assert set(steps[soft:120 - soft]) == {each}


def test_too_few_pictures_are_said_with_where_to_draw_more(tmp_path):
    numbers = movement(tmp_path / "way", 30)
    _, [says] = plan([tmp_path / "way"], FPS, [numbers], seconds=2)
    assert "frames repeat a picture" in says and ("between p0.png and p1.png" in says or "between p28.png and p29.png" in says)


def test_folders_are_joined_with_a_rest_a_hold_and_a_fade(desk, tmp_path):
    settings, _, _, narro, _ = desk
    narro("new", "film", "--title", "Film")
    first = movement(tmp_path / "first", 60)
    movement(tmp_path / "second", 60, back=(200, 0, 0))
    clip = narro("clip", "film", str(tmp_path / "first"), str(tmp_path / "second"), "--fps", "60", "--name", "both", "--along", str(first), "--rest", "0.5", "--hold", "0.25", "--fade", "0.2").splitlines()[0]
    frames = frames_of(settings, clip)
    assert len(frames) == 2 * (30 + 60 + 15)
    places = bars(frames[:105])
    assert np.abs(places[:30]).max() < 0.002 and np.abs(places[-15:] - 1).max() < 0.002
    red = frames[105:135, 5, 5, 0]
    assert np.abs(red[:12] - 200 * np.arange(1, 13) / 12).max() < 6 and np.abs(red[12:] - 200).max() < 4
    assert frames[104, 5, 5, 0] < 4


def test_a_part_is_kept_and_turned(desk, tmp_path):
    settings, _, _, narro, _ = desk
    narro("new", "film", "--title", "Film")
    folder = tmp_path / "way"
    folder.mkdir()
    picture = np.zeros((HIGH, WIDE, 3), np.uint8)
    picture[:, 500:540] = 255
    for index in range(3):
        Image.fromarray(picture).save(folder / f"{index}.png")
    for crop, turn, wide, high, rows in (("200x100+400+10", "left", 100, 200, (60, 100)), ("200x100+400+10", "right", 100, 200, (100, 140)), ("400x100", None, 400, 100, None)):
        words = ["clip", "film", str(folder), "--fps", "60", "--name", "part", "--crop", crop]
        if turn:
            words += ["--turn", turn]
        frame = frames_of(settings, narro(*words).strip(), wide, high)[0, :, :, 0]
        if rows:
            assert (np.flatnonzero(frame.mean(1) > 128) == np.arange(*rows)).all()
        else:
            assert (np.flatnonzero(frame.mean(0) > 128) == np.arange(380, 400)).all()


@pytest.mark.parametrize("words, pace, says", [
    ("0 1 2", {}, "has 3 numbers for the 4 pictures"),
    ("0 1 0.5 2", {}, "goes back at p2.png, from 1 to 0.5"),
    ("0, 1, x, 2", {}, "holds \"x\", which is not a number"),
    ("1 1 1 1", {}, "does not grow"),
    ("0 1 2 3", {"seconds": 0}, "needs two pictures and two frames"),
])
def test_numbers_that_do_not_fit_are_refused(tmp_path, words, pace, says):
    folder = tmp_path / "way"
    folder.mkdir()
    for index in range(4):
        draw_bar(folder / f"p{index}.png", 0)
    numbers = tmp_path / "way.txt"
    numbers.write_text(words)
    with pytest.raises(Refused) as refused:
        plan([folder], FPS, [numbers], **pace)
    assert says in str(refused.value)


def test_a_fade_longer_than_the_rest_is_refused(tmp_path):
    for name in ("a", "b"):
        movement(tmp_path / name, 3)
    with pytest.raises(Refused, match="--rest is at least as long as --fade"):
        plan([tmp_path / "a", tmp_path / "b"], FPS, fade=0.3)
