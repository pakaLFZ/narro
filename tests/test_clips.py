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
from narro.store import Refused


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
    light, narrow = tmp_path / "light.mp4", tmp_path / "narrow.mp4"
    clips.make_copy(settings, heavy, light)
    clips.make_copy(settings, tall, narrow)
    facts = engine.probe(settings, light)
    assert heavy.read_bytes() == before
    assert (facts["width"], facts["height"], facts["frames"], facts["fps"]) == (1280, 720, 60, 60)
    # Noise is the hardest picture there is, and the hardware encoder keeps to its limit only roughly.
    assert engine.busiest_second(settings, light) <= clips.MOST_MEGABITS * 2.5 < engine.busiest_second(settings, heavy) / 4
    assert key_frames(settings, light) >= 4
    facts = engine.probe(settings, narrow)
    assert (facts["width"], facts["height"], facts["frames"]) == (720, 1280, 30)


def replaced(settings, clip, way, source="testsrc2=s=320x200:r=30:d=0.7"):
    """Puts another clip under the same name, as a finished file moved there or by writing over the old one."""
    new = draw(settings, clip.with_name("new-one.mov"), source, "-pix_fmt", "yuv420p")
    if way == "moved":
        new.replace(clip)
    else:
        clip.write_bytes(new.read_bytes())
        new.unlink()


@pytest.mark.parametrize("way", ["moved", "written over"])
def test_an_address_keeps_its_file_when_the_clip_is_replaced(desk, way):
    settings, studio, url, narro, wait = desk
    studio.start("clip", "Clip", "vertical")
    clip = draw(settings, studio.folder("clip") / "script" / "media" / "take.mp4", "testsrc2=s=640x360:r=30:d=1", "-pix_fmt", "yuv420p")
    first = clip.read_bytes()
    opened = urllib.request.urlopen(f"{url}stage/clip/").url
    full = urllib.request.urlopen(f"{url}stage/clip/full/").url
    replaced(settings, clip, way)
    for page in (opened, full):
        assert urllib.request.urlopen(f"{page}media/take.mp4").read() == first
    until = time.time() + 20
    news = {"coming": True}
    while news["coming"] and time.time() < until:
        news = json.loads(urllib.request.urlopen(f"{opened}clips").read())
    assert news["newer"] == ["media/take.mp4"]
    assert urllib.request.urlopen(f"{url}stage/clip/{news['now']}/media/take.mp4").read() == clip.read_bytes()
    assert urllib.request.urlopen(f"{opened}media/take.mp4").read() == first
    assert urllib.request.urlopen(f"{url}stage/clip/media/take.mp4").url.split("/")[-3].isdigit()


def test_a_version_replaced_long_ago_is_refused_and_takes_no_room(tmp_path, monkeypatch):
    settings = load()
    clip = draw(settings, tmp_path / "clip" / "script" / "media" / "take.mp4", "testsrc2=s=320x200:r=30:d=0.5", "-pix_fmt", "yuv420p")
    other = draw(settings, clip.with_name("take-2.mp4"), "testsrc2=s=320x200:r=30:d=0.4", "-pix_fmt", "yuv420p")
    kept = clips.Clips(settings)
    first = kept.open(clip.parent)
    monkeypatch.setattr(clips, "SETTLES_IN", 0)
    replaced(settings, clip, "moved")
    second = kept.open(clip.parent)
    kept.clear(clip)
    assert kept.playable(clip, first).stat().st_size and kept.playable(clip, first) != kept.playable(clip, second)
    monkeypatch.setattr(clips, "KEPT_FOR", 0)
    kept.clear(clip)
    with pytest.raises(Refused):
        kept.playable(clip, first)
    assert kept.playable(clip, second).read_bytes() == clip.read_bytes()
    assert kept.playable(other, first).read_bytes() == other.read_bytes()


