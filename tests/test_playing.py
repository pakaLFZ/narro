"""A film plays as soon as it is asked to and never sticks, also just after an agent has made its clips."""
import contextlib
import json
import subprocess
import time

import pytest
from playwright.sync_api import Error, sync_playwright

from narro import clips
from narro import render as engine

SCENES = 9
SECONDS = 1.5

# Looks with every frame how long the page stood still, and how far the clip that is seen is from the film.
WATCH = """() => {
  window.seen = { still: 0, late: 0, frames: 0 };
  let before = performance.now();
  const look = () => {
    const now = performance.now();
    seen.still = Math.max(seen.still, now - before);
    before = now;
    const words = document.querySelector("#now b").textContent.split(":");
    const moment = Number(words[0]) * 60 + Number(words[1]);
    const index = Math.min(SCENES - 1, Math.floor(moment / SECONDS));
    const clip = document.getElementById("film").contentDocument.querySelector(`[data-layer="take-${index}"] video`);
    const into = moment - index * SECONDS;
    if (into > 0.4 && into < SECONDS - 0.1) {
      seen.late = Math.max(seen.late, Math.abs(clip.currentTime - into));
      seen.frames += 1;
    }
    if (moment < SCENES * SECONDS - 0.2) requestAnimationFrame(look);
    else seen.over = true;
  };
  requestAnimationFrame(look);
}""".replace("SCENES", str(SCENES)).replace("SECONDS", str(SECONDS))
STAGE = "document.getElementById('film').contentDocument"


