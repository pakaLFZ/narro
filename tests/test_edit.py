"""A person makes a whole short by hand in the editor while the agent works on the same film."""
import json
import os
import re
import subprocess
import time
import wave

import pytest
from PIL import Image
from playwright.sync_api import expect, sync_playwright

from narro import film as films
from narro import render as engine
from narro.retime import resize
from test_loop import add_version

SHOTS = os.environ.get("NARRO_SHOTS")


def open_browser(driver, settings):
    """Chrome, or with NARRO_BROWSER=webkit the engine the Mac app runs on."""
    if os.environ.get("NARRO_BROWSER") == "webkit":
        return driver.webkit.launch()
    return driver.chromium.launch(executable_path=settings["chrome"], ignore_default_args=["--hide-scrollbars"])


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


def told_near(words, pattern, x, y):
    """The place a comment names is where the pointer was, to one pixel of the screen (about four of the film's)."""
    found = re.search(pattern + r" x (\d+), y (\d+)", words)
    return bool(found) and abs(int(found[1]) - x) <= 4 and abs(int(found[2]) - y) <= 4


def make(page, name):
    page.get_by_role("button", name=re.compile("^Add a shape")).click()
    page.get_by_role("menuitem", name=name, exact=True).click()


def middle(locator):
    box = box_of(locator)
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def score_with_hits(studio, slug):
    """The score once an effect is in it: the page sends it after the style, whose answer takes as long as the music does."""
    for _ in range(100):
        score = json.loads((studio.folder(slug) / "script" / "music.json").read_text())
        if score.get("hits"):
            return score
        time.sleep(0.05)
    raise AssertionError(f"no effect arrived: {score}")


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
        make(page, "Box")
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
        score = score_with_hits(studio, slug)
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
        page.keyboard.press("Escape")
        page.keyboard.press("r")
        spot = on_frame(page, layer_of(studio, slug, "box")["x"], layer_of(studio, slug, "box")["y"])
        page.mouse.move(*spot, steps=3)
        page.keyboard.type("Make this one bounce")
        page.keyboard.press("Enter")
        assert slug in agent.communicate(timeout=15)[0]
        told = narro("notes", slug)
        assert "Make this one bounce" in told and "layer: box" in told and "the film in the editor" in told
        assert told_near(told, "pointed at", 504, 768) and "box (x 334 to 694, y 588 to 948)" in told
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Claude", exact=True).click()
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
        make(page, "Circle")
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