def test_a_clip_that_is_clear_in_places_has_no_copy(tmp_path):
    settings = load()
    clear = draw(settings, tmp_path / "clip" / "script" / "media" / "clear.mov", "color=red@0.5:s=320x200:r=30:d=0.2,format=yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444")
    clips.make_copy(settings, clear, tmp_path / "light.mp4")
    assert not (tmp_path / "light.mp4").exists()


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
        making = news["coming"]
    assert slowest < 0.5
    assert news["newer"] == ["media/easy.mp4", "media/heavy.mp4"]
    assert news["playing"] == {"media/easy.mp4": "original", "media/heavy.mp4": "original"}
    for clip in (heavy, easy):
        assert fetch(f"{opened}media/{clip.name}")[1] == clip.stat().st_size
        assert fetch(f"{url}stage/clip/{news['now']}/media/{clip.name}")[1] == clips.versions(clip)[-1].light.stat().st_size
        assert fetch(f"{url}stage/clip/full/media/{clip.name}")[1] == clip.stat().st_size
    later = json.loads(urllib.request.urlopen(f"{url}stage/clip/{news['now']}/clips").read())
    assert later["playing"] == {"media/easy.mp4": "copy", "media/heavy.mp4": "copy"} and not later["newer"]
    full = json.loads(urllib.request.urlopen(f"{url}stage/clip/full/clips").read())
    assert full["playing"] == {"media/easy.mp4": "original", "media/heavy.mp4": "original"} and not full["newer"]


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


def show_take(clip):
    """A film of six seconds with nothing but that clip in it."""
    path = clip.parents[1] / "film.json"
    layer = {
        "id": "take",
        "name": "Take",
        "type": "video",
        "src": "media/take.mp4",
        "start": 0,
        "end": 6,
        "style": {"width": 1920, "height": 1080},
    }
    changed = {
        "duration": 6,
        "scenes": [],
        "layers": [layer],
    }
    path.write_text(json.dumps(json.loads(path.read_text()) | changed))


def test_an_open_page_goes_over_to_a_clip_that_replaced_another(desk):
    settings, studio, url, narro, wait = desk
    studio.start("clip", "Clip", "wide")
    clip = draw(settings, studio.folder("clip") / "script" / "media" / "take.mp4", "color=red:s=640x360:r=30:d=6", "-pix_fmt", "yuv420p")
    show_take(clip)
    look = "() => { const video = document.getElementById('film').contentDocument?.querySelector('video'); return video?.readyState >= 2 && [video.videoWidth, video.paused]; }"
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(url + "v/clip")
        page.wait_for_function(f"() => ({look})()?.[0] === 640")
        page.wait_for_timeout(3000)
        page.keyboard.press("Space")
        page.wait_for_function(f"() => ({look})()?.[1] === false")
        replaced(settings, clip, "moved", "color=blue:s=320x180:r=30:d=4")
        page.wait_for_timeout(2500)
        assert page.evaluate(look) == [640, False]
        page.keyboard.press("Space")
        page.wait_for_function(f"() => ({look})()?.[0] === 320", timeout=20000)
        assert page.evaluate("document.getElementById('film').contentDocument.querySelector('video').duration") == 4
        browser.close()


def test_a_clip_shorter_than_its_layer_rests_on_its_last_picture(desk):
    settings, studio, url, narro, wait = desk
    studio.start("clip", "Clip", "wide")
    show_take(draw(settings, studio.folder("clip") / "script" / "media" / "take.mp4", "testsrc2=s=640x360:r=30:d=2", "-pix_fmt", "yuv420p"))
    with sync_playwright() as driver:
        for engine_of_page in (driver.chromium.launch(executable_path=settings["chrome"]), driver.webkit.launch()):
            page = engine_of_page.new_page(viewport={"width": 1280, "height": 800})
            page.goto(url + "v/clip")
            page.wait_for_function("() => document.getElementById('film').contentDocument?.querySelector('video')?.readyState >= 2")
            page.wait_for_timeout(500)
            page.evaluate("""() => { const video = document.getElementById('film').contentDocument.querySelector('video'); window.jumps = 0; window.lowest = 9; video.addEventListener('seeking', () => { jumps += 1; });
              setInterval(() => { if (video.currentTime > 1.9) window.reached = true; if (window.reached) lowest = Math.min(lowest, video.currentTime); }, 5); }""")
            page.keyboard.press("Space")
            page.wait_for_function("() => parseFloat(document.getElementById('now').textContent.split(':')[1]) > 4")
            lowest, jumps = page.evaluate("[lowest, jumps]")
            assert lowest > 1.8 and jumps <= 3
            page.keyboard.press("Space")
            page.wait_for_timeout(700)
            page.evaluate("jumps = 0")
            page.wait_for_timeout(700)
            assert page.evaluate("jumps") == 0
            engine_of_page.close()
