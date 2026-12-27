"""The scenes at the left are still pictures of the film: a clip in one is a frame of it, and nothing there plays, decodes or stays connected."""
import io
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

from narro import stills
from narro.config import load
from narro.render import tool
from narro.store import Refused

COLOURS = {
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "white": (255, 255, 255),
}


def make_clip(settings, path):
    """A second of each colour, tagged as a recording of the screen is."""
    command = [tool(settings, "ffmpeg"), "-v", "error"]
    for colour in COLOURS:
        command += ["-f", "lavfi", "-i", f"color={colour}:s=1600x1000:r=30:d=1"]
    command += ["-filter_complex", f"concat=n={len(COLOURS)},scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_int,format=yuv420p", "-colorspace", "bt709", "-color_range", "tv", "-c:v", "libx264", str(path)]
    subprocess.run(command, check=True)


def near(pixel, colour):
    for shown, wanted in zip(pixel, COLOURS[colour]):
        if abs(shown - wanted) > 12:
            return False
    return True


def test_a_still_is_the_frame_at_its_second(tmp_path):
    settings = load()
    clip = tmp_path / "three.mp4"
    room = tmp_path / "room"
    make_clip(settings, clip)
    for second, colour in [(0, "red"), (0.95, "red"), (1.5, "green"), (2.5, "blue"), (99, "white")]:
        with Image.open(stills.still(settings, clip, second, room)) as picture:
            assert picture.size == (960, 600)
            assert near(picture.convert("RGB").getpixel((480, 300)), colour), (second, picture.getpixel((480, 300)))
            if colour == "white":
                assert picture.convert("RGB").getpixel((480, 300)) == COLOURS[colour]
    first = stills.still(settings, clip, 1.5, room)
    made = first.stat().st_mtime_ns
    assert stills.still(settings, clip, 1.5, room) == first and first.stat().st_mtime_ns == made
    os.utime(clip, (1, 1))
    assert stills.still(settings, clip, 1.5, room) != first
    with pytest.raises(Refused):
        stills.still(settings, tmp_path / "gone.mp4", 0, room)


def test_the_scenes_hold_no_video(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    script = studio.folder("clip") / "script"
    (script / "media").mkdir(exist_ok=True)
    make_clip(settings, script / "media" / "three.mp4")
    film = json.loads((script / "film.json").read_text())
    size = {
        "width": 900,
        "height": 700,
    }
    film["scenes"] = []
    for name, start in [("Video", 0), ("Screen", 3), ("Words", 6)]:
        scene = {
            "name": name,
            "start": start,
        }
        film["scenes"].append(scene)
    film["duration"] = 9
    film["layers"] = [
        {
            "id": "plain",
            "type": "video",
            "src": "media/three.mp4",
            "start": 0,
            "end": 3,
            "from": 0.3,
            "style": size,
        },
        {
            "id": "window",
            "type": "screen",
            "src": "media/three.mp4",
            "start": 3,
            "end": 6,
            "from": 1.3,
            "style": size,
        },
        {
            "id": "words",
            "type": "text",
            "text": "Words",
            "start": 6,
            "end": 9,
        },
    ]
    (script / "film.json").write_text(json.dumps(film))
    with sync_playwright() as driver:
        if os.environ.get("NARRO_BROWSER") == "webkit":
            browser = driver.webkit.launch()
        else:
            browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(15000)
        asked = []
        page.on("request", lambda request: asked.append(request.url))
        page.goto(url + "v/clip")
        page.wait_for_function("document.querySelectorAll('#sheets .mini > *').length === 3")

        def colour_of(index):
            x, y = page.evaluate("(index) => { const box = document.querySelectorAll('#sheets .sheet')[index].getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; }", index)
            spot = {
                "x": x,
                "y": y,
                "width": 1,
                "height": 1,
            }
            return Image.open(io.BytesIO(page.screenshot(clip=spot))).convert("RGB").getpixel((0, 0))

        def stills_asked():
            return [each for each in asked if "/still/" in each]

        assert near(colour_of(0), "green") and near(colour_of(1), "blue")
        assert page.locator("#sheets video").count() == 0
        assert page.locator("#sheets img").count() == 2
        assert page.evaluate("document.getElementById('film').contentDocument.querySelectorAll('video').length") == 2
        assert len({re.sub(r".*/still/", "", each) for each in stills_asked()}) == 2

        # Only the scene whose look changed is drawn again, and its clip follows the new place in the file.
        page.evaluate("for (const mini of document.querySelectorAll('#sheets .mini')) new MutationObserver(() => { mini.drawn = true; }).observe(mini, { childList: true, subtree: true, attributes: true })")
        before = len(stills_asked())
        page.evaluate("""async () => {
          const { change } = await import(new URL("film.js", document.baseURI));
          change([{ do: "layer", id: "plain", set: { from: 1.4 } }]);
        }""")
        page.wait_for_function("document.querySelector('#sheets .mini').drawn")
        page.wait_for_timeout(300)
        assert near(colour_of(0), "blue")
        assert page.evaluate("[...document.querySelectorAll('#sheets .mini')].map((mini) => Boolean(mini.drawn))") == [True, False, False]
        assert {re.sub(r".*/", "", each) for each in stills_asked()[before:]} == {"2.600.jpg"}
        assert page.locator("#sheets video").count() == 0
        browser.close()
