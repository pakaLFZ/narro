"""The top row and the window's own buttons, which Windows leaves to the page, looked at in a browser that says it is the app on each system."""
import json
import shutil

import pytest
from playwright.sync_api import expect, sync_playwright

from narro.cli import request
from test_edit import open_browser

AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0"
SHELL = """
window.asked = [];
window.maximised = false;
window.__TAURI_INTERNALS__ = { invoke: async (name) => {
  asked.push(name);
  if (name.endsWith("|internal_toggle_maximize")) { maximised = !maximised; dispatchEvent(new Event("resize")); }
  if (name === "agent_line") return "Use narro: run `narro skill` first.";
  return name.endsWith("|is_maximized") ? maximised : false;
} };
"""


def test_the_window_buttons_of_windows(desk, tmp_path):
    settings, studio, url, *_ = desk
    studio.start("clip", "Clip", "wide")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(user_agent=AGENT, viewport={"width": 1100, "height": 700})
        page.add_init_script(SHELL)
        page.goto(url + "v/clip")
        ours = page.locator("#window-buttons")
        maximise = ours.get_by_role("button", name="Maximise")
        expect(maximise).to_be_visible()
        for name in ("Minimise", "Maximise", "Close"):
            box = ours.get_by_role("button", name=name).bounding_box()
            assert (box["y"], box["width"], box["height"]) == (0, 46, 40)
        assert box["x"] + box["width"] == 1100
        expect(page.get_by_role("button", name="Undo (Ctrl+Z)")).to_be_visible()
        last = page.locator("#right-tools > :last-child").bounding_box()
        assert last["x"] + last["width"] <= 1100 - 3 * 46
        page.set_viewport_size({"width": 720, "height": 480})
        page.screenshot(path=str(tmp_path / "small.png"))
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.set_viewport_size({"width": 1100, "height": 700})
        page.locator("#tabs").get_by_role("button", name="Claude").click()
        page.screenshot(path=str(tmp_path / "agent.png"))
        page.get_by_role("button", name="Copy a line for your agent").click()
        expect(page.locator("#toast")).to_contain_text("Paste it to your agent")
        assert page.evaluate("navigator.clipboard.readText()") == "Use narro: run `narro skill` first."
        maximise.click()
        expect(ours.get_by_role("button", name="Restore")).to_be_visible()
        ours.get_by_role("button", name="Close").click()
        assert "plugin:window|close" in page.evaluate("asked")
        browser.close()


def test_a_browser_and_a_mac_have_no_such_buttons(desk):
    settings, _, url, *_ = desk
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page()
        page.goto(url)
        expect(page.locator("#left-tools")).to_be_visible()
        expect(page.locator("#window-buttons")).to_be_hidden()
        assert page.get_by_role("button", name="Copy a line for your agent").count() == 0
        browser.close()


SHELLS = {
    "browser": (None, None),
    "mac": (False, None),
    "mac, full screen": (True, None),
    "windows": (False, AGENT),
    "windows, full screen": (True, AGENT),
}
ROW = """() => {
  const boxes = [...document.querySelectorAll("#top .group > *, #window-buttons > button")].filter((each) => each.getClientRects().length).map((each) => [each.getBoundingClientRect(), each.ariaLabel ?? each.textContent]);
  boxes.sort((a, b) => a[0].left - b[0].left);
  const wrong = [];
  boxes.forEach(([box, name], index) => {
    if (index && box.left < boxes[index - 1][0].right - 0.1) wrong.push(`${name} lies on ${boxes[index - 1][1]}`);
    if (box.left < LEFT || box.right > innerWidth + 0.1) wrong.push(`${name} is outside`);
  });
  return [boxes.length, wrong];
}"""


@pytest.mark.parametrize("shell", SHELLS)
def test_no_button_of_the_row_touches_another(desk, shell):
    """At every width a window can have, with the most the row ever holds: a version of two digits, and a render under way."""
    settings, studio, url, narro, _ = desk
    full, agent = SHELLS[shell]
    narro("new", "page", "--title", "Page", "--poster")
    narro("new", "clip", "--title", "Clip")
    narro("render", "clip", "--summary", "First", "--draft")
    twelfth = studio.version_folder("clip", 12)
    shutil.copytree(studio.version_folder("clip", 1), twelfth)
    facts = json.loads((twelfth / "version.json").read_text())
    (twelfth / "version.json").write_text(json.dumps(facts | {"v": 12}))
    measure = ROW.replace("LEFT", "82" if shell == "mac" else "0")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(user_agent=agent, viewport={"width": 1440, "height": 600})
        if full is not None:
            page.add_init_script(f"window.__TAURI_INTERNALS__ = {{ invoke: async (name) => name.endsWith('|is_fullscreen') && {json.dumps(full)} }};")

        def sweep(what):
            for width in [*range(1440, 720, -12), 720]:
                page.set_viewport_size({"width": width, "height": 600})
                page.wait_for_function("(width) => innerWidth === width", arg=width)
                page.evaluate("() => new Promise(requestAnimationFrame)")
                count, wrong = page.evaluate(measure)
                assert count > 10 and wrong == [], f"{shell}, {what}, {width} px"

        page.goto(url + "v/page")
        expect(page.locator("#tools button").first).to_be_visible()
        sweep("a poster")
        page.goto(url + "v/clip")
        expect(page.locator("#tools button").first).to_be_visible()
        sweep("editing")
        request(url + "tell", {"type": "render", "slug": "clip", "percent": 100}).close()
        expect(page.locator(".rendering")).to_be_visible()
        sweep("editing while it renders")
        page.get_by_role("button", name="Mode: Edit").click()
        page.get_by_role("menuitem", name="Review").click()
        expect(page.get_by_role("button", name="Undo the last mark")).to_be_visible()
        sweep("reviewing while it renders")
        request(url + "tell", {"type": "render", "slug": "clip", "percent": None}).close()
        expect(page.locator(".rendering")).to_have_count(0)
        sweep("reviewing")
        browser.close()
