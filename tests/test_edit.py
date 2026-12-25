"""A person makes a whole short by hand in the editor while the agent works on the same film."""
import json
import os
import re
import time

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from narro import film as films
from narro import render as engine

SHOTS = os.environ.get("NARRO_SHOTS")


def open_browser(driver, settings):
    """Chrome, or with NARRO_BROWSER=webkit the engine the Mac app runs on."""
    if os.environ.get("NARRO_BROWSER") == "webkit":
        return driver.webkit.launch()
    return driver.chromium.launch(executable_path=settings["chrome"])


def shot(page, name):
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/{name}.png")


def settled(page):
    page.wait_for_function("window.idle?.() ?? true")
    page.wait_for_timeout(250)


def drag(page, start, end, steps=6):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=steps)
    page.mouse.up()


def box_of(locator):
    """Where it is, once it is not being drawn again."""
    for _ in range(40):
        box = locator.bounding_box()
        if box:
            return box
        locator.page.wait_for_timeout(50)
    raise AssertionError(f"{locator} is not on the page")


def middle(locator):
    box = box_of(locator)
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def layer_of(studio, slug, name):
    for layer in studio.film(slug)["layers"]:
        if layer["id"] == name:
            return layer
    return None


def on_frame(page, x, y):
    box = page.locator("#hand").bounding_box()
    width = page.evaluate("document.getElementById('film').clientWidth")
    return box["x"] + x * box["width"] / width, box["y"] + y * box["width"] / width


