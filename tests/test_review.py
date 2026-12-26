"""Faults put into a clip by hand are found where they are, and a clean clip has none."""
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from narro.config import load
from narro.render import tool
from narro.review import find_faults, review, watch
from tests.test_study import write_clip

SIZE = (640, 360)


def picture(left, ground="white"):
    page = Image.new("RGB", SIZE, ground)
    pen = ImageDraw.Draw(page)
    pen.text((20, 20), "A title that stands still", fill="black", font_size=28)
    pen.rectangle((left, 160, left + 90, 250), fill="#c02020")
    pen.ellipse((left + 20, 180, left + 60, 220), fill="#2040c0")
    return page


@pytest.mark.parametrize("crf", [16, 26])
def test_faults_are_found_where_they_are(tmp_path, crf):
    settings = load()
    clean = []
    for frame in range(240):
        clean.append(picture(20 + frame * 2))
    assert review(settings, write_clip(settings, tmp_path / "clean.mp4", clean, 60, crf=crf), tmp_path / "clean")["faults"] == []

    broken = list(clean)
    for frame in range(41, 45):
        broken[frame] = clean[40]
    broken[90] = picture(20 + 90 * 2 + 60)
    for frame in range(130, 170):
        broken[frame] = picture(20 + frame * 2 - 200)
    for frame in range(200, 240):
        broken[frame] = Image.new("RGB", SIZE, "white")
    found = review(settings, write_clip(settings, tmp_path / "broken.mp4", broken, 60, crf=crf), tmp_path / "broken")
    seen = {}
    for fault in found["faults"]:
        seen.setdefault(fault["kind"], []).append(fault["frame"])
    assert seen["repeats"] == [41]
    assert seen["odd frame"] == [90]
    assert seen["empty"] == [200]
    jumps = []
    for fault in find_faults(*watch(settings, tmp_path / "broken.mp4", 640 / 360), [], 60):
        if fault["kind"] == "jump":
            jumps.append(fault["frame"])
    assert {130, 170} <= set(jumps)
    assert Image.open(found["sheet"]).width > 300
