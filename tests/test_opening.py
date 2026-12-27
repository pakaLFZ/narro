"""A film opens with its layers, scenes and play button, however the person came to it and whatever happened to the server or the film meanwhile."""
import json
import os
import signal
import subprocess
import sys
import time

import pytest
from playwright.sync_api import expect, sync_playwright

from test_edit import open_browser
from test_loop import add_version

OPENED = """() => {
  const layers = document.getElementById("film").contentDocument?.querySelectorAll("#stage [data-layer]").length;
  const play = document.querySelector("#dock-top [aria-label^='Play']");
  return layers > 0 && document.querySelectorAll("#sheets .slide").length > 0 && play && !play.disabled && !document.body.classList.contains("opening");
}"""


@pytest.fixture
def window(desk):
    settings, studio, url, *_ = desk
    studio.start("first", "First", "wide")
    studio.start("second", "Second", "wide")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(10000)
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url)
        yield page
        browser.close()
        assert problems == []


def enter(page, title):
    page.get_by_role("link", name=title, exact=True).click()
    page.wait_for_function(OPENED)


def stop_server(studio):
    pid = json.loads((studio.root / ".server.json").read_text())["pid"]
    os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))


def start_server(tmp_path):
    environment = os.environ | {"NARRO_CONFIG": str(tmp_path / "config.json")}
    server = subprocess.Popen([sys.executable, "-m", "narro.cli", "serve"], env=environment, stdout=subprocess.PIPE, text=True)
    server.stdout.readline()
    return server


def test_back_moves_the_window_and_not_the_picture_in_it(window):
    page = window
    for title in ("First", "Second", "First"):
        enter(page, title)
        page.get_by_role("button", name="All videos").first.click()
    enter(page, "Second")
    page.evaluate("history.back()")
    expect(page.locator("#home")).to_be_visible()
    page.evaluate("history.back()")
    page.wait_for_url("**/v/first")
    page.wait_for_function(OPENED)
    assert "/stage/first/" in page.evaluate("document.getElementById('film').contentWindow.location.href")


def test_a_lost_picture_comes_back(desk, window):
    studio = desk[1]
    page = window
    add_version(desk[0], studio, "first", 1, "red")
    enter(page, "First")
    page.get_by_role("button", name="Mode: Edit").click()
    page.get_by_role("menuitem", name="Review").click()
    page.evaluate("document.getElementById('film').contentWindow.location.replace('about:blank')")
    page.evaluate("history.back()")
    expect(page.locator("#home")).to_be_visible()
    page.evaluate("history.forward()")
    page.wait_for_function(OPENED)


def test_the_page_waits_for_a_server_that_is_away(desk, window, tmp_path):
    studio = desk[1]
    page = window
    enter(page, "First")
    page.get_by_role("button", name="All videos").first.click()
    stop_server(studio)
    page.get_by_role("link", name="Second", exact=True).click()
    expect(page.locator("#opening")).to_have_text("narro does not answer. Trying again…")
    expect(page.locator("#edit")).to_be_hidden()
    server = start_server(tmp_path)
    try:
        page.wait_for_function(OPENED)
        expect(page.locator("#opening")).to_be_hidden()
    finally:
        server.kill()
        server.wait()


def test_a_film_rebuilt_while_the_server_starts_again(desk, window, tmp_path):
    studio = desk[1]
    page = window
    enter(page, "First")
    stop_server(studio)
    path = studio.folder("first") / "script" / "film.json"
    film = json.loads(path.read_text())
    film["scenes"] = [{"name": "Rebuilt", "start": 0}, {"name": "Added", "start": 1}]
    path.write_text(json.dumps(film))
    server = start_server(tmp_path)
    try:
        expect(page.locator("#sheets .slide")).to_have_count(2)
        expect(page.locator("#sheets").get_by_role("button", name="Added")).to_be_visible()
        page.wait_for_function(OPENED)
    finally:
        server.kill()
        server.wait()


def test_a_film_with_a_mistake_says_so_and_opens_once_it_is_mended(desk, window):
    studio = desk[1]
    page = window
    path = studio.folder("first") / "script" / "film.json"
    whole = path.read_text()
    path.write_text(whole[:-20])
    page.get_by_role("link", name="First", exact=True).click()
    expect(page.locator("#opening")).to_contain_text("film.json")
    time.sleep(1)
    path.write_text(whole)
    page.wait_for_function(OPENED)


def test_a_version_is_chosen_while_editing(desk, window):
    settings, studio, *_ = desk
    page = window
    add_version(settings, studio, "first", 1, "red")
    add_version(settings, studio, "first", 2, "blue")
    enter(page, "First")
    page.get_by_role("button", name="v2", exact=True).click()
    page.get_by_role("menuitem", name="Version 1").click()
    expect(page.locator("#watch")).to_be_visible()
    expect(page.get_by_role("button", name="Version 1", exact=True)).to_be_visible()
    page.wait_for_function("document.getElementById('video').src.includes('/first/1/')")
