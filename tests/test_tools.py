"""The tools canvae, folio and narro share: their order, the input beside the pointer, one input for all marks, their colour and thickness, Space, and comments without words."""
import re

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from test_edit import box_of, drag, on_frame, open_film, shot


def beside(bar, spot):
    box = box_of(bar)
    return box["x"] - spot[0] == pytest.approx(16, abs=1.5) and box["y"] - spot[1] == pytest.approx(14, abs=1.5)


def test_the_shared_tools(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")

    def notes():
        return studio.read_talk("clip")["notes"]

    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        bar = page.locator("#comment-bar")
        field = bar.get_by_role("textbox")
        ink = page.locator("#ink")
        select = page.get_by_role("button", name="Select (V)")

        names = page.locator("#tools > *").evaluate_all("(all) => all.map((each) => (each.getAttribute('aria-label') ?? '|').split(/[ :]/)[0])")
        assert [name for name in names if name != "Redo"][:11] == ["Select", "|", "Region", "Pen", "Box", "Arrow", "|", "Undo", "Eraser", "|", "Add"], names
        assert names[names.index("Add") + 1] == "Text"

        # Region: the input stays beside the pointer through the drag and rests where it lets go.
        page.keyboard.press("r")
        page.mouse.move(*on_frame(page, 200, 500))
        page.mouse.down()
        for x, y in [(300, 600), (500, 900), (400, 800)]:
            page.mouse.move(*on_frame(page, x, y))
            assert beside(bar, on_frame(page, x, y))
        page.mouse.up()
        page.mouse.move(*on_frame(page, 800, 300))
        assert beside(bar, on_frame(page, 400, 800))
        expect(field).to_be_focused()
        assert not ink.is_visible()

        # Space in the empty input puts the tool down, keeps nothing, and does not play the film.
        page.keyboard.press("Space")
        expect(select).to_have_attribute("aria-pressed", "true")
        expect(bar).to_be_hidden()
        assert notes() == [] and page.get_by_role("button", name=re.compile("^Play")).count() >= 1

        # Taking the last letter away lets the input go on with the pointer.
        page.mouse.move(*on_frame(page, 300, 300))
        page.keyboard.press("r")
        page.keyboard.type("ab")
        page.keyboard.press("Backspace")
        page.keyboard.press("Backspace")
        page.mouse.move(*on_frame(page, 500, 500))
        assert beside(bar, on_frame(page, 500, 500))
        page.keyboard.press("Space")

        # The pen brings the second row, and nothing moves for it.
        places = "() => [...document.querySelectorAll('#rail, #talk, #board, #dock')].map((each) => JSON.stringify(each.getBoundingClientRect())).join()"
        before = page.evaluate(places)
        page.get_by_role("button", name="Pen (P)").click()
        expect(ink).to_be_visible()
        assert page.evaluate(places) == before
        between = box_of(ink)
        assert between["x"] == pytest.approx(box_of(page.locator("#rail"))["width"], abs=1) and between["x"] + between["width"] == pytest.approx(box_of(page.locator("#talk"))["x"], abs=1)
        assert between["y"] == pytest.approx(40, abs=0.5) and between["height"] == pytest.approx(40, abs=1)

        # One input for all marks, beside the pointer that drew the first; each mark keeps its colour and thickness.
        ink.get_by_role("button", name="Green").click()
        drag(page, on_frame(page, 200, 400), on_frame(page, 500, 420))
        assert beside(bar, on_frame(page, 500, 420))
        ink.get_by_role("button", name="Thick", exact=True).click()
        page.get_by_role("button", name="Box (B)").click()
        drag(page, on_frame(page, 200, 1200), on_frame(page, 600, 1500))
        assert beside(bar, on_frame(page, 500, 420))
        shot(page, "tools-marks")
        ink.get_by_role("button", name="Send to agent").click()
        page.wait_for_timeout(400)
        [note] = notes()
        assert note["text"] == "" and [(mark["type"], mark["color"], mark["width"]) for mark in note["drawing"]] == [("pen", "#30a46c", 4), ("box", "#30a46c", 7)]
        expect(page.locator("#tracks .comment")).to_have_text("Marked")
        expect(bar).to_be_hidden()
        expect(page.get_by_role("button", name="Box (B)")).to_have_attribute("aria-pressed", "true")

        # The first letter with a drawing tool opens the input at the pointer; letters choose no tool.
        page.mouse.move(*on_frame(page, 700, 1000))
        page.keyboard.type("very slow")
        expect(field).to_have_value("very slow")
        page.keyboard.press("Enter")
        page.wait_for_timeout(400)
        assert notes()[1]["text"] == "very slow" and notes()[1]["point"][0] == pytest.approx(700 / 1080, abs=0.01)
        page.keyboard.press("Space")
        expect(select).to_have_attribute("aria-pressed", "true")
        expect(ink).to_be_hidden()

        # The copy button lights up for a moment and keeps its icon.
        copy = page.get_by_role("button", name="Copy video and moment")
        icon = copy.inner_html()
        copy.click()
        expect(copy).to_have_attribute("data-copied", "")
        assert copy.inner_html() == icon
        expect(copy).not_to_have_attribute("data-copied", "")
        page.set_viewport_size({"width": 720, "height": 480})
        expect(copy).to_be_visible()
        boxes = page.locator("#top .group > *:visible").evaluate_all("(all) => all.map((each) => { const box = each.getBoundingClientRect(); return [box.left, box.right]; })")
        for left, right in zip(boxes, boxes[1:]):
            assert left[1] <= right[0] + 0.5
        assert boxes[-1][1] <= 720
        page.set_viewport_size({"width": 1440, "height": 900})

        # The conversations have no line round them; Claude's name stands above what it says.
        narro("reply", "clip", note["id"], "Moved up.")
        page.get_by_role("button", name="Claude", exact=True).click()
        card = page.locator(".card").filter(has=page.get_by_label("Marked, without words"))
        card.click()
        expect(card.locator(".who")).to_have_text("Claude")
        assert page.locator(".card, .card *").evaluate_all("(all) => all.every((each) => { const look = getComputedStyle(each); return look.borderTopWidth === '0px' && (look.outlineStyle === 'none' || each.matches(':focus-visible')); })")
        shot(page, "tools-talk")

        # The agent gets the picture with the mark in its colour.
        told = narro("notes", "clip")
        assert "no words: look at what they marked" in told
        picture = re.search(r"with their drawing: (.+)", told).group(1)
        found = Image.open(picture).convert("RGB").getcolors(1 << 24)
        assert any(sum(abs(one - other) for one, other in zip(colour, (0x30, 0xA4, 0x6C))) < 12 for count, colour in found)
        browser.close()
