"""The studio's library: files come in, are found, tidied and used by a video, and what is played is always heard."""
import subprocess
from pathlib import Path

import numpy as np
import pytest
from playwright.sync_api import expect, sync_playwright

from narro import media, sound
from narro.render import tool
from narro.store import Refused, Studio
from narro.system import WINDOWS
from test_edit import make, open_browser, shot

FINDER = "Open in Explorer" if WINDOWS else "Open in Finder"


@pytest.fixture
def studio(tmp_path):
    return Studio(tmp_path / "studio")


def written(path, text="one"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def names(studio, place="library"):
    found = []
    for each in media.everything(studio)["files"]:
        if each["place"] == place:
            found.append(each["id"])
    return sorted(found)


def test_the_same_file_is_kept_once_and_another_of_its_name_beside_it(studio, tmp_path):
    first = written(tmp_path / "in" / "Hello, 世界.md")
    assert media.add(studio, first, "cavitas/launch") == media.add(studio, first, "cavitas/launch")
    media.add(studio, written(tmp_path / "other" / first.name, "two"), "cavitas/launch")
    assert names(studio) == ["media/cavitas/launch/Hello, 世界-2.md", "media/cavitas/launch/Hello, 世界.md"]
    assert media.everything(studio)["folders"] == ["cavitas", "cavitas/launch"]
    with pytest.raises(Refused, match="not .exe"):
        media.add(studio, written(tmp_path / "in" / "a.exe"))


def test_a_file_is_moved_renamed_and_thrown_away(studio, tmp_path):
    path = media.add(studio, written(tmp_path / "in" / "post.txt"))
    path = media.rename(studio, "media/post.txt", "first post.txt")
    path = media.move(studio, "media/first post.txt", "launch")
    assert names(studio) == ["media/launch/first post.txt"]
    media.rename_folder(studio, "launch", "done")
    media.drop(studio, "media/done/first post.txt")
    assert names(studio) == [] and [each.read_text() for each in (studio.root / ".trash").iterdir()] == ["one"]


def test_a_video_takes_its_own_copy_and_its_files_stay_its_own(studio, tmp_path):
    studio.start("clip", "Clip", "vertical")
    media.add(studio, written(tmp_path / "in" / "my logo.SVG", "<svg/>"))
    used = media.use(studio, "clip", "media/my logo.SVG")
    assert used == media.use(studio, "clip", "media/my logo.SVG")
    assert used.name == "my-logo.svg" and names(studio, "video") == ["clip/script/media/my-logo.svg"]
    written(studio.root / "clip" / "exports" / "clip-v1.mp4")
    assert names(studio, "finished") == ["clip/exports/clip-v1.mp4"]
    with pytest.raises(Refused, match="belongs to a video"):
        media.drop(studio, "clip/exports/clip-v1.mp4")
    assert media.add(studio, media.find(studio, "clip/exports/clip-v1.mp4"), "done").parent.name == "done"


@pytest.mark.parametrize("name", ["../secret.txt", "media/../../secret.txt", "/etc/hosts.txt", "clip/talk.txt", "clip/script/film.txt", ".library/taste.txt", "media/link.txt", "", None])
def test_nothing_outside_the_media_is_given(studio, tmp_path, name):
    studio.start("clip", "Clip", "vertical")
    for path in ["secret.txt", "studio/clip/talk.txt", "studio/clip/script/film.txt", "studio/.library/taste.txt"]:
        written(tmp_path / path)
    if not WINDOWS:
        media.shelf(studio).joinpath("link.txt").symlink_to(tmp_path / "secret.txt")
    with pytest.raises(Refused, match="among the media"):
        media.find(studio, name)


def test_the_command_puts_files_in_and_finds_them(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    said = narro("media", "add", str(written(tmp_path / "in" / "posts.md")), "--folder", "cavitas")
    assert said == "media/cavitas/posts.md\n"
    assert "posts.md  document, 3 B" in narro("media", "list", "POSTS")
    assert "Nothing like that" in narro("media", "list", "--kind", "video")
    assert Path(narro("media", "path", "media/cavitas/posts.md").strip()).read_text() == "one"


def test_loudness_is_the_same_worked_out_in_stretches():
    """Against the weighting done over the whole sound at once, on one longer than several stretches."""
    count = 3 * sound.STRETCH + 777
    moments = np.arange(count) / sound.RATE
    tone = (0.2 * np.sin(2 * np.pi * 55 * moments) * (np.sin(2 * moments) > 0)).astype(np.float32)
    noise = np.random.default_rng(1).standard_normal((2, count)).astype(np.float32)
    heard = tone + 0.05 * noise
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(count, 1 / sound.RATE) / sound.RATE)
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z**2) / (1 - 1.69065929318241 * z + 0.73248077421585 * z**2)
    high = (1 - 2 * z + z**2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z**2)
    whole = np.fft.irfft(np.fft.rfft(heard) * np.abs(shelf * high), count)
    assert np.abs(sound.weigh(heard) - whole)[:, 2000:-2000].max() < 1e-4