def test_a_late_reading_takes_no_edit_back(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.evaluate("import('./film.js').then(film => film.pick(['hook']))")
        settled(page)
        first = layer_of(studio, "clip", "hook")

        # The film is read after one edit, and that reading arrives only when the next edit has been answered.
        page.evaluate("""() => {
          const real = window.fetch;
          window.held = [];
          window.fetch = async (...all) => {
            const answer = await real(...all);
            const place = String(all[0]);
            if (place.endsWith("api/v/clip") && held) await new Promise((done) => held.push(done));
            if (place.endsWith("/film") && held?.length) setTimeout(() => {
              const waiting = held;
              held = null;
              for (const done of waiting) done();
            }, 50);
            return answer;
          };
        }""")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("held.length > 0")
        page.evaluate("""() => {
          window.shown = [];
          const look = () => {
            const value = Number(document.querySelector("#design [aria-label='X']")?.value);
            if (shown.at(-1) !== value) shown.push(value);
            requestAnimationFrame(look);
          };
          look();
        }""")
        page.keyboard.press("ArrowRight")
        page.wait_for_function("held === null")
        page.wait_for_timeout(900)
        x = round(first["x"])
        assert page.evaluate("shown") == [x + 1, x + 2]
        assert page.locator("#toast").is_hidden()
        page.keyboard.press("Meta+z")
        page.keyboard.press("Meta+z")
        settled(page)
        assert layer_of(studio, "clip", "hook") == first

        # The agent may still go back to a film that was here before.
        path = studio.folder("clip") / "script" / "film.json"
        before = path.read_text()
        page.keyboard.press("ArrowRight")
        settled(page)
        path.write_text(before)
        page.wait_for_function(f"Number(document.querySelector(\"#design [aria-label='X']\").value) === {x}")
        expect(page.locator("#toast")).to_contain_text("Claude changed the film")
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


def test_a_demo_by_hand(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip", "--shape", "wide")
    picture = tmp_path / "app.png"
    Image.new("RGB", (1600, 1000), "#ffffff").save(picture)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.set_input_files("#file", str(picture))
        page.wait_for_selector(".track[data-id='image']")
        settled(page)
        page.get_by_role("button", name="In a window").click()
        settled(page)
        screen = layer_of(studio, "clip", "image")
        assert screen["type"] == "screen" and screen["ratio"] == 1.6 and screen["style"]["frame"] == "window"

        # The pointer goes where it is dragged, at the moment on the playhead.
        for _ in range(2):
            page.keyboard.press("Escape")
            page.keyboard.press("Shift+ArrowRight")
        page.locator(".track[data-id='image'] .head").click()
        point = page.locator("#hand [data-point]")
        start = middle(point)
        drag(page, start, (start[0] + 60, start[1] - 40))
        settled(page)
        after = middle(point)
        assert abs(after[0] - start[0] - 60) < 1.5 and abs(after[1] - start[1] + 40) < 1.5
        path = layer_of(studio, "clip", "image")["path"]
        assert [spot[0] for spot in path] == [0, 2] and path[1][3] == 1 and path[1][1] > 0.5 > path[1][2]

        page.get_by_role("button", name="Click at the playhead").click()
        page.get_by_role("button", name="From the clicks").click()
        settled(page)
        screen = layer_of(studio, "clip", "image")
        assert screen["clicks"][0]["t"] == 2 and screen["clicks"][0]["x"] == path[1][1]
        assert screen["zooms"][0]["start"] < 2 < screen["zooms"][0]["end"]
        shot(page, "demo")

        # A cursor takes hold of any layer where its motion begins and lets go where it ends.
        page.keyboard.press("Escape")
        make(page, "Circle")
        page.get_by_label(re.compile("^Record motion")).click()
        page.keyboard.press("Escape")
        page.keyboard.press("Shift+ArrowLeft")
        page.keyboard.press("Shift+ArrowRight")
        page.locator(".track[data-id='circle'] .head").click()
        page.keyboard.press("Shift+ArrowRight")
        for _ in range(12):
            page.keyboard.press(".")
        page.keyboard.press("Shift+ArrowRight")
        page.get_by_label("Stop recording motion").click()
        page.get_by_role("button", name="Add the cursor").click()
        settled(page)
        circle, cursor = layer_of(studio, "clip", "circle"), layer_of(studio, "clip", "cursor")
        held = cursor["clicks"][0]
        moved = [key for key in cursor["keys"]["x"] if held["t"] <= key["t"] <= held["until"]]
        assert [round(b["v"] - a["v"], 2) for a, b in zip(moved, moved[1:])] == [round(b["v"] - a["v"], 2) for a, b in zip(circle["keys"]["x"], circle["keys"]["x"][1:])]
        assert cursor["start"] + held["t"] == circle["start"] + circle["keys"]["x"][0]["t"]
        browser.close()


def test_the_row_starts_at_the_edge_in_full_screen(desk):
    """The Mac window says whether it is full screen; a stand-in for it answers here."""
    settings, studio, url, narro, wait = desk
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.add_init_script("window.isFull = false; window.__TAURI_INTERNALS__ = { invoke: async (name) => name.endsWith('is_fullscreen') ? window.isFull : null };")
        page.goto(url)
        back = page.get_by_role("button", name="Back", exact=True)
        expect(back).to_be_visible()
        page.wait_for_timeout(200)
        beside_lights = box_of(back)["x"]
        assert beside_lights > 70
        page.evaluate("window.isFull = true")
        page.set_viewport_size({"width": 1500, "height": 900})
        page.wait_for_timeout(200)
        assert box_of(back)["x"] == pytest.approx(8, abs=1)
        page.evaluate("window.isFull = false")
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(200)
        assert box_of(back)["x"] == beside_lights

        # The real window still says full screen at its last resize, and lets go of it half a second later without another.
        page.evaluate("window.isFull = true")
        page.set_viewport_size({"width": 1500, "height": 900})
        expect(page.locator("html[data-full]")).to_have_count(1)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(200)
        assert box_of(back)["x"] == pytest.approx(8, abs=1)
        page.wait_for_timeout(300)
        page.evaluate("window.isFull = false")
        expect(page.locator("html[data-full]")).to_have_count(0)
        assert box_of(back)["x"] == beside_lights
        browser.close()


def test_comments_as_in_folio(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    picture = tmp_path / "like this.png"
    Image.new("RGB", (60, 40), "#34c759").save(picture)

    def notes():
        return studio.read_talk("clip")["notes"]

    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        bar = page.locator("#comment-bar")
        field = bar.get_by_role("textbox")

        # With Region chosen the input is at the pointer and holds the caret; typing begins a comment on what is there.
        blank = on_frame(page, 900, 1600)
        page.mouse.move(*blank)
        page.keyboard.press("r")
        expect(bar).to_be_visible()
        box = box_of(bar)
        assert abs(box["x"] - blank[0] - 16) < 2 or box["x"] + box["width"] < blank[0]
        page.keyboard.type("Add a price here")

        # The agent saving the film meanwhile does not take the words away.
        path = studio.folder("clip") / "script" / "film.json"
        film = json.loads(path.read_text())
        path.write_text(json.dumps(film | {"background": "#222222"}))
        page.wait_for_timeout(900)
        expect(field).to_have_value("Add a price here")
        shot(page, "comment")
        page.keyboard.press("Enter")
        page.wait_for_timeout(400)
        [note] = notes()
        assert note["sent"] and note["region"] is None and abs(note["point"][0] - 900 / 1080) < 0.01
        assert told_near(note["place"], "point", 900, 1600) and "on blank space; nearest: " in note["place"] and "lower right" in note["place"]

        # A drag takes a box; leaving an empty input drops it, leaving a written one sends it.
        start, end = on_frame(page, 200, 1300), on_frame(page, 600, 1500)
        drag(page, start, end)
        expect(bar).to_be_visible()
        assert box_of(bar)["x"] - end[0] == pytest.approx(16, abs=1.5) and box_of(bar)["y"] - end[1] == pytest.approx(14, abs=1.5)
        page.keyboard.press("v")
        assert page.locator(".sketch .area").count() == 1
        field.fill("")
        page.mouse.click(*middle(page.locator("#tabs")))
        page.wait_for_timeout(300)
        assert page.locator(".sketch .area").count() == 0 and len(notes()) == 1
        page.keyboard.press("Escape")
        page.keyboard.press("r")
        drag(page, start, end)
        page.keyboard.type("Make room")
        bar.locator("input[type=file]").set_input_files(str(picture))
        expect(bar.locator(".files")).to_contain_text("like this.png")
        page.get_by_role("button", name="Claude", exact=True).click()
        page.wait_for_timeout(500)
        note = notes()[1]
        assert note["text"] == "Make room" and note["region"] == pytest.approx([200 / 1080, 1300 / 1920, 400 / 1080, 200 / 1920], abs=0.004)
        assert studio.attachment("clip", note["files"][0]["file"]).read_bytes() == picture.read_bytes()

        # A click takes the layer under it. Pen marks join the comment, and the eraser takes them out.
        hook = layer_of(studio, "clip", "hook")
        page.mouse.click(*on_frame(page, hook["x"], hook["y"]))
        page.get_by_role("button", name="Pen (P)").click()
        drag(page, on_frame(page, 200, 1000), on_frame(page, 700, 1100))
        drag(page, on_frame(page, 200, 1300), on_frame(page, 700, 1400))
        assert page.locator(".sketch .colours polyline").count() == 2
        page.get_by_role("button", name=re.compile("^Eraser")).click()
        drag(page, on_frame(page, 450, 1250), on_frame(page, 450, 1450))
        assert page.locator(".sketch .colours polyline").count() == 1
        field.fill("Bigger")
        page.keyboard.press("Enter")
        page.wait_for_timeout(400)
        note = notes()[2]
        assert note["layer"] == "hook" and len(note["drawing"]) == 1 and "over hook" in note["place"]

        # What the agent reads: the place, the frame, the part pointed at, and the file.
        told = narro("notes", "clip")
        assert told.count("what they point at: ") == 3 and "attached: " in told
        box = re.search(r"place: box x (\d+) to (\d+), y (\d+) to (\d+)", told[told.index("Make room") - 900:told.index("Make room")])
        assert [int(side) for side in box.groups()] == pytest.approx([200, 600, 1300, 1500], abs=4)

        # Only the open comment is drawn on the picture. An answer rings the bell on a closed card.
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Claude", exact=True).click()
        assert page.locator(".sketch .area").count() == 0
        card = page.locator(".card", has_text="Make room")
        narro("reply", "clip", notes()[1]["id"], "There is room now.")
        expect(card.locator(".bell")).to_have_count(1)
        card.click()
        assert page.locator(".sketch .area").count() == 1
        expect(card.locator(".bell")).to_have_count(0)
        page.get_by_label("Reply").fill("Thank you")
        page.keyboard.press("Enter")
        expect(card).to_contain_text("Thank you")
        shot(page, "comments")
        card.hover()
        card.get_by_role("button", name="Resolve").click()
        page.wait_for_timeout(300)
        assert notes()[1]["status"] == "done" and notes()[1]["replies"][-1]["text"] == "Thank you"

        # Back and Forward go where they went.
        page.get_by_role("button", name="All videos").click()
        page.get_by_role("button", name="Back", exact=True).click()
        page.wait_for_url("**/v/clip")
        page.get_by_role("button", name="Forward", exact=True).click()
        expect(page.locator("#home")).to_be_visible()
        browser.close()


def test_the_playhead_is_one_line_over_every_row(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        for _ in range(4):
            page.keyboard.press("Shift+ArrowRight")
        page.mouse.move(700, 300)
        settled(page)

        def column(x):
            page.screenshot(path=str(tmp_path / "now.png"))
            box = box_of(page.locator("#tracks"))
            picture = Image.open(tmp_path / "now.png").convert("L")
            return [picture.getpixel((round(x), y)) for y in range(round(box["y"]) + 18, round(box["y"] + box["height"]) - 1)]

        def playhead():
            return page.evaluate("document.getElementById('head').getBoundingClientRect().left")

        assert max(column(playhead())) < 110
        for _ in range(4):
            page.get_by_role("button", name="Zoom in").click()
        page.evaluate("document.getElementById('tracks').scrollLeft += 1e6")
        settled(page)
        names = box_of(page.locator(".track.scenes .head"))
        assert playhead() < names["x"] + names["width"]
        assert page.locator("#head").evaluate("node => getComputedStyle(node).visibility") == "hidden"
        browser.close()


def rows_of(page):
    """The timeline's own numbers: how far it is scrolled, how long a second is, and where the playhead stands from its left edge."""
    return page.evaluate("""() => {
      const tracks = document.getElementById("tracks");
      const names = 160;
      const film = parseFloat(document.querySelector(".inner").style.getPropertyValue("--wide"));
      const left = tracks.getBoundingClientRect().left + names;
      return { left, scrolled: tracks.scrollLeft, down: tracks.scrollTop, room: tracks.clientWidth - names, wide: film, playhead: document.getElementById("head").getBoundingClientRect().left - left };
    }""")


def time_at(page, x, duration=10):
    rows = rows_of(page)
    return (x - rows["left"] + rows["scrolled"]) / rows["wide"] * duration


def wheel(page, x, y, across, down, key=None):
    page.mouse.move(x, y)
    if key:
        page.keyboard.down(key)
    page.mouse.wheel(across, down)
    if key:
        page.keyboard.up(key)
    page.wait_for_timeout(120)


def tone(path, seconds, loud_from, loud_to):
    """A sound that is silent but for one stretch."""
    rate = 8000
    samples = bytearray()
    for index in range(int(seconds * rate)):
        loud = loud_from <= index / rate < loud_to and index % 20 < 10
        samples += (20000 if loud else 0).to_bytes(2, "little", signed=True)
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(bytes(samples))


@pytest.mark.parametrize("size", [(1440, 900), (720, 480)])
def test_the_timeline_hides_and_shows(desk, size):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    narro("render", "clip", "--summary", "First", "--draft")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        page.set_default_timeout(6000)
        page.add_init_script("window.__TAURI_INTERNALS__ = { invoke: async () => null };")
        page.goto(url + "v/clip")
        page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('[data-layer]')")
        settled(page)
        hide = page.get_by_role("button", name="Hide the timeline (H)")
        show = page.get_by_role("button", name="Show the timeline (H)")
        for mode, rows, clock in [("Edit", "#tracks", "#now"), ("Review", "#timeline", "#time")]:
            if mode == "Review":
                page.get_by_role("button", name="Mode: Edit").click()
                page.get_by_role("menuitem", name="Review").click()
                page.wait_for_timeout(500)
            picture = page.locator("#board" if mode == "Edit" else "#screen")
            before = box_of(picture)
            button = box_of(hide)
            panel = box_of(page.locator("#right-tools .icon").last)
            assert panel["x"] - button["x"] - button["width"] == pytest.approx(2, abs=0.5) and button["width"] == 32
            overlaps = page.evaluate("""() => {
              const boxes = [...document.querySelectorAll("#top button")].map((button) => button.getBoundingClientRect());
              return boxes.some((box, index) => index && box.left < boxes[index - 1].right - 0.5) || boxes.at(-1).right > innerWidth;
            }""")
            assert not overlaps, mode
            hide.click()
            page.wait_for_timeout(200)
            assert show.get_attribute("aria-expanded") == "false" and show.get_attribute("data-tip")
            assert not page.locator(rows).is_visible()
            assert box_of(picture)["height"] > before["height"] + 50
            shot(page, f"hidden-{mode}-{size[0]}")

            # Play and the time stay where they were.
            page.locator("#dock-top" if mode == "Edit" else "#transport").get_by_role("button", name=re.compile("^Play \\(")).click()
            page.wait_for_timeout(500)
            page.keyboard.press(" ")
            assert float(page.locator(f"{clock} b").inner_text().split(":")[1]) > 0.1
            page.reload()
            page.wait_for_selector("#right-tools .icon")
            expect(show).to_be_visible()
            page.wait_for_timeout(400)
            page.keyboard.press("h")
            expect(hide).to_be_visible()
            if mode == "Edit":
                assert page.locator(rows).is_visible()
            page.wait_for_timeout(200)
        browser.close()


def test_the_timeline_is_dragged_taller(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    narro("render", "clip", "--summary", "First", "--draft")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        dock = page.locator("#dock")
        first = box_of(dock)
        edge = (first["x"] + 300, first["y"])
        page.mouse.move(*edge)
        page.mouse.down()
        for up in (40, 90, 140):
            page.mouse.move(edge[0], edge[1] - up, steps=2)
            page.wait_for_timeout(80)
            assert box_of(dock)["y"] == pytest.approx(first["y"] - up, abs=1.5)
            board = box_of(page.locator("#board"))
            assert board["y"] + board["height"] <= box_of(dock)["y"]
        shot(page, "taller")
        page.mouse.move(edge[0], 5, steps=3)
        page.mouse.up()
        page.wait_for_timeout(200)
        assert box_of(dock)["height"] == 900 - 248
        page.reload()
        page.wait_for_timeout(600)
        assert box_of(dock)["height"] == 900 - 248

        # A small window holds it to what fits, and the large one has it back.
        page.set_viewport_size({"width": 1000, "height": 500})
        page.wait_for_timeout(200)
        assert box_of(dock)["height"] == 500 - 248
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(200)
        top = box_of(dock)
        assert top["height"] == 900 - 248
        drag(page, (top["x"] + 300, top["y"]), (top["x"] + 300, 890))
        assert box_of(dock)["height"] == 148
        top = box_of(dock)
        page.mouse.dblclick(top["x"] + 300, top["y"])
        assert box_of(dock)["height"] == first["height"]

        # The review's pictures grow with their panel.
        page.get_by_role("button", name="Mode: Edit").click()
        page.get_by_role("menuitem", name="Review").click()
        page.wait_for_timeout(500)
        pictures = page.locator("#strip-pictures")
        assert box_of(pictures)["height"] == 48
        review = box_of(page.locator("#review-dock"))
        drag(page, (review["x"] + 300, review["y"]), (review["x"] + 300, review["y"] - 60))
        page.wait_for_timeout(200)
        assert box_of(pictures)["height"] == 108
        shot(page, "review-taller")
        browser.close()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_many_rows_scroll_between_the_scenes_and_the_music(desk, tmp_path, theme):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.evaluate(f"localStorage.setItem('narro.look', '\"{theme}\"')")
        page.reload()
        page.wait_for_selector(".track[data-id]")
        page.keyboard.press("Meta+a")
        page.keyboard.press("Meta+d")
        page.keyboard.press("Meta+a")
        page.keyboard.press("Meta+d")
        page.keyboard.press("Escape")
        for _ in range(4):
            page.keyboard.press("Shift+ArrowRight")
        settled(page)
        tracks = page.locator("#tracks")
        assert page.locator(".track[data-id]").count() == 16
        assert tracks.evaluate("node => node.offsetWidth - node.clientWidth") == 10
        box = box_of(tracks)

        def look():
            page.mouse.move(700, 300)
            page.wait_for_timeout(150)
            page.screenshot(path=str(tmp_path / "now.png"))
            return Image.open(tmp_path / "now.png").convert("L")

        def thumb(picture):
            """Where the scroll bar's handle is drawn, down its own column."""
            x = round(box["x"] + box["width"] - 5)
            shades = [picture.getpixel((x, y)) for y in range(round(box["y"]) + 2, round(box["y"] + box["height"]) - 2)]
            rest = max(set(shades), key=shades.count)
            strong = max(abs(shade - picture.getpixel((round(box["x"]) + 100, round(box["y"]) + 4))) for shade in shades)
            return strong > 15, shades, rest

        before = look()
        assert thumb(before)[0]
        still = [page.locator(".ruler"), page.locator(".track.scenes"), page.locator(".track.sound")]
        places = [box_of(each)["y"] for each in still]
        row = box_of(page.locator(".track[data-id]").first)
        wheel(page, 800, row["y"] + 20, 0, 120)
        assert rows_of(page)["down"] > 60
        assert [box_of(each)["y"] for each in still] == places
        after = look()
        assert thumb(after)[0] and thumb(after)[1] != thumb(before)[1]
        shot(page, f"scrolled-{theme}")

        # The playhead is still one unbroken line, over the ruler, the scenes, every row and the music.
        x = round(rows_of(page)["left"] + rows_of(page)["playhead"])
        column = [after.getpixel((x, y)) for y in range(round(box["y"]) + 18, round(box["y"] + box["height"]) - 1)]
        assert max(column) < 110 if theme == "light" else min(column) > 145
        browser.close()


def test_a_closer_look_at_part_of_the_film(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        lane = box_of(page.locator(".track.rest .lane"))
        x, y = lane["x"] + 450, lane["y"] + 10
        fit = rows_of(page)["wide"]

        # Command or Control and the wheel zoom around the pointer.
        for key in ["Meta", "Control"]:
            moment = time_at(page, x)
            for _ in range(5):
                wheel(page, x, y, 0, -30, key)
            assert time_at(page, x) == pytest.approx(moment, abs=0.02)
        close = rows_of(page)["wide"]
        assert close > fit * 10
        wheel(page, x, y, 200, 0)
        assert rows_of(page)["scrolled"] > 100

        # A pinch in the app comes as a gesture.
        moment = time_at(page, x)
        page.evaluate("""([x, y]) => {
          const tracks = document.getElementById("tracks");
          for (const [kind, scale] of [["gesturestart", 1], ["gesturechange", 0.8], ["gesturechange", 0.5]]) tracks.dispatchEvent(Object.assign(new Event(kind, { bubbles: true, cancelable: true }), { scale, clientX: x, clientY: y }));
        }""", [x, y])
        page.wait_for_timeout(100)
        assert rows_of(page)["wide"] == pytest.approx(close / 2, rel=0.01)
        assert time_at(page, x) == pytest.approx(moment, abs=0.02)

        # Shift Z shows all of it, and again goes back in at the playhead.
        page.keyboard.press("Shift+z")
        assert rows_of(page)["wide"] == pytest.approx(fit, abs=1)
        assert page.locator("#tracks").evaluate("node => node.scrollWidth <= node.clientWidth")
        page.mouse.click(lane["x"] + 500, lane["y"] + 10)
        page.keyboard.press("Shift+z")
        rows = rows_of(page)
        assert rows["wide"] == pytest.approx(close / 2, rel=0.01) and rows["playhead"] == pytest.approx(rows["room"] / 2, abs=3)

        # The keys, the buttons and the slider keep the playhead where it is.
        for act in [lambda: page.keyboard.press("Meta+-"), lambda: page.get_by_role("button", name="Zoom out").click(), lambda: page.keyboard.press("Meta+="), lambda: page.get_by_role("button", name="Zoom in").click()]:
            wide = rows_of(page)["wide"]
            act()
            now = rows_of(page)
            assert now["wide"] != wide and now["playhead"] == pytest.approx(rows["playhead"], abs=3)
        slider = page.get_by_label("Zoom of the timeline")
        box = box_of(slider)
        page.mouse.move(*middle(slider))
        page.mouse.down()
        seen = []
        for across in (0.6, 0.75, 0.9):
            page.mouse.move(box["x"] + box["width"] * across, box["y"] + box["height"] / 2)
            page.wait_for_timeout(60)
            seen.append(rows_of(page)["wide"])
        page.mouse.up()
        assert seen == sorted(seen) and seen[0] < seen[2]
        assert rows_of(page)["playhead"] == pytest.approx(rows["playhead"], abs=4)
        page.keyboard.press("Shift+z")
        assert float(slider.input_value()) == 0

        # Z fills the rows with the scene at the playhead, or with the layer that is chosen.
        page.mouse.click(lane["x"] + 0.4 * fit, lane["y"] + 10)
        page.keyboard.press("z")
        rows = rows_of(page)
        assert time_at(page, rows["left"] + 24) == pytest.approx(3, abs=0.02) and time_at(page, rows["left"] + rows["room"] - 24) == pytest.approx(5.5, abs=0.02)
        page.locator(".track[data-id='close'] .head").click() if page.locator(".track[data-id='close']").count() else page.locator(".track[data-id] .head").last.click()
        page.get_by_role("button", name=re.compile("^Zoom to what is chosen")).click()
        rows = rows_of(page)
        assert time_at(page, rows["left"] + 24) == pytest.approx(8, abs=0.02)
        shot(page, "closer")
        browser.close()


def test_the_rows_go_along_with_the_playhead(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        for _ in range(6):
            page.keyboard.press("Meta+=")
        rows = rows_of(page)
        second = rows["wide"] / 10
        shown = rows["room"] / second
        assert shown < 1.5

        # Playing turns the page; the playhead never leaves the rows.
        page.keyboard.press(" ")
        for _ in range(12):
            page.wait_for_timeout(150)
            assert -1 <= rows_of(page)["playhead"] <= rows["room"]
        assert rows_of(page)["scrolled"] > 100

        # Whoever scrolls away to look elsewhere is left there.
        page.evaluate("document.getElementById('tracks').scrollLeft = 6 * %f" % second)
        page.wait_for_timeout(500)
        assert rows_of(page)["scrolled"] == pytest.approx(6 * second, abs=2)
        page.keyboard.press(" ")
        page.wait_for_timeout(100)

        # A step to a moment out of view brings it into view.
        page.keyboard.press("Home")
        assert rows_of(page)["playhead"] == pytest.approx(0, abs=1)
        for _ in range(3):
            page.keyboard.press("'")
        rows = rows_of(page)
        assert 0 <= rows["playhead"] <= rows["room"]

        # A bar held at the end of the rows scrolls them on, and stays under the pointer.
        page.keyboard.press("Home")
        page.wait_for_timeout(150)
        bar = page.locator(".track[data-id='hook'] .bar")
        box = box_of(bar)
        held = (rows["left"] + 200, box["y"] + 12)
        page.mouse.move(*held)
        page.mouse.down()
        page.mouse.move(rows["left"] + rows["room"] - 4, held[1], steps=5)
        page.wait_for_timeout(700)
        rows = rows_of(page)
        assert rows["scrolled"] > 100
        page.mouse.move(rows["left"] + 400, held[1], steps=4)
        page.wait_for_timeout(100)
        rows = rows_of(page)
        page.keyboard.down("Meta")
        page.mouse.move(rows["left"] + 401, held[1])
        page.wait_for_timeout(100)
        start = box_of(bar)["x"]
        page.mouse.up()
        page.keyboard.up("Meta")
        assert rows["left"] + 401 - start == pytest.approx(200, abs=second / 30 + 2)
        settled(page)
        assert layer_of(studio, "clip", "hook")["start"] > 0.4
        browser.close()


def test_only_what_changed_is_drawn_again(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.locator(".track[data-id='hook'] .bar").click()
        settled(page)

        def known():
            page.evaluate("for (const node of document.querySelectorAll('#tracks *, #design *, #music *, #strip *, #dock-top *')) node.known = true")

        def made_again():
            """The rows, the parts of the panel and the lines in them that are new since the last look."""
            found = page.evaluate("""() => {
              const names = new Set();
              for (const node of document.querySelectorAll("#tracks *, #design *, #music *, #strip *, #dock-top *")) {
                if (node.known) continue;
                const place = node.closest(".track[data-id], .line, .section, .track, #music, #strip, #dock-top");
                names.add(place.dataset.id ?? (place.id || place.querySelector("input, .fold")?.getAttribute("aria-label") || place.className));
              }
              return [...names].sort();
            }""")
            known()
            return found

        # Something moved on the picture makes only its own two numbers again, and the server's answer nothing.
        known()
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        settled(page)
        assert made_again() == ["X", "Y"]
        assert page.get_by_label("X", exact=True).input_value() == str(round(layer_of(studio, "clip", "hook")["x"]))

        # A bar dragged along the time is the same bar in another place.
        x, y = middle(page.locator(".track[data-id='hook'] .bar"))
        drag(page, (x, y), (x + 60, y))
        settled(page)
        assert made_again() == []
        assert layer_of(studio, "clip", "hook")["start"] > 0.1

        # Another scale moves every row and makes none again; only the numbers on the ruler are new.
        before = box_of(page.locator(".track[data-id='hook'] .bar"))["width"]
        page.keyboard.press("Meta+=")
        page.wait_for_timeout(100)
        assert box_of(page.locator(".track[data-id='hook'] .bar"))["width"] == pytest.approx(before * 1.5, rel=0.01)
        assert set(made_again()) <= {"track ruler"}

        # A row in another place is the same row, lying still.
        rows = page.locator(".track[data-id]")
        order = rows.evaluate_all("rows => rows.map(row => row.dataset.id)")
        x, y = middle(page.locator(".track[data-id='hook'] .head .name"))
        way = 1 if order[0] == "hook" else -1
        drag(page, (x, y), (x, y + 26 * way))
        settled(page)
        moved = rows.evaluate_all("rows => rows.map(row => row.dataset.id)")
        assert moved.index("hook") == order.index("hook") + way
        assert made_again() == []
        assert rows.evaluate_all("rows => rows.every(row => !row.style.transform && row.className === 'track')")

        # Words that are no number give way to the number again.
        field = page.get_by_label("X", exact=True)
        value = field.input_value()
        field.fill("far")
        field.press("Enter")
        settled(page)
        assert page.get_by_label("X", exact=True).input_value() == value
        browser.close()


def test_a_time_or_a_frame_is_typed_to_go_there(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        now = page.locator("#now")
        field = page.get_by_label("Time or frame to go to")
        for words, shown in [("4.5", "0:04.50"), ("0:02.2", "0:02.20"), ("90f", "0:03.00"), ("+10", "0:03.33"), ("-10f", "0:03.00"), ("+1.5", "0:04.50"), ("3:00", "0:09.97"), ("-600", "0:00.00")]:
            now.click()
            expect(field).to_be_focused()
            field.fill(words)
            field.press("Enter")
            expect(now).to_have_text(f"{shown} / 0:10.00")

        # Words that name no moment, Escape and a click elsewhere leave the playhead where it is.
        for leave in [lambda: (field.fill("soon"), field.press("Enter")), lambda: (field.fill("5"), field.press("Escape")), lambda: (field.fill("5"), page.mouse.click(*middle(page.locator("#dock-top"))))]:
            now.click()
            leave()
            expect(field).to_have_count(0)
            expect(now).to_have_text("0:00.00 / 0:10.00")

        # The time stands still while it is typed, and runs again with the film.
        page.keyboard.press(" ")
        page.wait_for_timeout(400)
        now.click()
        value = field.input_value()
        page.wait_for_timeout(300)
        assert value != "0:00.00" and field.input_value() == value
        shot(page, "time-typed")
        field.press("Escape")
        now.focus()
        page.keyboard.press("Enter")
        expect(field).to_be_focused()
        field.fill("2")
        field.press("Enter")
        page.keyboard.press(" ")
        page.wait_for_timeout(500)
        page.keyboard.press(" ")
        assert now.inner_text() > "0:02.10"
        browser.close()


def test_a_marked_stretch(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        now = lambda: float(page.locator("#now b").inner_text().split(":")[1])

        # The arrows and ; ' go from cut to cut.
        page.keyboard.press("ArrowDown")
        assert now() == 3
        page.keyboard.press("'")
        assert now() == 5.5
        page.keyboard.press(";")
        page.keyboard.press("ArrowUp")
        assert now() == 0
        page.keyboard.press("'")

        # I and O mark; L and play stay inside.
        page.keyboard.press("i")
        for _ in range(12):
            page.keyboard.press(".")
        page.keyboard.press("o")
        page.wait_for_timeout(80)
        band = page.locator(".stretch")
        box = box_of(band)
        assert time_at(page, box["x"]) == pytest.approx(3, abs=0.02) and time_at(page, box["x"] + box["width"]) == pytest.approx(3.4, abs=0.02)
        page.keyboard.press("l")
        page.keyboard.press("Home")
        page.keyboard.press(" ")
        seen = []
        for _ in range(12):
            page.wait_for_timeout(100)
            seen.append(now())
        page.keyboard.press(" ")
        assert min(seen) >= 2.99 and max(seen) <= 3.41 and seen != sorted(seen), seen

        # Its end is dragged, live, and lands on the next cut, with a line there meanwhile.
        rows = rows_of(page)
        cut = rows["left"] + 0.55 * rows["wide"]
        page.mouse.move(box["x"] + box["width"] - 3, box["y"] + 10)
        page.mouse.down()
        page.mouse.move(cut - 40, box["y"] + 10, steps=4)
        page.wait_for_timeout(80)
        assert box_of(band)["width"] > box["width"] + 50 and not page.locator("#pull").is_visible()
        page.mouse.move(cut - 6, box["y"] + 10, steps=2)
        page.wait_for_timeout(80)
        assert box_of(page.locator("#pull"))["x"] == pytest.approx(cut, abs=1)
        shot(page, "stretch")
        page.mouse.up()
        assert not page.locator("#pull").is_visible()
        wide = box_of(band)
        assert time_at(page, wide["x"] + wide["width"]) == pytest.approx(5.5, abs=0.01)

        # Esc unmarks it. Shift and a drag on the ruler marks another.
        page.keyboard.press("Escape")
        expect(band).to_have_count(0)
        page.keyboard.down("Shift")
        drag(page, (rows["left"] + 100, box["y"] + 10), (rows["left"] + 300, box["y"] + 10))
        page.keyboard.up("Shift")
        page.wait_for_timeout(80)
        assert box_of(band)["width"] == pytest.approx(200, abs=8)

        # N stops the snapping, for the timeline too.
        page.keyboard.press("n")
        assert page.get_by_role("button", name="Snap (N)").get_attribute("aria-pressed") == "false"
        browser.close()


def test_time_is_taken_out_and_put_in(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    path = studio.folder("clip") / "script" / "film.json"
    film = json.loads(path.read_text())
    film["layers"].append({"id": "back", "name": "Back", "type": "shape", "start": 0, "end": 10, "x": 540, "y": 960, "keys": {"opacity": [{"t": 0, "v": 0.2}, {"t": 4, "v": 0.5}, {"t": 9, "v": 1}]}, "style": {"form": "rect", "width": 1080, "height": 1920, "fill": "#222222"}})
    film["layers"].append({"id": "stay", "name": "Stay", "type": "shape", "start": 6, "end": 7, "x": 540, "y": 960, "locked": True, "style": {"form": "rect", "width": 100, "height": 100, "fill": "#444444"}})
    path.write_text(json.dumps(film))
    narro("music", "clip", "--style", "calm")
    sound = tmp_path / "talk.wav"
    tone(sound, 10, 4, 5)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.set_input_files("#file", str(sound))
        page.wait_for_selector(".track[data-id='audio']")
        settled(page)
        page.keyboard.press("Escape")

        # A sound's own row shows where it is loud.
        page.wait_for_selector(".track[data-id='audio'] .wave")
        heights = page.locator(".track[data-id='audio'] .wave").evaluate("""canvas => {
          const pen = canvas.getContext("2d");
          const tall = (from, to) => {
            let most = 0;
            for (let x = Math.round(canvas.width * from); x < canvas.width * to; x += 1) {
              const drawn = pen.getImageData(x, 0, 1, canvas.height).data.filter((_, index) => index % 4 === 3 && _ > 0).length;
              most = Math.max(most, drawn);
            }
            return most;
          };
          return [tall(0.1, 0.35), tall(0.42, 0.48), tall(0.55, 0.9)];
        }""")
        assert heights[1] > 8 * max(heights[0], heights[2], 1) or heights[1] > 10 > 3 >= max(heights[0], heights[2]), heights
        shot(page, "sound-in-its-row")

        # An effect after the cut comes along with it.
        page.get_by_role("button", name="Music", exact=True).click()
        for _ in range(9):
            page.keyboard.press("Shift+ArrowRight")
        page.get_by_role("button", name="Whoosh").click()
        settled(page)
        music = studio.folder("clip") / "script" / "music.json"
        assert score_with_hits(studio, "clip")["hits"][0]["at"] == 9
        before = studio.film("clip")

        # The scene from 3 to 5.5 s goes, from every row.
        page.keyboard.press("Home")
        page.keyboard.press("'")
        page.keyboard.press("i")
        page.keyboard.press("'")
        page.keyboard.press("o")
        page.keyboard.press("Shift+Backspace")
        settled(page)
        after = studio.film("clip")
        assert after["duration"] == 7.5
        assert [(scene["name"], scene["start"]) for scene in after["scenes"]] == [("Hook", 0), ("Point 2", 3), ("Close", 5.5)]
        assert layer_of(studio, "clip", "point-1") is None and layer_of(studio, "clip", "point-2")["start"] == 3
        back = layer_of(studio, "clip", "back")
        assert back["end"] == 7.5 and [(key["t"], key["v"]) for key in back["keys"]["opacity"]] == [(0, 0.2), (6.5, 1)]
        assert layer_of(studio, "clip", "stay")["start"] == 6
        first, second = layer_of(studio, "clip", "audio"), layer_of(studio, "clip", "audio-2")
        assert (first["start"], first["end"], second["start"], second["end"], second["from"]) == (0, 3, 3, 7.5, 5.5)
        assert json.loads(music.read_text())["hits"][0]["at"] == 6.5
        expect(page.locator("#toast")).to_contain_text("2.50 s taken out of every row")
        shot(page, "taken-out")

        # One press takes all of it back.
        page.keyboard.press("Meta+z")
        settled(page)
        assert studio.film("clip") == before and json.loads(music.read_text())["hits"][0]["at"] == 9

        # A second put in moves what comes later, and what runs across gets longer.
        ruler = box_of(page.locator(".ruler .lane"))
        rows = rows_of(page)
        page.mouse.click(ruler["x"] + 0.3 * rows["wide"], ruler["y"] + 10, button="right")
        page.get_by_role("menuitem", name="Put a second in here").click()
        settled(page)
        longer = studio.film("clip")
        assert longer["duration"] == 11 and [scene["start"] for scene in longer["scenes"]] == [0, 4, 6.5, 9]
        assert layer_of(studio, "clip", "hook")["end"] == 3 and layer_of(studio, "clip", "point-1")["start"] == 4
        assert [key["t"] for key in layer_of(studio, "clip", "back")["keys"]["opacity"]] == [0, 5, 10]
        page.keyboard.press("Meta+z")
        settled(page)
        assert studio.film("clip") == before

        # A layer's own menu, and its time moved by a frame.
        page.locator(".track[data-id='point-2'] .bar").click(button="right")
        shot(page, "layer-menu")
        page.get_by_role("menuitem", name="Take its time out of every row").click()
        settled(page)
        assert studio.film("clip")["duration"] == 7.5
        page.keyboard.press("Meta+z")
        settled(page)
        page.locator(".track[data-id='point-2'] .head").click()
        page.keyboard.press("Alt+ArrowRight")
        settled(page)
        point = layer_of(studio, "clip", "point-2")
        assert (point["start"], point["x"]) == (5.533, layer_of(studio, "clip", "point-1")["x"])
        browser.close()


def comment_at(page, url, name, frame, end=None):
    op = {
        "kind": "note",
        "id": name,
        "v": 0,
        "frame": frame,
        "end": end,
        "text": f"About {name}",
        "place": "",
        "drawing": [],
        "files": [],
    }
    assert page.request.post(f"{url}api/v/clip/op", data=op).ok


def test_a_scene_ends_or_begins_at_the_playhead(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    path = studio.folder("clip") / "script" / "film.json"
    film = json.loads(path.read_text())
    for layer in film["layers"]:
        if layer["id"] == "point-1":
            layer["out"] = {"kind": "fade", "seconds": 0.3}
    film["layers"].append({"id": "back", "name": "Back", "type": "shape", "start": 0, "end": 10, "x": 540, "y": 960, "keys": {"opacity": [{"t": 0, "v": 0.2}, {"t": 9, "v": 1}]}, "style": {"form": "rect", "width": 1080, "height": 1920, "fill": "#222222"}})
    path.write_text(json.dumps(film))
    hits = [{"at": 1, "sound": "pop"}, {"at": 5.2, "sound": "pop"}, {"at": 9, "sound": "whoosh"}]
    music = studio.folder("clip") / "script" / "music.json"
    music.write_text(json.dumps({"style": "calm", "seed": 1, "level": 0, "hits": hits}))
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        for name, frame, end in [("comment-early", 60, None), ("comment-in-the-cut", 160, None), ("comment-long", 120, 200), ("comment-late", 270, None)]:
            comment_at(page, url, name, frame, end)
        expect(page.locator(".comment")).to_have_count(4)
        fps = film["fps"]
        assert fps == 30

        def everything():
            places = {note["id"]: (note["frame"], note["end"]) for note in studio.read_talk("clip")["notes"]}
            return studio.film("clip"), json.loads(music.read_text())["hits"], places

        def holds(film, hits, places):
            """What the disk comes to; an edit waits for the answer to the one before it."""
            for _ in range(60):
                if everything() == (film, hits, places):
                    return
                page.wait_for_timeout(50)
            assert everything() == (film, hits, places)

        def go(seconds):
            page.locator("#now").click()
            page.get_by_label("Time or frame to go to").fill(str(seconds))
            page.keyboard.press("Enter")

        before = everything()
        edits, kept, _ = resize(before[0], hits, "Point 1", 2)
        shorter = (films.change(before[0], edits), kept, {"comment-early": (60, None), "comment-in-the-cut": (150, None), "comment-long": (120, 185), "comment-late": (255, None)})
        assert shorter[0]["duration"] == 9.5 and kept[-1]["at"] == 8.5

        # W ends the scene at the playhead, by the rules of `narro scene`; one Undo brings back layers, scenes, effects and comments.
        go(5)
        page.keyboard.press("w")
        expect(page.locator("#toast")).to_contain_text("“Point 1” ends 0.50 s sooner")
        holds(*shorter)
        shot(page, "scene-ended")
        page.keyboard.press("Meta+z")
        holds(*before)
        page.keyboard.press("Meta+Shift+z")
        holds(*shorter)
        page.keyboard.press("Meta+z")
        holds(*before)

        # So does the scene's menu, and the menu of the scene's picture at the left; a scene the playhead is not in offers neither.
        page.locator(".chapter", has_text="Point 1").click()
        page.get_by_role("menuitem", name="End the scene here").click()
        holds(*shorter)
        page.get_by_role("button", name="Undo", exact=True).last.click()
        holds(*before)
        page.locator(".slide").nth(1).click(button="right")
        page.get_by_role("menuitem", name="End the scene here").click()
        holds(*shorter)
        page.keyboard.press("Meta+z")
        holds(*before)
        page.locator(".chapter", has_text="Close").click()
        expect(page.get_by_role("menuitem", name="Rename")).to_be_visible()
        expect(page.get_by_role("menuitem", name="End the scene here")).to_have_count(0)
        page.keyboard.press("Escape")

        # A scene's right edge is dragged, and what follows moves along while it is.
        chip = box_of(page.locator(".chapter", has_text="Point 1"))
        second = rows_of(page)["wide"] / 10
        held = (chip["x"] + chip["width"] - 2, chip["y"] + 10)
        for seconds, scene in [(-0.5, 2), (1, 3.5)]:
            follows = box_of(page.locator(".track[data-id='close'] .bar" if layer_of(studio, "clip", "close") else ".track[data-id='point-2'] .bar"))["x"]
            page.mouse.move(*held)
            page.mouse.down()
            page.keyboard.down("Meta")
            page.mouse.move(held[0] + seconds * second, held[1], steps=8)
            page.wait_for_timeout(100)
            now = box_of(page.locator(".track[data-id='close'] .bar" if layer_of(studio, "clip", "close") else ".track[data-id='point-2'] .bar"))["x"]
            assert now - follows == pytest.approx(seconds * second, abs=second / fps + 1)
            page.mouse.up()
            page.keyboard.up("Meta")
            page.wait_for_timeout(400)
            made = everything()
            edits, kept, _ = resize(before[0], hits, "Point 1", scene)
            assert (made[0], made[1]) == (films.change(before[0], edits), kept)
            page.keyboard.press("Meta+z")
            holds(*before)

        # Q takes out what the scene shows before the playhead.
        go(3.5)
        page.keyboard.press("q")
        page.wait_for_timeout(500)
        made = everything()
        assert made[0]["duration"] == 9.5 and [scene["start"] for scene in made[0]["scenes"]] == [0, 3, 5, 7.5]
        assert (layer_of(studio, "clip", "point-1")["start"], layer_of(studio, "clip", "point-1")["end"]) == (3, 5)
        page.keyboard.press("Meta+z")
        holds(*before)
        browser.close()


def test_what_a_split_cut_off_goes_without_a_hole(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    path = studio.folder("clip") / "script" / "film.json"
    film = json.loads(path.read_text())
    for layer in film["layers"]:
        if layer["id"] == "point-1":
            layer["out"] = {"kind": "fade", "seconds": 0.3}
    path.write_text(json.dumps(film))
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        before = studio.film("clip")
        shorter = films.change(before, resize(before, [], "Point 1", 2)[0])
        toast = page.locator("#toast")

        def holds(film):
            for _ in range(60):
                if studio.film("clip") == film:
                    return
                page.wait_for_timeout(50)
            assert studio.film("clip") == film

        def at_five():
            page.keyboard.press("Escape")
            page.locator("#now").click()
            page.get_by_label("Time or frame to go to").fill("5")
            page.keyboard.press("Enter")

        # What was split off is chosen: Delete or Command X ends the scene there, with the way out it had.
        for key in ["Delete", "Meta+x"]:
            at_five()
            page.keyboard.press("s")
            page.keyboard.press(key)
            holds(shorter)
            page.keyboard.press("Meta+z")
            page.wait_for_timeout(400)
            assert layer_of(studio, "clip", "point-1-2") is None and studio.film("clip")["duration"] == 10 and len(studio.film("clip")["layers"]) == len(before["layers"]) + 1
            page.keyboard.press("Meta+z")
            holds(before)

        # The split itself offers it, as one step.
        at_five()
        page.keyboard.press("s")
        toast.get_by_role("button", name="End the scene here").click()
        holds(shorter)
        page.keyboard.press("Meta+z")
        holds(before)

        # A trim leaves the time as it is, and offers to close the gap; one Undo then brings all of it back.
        for trim in ["key", "drag"]:
            at_five()
            bar = page.locator(".track[data-id='point-1'] .bar")
            bar.click()
            if trim == "key":
                page.keyboard.press("]")
            else:
                box = box_of(bar)
                drag(page, (box["x"] + box["width"] - 2, box["y"] + 11), (box["x"] + box["width"] - 2 - rows_of(page)["wide"] / 20, box["y"] + 11))
            expect(toast).to_contain_text("“Point 1” shows nothing for its last 0.50 s now.")
            page.wait_for_timeout(300)
            assert studio.film("clip")["duration"] == 10 and layer_of(studio, "clip", "point-1")["end"] == 5
            toast.get_by_role("button", name="Close the gap").click()
            holds(shorter)
            page.keyboard.press("Meta+z")
            holds(before)

        # A layer taken away elsewhere asks nothing, and a trim with nothing chosen says what to do.
        page.keyboard.press("Escape")
        page.keyboard.press("]")
        expect(toast).to_contain_text("press W to end the scene here")
        browser.close()


def test_a_recording_played_faster(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    ffmpeg = engine.tool(settings, "ffmpeg")
    take = tmp_path / "take.mp4"
    # Each frame is a little brighter than the last, and it sounds only from 4 to 5 s.
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "nullsrc=s=540x960:r=30:d=8,geq=lum='16+N*0.8':cb=128:cr=128", "-f", "lavfi", "-i", "aevalsrc='if(between(t,4,5),0.5*sin(3000*t),0)':d=8", "-pix_fmt", "yuv420p", "-c:a", "aac", str(take)], check=True)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.keyboard.press("Meta+a")
        page.keyboard.press("Backspace")
        page.set_input_files("#file", str(take))
        page.wait_for_selector(".track[data-id='video']")
        settled(page)
        assert layer_of(studio, "clip", "video")["end"] == 8
        page.locator(".track[data-id='video'] .bar").click(button="right")
        page.get_by_role("menuitem", name="Speed").click()
        page.get_by_role("menuitem", name="2×", exact=True).click()
        settled(page)
        video = layer_of(studio, "clip", "video")
        assert (video["speed"], video["start"], video["end"], video["from"]) == (2, 0, 4, 0)
        expect(page.locator(".track[data-id='video'] .bar")).to_contain_text("2× take")
        shot(page, "faster")

        # Cut in the middle, the second half goes on where the first one stopped.
        for _ in range(3):
            page.keyboard.press("Escape")
        page.keyboard.press("Home")
        for _ in range(3):
            page.keyboard.press("Shift+ArrowRight")
        page.keyboard.press("s")
        settled(page)
        assert layer_of(studio, "clip", "video-2")["from"] == 6
        browser.close()
    narro("render", "clip", "--summary", "Faster", "--draft")
    made = studio.folder("clip") / "versions" / "v001" / "video.mp4"

    def brightness(source, moment):
        return subprocess.run([ffmpeg, "-v", "error", "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout[0]

    for moment in (0.5, 1.5, 2.5, 3.5):
        assert brightness(made, moment + 0.01) == pytest.approx(brightness(take, moment * 2 + 0.01), abs=4), moment
    heard = subprocess.run([ffmpeg, "-v", "error", "-i", str(made), "-f", "s16le", "-ac", "1", "-ar", "8000", "-"], capture_output=True, check=True).stdout
    samples = memoryview(heard).cast("h")
    loud = [max(samples[round(at * 8000):round((at + 0.1) * 8000)]) for at in (1.5, 2.2, 3)]
    assert loud[1] > 10 * max(loud[0], loud[2], 1)


def test_comments_show_on_the_timeline(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        for _ in range(4):
            page.keyboard.press("Shift+ArrowRight")
        page.keyboard.press("r")
        page.mouse.move(*on_frame(page, 540, 900), steps=3)
        page.keyboard.type("Slower here")
        page.keyboard.press("Enter")
        page.get_by_role("button", name="Select (V)").click()
        slower = page.get_by_role("button", name="Comment: Slower here")
        expect(slower).to_be_visible()
        assert dot_time(page, slower) == pytest.approx(4, abs=0.05)
        page.keyboard.press("Home")
        settled(page)
        assert page.locator("#now b").inner_text() == "0:00.00"
        slower.click()
        assert page.locator("#now b").inner_text() == "0:04.00"
        expect(page.locator(".card.on")).to_contain_text("Slower here")
        browser.close()


def film_with_a_clip(settings, studio, narro, tmp_path):
    narro("new", "clip", "--title", "Clip")
    take = studio.folder("clip") / "script" / "media" / "take.mp4"
    take.parent.mkdir(exist_ok=True)
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=540x960:r=30:d=8", "-pix_fmt", "yuv420p", str(take)], check=True)
    path = studio.folder("clip") / "script" / "film.json"
    film = json.loads(path.read_text())
    layer = {
        "id": "take",
        "type": "video",
        "name": "take",
        "src": "media/take.mp4",
        "start": 0,
        "end": 8,
        "x": 540,
        "y": 960,
        "style": {
            "width": 1080,
            "height": 1920,
        },
    }
    film["duration"] = 8
    film["layers"] = [layer]
    path.write_text(json.dumps(film))


SLOW_CLIP = """() => {
  const clip = document.getElementById("film").contentDocument.querySelector("video");
  let from = 0, begun = performance.now(), landing = null, target = 0;
  window.jumps = 0;
  const at = () => (landing || clip.paused ? from : from + (performance.now() - begun) / 1000);
  Object.defineProperty(clip, "seeking", { get: () => Boolean(landing) });
  Object.defineProperty(clip, "currentTime", { get: at, set: (time) => {
    jumps += 1;
    from = at();
    target = time;
    clearTimeout(landing);
    landing = setTimeout(() => { landing = null; from = target; begun = performance.now(); clip.dispatchEvent(new Event("seeked")); }, 600);
  } });
  clip.addEventListener("play", () => (begun = performance.now()));
  window.late = () => Number(document.querySelector("#now b").textContent.split(":")[1]) - clip.currentTime;
}"""


def test_a_clip_that_is_late_catches_up(desk, tmp_path):
    """Jumps that take 0.6 s to land: one at a time, so the clip shows again and is in time."""
    settings, studio, url, narro, wait = desk
    film_with_a_clip(settings, studio, narro, tmp_path)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.wait_for_function("document.getElementById('film').contentDocument.querySelector('video').readyState === 4")
        # Going over to the light copy is a jump too, so it is over before they are counted.
        until = time.time() + 20
        while time.time() < until and page.evaluate("""async () => {
          const news = await fetch(document.getElementById("film").contentWindow.location.href + "clips").then((answer) => answer.json());
          return news.coming || news.newer.length > 0;
        }"""):
            page.wait_for_timeout(100)
        page.wait_for_timeout(600)
        for _ in range(3):
            page.keyboard.press("Shift+ArrowRight")
        page.evaluate(SLOW_CLIP)
        page.keyboard.press(" ")
        page.wait_for_timeout(2600)
        assert page.evaluate("jumps") <= 3
        assert abs(page.evaluate("late()")) < 0.3
        page.keyboard.press(" ")

        # Drawn along the ruler, the clip ends at the last place asked for.
        lane = box_of(page.locator("#tracks .ruler .lane"))
        page.evaluate("jumps = 0")
        drag(page, (lane["x"] + 40, lane["y"] + 8), (lane["x"] + 200, lane["y"] + 8), steps=30)
        page.wait_for_timeout(1600)
        assert page.evaluate("jumps") <= 3
        assert abs(page.evaluate("late()")) < 0.05
        browser.close()


def test_a_clip_that_ends_early_keeps_its_last_picture(desk, tmp_path):
    """A clip a fifth of a second ahead reaches its end before its layer does, and must not begin anew."""
    settings, studio, url, narro, wait = desk
    film_with_a_clip(settings, studio, narro, tmp_path)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.wait_for_function("document.getElementById('film').contentDocument.querySelector('video').readyState === 4")
        for _ in range(6):
            page.keyboard.press("Shift+ArrowRight")
        page.keyboard.press(" ")
        page.wait_for_timeout(700)
        seen = page.evaluate("""() => new Promise((done) => {
          // At the film's end another player may take this one's place, to go over to the light copy.
          const clip = () => document.getElementById("film").contentDocument.querySelector("video"), seen = [];
          clip().currentTime += 0.2;
          const look = () => (seen.push(clip().currentTime), seen.length < 120 ? requestAnimationFrame(look) : done(seen));
          setTimeout(look, 300);
        })""")
        assert min(seen) >= 6, min(seen)
        assert max(seen) > 7.9
        browser.close()


def test_the_picture_comes_when_the_server_was_away(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    film_with_a_clip(settings, studio, narro, tmp_path)
    refused = {
        "page": 0,
        "clip": 0,
    }

    def away(route):
        kind = "clip" if "/media/" in route.request.url else "page"
        if refused[kind] < 2:
            refused[kind] += 1
            return route.abort("connectionrefused")
        return route.continue_()

    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.route(re.compile(r"/stage/clip/($|\d+/media/)"), away)
        page.goto(f"{url}v/clip")
        page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('video')?.readyState === 4", timeout=20000)
        assert set(refused.values()) == {2}
        browser.close()


def dot_time(page, comment):
    return time_at(page, box_of(comment)["x"] + 9)


def test_comments_have_a_row_of_their_own(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        row = page.locator(".track.comments")
        assert row.count() == 0

        def write(number, frame, end, text):
            note = {
                "kind": "note",
                "id": f"{number:032x}",
                "v": 0,
                "frame": frame,
                "end": end,
                "text": text,
            }
            studio.apply("clip", note)
            return page.get_by_role("button", name=f"Comment: {text}")

        stretch = write(1, 60, 150, "The whole entrance is too fast")
        inside = write(2, 120, None, "Slower here")
        beside = write(3, 121, None, "And softer")
        fixed = write(4, 200, None, "A warmer grey")
        done = write(5, 240, None, "Louder")
        first = write(6, 0, None, "Begin on the picture")
        last = write(7, 299, None, "Hold the end")
        resolve = {
            "kind": "status",
            "note": f"{5:032x}",
            "status": "done",
        }
        studio.apply("clip", resolve)
        narro("reply", "clip", f"{4:032x}", "Warmer now.", "--fixed")
        expect(row.locator(".comment.done")).to_have_count(1)
        everyone = [stretch, inside, beside, fixed, done, first, last]
        expect(row.locator(".comment")).to_have_count(len(everyone))
        expect(row.locator(".head")).to_have_text("Comments")
        assert page.locator(".ruler button").count() == 0

        # Each stands at its moment, and none lies on another.
        def check_places():
            boxes = []
            for comment in everyone:
                boxes.append(box_of(comment))
            for index, one in enumerate(boxes):
                for other in boxes[index + 1:]:
                    assert one["x"] + one["width"] <= other["x"] or other["x"] + other["width"] <= one["x"] or one["y"] + one["height"] <= other["y"] or other["y"] + other["height"] <= one["y"]
            space = box_of(row)
            for each in boxes:
                assert each["width"] >= 15 and space["y"] <= each["y"] and each["y"] + each["height"] <= space["y"] + space["height"]
            for comment, moment in [(inside, 4), (beside, 121 / 30), (fixed, 200 / 30), (done, 8)]:
                assert dot_time(page, comment) == pytest.approx(moment, abs=0.03)
            start = box_of(stretch)["x"]
            long = stretch.evaluate("node => parseFloat(getComputedStyle(node, '::after').width)")
            assert time_at(page, start) == pytest.approx(2, abs=0.02) and time_at(page, start + long) == pytest.approx(5, abs=0.02)

        check_places()
        expect(stretch.locator("span")).to_have_text("The whole entrance is too fast")
        assert last.locator("span").count() == 0
        looks = set()
        for comment in [inside, fixed, done]:
            looks.add(comment.evaluate("node => { const dot = getComputedStyle(node, '::before'); return dot.backgroundColor + dot.boxShadow; }"))
        assert len(looks) == 3

        # A press on one goes to its moment and opens it; the chosen layer stays chosen.
        page.locator(".track[data-id='hook'] .head").click()
        page.mouse.click(*middle(stretch))
        assert page.locator("#now b").inner_text() == "0:02.00"
        expect(page.locator(".card.on")).to_contain_text("The whole entrance is too fast")
        expect(page.locator(".card.on")).to_be_visible()
        assert page.locator(".track[data-id='hook'] .bar.on").count() == 1
        page.get_by_role("button", name="Design", exact=True).click()
        stretch.click()
        expect(page.locator(".card.on")).to_be_visible()

        # The row goes along with zoom and scrolling; its name stays at the left.
        names = box_of(row.locator(".head"))["x"]
        for _ in range(3):
            page.get_by_role("button", name="Zoom in").click()
        check_places()
        lane = box_of(page.locator(".track[data-id='hook']"))
        apart = box_of(row)["y"] - lane["y"]
        wheel(page, 800, lane["y"] + 10, 150, 0)
        wheel(page, 800, lane["y"] + 10, 0, 40)
        rows = rows_of(page)
        assert rows["scrolled"] > 100 and rows["down"] > 20
        check_places()
        assert box_of(row)["y"] - box_of(page.locator(".track[data-id='hook']"))["y"] == apart
        assert box_of(row.locator(".head"))["x"] == names

        # Without room the words give way, and the dots stay apart.
        page.set_viewport_size({"width": 720, "height": 480})
        page.keyboard.press("Shift+z")
        page.wait_for_timeout(200)
        check_places()
        browser.close()


def test_the_playhead_stays_under_the_pointer_in_review(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    add_version(settings, studio, "clip", 1, "white")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.get_by_role("button", name="Mode: Edit").click()
        page.get_by_role("menuitem", name="Review").click()
        page.wait_for_function("document.getElementById('video').readyState >= 2 && !document.getElementById('video').seeking")
        strip = box_of(page.locator("#strip-pictures"))
        y = strip["y"] + strip["height"] / 2
        frame = strip["width"] / 120

        def at(part):
            page.mouse.move(strip["x"] + part * strip["width"], y)
            assert middle(page.locator("#playhead"))[0] == pytest.approx(strip["x"] + part * strip["width"], abs=frame)

        page.mouse.move(strip["x"] + 0.1 * strip["width"], y)
        page.mouse.down()
        for step in range(11, 60, 2):
            at(step / 100)

        # A seek that takes long, and one that is over before the page has heard of it.
        page.evaluate("Object.defineProperty(document.getElementById('video'), 'seeking', { configurable: true, get: () => true })")
        for part in (0.7, 0.8, 0.5):
            at(part)
        page.evaluate("Object.defineProperty(document.getElementById('video'), 'seeking', { configurable: true, get: () => false })")
        at(0.3)
        page.evaluate("delete document.getElementById('video').seeking")
        page.mouse.up()
        page.wait_for_function("!document.getElementById('video').seeking")
        page.wait_for_timeout(300)
        assert middle(page.locator("#playhead"))[0] == pytest.approx(strip["x"] + 0.3 * strip["width"], abs=frame)
        assert page.evaluate("document.getElementById('video').currentTime") == pytest.approx(1.2, abs=0.04)
        browser.close()


def test_esc_leaves_the_comment_tool_and_not_full_screen(desk):
    """The Mac window leaves full screen for an Esc the page did not use."""
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.evaluate("addEventListener('keydown', (event) => { window.used = event.defaultPrevented; })")
        field = page.locator("#comment-bar textarea")
        select = page.get_by_role("button", name="Select (V)")

        def escape():
            page.keyboard.press("Escape")
            return page.evaluate("window.used")

        assert not escape()
        for words in ("", "Half a thought"):
            for typing in (True, False):
                page.mouse.move(*on_frame(page, 900, 1600))
                page.keyboard.press("r")
                expect(field).to_be_focused()
                page.keyboard.type(words)
                if not typing:
                    field.evaluate("node => node.blur()")
                assert escape()
                expect(page.locator("#comment-bar")).to_be_hidden()
                expect(select).to_have_attribute("aria-pressed", "true")
                assert not escape()
        assert studio.read_talk("clip")["notes"] == []

        # A chosen layer is let go first.
        page.locator(".track[data-id='hook'] .head").click()
        assert escape()
        expect(page.locator(".bar.on")).to_have_count(0)
        assert not escape()
        browser.close()


def test_full_screen_plays_the_film_alone(desk):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        before = box_of(page.locator("#board"))
        page.keyboard.press("f")
        page.wait_for_timeout(700)
        board = box_of(page.locator("#board"))
        assert board["height"] > before["height"] and abs(board["height"] - page.evaluate("innerHeight")) < 2
        assert not page.locator("#top").is_visible() and not page.locator("#dock").is_visible()
        shot(page, "full-screen")
        page.keyboard.press(" ")
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        assert page.locator("#top").is_visible()
        assert float(page.locator("#now b").inner_text().split(":")[1]) > 0.2
        after = box_of(page.locator("#board"))
        assert abs(after["height"] - before["height"]) < 2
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


def test_a_shadow_has_a_width_and_a_darkness(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    film_with_a_clip(settings, studio, narro, tmp_path)
    with sync_playwright() as driver:
        browser, page = open_film(driver, settings, url, "clip")
        page.locator('#tracks [data-id="take"]').first.click()
        expect(page.get_by_label("Darkness", exact=True)).to_have_count(0)
        for label, value in (("Shadow", "22"), ("Darkness", "14")):
            page.get_by_label(label, exact=True).fill(value)
            page.keyboard.press("Enter")
        settled(page)
        assert layer_of(studio, "clip", "take")["style"]["shadow_strength"] == 0.14
        drawn = page.evaluate("getComputedStyle(document.getElementById('film').contentDocument.querySelector('[data-layer=take]')).boxShadow")
        assert drawn.startswith("rgba(0, 0, 0, 0.14)") and " 22px " in drawn, drawn
        browser.close()
