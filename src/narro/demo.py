"""Plays a list of steps on a web page in a headless browser and records it without a pointer, with the pointer's path, clicks and zooms beside the video.

The real mouse in the page moves along the very path the pointer is drawn on afterwards. Relatives: playcast (https://github.com/kolodny/playcast), tourcast (https://pypi.org/project/tourcast/), pagecast (https://github.com/mcpware/pagecast) and playwright-recast (https://thepatriczek.github.io/playwright-recast/docs/pipeline/cursor-overlay).
"""
import base64
import difflib
import hashlib
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import render
from .record import HOLD_SECONDS, JOIN_SECONDS, LARGEST_ZOOM, LEAD_SECONDS, ROOM, SMALLEST_ZOOM
from .render import BT709, tool
from .store import SLUG, Refused

RATE = 60
SLOW = 4
BEAT = 1 / 60
STAMP_SLACK = 0.0004
LONGEST = 180
LONGEST_DRAG = 60
SLEPT_SECONDS = 1
FIND_SECONDS = 3
MOST_NAMED = 8
APPEAR_SECONDS = 20
OPEN_SECONDS = 30
REST_SECONDS = 0.3
PRESS_SECONDS = 0.09
DRAG_SECONDS = 0.9
END_SECONDS = 0.6
PATH_ERROR = 0.001
RESTING_PLACE = (0.54, 0.72)
QUALITY = 93
GPU = ["--use-angle=metal"] if sys.platform == "darwin" else []
FRAME_TRACE = "disabled-by-default-devtools.timeline.frame"
SECRET = "input[type=password], input[autocomplete*=password], input[autocomplete=one-time-code], input[autocomplete^=cc-]"

VERBS = {
    "open": set(),
    "click": set(),
    "type": {"into"},
    "press": set(),
    "drag": {"to"},
    "hover": set(),
    "scroll": set(),
    "wait": set(),
}
MAY_HAVE = {
    "scroll": {"over"},
    "drag": {"seconds"},
}
ON_ANY = {"say", "zoom", "hold"}

