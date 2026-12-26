"""What the editor plays for a clip: the clip at once, and a light copy once one has been made."""
import json
import subprocess
import time
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

from narro import clips
from narro import render as engine
from narro.config import load


def draw(settings, path, source, *encoder):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", source, *encoder, str(path)], check=True)
    return path


def noise(settings, path, seconds):
    return draw(settings, path, f"color=gray:s=1920x1080:r=60:d={seconds},noise=alls=80:allf=t", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p")


def key_frames(settings, video):
    command = [engine.tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey", "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(video)]
    return len(subprocess.run(command, check=True, capture_output=True, text=True).stdout.split())


def fetch(address, first=0, last=1):
    with urllib.request.urlopen(urllib.request.Request(address, headers={"Range": f"bytes={first}-{last}"})) as answer:
        return answer.read(), int(answer.headers["Content-Range"].split("/")[1])


@pytest.mark.parametrize("missing", [False, True])
def test_a_light_copy_is_small_and_quick_to_seek(tmp_path, monkeypatch, missing):
    settings = load()
    if missing:
        monkeypatch.setattr(clips, "HARDWARE", ["-c:v", "no_such_encoder"])
    media = tmp_path / "clip" / "script" / "media"
    heavy, tall = noise(settings, media / "heavy.mp4", 1), draw(settings, media / "tall.mp4", "testsrc2=s=1080x1920:r=30:d=1", "-pix_fmt", "yuv420p")
    before = heavy.read_bytes()
    for clip in (heavy, tall):
        clips.make_copy(settings, clip)
    light = clips.copy_of(heavy)
    facts = engine.probe(settings, light)
    assert heavy.read_bytes() == before
    assert (facts["width"], facts["height"], facts["frames"], facts["fps"]) == (1280, 720, 60, 60)
    # Noise is the hardest picture there is, and the hardware encoder keeps to its limit only roughly.
    assert engine.busiest_second(settings, light) <= clips.MOST_MEGABITS * 2.5 < engine.busiest_second(settings, heavy) / 4
    assert key_frames(settings, light) >= 4
    facts = engine.probe(settings, clips.copy_of(tall))
    assert (facts["width"], facts["height"], facts["frames"]) == (720, 1280, 30)


def test_only_the_copies_of_the_same_clip_are_replaced(tmp_path):
    settings = load()
    media = tmp_path / "clip" / "script" / "media"
    one, two = media / "take.mp4", media / "take-2.mp4"
    for clip in (one, two):
        draw(settings, clip, "testsrc2=s=320x200:r=30:d=0.5", "-pix_fmt", "yuv420p")
        clips.make_copy(settings, clip)
    old = clips.copy_of(one)
    draw(settings, one, "testsrc2=s=320x200:r=30:d=0.7", "-pix_fmt", "yuv420p")
    clips.make_copy(settings, one)
    assert not old.exists() and clips.copy_of(one).exists() and clips.copy_of(two).exists()


def test_a_clip_that_is_clear_in_places_has_no_copy(tmp_path):
    settings = load()
    clear = draw(settings, tmp_path / "clip" / "script" / "media" / "clear.mov", "color=red@0.5:s=320x200:r=30:d=0.2,format=yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444")
    clips.make_copy(settings, clear)
    assert not clips.copy_of(clear).exists()


def test_clips_are_answered_at_once_and_an_address_never_changes_its_file(desk):
    settings, studio, url, narro, wait = desk
    studio.start("clip", "Clip", "vertical")
    media = studio.folder("clip") / "script" / "media"
    heavy, easy = noise(settings, media / "heavy.mp4", 6), draw(settings, media / "easy.mp4", "testsrc2=s=640x360:r=30:d=1", "-pix_fmt", "yuv420p")
    opened = urllib.request.urlopen(f"{url}stage/clip/").url
    slowest = 0
    making = True
    until = time.time() + 60
    while making and time.time() < until:
        for clip in (heavy, easy):
            began = time.time()
            assert fetch(f"{opened}media/{clip.name}")[1] == clip.stat().st_size
            slowest = max(slowest, time.time() - began)
        news = json.loads(urllib.request.urlopen(f"{opened}clips").read())
        making = news["making"]
    assert slowest < 0.5
    assert news["made"] == ["media/easy.mp4", "media/heavy.mp4"]
    assert news["playing"] == {"media/easy.mp4": "original", "media/heavy.mp4": "original"}
    for clip in (heavy, easy):
        assert fetch(f"{opened}media/{clip.name}")[1] == clip.stat().st_size
        assert fetch(f"{url}stage/clip/{news['now']}/media/{clip.name}")[1] == clips.copy_of(clip).stat().st_size
        assert fetch(f"{url}stage/clip/full/media/{clip.name}")[1] == clip.stat().st_size
    later = json.loads(urllib.request.urlopen(f"{url}stage/clip/{news['now']}/clips").read())
    assert later["playing"] == {"media/easy.mp4": "copy", "media/heavy.mp4": "copy"} and not later["made"]
    full = json.loads(urllib.request.urlopen(f"{url}stage/clip/full/clips").read())
    assert full["playing"] == {"media/easy.mp4": "original", "media/heavy.mp4": "original"} and not full["made"]


def test_an_open_page_changes_over_to_the_copy(desk):
    settings, studio, url, narro, wait = desk
    studio.start("clip", "Clip", "vertical")
    media = studio.folder("clip") / "script" / "media"
    noise(settings, media / "heavy.mp4", 4)
    path = media.parent / "film.json"
    layer = {
        "id": "take",
        "name": "Take",
        "type": "video",
        "src": "media/heavy.mp4",
        "start": 0,
        "end": 4,
        "style": {"width": 1080, "height": 608},
    }
    changed = {
        "duration": 4,
        "scenes": [],
        "layers": [layer],
    }
    path.write_text(json.dumps(json.loads(path.read_text()) | changed))
    look = "() => { const video = document.getElementById('film').contentDocument?.querySelector('video'); return video && [video.videoWidth, video.readyState, Math.round(video.currentTime * 10) / 10]; }"
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url + "v/clip")
        page.wait_for_function(f"() => {{ const seen = ({look})(); return seen && seen[1] >= 2; }}")
        assert page.evaluate(look)[0] == 1920
        lane = page.locator("#tracks .ruler .lane").bounding_box()
        page.mouse.click(lane["x"] + 60, lane["y"] + lane["height"] / 2)
        page.wait_for_timeout(300)
        moment = page.evaluate(look)[2]
        page.wait_for_function(f"() => {{ const seen = ({look})(); return seen[0] === 1280 && seen[1] >= 2; }}", timeout=60000)
        assert moment > 0 and page.evaluate(look)[2] == moment
        browser.close()
    assert not problems