def test_a_short_by_hand(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    picture = tmp_path / "Sun set.png"
    Image.new("RGB", (600, 400), "#ff7a00").save(picture)
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(6000)
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url)

        # A new video, with nobody's help.
        page.get_by_role("button", name="New", exact=True).click()
        page.get_by_label("Title").fill("My first short")
        shot(page, "new")
        page.get_by_role("button", name="Create").click()
        page.wait_for_url("**/v/my-first-short")
        slug = "my-first-short"
        page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('[data-layer]')")
        settled(page)
        first = layer_of(studio, slug, "hook")

        # Dragging the title moves it, and lands on the middle line.
        start = on_frame(page, first["x"], first["y"])
        drag(page, start, on_frame(page, 545, first["y"] + 200))
        settled(page)
        moved = layer_of(studio, slug, "hook")
        assert moved["x"] == 540
        assert abs(moved["y"] - first["y"] - 200) < 12
        page.keyboard.press("Meta+z")
        settled(page)
        assert layer_of(studio, slug, "hook") == first
        page.keyboard.press("Meta+Shift+z")
        settled(page)
        assert layer_of(studio, slug, "hook") == moved

        # Sizing by a corner keeps the far corner where it was.
        page.mouse.click(*on_frame(page, 900, 1700))
        page.mouse.click(*on_frame(page, moved["x"], moved["y"]))
        grip = middle(page.locator("#hand [data-side='1 1']"))
        far = middle(page.locator("#hand [data-side='-1 -1']"))
        drag(page, grip, (grip[0] - 40, grip[1] - 40))
        settled(page)
        # The title's scale has keyframes, so its size here is the keyframe's.
        assert layer_of(studio, slug, "hook")["keys"]["scale"][0]["v"] < moved["keys"]["scale"][0]["v"]
        after = middle(page.locator("#hand [data-side='-1 -1']"))
        assert abs(after[0] - far[0]) < 2 and abs(after[1] - far[1]) < 2

        # Typing on the frame.
        page.mouse.dblclick(*on_frame(page, moved["x"], moved["y"]))
        page.keyboard.type("Made by hand")
        page.keyboard.press("Escape")
        settled(page)
        assert layer_of(studio, slug, "hook")["text"] == "Made by hand"

        # Recording motion: a move at another moment becomes keyframes.
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Box", exact=True).click()
        settled(page)
        assert layer_of(studio, slug, "box")["type"] == "shape"
        page.get_by_label(re.compile("^Record motion")).click()
        for _ in range(3):
            page.keyboard.press(".")
        page.keyboard.press("Shift+ArrowRight")
        settled(page)
        keys = layer_of(studio, slug, "box")["keys"]["x"]
        assert [key["t"] for key in keys] == [0, 0.1] and keys[1]["v"] == keys[0]["v"] + 10
        page.get_by_label("Stop recording motion").click()

        # Trimming and moving in the timeline.
        bar = box_of(page.locator(".track[data-id='box'] .bar"))
        drag(page, (bar["x"] + bar["width"] - 2, bar["y"] + 12), (bar["x"] + bar["width"] - 72, bar["y"] + 12))
        settled(page)
        assert layer_of(studio, slug, "box")["end"] < 3
        shot(page, "motion")

        # The row follows the pointer; the order changes when it is let go.
        row = box_of(page.locator(".track[data-id='box'] .head"))
        page.mouse.move(row["x"] + 60, row["y"] + 15)
        page.mouse.down()
        page.mouse.move(row["x"] + 60, row["y"] + 52, steps=5)
        assert "translateY(37px)" in page.locator(".track[data-id='box']").get_attribute("style")
        page.wait_for_timeout(200)
        shot(page, "reorder")
        page.mouse.up()
        settled(page)
        assert [layer["id"] for layer in studio.film(slug)["layers"]][:2] == ["hook", "box"]

        # Two scenes change places, with what is in them.
        before = studio.film(slug)
        sheets = page.locator("#rail .slide")
        first, second = box_of(sheets.nth(1)), box_of(sheets.nth(2))
        drag(page, (first["x"] + 80, first["y"] + 60), (second["x"] + 80, second["y"] + 70), steps=8)
        settled(page)
        after = studio.film(slug)
        assert [scene["name"] for scene in after["scenes"]] == ["Hook", "Point 2", "Point 1", "Close"]
        assert layer_of(studio, slug, "point-2")["start"] == 3 and layer_of(studio, slug, "point-1")["start"] == 5.5
        page.keyboard.press("Meta+z")
        settled(page)
        assert studio.film(slug) == before

        # A picture from the disk.
        page.set_input_files("#file", str(picture))
        page.wait_for_selector(".track[data-id='image']")
        settled(page)
        image = layer_of(studio, slug, "image")
        assert image["src"] == "media/Sun-set.png" and image["style"]["width"] / image["style"]["height"] == 1.5

        # Music, and an effect at the playhead.
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Music", exact=True).click()
        page.get_by_role("button", name=re.compile("^Calm")).click()
        page.get_by_role("button", name="Whoosh").click()
        settled(page)
        score = json.loads((studio.folder(slug) / "script" / "music.json").read_text())
        assert score["style"] == "calm" and score["hits"][0]["sound"] == "whoosh"
        page.wait_for_function("document.querySelector('.wave').width > 300")
        shot(page, "music")

        # Play moves the playhead at the speed of the clock.
        page.keyboard.press("Home")
        page.keyboard.press(" ")
        page.wait_for_timeout(1000)
        page.keyboard.press(" ")
        shown = page.locator("#now b").inner_text()
        assert 0.8 < float(shown.split(":")[1]) < 1.6, shown

        # The agent changes the film meanwhile: it shows, and the person can take it back.
        film = studio.film(slug)
        path = studio.folder(slug) / "script" / "film.json"
        frame = page.frame_locator("#film")
        for layer in film["layers"]:
            if layer["id"] == "hook":
                layer["text"] = "Changed by the agent"
        path.write_text(json.dumps(film | {"layers": [{"id": "broken"}]}))
        expect(page.locator("#toast")).to_contain_text("saved with a mistake")
        expect(frame.locator("[data-layer='hook']")).to_have_text("Made by hand")
        path.write_text(json.dumps(film))
        expect(frame.locator("[data-layer='hook']")).to_have_text("Changed by the agent")
        page.get_by_role("button", name="Undo", exact=True).click()
        expect(frame.locator("[data-layer='hook']")).to_have_text("Made by hand")
        settled(page)
        assert layer_of(studio, slug, "hook")["text"] == "Made by hand"

        # A note on the film itself, before any render.
        agent = wait(slug)
        page.wait_for_timeout(500)
        page.mouse.click(*on_frame(page, layer_of(studio, slug, "hook")["x"], layer_of(studio, slug, "hook")["y"]))
        page.get_by_role("button", name="Ask Claude").click()
        page.keyboard.type("Make this one bounce")
        page.get_by_role("button", name="Add note").click()
        page.get_by_role("button", name="Send to Claude").click()
        assert slug in agent.communicate(timeout=15)[0]
        told = narro("notes", slug)
        assert "Make this one bounce" in told and "layer: " in told and "the film in the editor" in told
        note = re.search(r"\[(\w+)\]", told)[1]
        narro("reply", slug, note, "It bounces now.", "--fixed")
        expect(page.locator(".card")).to_contain_text("It bounces now.")
        shot(page, "claude")

        # Export renders what is not rendered yet, then checks it for each app.
        page.get_by_role("button", name="Export").click()
        expect(page.locator("dialog")).to_contain_text("Exported", timeout=45_000)
        shot(page, "exported")
        made = studio.folder(slug) / "exports" / f"{slug}-v1.mp4"
        facts = engine.media_facts(settings, made)
        assert (facts["width"], facts["height"], facts["sound"]) == (1080, 1920, True)
        assert abs(facts["duration"] - studio.film(slug)["duration"]) < 0.1
        page.locator("dialog").get_by_role("button", name="Done").click()
        assert problems == []
        browser.close()


