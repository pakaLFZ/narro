"""A folder's style: the data and its refusals, the commands, and New inside a styled folder."""
import copy
import json
import re
import subprocess

import pytest
from playwright.sync_api import expect, sync_playwright

from narro import film as films
from narro import library, styles
from narro.store import Refused, Studio
from test_edit import layer_of, open_browser, settled, shot

LOGO = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 8 8"><path fill="#0b0c0e" d="M0 0h8v8H0z"/></svg>'
WORDS = {
    "font": "Helvetica Neue",
    "weight": 500,
    "line": 1.0,
    "spacing": -0.042,
    "color": "ink",
    "align": "left",
}
STYLE = {
    "background": "#ffffff",
    "colors": {
        "ink": "#0b0c0e",
        "grey": "#5c646e",
        "blue": "#2346ad",
    },
    "texts": {
        "title": WORDS,
        "say": WORDS | {"color": "grey", "line": 1.2},
    },
    "code": "Menlo",
    "logo": "media/logo.svg",
    "rules": ["One blue, and only for links."],
    "measures": {
        "wide": {
            "margin": 80,
            "logo": 160,
            "sizes": {
                "title": 104,
                "say": 52,
            },
        },
        "link": {
            "margin": 64,
            "top": 60,
            "logo": 96,
            "column": 540,
            "sizes": {
                "title": 88,
                "say": 38,
            },
        },
    },
}


def written(folder, style=STYLE):
    (folder / "media").mkdir(parents=True, exist_ok=True)
    (folder / "media" / "logo.svg").write_text(LOGO)
    (folder / "style.json").write_text(json.dumps(style))
    return folder / "style.json"


@pytest.fixture
def studio(tmp_path):
    return Studio(tmp_path / "studio")


def test_a_shape_without_measures_takes_the_nearest():
    link = styles.measures_for(STYLE, "link")
    assert (link["from"], link["left"], link["top"], link["logo"], link["sizes"]["title"]) == ("link", 64, 60, 96, 88)
    upright = styles.measures_for(STYLE, "vertical")
    assert upright["from"] == "wide"
    assert (upright["left"], upright["top"], upright["right"], upright["bottom"]) == (120, 288, 888, 1248)
    assert upright["sizes"]["title"] == 104
    assert styles.measures_for(STYLE, "a3")["sizes"]["title"] == round(104 * (1754 * 2480 / (1920 * 1080)) ** 0.5)
    with pytest.raises(Refused, match="shape is one of"):
        styles.measures_for(STYLE, "round")


@pytest.mark.parametrize("path, value, words", [
    ("background", "white", "background is a colour"),
    ("colors.ink", "black", "the colour ink is a colour"),
    ("texts.title.color", "red", "the text style title's color is the name of a colour here, ink, grey, blue"),
    ("texts.title.size", 90, 'the text style title has no "size"'),
    ("texts.title.weight", 5000, "the text style title's weight is a number from 100 to 900"),
    ("texts.say", None, 'texts has no "say"'),
    ("measures.wide.margin", "80", "the measures of wide: margin is a number"),
    ("measures.wide.sizes.say", None, "the measures of wide: the size of say is a number"),
    ("measures.round", {}, "a shape in measures is one of"),
    ("logo", "../logo.svg", "logo is a picture in the media folder"),
    ("rules", "Be brief", "rules is a list"),
    ("margin", 80, 'a style has no "margin"'),
])
def test_a_mistake_is_refused_by_name(path, value, words):
    style = copy.deepcopy(STYLE)
    films.put(style, path, value)
    with pytest.raises(Refused, match="^style.json: " + re.escape(words)):
        styles.check(style)


def test_every_start_stays_in_the_frame():
    titles = ["Fast", "Fastest out of the box", "What cavitas does for people who study porous crystals", "Internationalisierungsgrad der Forschung", "多孔晶体里的空腔怎么看", "a word " * 17]
    for shape, size in films.PLACES["shapes"].items():
        measures = styles.measures_for(STYLE, shape)
        for title in titles:
            film = films.check(styles.starter(STYLE, title, shape, "poster"))
            above = 0
            for name in ("logo", "title", "say"):
                [layer] = [each for each in film["layers"] if each["id"] == name]
                look = layer["style"]
                half = look["height"] / 2 if name == "logo" else look["size"] * (layer["text"].count("\n") * look["line"] / 2 + styles.HALF_CAPITAL)
                assert layer["y"] - half > above, (shape, title, name)
                above = layer["y"] + half
            assert above <= measures["bottom"], (shape, title)


def test_a_style_goes_with_its_folder(studio, tmp_path):
    source = written(tmp_path / "mine")
    library.save_style(studio, "Launch / one", source)
    library.begin(studio, "first", "First", "link", "poster", folder="launch / ONE")
    assert library.style_for(studio, "first")["background"] == "#ffffff"
    library.change_folder(studio, "Launch / one", "..")
    assert library.styled(studio) == [".."]
    assert library.style_for(studio, "first")["colors"] == STYLE["colors"]
    library.change_folder(studio, "..", "Later")
    library.change_folder(studio, "Later", "later")
    assert library.styled(studio) == ["later"]

    # Saved over, or its folder removed, the old one lies whole in the bin.
    library.save_style(studio, "later", library.style_folder(studio, "later") / "style.json")
    library.change_folder(studio, "later")
    assert library.styled(studio) == [] and library.style_for(studio, "first") is None
    binned = list((studio.root / ".trash").glob("style-later-*/media/logo.svg"))
    assert [path.read_text() for path in binned] == [LOGO, LOGO]

    # A refused style leaves the one that was there.
    library.save_style(studio, "kept", source)
    (source.parent / "media" / "logo.svg").unlink()
    with pytest.raises(Refused, match="names media/logo.svg, which is not in"):
        library.save_style(studio, "kept", source)
    assert library.style_of(studio, "kept")
    assert not list(library.room(studio).glob(".style-*"))


