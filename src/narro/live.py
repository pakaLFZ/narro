"""Films an app that is running already, through the debugging port of its Chromium. The app runs slowed down, so that every frame of the video has a picture of its own, and the video is at the app's true speed.

A page's clocks taken over by script are from timecut (https://github.com/tungs/timecut); CSS movements are slowed by Chrome itself (https://chromedevtools.github.io/devtools-protocol/tot/Animation/#method-setPlaybackRate).
"""
import math
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np

from .demo import BEAT, RATE, Take, check_steps, develop
from .store import SLUG, Refused

CONNECT_SECONDS = 5
ARRIVE_SECONDS = 0.5  # until the pages inside the app's page, each in a process of its own, are known too
SLOWEST = 16
MOST_LATE = 0.05
CLOCK = """(slow) => {
  if (!window.narroClock) {
    const now = performance.now.bind(performance);
    const day = Date.now.bind(Date);
    const frame = requestAnimationFrame.bind(window);
    const later = setTimeout.bind(window);
    const again = setInterval.bind(window);
    const enough = clearInterval.bind(window);
    const stamp = Object.getOwnPropertyDescriptor(Event.prototype, "timeStamp").get;
    const beats = new Map();
    let rate = 1, since = 0, begun = 0;
    const slowed = (moment) => (moment < since ? moment : begun + (moment - since) / rate);
    const media = (node) => { node.playbackRate = 1 / rate; };
    const pace = (slow) => {
      const at = now();
      [begun, since] = slow === 1 ? [0, 0] : [slowed(at), at];
      rate = slow;
      for (const beat of beats.values()) {
        enough(beat.id);
        beat.id = again(beat.work, beat.wait * rate, ...beat.given);
      }
      document.querySelectorAll("video, audio").forEach(media);
    };
    window.narroClock = { pace };
    Performance.prototype.now = () => slowed(now());
    Date.now = () => Math.round(day() - now() + slowed(now()));
    window.Date = new Proxy(Date, {
      construct: (Real, given) => (given.length ? new Real(...given) : new Real(Real.now())),
      apply: (Real) => new Real(Real.now()).toString(),
    });
    window.requestAnimationFrame = (draw) => frame(() => draw(slowed(now())));
    window.setTimeout = (work, wait = 0, ...given) => later(work, wait * rate, ...given);
    window.setInterval = (work, wait = 0, ...given) => {
      const id = again(work, wait * rate, ...given);
      beats.set(id, { id, work, wait, given });
      return id;
    };
    window.clearInterval = (id) => {
      enough(beats.get(id)?.id ?? id);
      beats.delete(id);
    };
    Object.defineProperty(Event.prototype, "timeStamp", { get() { return slowed(stamp.call(this)); }, configurable: true });
    addEventListener("play", (event) => media(event.target), true);
  }
  narroClock.pace(slow);
}"""


class AppTake(Take):
    def __init__(self, *given):
        super().__init__(*given)
        self.taken = []

    def beat_drawn(self) -> float:
        """A browser hands a page the mouse just before it draws, and answers then. Asking the page itself would take longer than a frame when its drawing is heavy."""
        return time.time()

    def move(self, x: float, y: float) -> None:
        began = time.time()
        super().move(x, y)
        self.taken.append(time.time() - began)

    def too_fast(self) -> str:
        """What to say when the app took the mouse more slowly than the frames came, so that some of them repeat."""
        late = np.count_nonzero(np.array(self.taken) > self.frame)
        if late <= MOST_LATE * len(self.taken):
            return ""
        needed = math.ceil((np.percentile(self.taken, 95) + BEAT) * RATE)
        advice = f"Record it again with --slow {needed}." if needed <= SLOWEST else "The app draws too slowly for this: make its window smaller, or what it shows lighter."
        return f"{late} of {len(self.taken)} moves of the pointer took the app longer than a frame, so frames repeat. {advice}"


def find_page(browser, window):
    """The app's one page, or the one whose title or address has the words of window. A refusal names titles only, as an address may hold a secret."""
    titles = []
    fitting = []
    for context in browser.contexts:
        for page in context.pages:
            title = page.title()
            if page.url.startswith("devtools://"):
                continue
            titles.append(f"\"{title}\"")
            if not window or window.lower() in f"{title} {page.url}".lower():
                fitting.append(page)
    if len(fitting) != 1:
        asked = f" \"{window}\"" if window else ""
        raise Refused(f"{len(fitting) or 'No'} pages of the app fit{asked}. Name one with --window, by words of its title or address. Their titles: {', '.join(titles) or 'none, it has no page'}.")
    return fitting[0]


class Pace:
    """How fast the app's page and every page inside it run, those that open later too."""

    def __init__(self, page):
        self.page = page
        self.slow = 1

    def slow_frame(self, frame) -> None:
        from playwright.sync_api import Error
        try:
            frame.evaluate(CLOCK, self.slow)
        except Error:
            return  # it closed meanwhile
        self.slow_movements(frame)

    def slow_movements(self, frame) -> None:
        """Movements in CSS. A page in a process of its own has a session of its own; the others go with the page that holds them."""
        from playwright.sync_api import Error
        rate = {
            "playbackRate": 1 / self.slow,
        }
        try:
            session = self.page.context.new_cdp_session(self.page if frame == self.page.main_frame else frame)
        except Error:
            return
        session.send("Animation.enable")
        session.send("Animation.setPlaybackRate", rate)

    def set(self, slow: float) -> None:
        self.slow = slow
        for frame in self.page.frames:
            self.slow_frame(frame)

    def begin(self, slow: float) -> None:
        self.page.add_init_script(f"({CLOCK})({slow})")
        self.page.on("framenavigated", self.slow_frame)
        self.set(slow)

    def end(self) -> None:
        self.page.remove_listener("framenavigated", self.slow_frame)
        self.set(1)


def film_app(settings: dict, port: int, steps: list, folder: Path, name: str, slow: float = 6, window=None) -> dict:
    """Plays the steps in the running app and writes folder/<name>.mp4; returns what demo.play() does, and what there is to say about it. The app stays open, at its true speed again."""
    check_steps(steps, opens=False)
    if not SLUG.match(name):
        raise Refused("A clip's name is lower-case letters, digits and hyphens.")
    if not 1 <= slow <= SLOWEST:
        raise Refused(f"--slow is from 1, the app's true speed, to {SLOWEST}.")
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise Refused("Filming an app needs Playwright. Install it with: pip install \"narro[demo]\"")
    room = Path(tempfile.mkdtemp(prefix="narro-app-"))
    try:
        with sync_playwright() as driver:
            try:
                browser = driver.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=CONNECT_SECONDS * 1000, no_defaults=True)
            except Error:
                raise Refused(f"No app answers on port {port}. Start it with --remote-debugging-port={port} --disable-renderer-backgrounding --disable-backgrounding-occluded-windows; the last two let it draw while another window covers it.")
            page = find_page(browser, window)
            page.wait_for_timeout(ARRIVE_SECONDS * 1000)
            wide, high, scale = page.evaluate("[innerWidth, innerHeight, devicePixelRatio]")
            pace = Pace(page)
            try:
                pace.begin(slow)
                take = AppTake(page, (wide, high), room, {}, slow)
                take.follow(steps, scale)
                trace = take.finish()
            finally:
                pace.end()
                browser.close()
        made = develop(settings, take, trace, room, folder, name, (round(wide * scale / 2) * 2, round(high * scale / 2) * 2))
        return made | {
            "says": take.too_fast(),
        }
    finally:
        shutil.rmtree(room, ignore_errors=True)