def test_a_poster_by_hand(desk):
    settings, studio, url, narro, wait = desk
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(6000)
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url)
        page.get_by_role("button", name="New", exact=True).click()
        page.get_by_label("Title").fill("Studio night")
        page.locator("dialog").get_by_role("button", name="Poster").click()
        page.locator("dialog").get_by_role("button", name=re.compile("^A4")).click()
        page.get_by_role("button", name="Create").click()
        page.wait_for_url("**/v/studio-night")
        page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('[data-layer]')")
        settled(page)
        page.get_by_role("button", name="Circle").click()
        settled(page)
        page.get_by_role("button", name="Page 1").click(button="right")
        page.get_by_role("menuitem", name="Duplicate").click()
        settled(page)
        film = studio.film("studio-night")
        assert film["duration"] == 2 and len(film["layers"]) == 6
        shot(page, "poster")
        page.get_by_role("button", name="Export").click()
        expect(page.locator("dialog")).to_contain_text("studio-night.pdf", timeout=30_000)
        folder = studio.folder("studio-night") / "exports"
        assert Image.open(folder / "studio-night-2.png").size == (2480, 3508)
        assert (folder / "studio-night.pdf").read_bytes().count(b"/Type /Page\n") == 2
        assert problems == []
        browser.close()


def test_templates_and_taste(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "first", "--title", "First", "--shape", "square")
    narro("music", "first", "--style", "drive")
    narro("template", "save", "first", "Square talk", "--says", "Short answers")
    assert "square-talk: Square talk, video, square, 10 s. Short answers" in narro("template", "list")
    narro("taste", "add", "Titles are heavy and left-aligned", "--said", "I like the big left titles", "--from", "first")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(6000)
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url + "v/first")
        page.get_by_role("button", name="Claude", exact=True).click()
        expect(page.locator("#taste")).to_contain_text("You said: I like the big left titles")

        # The person adds to it by hand, and the agent sees that before it makes the next video.
        page.get_by_role("button", name="Something you like").click()
        page.get_by_label("What Claude should remember").fill("Drop shadows")
        page.keyboard.press("Enter")
        expect(page.locator("#taste")).to_contain_text("Drop shadows")
        shot(page, "taste")
        said = narro("new", "second", "--title", "Second")
        assert "likes: Titles are heavy" in said and "avoid: Drop shadows" in said

        # What the agent adds appears at once, and the person can strike it out.
        narro("taste", "add", "Lo-fi music")
        entry = page.locator("#taste .entry", has_text="Lo-fi music")
        entry.hover()
        entry.get_by_role("button", name="Forget this").click()
        expect(entry).to_have_count(0)
        assert "Lo-fi" not in narro("taste")

        # A new video from the template has its shape, layers and music.
        page.get_by_role("button", name="All videos").click()
        page.get_by_role("button", name="New", exact=True).click()
        page.locator("dialog").get_by_role("button", name="Square talk").click()
        page.get_by_label("Title").fill("Third")
        shot(page, "template")
        page.get_by_role("button", name="Create").click()
        page.wait_for_url("**/v/third")
        assert studio.film("third") == studio.film("first")
        assert json.loads((studio.folder("third") / "script" / "music.json").read_text())["style"] == "drive"
        assert problems == []
        browser.close()


