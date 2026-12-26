"""What a person does with rendered versions: two at once, a look along the filmstrip, and the keys editors know."""
import re

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright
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


def test_the_filmstrip_shows_the_picture_under_the_pointer(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    studio.create("clip", "A clip")
    add_version(settings, studio, "clip", 1, "white")
    with sync_playwright() as driver:
        browser, page, problems = open_review(driver, settings, url)
        peek = page.locator("#peek")
        assert not peek.is_visible()
        asked = []
        page.on("request", lambda request: asked.append(request.url))
        strip = box_of(page.locator("#strip-pictures"))
        y = strip["y"] + strip["height"] / 2
        before = page.evaluate("document.getElementById('video').currentTime")
        greys = []
        for part in (0.02, 0.5, 0.98):
            x = strip["x"] + part * strip["width"]
            page.mouse.move(x, y)
            expect(peek).to_be_visible()
            shown = box_of(peek)
            assert strip["x"] - 1 <= shown["x"] and shown["x"] + shown["width"] <= strip["x"] + strip["width"] + 1 and shown["y"] + shown["height"] < strip["y"]
            page.screenshot(path=tmp_path / "peek.png")
            picture = box_of(peek.locator("i"))
            greys.append(Image.open(tmp_path / "peek.png").convert("L").getpixel((round(picture["x"] + picture["width"] / 2), round(picture["y"] + picture["height"] / 2))))
            if part == 0.5:
                shot(page, "peek")
                assert abs(shown["x"] + shown["width"] / 2 - x) < 1.5
                assert peek.inner_text() in {"0:01.97", "0:02.00"}
        for grey, frame in zip(greys, (2, 60, 117)):
            assert grey == pytest.approx(16 + frame * 1.8, abs=12), greys
        assert page.evaluate("document.getElementById('video').currentTime") == before
        assert asked == []

        # It is gone while the playhead is dragged, and when the pointer leaves.
        page.mouse.down()
        page.mouse.move(strip["x"] + 0.4 * strip["width"], y, steps=3)
        assert not peek.is_visible()
        page.mouse.up()
        page.mouse.move(strip["x"] + 0.3 * strip["width"], y)
        expect(peek).to_be_visible()
        page.mouse.move(600, 300)
        assert not peek.is_visible() and problems == []
        browser.close()


def test_the_keys_play_both_ways_and_go_from_comment_to_comment(desk):
    settings, studio, url, narro, wait = desk
    studio.create("clip", "A clip")
    add_version(settings, studio, "clip", 1, "white")
    with sync_playwright() as driver:
        browser, page, problems = open_review(driver, settings, url)
        speed = page.locator("#transport .word")
        time_now = "document.getElementById('video').currentTime"

        # L plays, faster with each press; K stops and the next play has its usual speed.
        for shown in ("1×", "2×", "4×", "8×", "8×"):
            page.keyboard.press("l")
            expect(speed).to_have_text(shown)
        page.keyboard.press("k")
        expect(speed).to_have_text("1×")
        assert page.evaluate("document.getElementById('video').paused")

        # J goes back at the speed it says, and stops at the first frame.
        strip = box_of(page.locator("#strip-pictures"))
        page.mouse.click(strip["x"] + strip["width"] - 3, strip["y"] + strip["height"] / 2)
        page.wait_for_function("!document.getElementById('video').seeking")
        start = page.evaluate(f"[{time_now}, performance.now()]")
        page.keyboard.press("j")
        expect(speed).to_have_text("−1×")
        page.wait_for_timeout(1000)
        end = page.evaluate(f"[{time_now}, performance.now()]")
        assert start[0] - end[0] == pytest.approx((end[1] - start[1]) / 1000, abs=0.3)
        page.keyboard.press("j")
        expect(speed).to_have_text("−2×")
        page.keyboard.press("k")
        expect(speed).to_have_text("1×")
        rest = page.evaluate(time_now)
        page.wait_for_timeout(300)
        assert page.evaluate(time_now) == rest > 0
        for _ in range(4):
            page.keyboard.press("j")
        page.wait_for_function(f"{time_now} < 0.03")
        expect(speed).to_have_text("1×")
        page.keyboard.press("j")
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(200)
        expect(speed).to_have_text("1×")

        # Shift L is the loop.
        page.keyboard.press("Shift+L")
        assert page.get_by_role("button", name="Loop the note's range (Shift L)").get_attribute("aria-pressed") == "true"

        # Down and Up go along the comments, in the order of their moments.
        for part in (0.75, 0.25, 0.5):
            page.mouse.click(strip["x"] + part * strip["width"], strip["y"] + strip["height"] / 2)
            page.keyboard.press("r")
            page.mouse.move(700, 300, steps=2)
            page.keyboard.type(f"At {part}")
            page.keyboard.press("Enter")
            page.wait_for_timeout(200)
            page.keyboard.press("Escape")
        expect(page.locator(".card")).to_have_count(3)
        page.mouse.click(strip["x"] + 2, strip["y"] + strip["height"] / 2)
        chosen = page.locator(".card.on .mine")
        for key, part in [("ArrowDown", 0.25), ("ArrowDown", 0.5), ("ArrowDown", 0.75), ("ArrowDown", 0.75), ("ArrowUp", 0.5)]:
            page.keyboard.press(key)
            expect(chosen).to_have_text(f"At {part}")
            page.wait_for_function(f"Math.abs({time_now} - {part * 4}) < 0.08")
        assert problems == []
        browser.close()