SLOW_CLOCK = """(() => {
  const slow = %d;
  const now = performance.now.bind(performance);
  const day = Date.now.bind(Date);
  const later = setTimeout.bind(window);
  const again = setInterval.bind(window);
  const stamp = Object.getOwnPropertyDescriptor(Event.prototype, "timeStamp").get;
  const began = day();
  window.narroClock = { now, slow, frame: requestAnimationFrame.bind(window) };
  Performance.prototype.now = () => now() / slow;
  Date.now = () => Math.round(began + (day() - began) / slow);
  window.Date = new Proxy(Date, {
    construct: (Real, given) => (given.length ? new Real(...given) : new Real(Real.now())),
    apply: (Real) => new Real(Real.now()).toString(),
  });
  window.setTimeout = (work, wait = 0, ...given) => later(work, wait * slow, ...given);
  window.setInterval = (work, wait = 0, ...given) => again(work, wait * slow, ...given);
  Object.defineProperty(Event.prototype, "timeStamp", { get() { return stamp.call(this) / slow; }, configurable: true });
  addEventListener("play", (event) => { event.target.playbackRate = 1 / slow; }, true);
})();""" % SLOW
WATCH = """for (const name of ["mousemove", "mousedown", "mouseup", "dragover", "drop"]) {
  addEventListener(name, () => {
    window.narroBeat = new Promise((tell) => narroClock.frame((beat) => tell((performance.timeOrigin + beat * narroClock.slow) / 1000)));
  }, { capture: true, passive: true });
}"""
BEAT_DRAWN = """() => {
  const beat = window.narroBeat ?? (performance.timeOrigin + narroClock.now()) / 1000;
  delete window.narroBeat;
  return beat;
}"""
NAMES = """() => {
  const names = new Set();
  for (const node of document.querySelectorAll("a, button, input, textarea, select, summary, label, h1, h2, h3, li, [id], [role], [aria-label], [draggable]")) {
    if (!node.checkVisibility()) continue;
    const words = (node.getAttribute("aria-label") || node.placeholder || node.innerText || "").trim().split("\\n")[0].slice(0, 60);
    if (words) names.add(words);
    if (node.id) names.add("#" + node.id);
  }
  return [...names].slice(0, 1000);
}"""
COVER = """(node, [x, y]) => {
  const top = node.getRootNode().elementFromPoint(x, y);
  if (!top || node.contains(top) || top.contains(node) || top.closest("label")?.control === node) return null;
  return top.tagName.toLowerCase() + (top.id ? "#" + top.id : "") + [...top.classList].map((name) => "." + name).join("");
}"""
SIGHTS = """([nodes, pointed]) => {
  const cover = %s;
  const outside = (box, room) => box.right <= room.left || box.bottom <= room.top || box.left >= room.right || box.top >= room.bottom;
  const scrolled = (pane, left, top) => ({ left: left - pane.scrollLeft, top: top - pane.scrollTop, right: left - pane.scrollLeft + pane.scrollWidth, bottom: top - pane.scrollTop + pane.scrollHeight });
  const page = document.scrollingElement;
  const unreachable = (node) => {
    let box = node.getBoundingClientRect();
    if (box.width <= 1 || box.height <= 1) return "has no size";
    const presses = node.closest("a, button, label, summary, [role=button]") ?? node;
    if (pointed && getComputedStyle(presses).pointerEvents === "none") return "lets the pointer through";
    for (let at = node, pane; at; at = pane) {
      const { position } = getComputedStyle(at);
      if (position === "fixed") return outside(box, { left: 0, top: 0, right: innerWidth, bottom: innerHeight }) ? "is off the page" : null;
      pane = (position === "absolute" && at.offsetParent) || at.parentElement || at.getRootNode().host;
      if (!pane || pane === document.body || pane === page || getComputedStyle(pane).overflow === "visible") continue;
      const edge = pane.getBoundingClientRect();
      const scrolls = /auto|scroll/.test(getComputedStyle(pane).overflow);
      if (outside(box, scrolls ? scrolled(pane, edge.left, edge.top) : edge)) return "is out of sight";
      box = edge;
    }
    return outside(box, scrolled(page, 0, 0)) ? "is off the page" : null;
  };
  return nodes.map((node) => {
    const box = node.getBoundingClientRect();
    const middle = [box.left + box.width / 2, box.top + box.height / 2];
    const words = (node.innerText || node.getAttribute("aria-label") || node.placeholder || "").trim().split("\\n")[0].slice(0, 40);
    const name = node.tagName.toLowerCase() + (node.id ? "#" + node.id : "") + [...node.classList].map((name) => "." + name).join("") + (words ? ` "${words}"` : "");
    return {
      says: `${name}, ${Math.round(box.width)} x ${Math.round(box.height)} at ${Math.round(box.left + scrollX)}, ${Math.round(box.top + scrollY)}`,
      unreachable: unreachable(node),
      cover: cover(node, middle),
    };
  });
}""" % COVER


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_words(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def check_step(step, number: int) -> None:
    where = f"Step {number}"
    if not isinstance(step, dict):
        raise Refused(f"{where} is not an object such as {{\"click\": \"Save\"}}.")
    verbs = []
    for verb in VERBS:
        if verb in step:
            verbs.append(verb)
    if len(verbs) > 1 or not (verbs or "say" in step):
        raise Refused(f"{where} needs exactly one of {', '.join(VERBS)}, or \"say\" alone; it has {', '.join(step) or 'nothing'}.")
    verb = verbs[0] if verbs else "say"
    needed = VERBS.get(verb, set())
    for key in step:
        if key != verb and key not in needed | MAY_HAVE.get(verb, set()) | ON_ANY:
            raise Refused(f"{where} has \"{key}\", which does not go with \"{verb}\".")
    for key in needed:
        if key not in step:
            raise Refused(f"{where} has \"{verb}\" without \"{key}\".")
    for key in ("open", "click", "press", "drag", "hover", "into", "over", "say"):
        if key in step and not is_words(step[key]):
            raise Refused(f"{where}: \"{key}\" is text that is not empty.")
    if "type" in step and (not isinstance(step["type"], str) or not step["type"]):
        raise Refused(f"{where}: \"type\" is the text to type.")
    if "scroll" in step and not is_number(step["scroll"]):
        raise Refused(f"{where}: \"scroll\" is a number of pixels, down when above 0.")
    if "wait" in step and not is_words(step["wait"]) and not (is_number(step["wait"]) and 0 <= step["wait"] <= LONGEST):
        raise Refused(f"{where}: \"wait\" is seconds, or a target to appear.")
    if "hold" in step and not (is_number(step["hold"]) and 0 <= step["hold"] <= LONGEST):
        raise Refused(f"{where}: \"hold\" is the seconds to rest after it.")
    if "seconds" in step and not (is_number(step["seconds"]) and 0.1 <= step["seconds"] <= LONGEST_DRAG):
        raise Refused(f"{where}: \"seconds\" is how long the drag lasts, from 0.1 to {LONGEST_DRAG}.")
    zoom = step.get("zoom", False)
    if zoom is not False and not (is_number(zoom) and 1 <= zoom <= 8):
        raise Refused(f"{where}: \"zoom\" is false, or a scale from 1 to 8.")
    to = step.get("to", "-")
    shift = isinstance(to, list) and len(to) == 2 and is_number(to[0]) and is_number(to[1])
    if not is_words(to) and not shift:
        raise Refused(f"{where}: \"to\" is a target, or [dx, dy] in pixels.")


def check_steps(steps, opens: bool = True) -> None:
    if not isinstance(steps, list) or not steps:
        raise Refused("The steps are a list such as [{\"open\": \"http://localhost:3000\"}, {\"click\": \"Save\"}].")
    for index, step in enumerate(steps):
        check_step(step, index + 1)
    if not opens:
        for index, step in enumerate(steps):
            if "open" in step:
                raise Refused(f"Step {index + 1} opens a page, but the app is running already: leave it out.")
    elif "open" not in steps[0]:
        raise Refused("Step 1 has to open a page: {\"open\": \"http://localhost:3000\"}.")


def read_steps(path, opens: bool = True) -> list:
    """The steps in a JSON file; a page it opens by a relative path is beside that file."""
    path = Path(path)
    if not path.is_file():
        raise Refused(f"There is no file of steps at {path}.")
    try:
        steps = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as reason:
        raise Refused(f"{path.name} is not JSON: {reason}")
    check_steps(steps, opens)
    for step in steps:
        if "open" in step and "://" not in step["open"]:
            step["open"] = str(path.parent.resolve() / Path(step["open"]).expanduser())
    return steps


def opened(steps: list) -> tuple:
    """What the steps open, by name, and those that are pages on this computer."""
    from .trace import clean_address
    names, pages = [], []
    for step in steps:
        place = step.get("open")
        if not place:
            continue
        if place.startswith(("http://", "https://")):
            name = clean_address(place)
        else:
            name = Path(place).name
            if Path(place).is_file() and Path(place) not in pages:
                pages.append(Path(place))
        if name not in names:
            names.append(name)
    return names, pages


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *words) -> None:
        pass