LISTEN = """
const Real = window.AudioContext;
window.outputs = [];
window.AudioContext = class extends Real {
  constructor() {
    super();
    outputs.push(this);
    this.ear = super.createAnalyser();
    this.ear.connect(super.destination);
  }
  get destination() { return this.ear ?? super.destination; }
};
window.loud = () => {
  const output = outputs.at(-1);
  if (output?.state !== "running") return false;
  const heard = new Float32Array(output.ear.fftSize);
  output.ear.getFloatTimeDomainData(heard);
  return heard.some((each) => Math.abs(each) > 0.001);
};
"""


def test_what_plays_is_heard(desk):
    """Before its mix is there, after an answer that failed, and when the Mac has stopped or shut the sound output."""
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    narro("music", "clip", "--style", "drive")
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1400, "height": 860})
        page.add_init_script(LISTEN)
        asked = []

        def late(route):
            asked.append(route)
            if len(asked) == 1:
                return route.fulfill(status=500, body="")
            page.wait_for_timeout(600)
            route.continue_()

        page.route("**/sound/*.wav", late)
        page.goto(url + "v/clip")
        page.get_by_role("button", name="Play (Space)").click()
        expect(page.get_by_text("Mixing the sound…")).to_be_visible()
        assert page.locator("#now").inner_text().startswith("0:00.00")
        page.wait_for_function("loud()", timeout=10000)
        expect(page.get_by_text("Mixing the sound…")).to_have_count(0)
        for stop in ["suspend", "close"]:
            page.evaluate(f"outputs.at(-1).{stop}()")
            page.wait_for_function("!loud()")
            page.wait_for_function("loud()", timeout=4000)
        page.get_by_role("button", name="Pause (Space)").click()
        page.wait_for_function("outputs.every((each) => each.state === 'closed')")
        browser.close()