def new_clip(settings, path, seconds, rate="8M"):
    path.parent.mkdir(parents=True, exist_ok=True)
    source = f"testsrc2=s=1920x1080:r=60:d={seconds},noise=alls=20:allf=t"
    subprocess.run([engine.tool(settings, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", source, *clips.ENCODERS[0][:2], "-b:v", rate, "-pix_fmt", "yuv420p", str(path)], check=True)


def film_of_new_clips(settings, studio, slug):
    """Scenes of a second and a half, each with a clip of its own that has no light copy yet."""
    studio.start(slug, slug.title(), "wide")
    script = studio.folder(slug) / "script"
    new_clip(settings, script / "media" / "take-0.mp4", 2)
    layers = []
    for index in range(SCENES):
        name = f"take-{index}"
        if index:
            clips.snapshot(script / "media" / "take-0.mp4", script / "media" / f"{name}.mp4")
        layer = {
            "id": name,
            "name": name,
            "type": "video",
            "src": f"media/{name}.mp4",
            "start": index * SECONDS,
            "end": (index + 1) * SECONDS,
            "volume": 0,
            "style": {"width": 1920, "height": 1080},
        }
        layers.append(layer)
    changed = {
        "duration": SCENES * SECONDS,
        "fps": 60,
        "scenes": [],
        "layers": layers,
    }
    path = script / "film.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | changed))


@pytest.fixture(params=["chrome", "webkit"])
def page(desk, request):
    settings = desk[0]
    with sync_playwright() as driver:
        browser = driver.webkit.launch() if request.param == "webkit" else driver.chromium.launch(executable_path=settings["chrome"])
        opened = browser.new_page(viewport={"width": 1280, "height": 800})
        problems = []
        opened.on("pageerror", lambda error: problems.append(str(error)))
        yield opened
        browser.close()
        assert problems == []


def test_a_film_of_new_clips_plays_at_once_and_never_sticks(desk, page):
    settings, studio, url, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    page.goto(f"{url}v/fresh")
    page.wait_for_function(f"{STAGE}?.querySelector('video')?.readyState >= 2")
    page.evaluate("() => { const view = document.getElementById('film').contentWindow; window.copied = 0; const draw = view.CanvasRenderingContext2D.prototype.drawImage; view.CanvasRenderingContext2D.prototype.drawImage = function (...rest) { copied += 1; return draw.apply(this, rest); }; }")
    pressed = time.time()
    page.keyboard.press("Space")
    page.wait_for_function("Number(document.querySelector('#now b').textContent.split(':')[1]) > 0", polling=20)
    assert time.time() - pressed < 5
    page.evaluate(WATCH)
    page.wait_for_function("seen.over", timeout=40000)
    seen = page.evaluate("seen")
    # Taking a picture from a clip that was never drawn stops WebKit for a whole second.
    assert seen["still"] < 700 and seen["late"] < 0.75 and seen["frames"] > 100, seen
    assert page.evaluate("copied") == 0
    # Standing still, it goes over to the copies.
    page.wait_for_function(f"[...{STAGE}.querySelectorAll('video')].every((clip) => clip.videoWidth === {clips.LONGEST_SIDE})", timeout=60000)


def test_the_soonest_needed_clips_are_loaded_first_and_none_when_the_film_is_left(desk, page):
    settings, studio, url, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    held = []

    def hold(route):
        held.append(route)

    page.route("**/media/*.mp4", hold)
    page.goto(f"{url}v/fresh")
    page.wait_for_function(f"{STAGE}?.querySelectorAll('video').length === {SCENES}")
    page.wait_for_timeout(700)
    asked = {route.request.url.split("/")[-1] for route in held}
    # Three on their way leave the browser connections for the sound and for what the person does.
    assert asked == {"take-0.mp4", "take-1.mp4", "take-2.mp4"}
    page.unroute("**/media/*.mp4")
    for route in held:
        # The browser may have given up one of them itself.
        with contextlib.suppress(Error):
            route.continue_()
    page.wait_for_function(f"[...{STAGE}.querySelectorAll('video')].every((clip) => clip.readyState === 4)", timeout=30000)
    kept = page.evaluate(f"(window.clips = [...{STAGE}.querySelectorAll('video')]).length")
    page.get_by_role("button", name="All videos").first.click()
    page.wait_for_function("clips.every((clip) => !clip.hasAttribute('src') && clip.networkState === 0)")
    assert kept == SCENES


def test_clips_that_cannot_be_loaded_keep_no_other_waiting(desk, page):
    settings, studio, url, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    for index in range(5):
        page.route(f"**/media/take-{index}.mp4", lambda route: route.abort())
    page.goto(f"{url}v/fresh")
    page.wait_for_function(f"{STAGE}?.querySelector('[data-layer=\"take-8\"] video')?.readyState === 4", timeout=20000)


def test_playing_never_makes_the_page_lay_itself_out(desk, page):
    settings, studio, url, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    page.goto(f"{url}v/fresh")
    page.wait_for_function(f"{STAGE}?.querySelector('video')?.readyState >= 2")
    page.keyboard.press("Space")
    page.wait_for_function("Number(document.querySelector('#now b').textContent.split(':')[1]) > 0.5", polling=20)
    asked = page.evaluate("""() => new Promise((done) => {
      const asked = {};
      const count = (name) => (asked[name] = (asked[name] ?? 0) + 1);
      const box = Element.prototype.getBoundingClientRect;
      Element.prototype.getBoundingClientRect = function () { count("getBoundingClientRect"); return box.call(this); };
      for (const [owner, name] of [[Element.prototype, "scrollLeft"], [Element.prototype, "clientWidth"], [HTMLElement.prototype, "offsetWidth"]]) {
        const facts = Object.getOwnPropertyDescriptor(owner, name);
        Object.defineProperty(owner, name, { ...facts, get() { count(name); return facts.get.call(this); } });
      }
      let frames = 0;
      const look = () => ((frames += 1) < 40 ? requestAnimationFrame(look) : done(asked));
      requestAnimationFrame(look);
    })""")
    assert sum(asked.values()) < 10, asked


def test_no_clip_is_told_to_play_once_the_film_moves(desk, page):
    """WebKit stops the page at each such call until the Mac's sound answers, which takes seconds on a busy Mac."""
    settings, studio, url, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    page.goto(f"{url}v/fresh")
    page.wait_for_function(f"[...({STAGE}?.querySelectorAll('video') ?? [])].filter((clip) => clip.videoWidth === {clips.LONGEST_SIDE} && clip.readyState === 4).length === {SCENES}", timeout=60000)
    page.keyboard.press("Space")
    page.wait_for_function("Number(document.querySelector('#now b').textContent.split(':')[1]) > 0", polling=20)
    page.evaluate("() => { const { prototype } = document.getElementById('film').contentWindow.HTMLMediaElement; const { play } = prototype; window.told = 0; prototype.play = function () { told += 1; return play.call(this); }; }")
    page.wait_for_function("Number(document.querySelector('#now b').textContent.split(':')[1]) > 5", timeout=20000)
    into = page.evaluate(f"{STAGE}.querySelector('[data-layer=\"take-3\"] video').currentTime")
    assert page.evaluate("told") == 0 and 0.2 < into < 1.2
    page.keyboard.press("Space")
    page.wait_for_function(f"[...{STAGE}.querySelectorAll('video')].every((clip) => clip.paused)")


def test_a_film_is_made_ready_before_anyone_opens_it(desk):
    settings, studio, *_ = desk
    film_of_new_clips(settings, studio, "fresh")
    (studio.folder("fresh") / "script" / "music.json").write_text(json.dumps({"style": "calm"}))
    room = studio.folder("fresh") / ".cache"
    until = time.time() + 60
    while time.time() < until and (len(list(room.glob("light-*.mp4"))) < SCENES or not list(room.glob("sound-*.wav"))):
        time.sleep(0.2)
    assert len(list(room.glob("light-*.mp4"))) == SCENES
    assert len(list(room.glob("sound-*.wav"))) == 1


def test_light_copies_nobody_uses_take_bounded_room(tmp_path, monkeypatch):
    kept = clips.Clips({})
    folder = tmp_path / "film" / "script" / "media"
    folder.mkdir(parents=True)
    room = clips.room_of(folder)
    room.mkdir()
    for index in range(4):
        clip = folder / f"take-{index}.mp4"
        clip.write_bytes(b"clip")
        kept.notice(clip)
        clips.versions(clip)[-1].light.write_bytes(b"x" * 100)
        time.sleep(0.01)
    monkeypatch.setattr(clips, "MOST_SPARE", 150)
    kept.tidy(folder, ["take-0.mp4"])
    assert len(list(room.glob("light-*"))) == 4
    monkeypatch.setattr(clips, "KEPT_FOR", 0)
    kept.tidy(folder, ["take-0.mp4"])
    assert {light.name.split(".")[0] for light in room.glob("light-*")} == {"light-take-0", "light-take-3"}