def address_of(place: str, served: dict) -> str:
    """Where the browser finds a page. A folder is served on this machine alone, by a server kept in served."""
    if "://" in place:
        if place.split("://")[0].lower() not in {"http", "https", "file"}:
            raise Refused(f"{place} is not a page: open an http or https address, or an .html file.")
        return place
    file = Path(place).expanduser().resolve()
    if file.is_dir():
        if not (file / "index.html").is_file():
            raise Refused(f"There is no index.html in the folder {place}, so there is no page to open.")
        if file not in served:
            served[file] = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=file))
            threading.Thread(target=served[file].serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{served[file].server_port}/"
    if not file.is_file() or file.suffix.lower() not in {".html", ".htm"}:
        raise Refused(f"There is no .html file at {place}, and no folder with an index.html. A web address starts with http:// or https://.")
    return file.as_uri()


def ease(p: float) -> float:
    """Minimum jerk: the speed of a hand that starts and ends at rest."""
    return p ** 3 * (10 + p * (6 * p - 15))


class Take:
    """One recording: the page, its frames and what the mouse did, all in the clock of time.time(). The page's own time and the mouse go slow times slower than in the video, so that Chrome has the time to draw every frame of it."""

    def __init__(self, page, size, room: Path, served: dict, slow: float = SLOW):
        self.page = page
        self.slow = slow
        self.frame = slow / RATE
        self.wide, self.high = size
        self.room = room
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.send("Animation.enable")
        self.served = served
        self.frames = []
        self.places = {}
        self.clicks = []
        self.actions = []
        self.moments = []
        self.dice = random.Random(7)
        self.traced = True

    def keep(self, event) -> None:
        stamps = event["metadata"]
        picture = self.room / f"{len(self.frames):06d}.jpg"
        picture.write_bytes(base64.b64decode(event["data"]))
        self.frames.append({
            "picture": picture,
            "stamp": stamps["timestamp"],
            "monotonic": stamps.get("monotonicTimestamp", math.inf),
        })
        received = {
            "sessionId": event["sessionId"],
        }
        self.cdp.send("Page.screencastFrameAck", received)

    def slow_down(self) -> None:
        """Movements made in CSS, and the beats a page draws on, have a clock of their own. It runs from each page's beginning, so the rate is set before the first page opens."""
        rate = {
            "playbackRate": 1 / self.slow,
        }
        self.cdp.send("Animation.setPlaybackRate", rate)

    def begin(self, scale: float) -> None:
        from playwright.sync_api import Error
        self.x, self.y = RESTING_PLACE[0] * self.wide, RESTING_PLACE[1] * self.high
        self.page.mouse.move(self.x, self.y)
        try:
            self.page.context.browser.start_tracing(page=self.page, categories=["-*", FRAME_TRACE])
        except Error:
            self.traced = False  # an app may offer no trace; drawn_times() then goes by the stamps alone
        self.cdp.on("Page.screencastFrame", self.keep)
        options = {
            "format": "jpeg",
            "quality": QUALITY,
            "maxWidth": round(self.wide * scale),
            "maxHeight": round(self.high * scale),
        }
        self.cdp.send("Page.startScreencast", options)
        waited = time.time() + 10
        while not self.frames:
            if time.time() > waited:
                raise Refused("The browser sent no picture of the page.")
            self.page.wait_for_timeout(20)
        self.page.wait_for_timeout(200)
        self.page.mouse.move(self.x, self.y)
        self.start = self.beat_drawn()
        self.awake = time.time() - time.monotonic()
        self.seen = self.x, self.y
        self.places[self.start] = self.seen

    def finish(self) -> dict:
        """The frames' trace, once the last frames are in."""
        self.rest(END_SECONDS)
        self.end = time.time()
        if self.end - time.monotonic() - self.awake > SLEPT_SECONDS:
            raise Refused("The computer slept while this was recorded. Keep it awake, and record it again.")
        self.page.wait_for_timeout(200)
        self.cdp.remove_listener("Page.screencastFrame", self.keep)
        self.cdp.send("Page.stopScreencast")
        return json.loads(self.page.context.browser.stop_tracing()) if self.traced else {"traceEvents": []}

    def rest(self, seconds: float) -> None:
        """Seconds of the video."""
        self.pause(seconds * self.slow)

    def pause(self, seconds: float) -> None:
        if time.time() + seconds - self.start > LONGEST * self.slow:
            raise Refused(f"The demo is over {LONGEST} s; make it shorter or cut it in two.")
        if seconds > 0:
            self.page.wait_for_timeout(seconds * 1000)

    def shares(self, seconds: float):
        """How much of a movement is done, at each frame of the video. The page gets it just after the frame before, so that it has beats to spare to draw it."""
        first = frame = math.floor((time.time() - self.start) / self.frame)
        done = 0
        while done < 1:
            frame = max(frame + 1, math.floor((time.time() - self.start) / self.frame))
            self.pause(self.start + frame * self.frame + BEAT / 2 - time.time())
            done = min(1, (frame - first) / (seconds * RATE))
            yield ease(done)

    def beat_drawn(self) -> float:
        return self.page.evaluate(BEAT_DRAWN)

    def note(self) -> float:
        """The beat at which the page drew what the mouse last did. The pointer is there from the first video frame that shows it, and until then where it was."""
        from playwright.sync_api import Error
        try:
            beat = self.beat_drawn()
        except Error:
            beat = time.time()
        frame = math.ceil((beat - self.start - BEAT / 2) / self.frame)
        self.places.setdefault(self.start + (frame - 1) * self.frame, self.seen)
        self.seen = self.x, self.y
        self.places[self.start + frame * self.frame] = self.seen
        return beat

    def move(self, x: float, y: float) -> None:
        self.x = min(self.wide - 1, max(0, x))
        self.y = min(self.high - 1, max(0, y))
        self.page.mouse.move(self.x, self.y)
        self.note()

    def travel(self, x: float, y: float, seconds=None) -> None:
        """The mouse goes there as a hand does, on a slight arc, and rests a moment."""
        from_x, from_y = self.x, self.y
        distance = math.hypot(x - from_x, y - from_y)
        for share in self.shares(seconds or 0.35 + 0.55 * min(1, distance / 900)):
            bow = 0.16 * share * (1 - share)
            self.move(from_x + (x - from_x) * share + (y - from_y) * bow, from_y + (y - from_y) * share - (x - from_x) * bow)
        self.rest(0.12)

    def wheel(self, pixels: float) -> None:
        gone = 0
        for share in self.shares(min(1.2, 0.4 + abs(pixels) / 1500)):
            self.page.mouse.wheel(0, pixels * share - gone)
            gone = pixels * share

    def press(self) -> float:
        self.page.mouse.down()
        beat = self.note()
        self.clicks.append({
            "t": beat,
            "x": self.x / self.wide,
            "y": self.y / self.high,
        })
        return beat

    def let_go(self) -> None:
        self.page.mouse.up()
        self.clicks[-1]["until"] = self.note()

    def find(self, target: str, seconds: float = FIND_SECONDS, pointed: bool = True):
        """The one element a target names, of those that can be reached: a field's label, its placeholder, visible text, a selector, then a part of a text. One that is covered counts only when it is alone."""
        from playwright.sync_api import Error
        page = self.page
        until = time.time() + seconds * self.slow
        while True:
            missed = []
            for named in (
                page.get_by_label(target, exact=True),
                page.get_by_placeholder(target, exact=True),
                page.get_by_text(target, exact=True),
                page.locator(target),
                page.get_by_text(target),
            ):
                try:
                    nodes = named.filter(visible=True).element_handles()
                    sights = page.evaluate(SIGHTS, [nodes, pointed])
                except Error:
                    continue
                reached = []
                clear = []
                for node, sight in zip(nodes, sights):
                    if sight["unreachable"]:
                        missed.append(f"{sight['says']}, {sight['unreachable']}")
                        continue
                    reached.append((node, sight["says"]))
                    if not sight["cover"]:
                        clear.append((node, sight["says"]))
                found = clear or reached
                if len(found) == 1:
                    return found[0][0]
                if found:
                    places = []
                    for _, says in found[:MOST_NAMED]:
                        places.append(says)
                    more = f"; and {len(found) - MOST_NAMED} more" if len(found) > MOST_NAMED else ""
                    raise Refused(f"\"{target}\" is {len(found)} things on the page: {'; '.join(places)}{more}. Name one with a selector.")
            if time.time() > until:
                if missed:
                    raise Refused(f"\"{target}\" is on the page but cannot be reached: {'; '.join(missed[:MOST_NAMED])}.")
                names = {}
                for name in page.evaluate(NAMES):
                    names[name.lower()] = name
                nearest = []
                for name in difflib.get_close_matches(target.lower(), names, 3, 0):
                    nearest.append(f"\"{names[name]}\"")
                raise Refused(f"nothing on the page is \"{target}\". The nearest are {', '.join(nearest) or 'none: the page is empty'}.")
            self.pause(0.05)

    def box(self, node) -> dict:
        """Where it is, once it holds still."""
        before = None
        for _ in range(180):
            box = node.bounding_box()
            if box and box == before:
                return box
            before = box
            self.pause(BEAT)
        raise Refused("the target does not hold still, or is gone.")

    def middle(self, box: dict) -> tuple:
        left, right = max(0, box["x"]), min(self.wide, box["x"] + box["width"])
        top, bottom = max(0, box["y"]), min(self.high, box["y"] + box["height"])
        return (left + right) / 2, (top + bottom) / 2

    def reach(self, target: str) -> dict:
        """The mouse goes to the target's middle, after scrolling it into view; the target's box in shares of the page."""
        node = self.find(target)
        box = self.box(node)
        if not 0 <= box["y"] + box["height"] / 2 <= self.high:
            self.wheel(box["y"] + box["height"] / 2 - self.high / 2)
            node.scroll_into_view_if_needed()
        for _ in range(3):
            box = self.box(node)
            x, y = self.middle(box)
            if math.hypot(x - self.x, y - self.y) < 0.5:
                break
            self.travel(x, y)
        else:
            raise Refused(f"\"{target}\" does not hold still.")
        cover = node.evaluate(COVER, [self.x, self.y])
        if cover:
            raise Refused(f"\"{target}\" is covered by {cover}.")
        return {
            "low": (max(0, box["x"] / self.wide), max(0, box["y"] / self.high)),
            "high": (min(1, (box["x"] + box["width"]) / self.wide), min(1, (box["y"] + box["height"]) / self.high)),
        }

    def click(self, target: str) -> dict:
        """Presses the target; the action so far, for its zoom."""
        action = self.reach(target)
        action["t"] = self.press()
        self.rest(PRESS_SECONDS)
        self.let_go()
        return action

    def keep_secrets(self) -> None:
        if self.page.evaluate("(secret) => document.activeElement?.matches(secret)", SECRET):
            raise Refused("the field is for a password, a code or a card; a demo never types those.")

    def type(self, text: str, into: str) -> dict:
        action = self.click(into)
        self.rest(0.2)
        self.keep_secrets()
        for letter in text:
            self.page.keyboard.type(letter)
            self.rest(self.dice.uniform(0.045, 0.1) + (0.05 if letter == " " else 0))
        return action

    def drag(self, target: str, to, seconds: float = DRAG_SECONDS) -> dict:
        action = self.reach(target)
        from_x, from_y = self.x, self.y
        action["t"] = self.press()
        self.rest(0.15)
        if isinstance(to, list):
            x, y = from_x + to[0], from_y + to[1]
        else:
            x, y = self.middle(self.box(self.find(to, pointed=False)))
        if not (0 <= x < self.wide and 0 <= y < self.high):
            raise Refused("the drag ends outside the visible part of the page; scroll first.")
        self.travel(x, y, seconds)
        self.let_go()
        across, down = (x - from_x) / self.wide, (y - from_y) / self.high
        low, high = action["low"], action["high"]
        action["low"] = max(0, min(low[0], low[0] + across)), max(0, min(low[1], low[1] + down))
        action["high"] = min(1, max(high[0], high[0] + across)), min(1, max(high[1], high[1] + down))
        return action

    def open(self, place: str) -> None:
        self.page.goto(address_of(place, self.served), wait_until="load", timeout=OPEN_SECONDS * 1000)

    def follow(self, steps: list, scale: float) -> None:
        """Every step in turn, recorded from when the first page is open."""
        from playwright.sync_api import Error
        for index, step in enumerate(steps):
            try:
                if index == 0:
                    step = dict(step)
                    if "open" in step:
                        self.open(step.pop("open"))
                    self.begin(scale)
                self.act(step)
            except Refused as reason:
                raise Refused(f"Step {index + 1}: {reason}")
            except Error as reason:
                raise Refused(f"Step {index + 1}: {str(reason).splitlines()[0]}")

    def act(self, step: dict) -> None:
        if "say" in step:
            self.moments.append({
                "t": time.time(),
                "say": step["say"].strip(),
            })
        action = None
        if "open" in step:
            self.open(step["open"])
        elif "click" in step:
            action = self.click(step["click"])
        elif "type" in step:
            action = self.type(step["type"], step["into"])
        elif "press" in step:
            if len(step["press"]) == 1:
                self.keep_secrets()
            self.page.keyboard.press(step["press"])
        elif "drag" in step:
            action = self.drag(step["drag"], step["to"], step.get("seconds", DRAG_SECONDS))
        elif "hover" in step:
            self.reach(step["hover"])
        elif "scroll" in step:
            if "over" in step:
                self.reach(step["over"])
            self.wheel(step["scroll"])
        elif isinstance(step.get("wait"), str):
            self.find(step["wait"], APPEAR_SECONDS, pointed=False)
        elif "wait" in step:
            self.rest(step["wait"])
        if action:
            action["until"] = time.time()
            action["zoom"] = step.get("zoom")
            self.actions.append(action)
        self.rest(step.get("hold", 0 if "wait" in step else REST_SECONDS))


def drawn_times(trace: dict, frames: list) -> list:
    """When the page drew what each frame shows. Chrome stamps a frame one to three beats after that; its own trace tells which drawing of the page was the last one put on the screen before the stamp."""
    begun = {}
    drawings = []
    for event in sorted(trace["traceEvents"], key=lambda event: event.get("ts", 0)):
        key = event["pid"], json.dumps(event.get("id2"))
        if event["name"] == "PipelineReporter" and event["ph"] == "b":
            begun[key] = {
                "page": event["ts"] / 1e6,
                "whole": "STATE_PRESENTED_ALL" in json.dumps(event["args"]),
                "screen": None,
            }
        elif event["name"] == "StartDrawToSwapStart" and event["ph"] == "b" and key in begun:
            begun[key]["screen"] = event["ts"] / 1e6
        elif event["name"] == "PipelineReporter" and key in begun:
            drawing = begun.pop(key)
            if drawing["whole"] and drawing["screen"]:
                drawings.append(drawing)
    drawings.sort(key=lambda drawing: drawing["screen"])
    times = []
    index = 0
    drawn = 0
    for frame in frames:
        while index < len(drawings) and drawings[index]["screen"] <= frame["monotonic"] + STAMP_SLACK:
            drawn = max(drawn, drawings[index]["page"])
            index += 1
        behind = frame["monotonic"] - drawn
        times.append(frame["stamp"] - (behind if behind < 4.5 * BEAT else BEAT))
    return times


def simplify(points: list) -> list:
    """The fewest points whose straight lines stay within PATH_ERROR of every point at its own time."""
    kept = {0, len(points) - 1}
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        start, end = points[first], points[last]
        worst, error = first, PATH_ERROR
        for index in range(first + 1, last):
            t, x, y = points[index]
            share = (t - start[0]) / (end[0] - start[0])
            off = max(abs(start[1] + (end[1] - start[1]) * share - x), abs(start[2] + (end[2] - start[2]) * share - y))
            if off > error:
                worst, error = index, off
        if worst > first:
            kept.add(worst)
            spans += [(first, worst), (worst, last)]
    few = []
    for index in sorted(kept):
        few.append(points[index])
    return few


def join(actions: list) -> list:
    """Actions close in time and place as one, so that they share a zoom."""
    groups = []
    for action in actions:
        if groups:
            group = groups[-1]
            low = min(group["low"][0], action["low"][0]), min(group["low"][1], action["low"][1])
            high = max(group["high"][0], action["high"][0]), max(group["high"][1], action["high"][1])
            near = max(high[0] - low[0], high[1] - low[1]) + ROOM <= 1 / SMALLEST_ZOOM
            soon = action["t"] - LEAD_SECONDS - group["until"] - HOLD_SECONDS < JOIN_SECONDS
            if near and soon and action["zoom"] == group["zoom"]:
                group["low"], group["high"], group["until"] = low, high, action["until"]
                continue
        groups.append(dict(action))
    return groups


def make_zooms(actions: list, seconds: float) -> list:
    """A zoom for each group of actions, from a little before it to a little after. Two with a short gap touch, which is one camera move from place to place; an action too wide for the smallest zoom, or whose step forbids it, gets none."""
    groups = join(actions)
    zooms = []
    for index, group in enumerate(groups):
        spread = max(group["high"][0] - group["low"][0], group["high"][1] - group["low"][1])
        scale = group["zoom"] or min(LARGEST_ZOOM, max(SMALLEST_ZOOM, 1 / (spread + ROOM)))
        middle = []
        for low, high in zip(group["low"], group["high"]):
            middle.append(min(1 - 0.5 / scale, max(0.5 / scale, (low + high) / 2)))
        begin = max(0, group["t"] - LEAD_SECONDS)
        if index:
            before = groups[index - 1]["until"]
            if begin - before - HOLD_SECONDS < JOIN_SECONDS:
                begin = max(begin, (before + group["t"]) / 2)
                zooms[-1]["end"] = begin
        zooms.append({
            "start": begin,
            "end": min(seconds, group["until"] + HOLD_SECONDS),
            "x": middle[0],
            "y": middle[1],
            "scale": scale,
            "shown": group["zoom"] is not False and (group["zoom"] or spread <= 1 / SMALLEST_ZOOM),
        })
    shown = []
    for zoom in zooms:
        if zoom.pop("shown"):
            shown.append(rounded(zoom))
    return shown


def rounded(values: dict) -> dict:
    kept = {}
    for name, value in values.items():
        kept[name] = round(value, 4) if isinstance(value, float) else value
    return kept


def write_video(settings: dict, frames: list, times: list, moments: list, size: tuple, target: Path) -> None:
    """Each video frame is the last picture the page had drawn by then."""
    command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(RATE), "-i", "-"]
    command += ["-vf", f"scale={size[0]}:{size[1]}:in_range=pc:in_color_matrix=bt601:{BT709}"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-movflags", "+faststart", str(target)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as maker:
        shown = 0
        for moment in moments:
            while shown + 1 < len(frames) and times[shown + 1] <= moment:
                shown += 1
            try:
                maker.stdin.write(frames[shown]["picture"].read_bytes())
            except BrokenPipeError:
                break
        _, problem = maker.communicate()
    if maker.returncode:
        raise Refused(f"The video was not made: {problem.decode()[-800:]}")


def name_of(steps: Path) -> str:
    """What the recordings of one file of steps begin with, so that doing it over finds the layer it made before."""
    return f"demo-{hashlib.sha256(str(Path(steps).resolve()).encode()).hexdigest()[:8]}-"


def develop(settings: dict, take: Take, trace: dict, room: Path, folder: Path, name: str, size: tuple) -> dict:
    """A finished take as folder/<name>.mp4 at the page's true speed, and what a screen layer holds."""
    count = round((take.end - take.start) / take.frame)
    moments = []
    for index in range(count):
        moments.append(take.start + index * take.frame + BEAT / 2)
    film = room / f"{name}.mp4"
    write_video(settings, take.frames, drawn_times(trace, take.frames), moments, size, film)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.move(film, folder / f"{name}.mp4")

    path = []
    for moment in sorted(take.places):
        x, y = take.places[moment]
        point = [round(max(0, moment - take.start) / take.slow, 4), round(x / take.wide, 4), round(y / take.high, 4)]
        if path and point[0] <= path[-1][0]:
            path.pop()
        path.append(point)
    for timed in [*take.clicks, *take.actions, *take.moments]:
        timed["t"] = max(0.0, timed["t"] - take.start) / take.slow
        if "until" in timed:
            timed["until"] = (timed["until"] - take.start) / take.slow
    clicks = []
    for click in take.clicks:
        clicks.append(rounded(click))
    moments = []
    for moment in take.moments:
        moments.append(rounded(moment))
    return {
        "src": f"media/{name}.mp4",
        "duration": round(count / RATE, 4),
        "width": size[0],
        "height": size[1],
        "path": simplify(path),
        "clicks": clicks,
        "zooms": make_zooms(take.actions, count / RATE),
        "moments": moments,
    }


def play(settings: dict, steps: list, folder: Path, name: str, size=(1280, 800), scale=2) -> dict:
    """Plays the steps and writes folder/<name>.mp4; returns what a screen layer holds: src, path, clicks and zooms, with the captions' moments."""
    check_steps(steps)
    if not SLUG.match(name):
        raise Refused("A demo's name is lower-case letters, digits and hyphens.")
    if round(size[0] * scale) % 2 or round(size[1] * scale) % 2:
        raise Refused(f"{size[0]} x {size[1]} at scale {scale} is not an even number of pixels each way.")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise Refused("Demos of web pages need Playwright. Install it with: pip install \"narro[demo]\"")
    room = Path(tempfile.mkdtemp(prefix="narro-demo-"))
    served = {}
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch(executable_path=render.browser(settings), args=[f"--force-device-scale-factor={scale}", "--disable-smooth-scrolling", *GPU])
            try:
                viewport = {
                    "width": size[0],
                    "height": size[1],
                }
                page = browser.new_context(viewport=viewport, device_scale_factor=scale, accept_downloads=False).new_page()
                page.add_init_script(SLOW_CLOCK + WATCH)
                take = Take(page, size, room, served)
                take.slow_down()
                take.follow(steps, scale)
                trace = take.finish()
            finally:
                browser.close()
        made = develop(settings, take, trace, room, folder, name, (round(size[0] * scale), round(size[1] * scale)))
    finally:
        for server in served.values():
            server.shutdown()
            server.server_close()
        shutil.rmtree(room, ignore_errors=True)
    return made