def test_the_library_is_worked_by_hand(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    picture = tmp_path / "blue sky.png"
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=blue:s=320x200", "-frames:v", "1", str(picture)], check=True)
    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        broken = []
        page.on("pageerror", broken.append)
        page.goto(url)
        page.get_by_role("button", name="Media", exact=True).click()
        page.get_by_role("button", name="New folder").click()
        page.get_by_label("Name", exact=True).fill("launch")
        page.get_by_role("button", name="Create").click()
        page.get_by_role("button", name="Open folder launch").click()
        page.locator("#home input[type=file]").set_input_files([str(picture), str(written(tmp_path / "posts.md", "Words to post"))])
        tile = page.get_by_role("button", name="blue sky.png", exact=True)
        expect(tile).to_be_visible()
        assert names(studio) == ["media/launch/blue sky.png", "media/launch/posts.md"]
        page.get_by_role("button", name="posts.md", exact=True).click()
        expect(page.locator("dialog pre")).to_have_text("Words to post")
        page.keyboard.press("Escape")
        expect(page.locator("dialog")).to_be_hidden()
        page.get_by_role("button", name="Options for posts.md").click()
        page.get_by_role("menuitem", name="Move to a folder").click()
        page.get_by_role("button", name="Library", exact=True).last.click()
        expect(page.get_by_role("button", name="posts.md", exact=True)).to_have_count(0)
        assert names(studio) == ["media/launch/blue sky.png", "media/posts.md"]
        shot(page, "media-library")
        page.goto(url + "v/clip")
        make(page, "From the media library")
        page.get_by_label("Search the media").fill("sky")
        page.get_by_role("button", name="blue sky.png", exact=True).click()
        expect(page.locator("dialog")).to_be_hidden()
        page.wait_for_function("window.idle?.() ?? true")
        for _ in range(40):
            if studio.film("clip")["layers"][0].get("src") == "media/blue-sky.png":
                break
            page.wait_for_timeout(50)
        assert studio.film("clip")["layers"][0]["name"] == "blue sky"
        page.goto(url + "?media=")
        page.get_by_role("button", name="In videos").click()
        page.get_by_role("button", name="Options for blue-sky.png").click()
        page.get_by_role("menuitem", name="Keep in the library").click()
        page.get_by_role("button", name="launch", exact=True).click()
        expect(page.get_by_text("Kept in launch.")).to_be_visible()
        assert "media/launch/blue sky.png" in names(studio) and "media/launch/blue-sky.png" not in names(studio)
        assert not broken
        browser.close()


def test_every_folder_file_and_layer_opens_in_the_finder(desk, tmp_path):
    settings, studio, url, narro, wait = desk
    narro("new", "clip", "--title", "Clip")
    narro("media", "add", str(written(tmp_path / "in" / "logo.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>')), "--folder", "launch/1 Post")
    narro("media", "add", str(written(tmp_path / "in" / "note.txt")), "--folder", "tool.app")
    root = studio.root / "media"
    asked = []

    def finder(page, said):
        asked.append(said)
        for _ in range(60):
            told = (tmp_path / "finder.txt").read_text().splitlines() if (tmp_path / "finder.txt").exists() else []
            if len(told) >= len(asked):
                break
            page.wait_for_timeout(50)
        assert told == asked

    with sync_playwright() as driver:
        browser = open_browser(driver, settings)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        page.goto(url + "?media=")
        here = page.get_by_role("button", name=FINDER, exact=True)
        here.click()
        finder(page, f"opened {root}")
        page.get_by_role("button", name="Options for tool.app").click()
        page.get_by_role("menuitem", name=FINDER).click()
        finder(page, f"shown {root / 'tool.app'}")
        page.get_by_role("button", name="Options for launch").click()
        page.get_by_role("menuitem", name=FINDER).click()
        finder(page, f"opened {root / 'launch'}")
        page.get_by_role("button", name="Open folder launch").click()
        page.get_by_role("button", name="Open folder 1 Post").click()
        here.click()
        finder(page, f"opened {root / 'launch' / '1 Post'}")
        page.get_by_role("button", name="Options for logo.svg").click()
        page.get_by_role("menuitem", name=FINDER).click()
        finder(page, f"shown {root / 'launch' / '1 Post' / 'logo.svg'}")
        shot(page, "open-in-finder")
        page.goto(url + "v/clip")
        make(page, "From the media library")
        page.get_by_label("Search the media").fill("logo")
        page.get_by_role("button", name="logo.svg", exact=True).click()
        page.locator("#design").get_by_role("button", name=FINDER).click()
        finder(page, f"shown {studio.root / 'clip' / 'script' / 'media' / 'logo.svg'}")
        shot(page, "layer-finder")
        page.locator(".track .bar", has_text="logo").click(button="right")
        page.get_by_role("menuitem", name=FINDER).click()
        finder(page, f"shown {studio.root / 'clip' / 'script' / 'media' / 'logo.svg'}")
        browser.close()
