"""The window's own buttons, which Windows leaves to the page, looked at in a browser that says it is the app on Windows."""
from playwright.sync_api import expect, sync_playwright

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
        for width in (720, 900, 1039, 1040):
            page.set_viewport_size({"width": width, "height": 480})
            page.wait_for_function("(width) => innerWidth === width && document.querySelector('#right-tools > :last-child').getBoundingClientRect().right <= width - 3 * 46", arg=width)
            groups = page.evaluate("Array.from(document.querySelectorAll('#top .group'), (group) => [group.firstElementChild.getBoundingClientRect().left, group.lastElementChild.getBoundingClientRect().right])")
            assert groups[0][1] < groups[1][0] and groups[1][1] < groups[2][0]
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
