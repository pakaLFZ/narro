"""What a person does with rendered versions: two at once, a look along the filmstrip, and the keys editors know."""
import re

import pytest
from playwright.sync_api import sync_playwright
from test_edit import box_of, open_browser, shot
from test_loop import add_version

# Each frame's grey level is its own number, so a clip's picture says which frame it shows.
FRAME = """(selector) => {
  const board = document.createElement("canvas");
  Object.assign(board, { width: 640, height: 360 });
  const pen = board.getContext("2d");
  pen.drawImage(document.querySelector(selector), 0, 0);
  return (pen.getImageData(320, 180, 1, 1).data[0]);
}"""
OPEN = "[document, document.getElementById('film').contentDocument].flatMap((page) => [...page.querySelectorAll('video')]).filter((clip) => clip.getAttribute('src')).length"
STILL = "[...document.querySelectorAll('#stage video')].every((clip) => clip.readyState >= 2 && !clip.seeking && clip.paused)"
TIMES = "[...document.querySelectorAll('#stage video')].map((clip) => clip.currentTime)"


def open_review(driver, settings, url, slug="clip", size=(1440, 900)):
    browser = open_browser(driver, settings)
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    page.set_default_timeout(8000)
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.goto(f"{url}v/{slug}")
    page.wait_for_function("document.getElementById('video').readyState >= 2")
    return browser, page, problems


def same_frame(page):
    page.wait_for_function(STILL)
    page.wait_for_timeout(150)
    first, second = page.evaluate(FRAME, "#video"), page.evaluate(FRAME, "#beside video")
    assert abs(first - second) <= 1, (first, second)
    return first


def test_two_versions_side_by_side(desk):
    settings, studio, url, narro, wait = desk
    studio.create("clip", "A clip")
    for number, shade in [(1, "white"), (2, "gray"), (3, "black")]:
        add_version(settings, studio, "clip", number, shade)
    with sync_playwright() as driver:
        browser, page, problems = open_review(driver, settings, url)
        assert page.evaluate(OPEN) == 1
        page.get_by_role("button", name="Two versions side by side (S)").click()
        page.wait_for_selector("#beside video")
        assert page.evaluate(OPEN) == 2
        left, right = box_of(page.locator("#screen")), box_of(page.locator("#beside"))
        assert left["y"] == right["y"] and left["width"] == pytest.approx(right["width"], abs=1) and left["x"] + left["width"] < right["x"]
        names = page.locator(".side-head .word")
        assert names.all_inner_texts() == ["Version 3", "Version 2"]
        start = same_frame(page)
        shot(page, "beside")

        # A step and a press on the filmstrip move both.
        for _ in range(5):
            page.keyboard.press("ArrowRight")
        assert same_frame(page) == pytest.approx(start + 9, abs=2)
        strip = box_of(page.locator("#strip-pictures"))
        page.mouse.click(strip["x"] + strip["width"] / 2, strip["y"] + strip["height"] / 2)
        same_frame(page)
        assert page.evaluate(TIMES) == pytest.approx([2, 2], abs=0.05)

        # They play together, and stop on the same frame.
        page.mouse.click(strip["x"] + 2, strip["y"] + strip["height"] / 2)
        same_frame(page)
        page.keyboard.press(" ")
        page.wait_for_timeout(1500)
        first, second = page.evaluate(TIMES)
        assert first > 0.7 and abs(first - second) < 0.12, (first, second)
        page.keyboard.press(" ")
        same_frame(page)

        # One is heard at a time, and M is for both.
        muted = "[...document.querySelectorAll('#stage video')].map((clip) => clip.muted)"
        assert page.evaluate(muted) == [False, True]
        page.get_by_role("button", name="Hear version 2").click()
        assert page.evaluate(muted) == [True, False]
        page.keyboard.press("m")
        assert page.evaluate(muted) == [True, True]
        page.keyboard.press("m")
        assert page.evaluate(muted) == [True, False]

        # Either side takes another version; the one the other side has changes places with it.
        names.nth(1).click()
        page.get_by_role("menuitem", name=re.compile("Version 1")).click()
        assert names.all_inner_texts() == ["Version 3", "Version 1"] and page.evaluate(OPEN) == 2
        names.nth(0).click()
        page.get_by_role("menuitem", name=re.compile("Version 1")).click()
        assert names.all_inner_texts() == ["Version 1", "Version 3"] and page.evaluate(OPEN) == 2
        same_frame(page)

        # Esc closes the second, and nothing of it is left.
        page.keyboard.press("Escape")
        assert page.evaluate(OPEN) == 1 and page.locator("#beside, .side-head").count() == 0
        assert page.evaluate("document.getElementById('video').muted") is False
        assert page.locator("#stage [title]").count() == 0 and problems == []
        browser.close()
