"""The whole loop in a real browser: a note drawn on a frame reaches the agent, and the agent's fix comes back. Works in a temporary studio with a synthetic clip, so it needs ffmpeg and Chromium but no render."""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from rushes import render as engine
from rushes.config import load
from rushes.store import Studio, now, write_json

SHOTS = os.environ.get("RUSHES_SHOTS")


def add_version(settings, studio, slug, number, shade):
    folder = studio.version_folder(slug, number)
    folder.mkdir(parents=True)
    # Each frame's grey level is its own number, so a picture of it says which frame it is.
    source = f"color=black:s=640x360:r=30:d=4,format=gray,geq=lum='16+N*1.8',drawbox=x=0:y=0:w=80:h=80:color={shade}:t=fill"
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "4", "-g", "15", "-movflags", "+faststart", str(folder / "video.mp4")], check=True)
    facts = engine.probe(settings, folder / "video.mp4")
    engine.make_strip(settings, folder / "video.mp4", facts, folder / "strip.jpg")
    write_json(folder / "version.json", {
        "v": number,
        "summary": f"Cut {number}",
        "draft": False,
        "created": now(),
        "scenes": [{"name": "First", "start": 0, "duration": 2}, {"name": "Second", "start": 2, "duration": 2}],
    } | facts)


@pytest.fixture
def desk(tmp_path):
    settings = load()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings |= {
        "studio": str(tmp_path / "studio"),
        "port": port,
    }
    config = tmp_path / "config.json"
    config.write_text(json.dumps(settings))
    environment = os.environ | {"RUSHES_CONFIG": str(config)}
    studio = Studio(settings["studio"])
    studio.create("clip", "A clip")
    add_version(settings, studio, "clip", 1, "white")
    server = subprocess.Popen([sys.executable, "-m", "rushes.cli", "serve"], env=environment, stdout=subprocess.PIPE, text=True)
    url = server.stdout.readline().strip()

    def rushes(*words):
        return subprocess.run([sys.executable, "-m", "rushes.cli", *words], env=environment, capture_output=True, text=True, check=True, timeout=30).stdout

    def wait():
        return subprocess.Popen([sys.executable, "-m", "rushes.cli", "wait", "clip"], env=environment, stdout=subprocess.PIPE, text=True)

    yield settings, studio, url, rushes, wait
    server.kill()
    server.wait()


def shown_frame(page):
    grey = page.evaluate("""() => { const c = document.createElement("canvas"); c.width = 640; c.height = 360; const g = c.getContext("2d"); g.drawImage(document.getElementById("video"), 0, 0); return g.getImageData(320, 180, 1, 1).data[0]; }""")
    return grey


def shot(page, name):
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{name}.png")


def test_loop(desk):
    settings, studio, url, rushes, wait = desk
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url + "v/clip")
        page.wait_for_function("document.getElementById('video').readyState >= 2")

        page.keyboard.press("Shift+ArrowRight")
        page.wait_for_function("!document.getElementById('video').seeking")
        for _ in range(7):
            page.keyboard.press("ArrowRight")
            page.wait_for_function("!document.getElementById('video').seeking")
        expect(page.locator("#time b")).to_have_text("0:01.23")

        exact = engine.still(settings, studio.version_folder("clip", 1) / "video.mp4", studio.version("clip", 1), 37, Path(settings["studio"]) / "exact.png")
        assert abs(shown_frame(page) - Image.open(exact).convert("RGB").getpixel((320, 180))[0]) <= 1

        agent = wait()
        page.wait_for_timeout(700)
        assert agent.poll() is None

        page.get_by_role("button", name="Box").click()
        frame = page.locator("#ink").bounding_box()
        page.mouse.move(frame["x"] + frame["width"] * 0.25, frame["y"] + frame["height"] * 0.25)
        page.mouse.down()
        page.mouse.move(frame["x"] + frame["width"] * 0.75, frame["y"] + frame["height"] * 0.75, steps=4)
        page.mouse.up()
        page.keyboard.type("Make <b>this</b> bigger")
        shot(page, "drawing")

        # The link to the server is slow: the note still shows at once.
        page.route("**/op", lambda route: (time.sleep(1.5), route.continue_()))
        page.get_by_role("button", name="Add note").click()
        expect(page.locator(".card .say")).to_have_text("Make <b>this</b> bigger", timeout=300)
        page.unroute("**/op")
        page.get_by_role("button", name="Send to Claude").click()
        assert "rushes notes clip" in agent.communicate(timeout=15)[0]

        told = rushes("notes", "clip")
        assert "frame 37" in told and "scene: First" in told and "Make <b>this</b> bigger" in told
        picture = Image.open(re.search(r"drawing: (\S+)", told)[1])
        assert picture.getpixel((320, 90))[0] > 200 and picture.getpixel((320, 90))[1] < 130
        note = re.search(r"\[(\w+)\]", told)[1]

        add_version(settings, studio, "clip", 2, "black")
        rushes("reply", "clip", note, "It is twice as big.", "--fixed")
        expect(page.locator(".card")).to_contain_text("Fixed in version 2")
        expect(page.locator("header")).to_contain_text("Version 2")
        page.locator(".card").click()
        shot(page, "fixed")
        expect(page.locator("header")).to_contain_text("Version 1")
        page.get_by_role("button", name="See the fix").click()
        expect(page.locator("header")).to_contain_text("Version 2")
        page.wait_for_function("document.getElementById('video').readyState >= 2 && !document.getElementById('video').seeking")
        expect(page.locator("#time b")).to_have_text("0:01.23")

        page.get_by_role("button", name="Done").click()
        page.get_by_role("button", name="Approve").click()
        page.wait_for_function("!Object.keys(localStorage).some((key) => key.includes('outbox') && localStorage[key] !== '[]')")
        talk = studio.read_talk("clip")
        assert talk["notes"][0]["status"] == "done" and talk["approved"] == 2
        assert problems == []
        browser.close()


def test_strangers_are_refused(desk):
    _, _, url, _, _ = desk
    root = "/".join(url.split("/")[:3])
    for path in ["/", "/wrong/api/videos", "/wrong/media/clip/1/video.mp4"]:
        with pytest.raises(urllib.error.HTTPError) as answer:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(root + path)
        assert answer.value.code == 404