def open_film(driver, settings, url, slug):
    browser = open_browser(driver, settings)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(6000)
    page.goto(f"{url}v/{slug}")
    page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('[data-layer]')")
    settled(page)
    return browser, page


def test_nothing_done_by_hand_is_lost(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    narro("new", "other", "--title", "Other")
    path = studio.folder("clip") / "script" / "film.json"
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")

        # Pressing a handle without moving it leaves undo and the agent's changes working.
        hook = layer_of(studio, "clip", "hook")
        page.mouse.click(*on_frame(page, hook["x"], hook["y"]))
        page.mouse.click(*middle(page.locator("#hand [data-side='1 1']")))
        page.keyboard.press("ArrowRight")
        settled(page)
        assert layer_of(studio, "clip", "hook")["x"] == hook["x"] + 1
        page.keyboard.press("Meta+z")
        settled(page)
        assert layer_of(studio, "clip", "hook") == hook

        # Copies made at once each get a name of their own.
        page.keyboard.press("Meta+a")
        page.keyboard.press("Meta+d")
        page.keyboard.press("Meta+d")
        settled(page)
        assert len(studio.film("clip")["layers"]) == 12
        for _ in range(2):
            page.keyboard.press("Meta+z")
        settled(page)
        assert len(studio.film("clip")["layers"]) == 4

        # An edit made while the agent's file has a mistake waits, and goes in once it is mended.
        page.keyboard.press("Escape")
        page.mouse.click(*on_frame(page, hook["x"], hook["y"]))
        right = path.read_text()
        path.write_text(json.dumps(json.loads(right) | {"scenes": None}))
        expect(page.locator("#toast")).to_contain_text("saved with a mistake")
        page.keyboard.press("Shift+ArrowRight")
        page.wait_for_timeout(300)
        path.write_text(right)
        page.wait_for_timeout(1200)
        settled(page)
        assert layer_of(studio, "clip", "hook")["x"] == hook["x"] + 10

        # Edits still on their way when another video is opened arrive all the same.
        page.route("**/film", lambda route: (time.sleep(0.4), route.continue_()))
        page.keyboard.press("Shift+ArrowRight")
        page.wait_for_timeout(50)
        page.keyboard.press("Shift+ArrowRight")
        page.get_by_role("button", name="All videos").click()
        page.get_by_role("link", name="Other").click()
        page.wait_for_timeout(1500)
        assert layer_of(studio, "clip", "hook")["x"] == hook["x"] + 30
        browser.close()


def test_folders(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 720, "height": 480})
        page.set_default_timeout(6000)
        page.goto(url)
        page.get_by_role("button", name="New folder").click()
        page.get_by_label("Name", exact=True).fill("Launch")
        page.get_by_role("button", name="Create").click()
        folder = page.get_by_role("link", name="Open folder Launch")
        expect(folder).to_contain_text("0 videos")
        page.get_by_role("link", name="Clip").hover()
        page.get_by_role("button", name="Move Clip to a folder").click()
        page.locator("#menu").get_by_role("button", name="Launch").click()
        expect(folder).to_contain_text("1 video")
        expect(page.get_by_role("link", name="Clip")).to_have_count(0)
        folder.click()
        expect(page.get_by_role("link", name="Clip")).to_be_visible()
        shot(page, "folder")
        page.get_by_role("button", name="Up", exact=True).click()
        folder.hover()
        page.get_by_role("button", name="Options for Launch").click()
        page.get_by_role("menuitem", name="Remove the folder").click()
        expect(folder).to_have_count(0)
        expect(page.get_by_role("link", name="Clip")).to_be_visible()
        browser.close()


def test_the_film_is_checked():
    film = films.starter("A title", "vertical")
    assert films.check(films.check(film)) == films.check(film)
    for wrong, said in [({"shape": "a4"}, "shape"), ({"duration": 0}, "duration"), ({"layers": [{"id": "a", "type": "text", "text": "x", "colour": "red"}]}, "colour")]:
        try:
            films.check(film | wrong)
        except Exception as reason:
            assert said in str(reason)
        else:
            raise AssertionError(f"{wrong} was let through")
