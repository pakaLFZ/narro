"""The browser that draws the videos is not there yet: narro says so, asks before it gets it, and goes on afterwards."""
import json
import os
import shutil
import subprocess
import sys

import pytest
from playwright.sync_api import expect, sync_playwright

from narro import render
from narro.config import load
from narro.store import Refused, Studio
from test_edit import open_browser


@pytest.fixture
def bare(desk, tmp_path):
    """narro beside the one of the desk, whose browser and engine are missing."""
    settings, studio, url, *_ = desk
    bare = settings | {"studio": str(tmp_path / "bare"), "port": settings["port"] + 1, "chrome": str(tmp_path / "chrome" / "shell"), "engine": str(tmp_path / "engine")}
    config = tmp_path / "bare.json"
    config.write_text(json.dumps(bare))
    modules = tmp_path / "engine" / "node_modules"
    for name in ("gsap", "@fontsource-variable"):
        shutil.copytree(os.path.join(settings["engine"], "node_modules", name), modules / name)
    server = subprocess.Popen([sys.executable, "-m", "narro.cli", "serve"], env=os.environ | {"NARRO_CONFIG": str(config)}, stdout=subprocess.PIPE, text=True)
    yield settings, bare, server.stdout.readline().strip()
    server.kill()
    server.wait()


def test_a_render_asks_before_it_gets_the_browser(bare):
    settings, _, url = bare
    asked = []

    def answer(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            return route.fulfill(status=400, json={"error": "Chrome Headless Shell did not come. Connect to the internet and try again."})
        route.fulfill(json={"ok": True})

    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1300, "height": 800})
        page.goto(url)
        page.get_by_role("button", name="New", exact=True).click()
        page.get_by_label("Title").fill("Clip")
        page.get_by_role("button", name="Create").click()
        page.route("**/api/browser", answer)
        page.get_by_role("button", name="Render a version").click()
        expect(page.locator("#toast")).to_contain_text("about 100 MB", timeout=15000)
        assert asked == []
        page.get_by_role("button", name="Get it").click()
        expect(page.locator("#toast")).to_contain_text("Connect to the internet", timeout=15000)
        page.get_by_role("button", name="Try again").click()
        expect(page.locator("#toast")).to_contain_text("about 100 MB", timeout=15000)
        assert len(asked) == 2
        browser.close()


def test_a_browser_that_does_not_come_is_told_in_words(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "engine_command", lambda settings: [sys.executable, "-c", "raise SystemExit('getaddrinfo ENOTFOUND')"])
    settings = load() | {"studio": str(tmp_path), "chrome": str(tmp_path / "chrome")}
    with pytest.raises(Refused, match="Connect to the internet"):
        render.get_browser(settings)
    with pytest.raises(render.NoBrowser):
        render.browser(settings)
    studio = Studio(tmp_path / "studio")
    studio.start("clip", "Clip", "wide")
    with pytest.raises(render.NoBrowser, match="`narro setup` gets it"):
        render.render(settings, studio, "clip", "First")
    assert studio.versions("clip") == []
