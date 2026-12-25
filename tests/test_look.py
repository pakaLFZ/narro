"""narro looks as folio's desktop app does: each control against the values read from folio itself (folio_look.json)."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

FOLIO = json.loads((Path(__file__).parent / "folio_look.json").read_text())
READ = """([selector, names]) => {
  const node = document.querySelector(selector);
  if (!node) return null;
  const style = getComputedStyle(node);
  const box = node.getBoundingClientRect();
  const places = { width: box.width, height: box.height, top: box.top, bottom: Math.round(innerHeight - box.bottom) };
  const found = {};
  for (const name of names) found[name] = name in places ? String(Math.round(places[name] * 10) / 10) : style[name];
  return found;
}"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_control_is_folios(desk, theme):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=settings["chrome"])
        page = browser.new_page(viewport={"width": 1248, "height": 784})
        page.set_default_timeout(6000)
        page.add_init_script(f"localStorage.setItem('narro.look', '\"{theme}\"')")
        page.goto(url + "v/clip")
        page.wait_for_selector(".slide[aria-current] .mini > *")
        wrong = []

        def compare(names):
            for name in names:
                folio = FOLIO[theme][name]
                shown = page.evaluate(READ, [folio["narro"], list(folio["folio"])])
                for part, value in folio["folio"].items():
                    if not shown or shown[part] != value:
                        wrong.append(f"{name}, {part}: folio {value}, narro {shown and shown[part]}")

        names = list(FOLIO[theme])
        second = names.index("second row")
        menu = names.index("menu")
        compare(names[:second])
        page.locator(".track[data-id='hook'] .bar").click()
        page.wait_for_selector("#strip .picker")
        page.mouse.move(600, 500)
        page.wait_for_timeout(200)
        compare(names[second:menu])
        page.locator("#strip .picker").first.click()
        page.mouse.move(600, 500)
        page.wait_for_timeout(300)
        compare(names[menu:])
        assert wrong == []
        browser.close()