def test_new_starts_in_the_style_unless_a_template_is_chosen(studio, tmp_path):
    library.save_style(studio, "launch", written(tmp_path / "mine"))
    path = library.begin(studio, "card", "Open source", "link", "poster", folder="launch")
    assert (path.parent / "media" / "logo.svg").read_text() == LOGO
    title = layer_of(studio, "card", "title")
    assert title["style"]["font"] == "Helvetica Neue" and title["style"]["size"] == 88 and title["style"]["color"] == "#0b0c0e"
    assert title["y"] - 88 * styles.HALF_CAPITAL == pytest.approx(204, abs=0.1)
    assert styles.strays(studio.film("card"), STYLE) == []
    library.begin(studio, "bare", "Bare", "wide", folder="launch", empty=True)
    assert studio.film("bare")["layers"] == [] and studio.film("bare")["background"] == "#ffffff"
    library.save_template(studio, "bare", "Bare one")
    library.begin(studio, "from", "From", template="bare-one", folder="launch")
    assert studio.film("from") == studio.film("bare")
    library.begin(studio, "plain", "Plain", folder="other")
    assert layer_of(studio, "plain", "hook")


def test_the_commands(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    source = written(tmp_path / "mine")
    assert "No folder has a style yet" in narro("style", "list")
    assert "ink #0b0c0e" in narro("style", "save", "launch", str(source))
    assert narro("style", "list") == "launch\n"
    told = narro("style", "show", "launch", "--shape", "vertical")
    assert "vertical, 1080x1920, worked out from wide: left 120" in told and "- One blue, and only for links." in told
    assert "link, 1280x640" not in told
    said = narro("new", "clip", "--title", "Clip", "--folder", "launch")
    assert "The style of launch" in said and "vertical, 1080x1920" in said
    assert "not in the folder's style" not in narro("check", "clip")
    studio.edit("clip", [
        {"do": "layer", "id": "title", "set": {"style.color": "#ff0000", "style.font": "Georgia"}},
        {"do": "layer", "id": "say", "set": {"style.size": 51}},
    ])
    told = narro("check", "clip")
    assert "colours not in the folder's style: #ff0000 (title)" in told
    assert "faces not in the folder's style: Georgia (title)" in told
    assert "sizes not in the folder's style: 51 (say)" in told

    # A mistake made in the kept file by hand is told, and stops neither the check nor the page.
    library.style_folder(studio, "launch").joinpath("style.json").write_text("{")
    assert "style.json is not JSON" in narro("check", "clip")
    narro("style", "drop", "launch")
    assert "No folder has a style yet" in narro("style", "list")
    with pytest.raises(subprocess.CalledProcessError) as refused:
        narro("style", "show", "launch")
    assert "The folder launch has no style" in refused.value.stderr


def test_new_in_a_styled_folder_by_hand(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("style", "save", "Launch", str(written(tmp_path / "mine")))
    narro("new", "plain", "--title", "Plain")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(6000)
        problems = []
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto(url)
        page.get_by_role("button", name="New", exact=True).click()
        expect(page.locator("dialog")).not_to_contain_text("in the style of")
        page.locator("dialog").get_by_role("button", name="Cancel").click()
        page.get_by_role("link", name="Open folder Launch").click()
        page.get_by_role("button", name="New", exact=True).click()
        expect(page.locator("dialog")).to_contain_text("Starts in the style of Launch.")
        page.locator("dialog").get_by_role("button", name="Poster", exact=True).click()
        page.locator("dialog").get_by_role("button", name="Link card").click()
        page.get_by_label("Title").fill("Open source")
        shot(page, "style-new")
        page.get_by_role("button", name="Create").click()
        page.wait_for_url("**/v/open-source")
        page.wait_for_function("document.getElementById('film').contentDocument?.querySelector('[data-layer]')")
        settled(page)
        assert layer_of(studio, "open-source", "logo")["src"] == "media/logo.svg"

        # A text added by hand is the style's title, and its colours come first on the card.
        page.keyboard.press("t")
        page.keyboard.type("By hand")
        page.keyboard.press("Escape")
        settled(page)
        added = layer_of(studio, "open-source", "text")
        assert added["text"] == "By hand"
        assert added["x"] == layer_of(studio, "open-source", "title")["x"]
        for name in ("font", "weight", "color", "size"):
            assert added["style"][name] == layer_of(studio, "open-source", "title")["style"][name]
        if not page.locator("#strip").is_visible():
            page.locator("#design .track[data-id='text']").click()
        page.locator("#strip").get_by_role("button", name="Text colour").click()
        first = page.locator(".colours [data-color]")
        assert [first.nth(index).get_attribute("aria-label") for index in range(4)] == ["Text colour ink", "Text colour grey", "Text colour blue", "Text colour #111111"]
        shot(page, "style-colours")
        first.nth(2).click()
        settled(page)
        assert layer_of(studio, "open-source", "text")["style"]["color"] == "#2346ad"
        assert page.locator("[title]").count() == 0
        assert problems == []
        browser.close()
