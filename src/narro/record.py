"""Records a window or a display without its pointer, and turns the pointer's log into the path, clicks and zooms a screen layer holds.

Recording is done by "narro recorder", a small Mac app of its own (desktop/recorder), so that macOS gives the Screen Recording permission to it alone.
Drawing the pointer afterwards, smoothed by a spring and with zooms to the clicks, follows Screenize (https://github.com/syi0808/screenize) and Reframed (https://github.com/jkuri/reframed).
"""
import json
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from .store import Refused
from .system import WINDOWS, alive

INSTALLED = Path("/Applications/narro.app/Contents/Resources/narro recorder.app")
PERMISSION = "macOS does not let narro see the screen yet. Open System Settings, Privacy & Security, Screen & System Audio Recording, turn on \"narro recorder\", then record again."
ON_WINDOWS = "narro does not record the screen on Windows yet. Record with the Snipping Tool, then add the video to the film."
ANSWER_SECONDS = 15
FINISH_SECONDS = 60

STEPS_A_SECOND = 120
SPRING = 20
DRAG_STEP_SECONDS = 0.1
PATH_ERROR = 0.003
FARTHEST = -1, 2

LEAD_SECONDS = 0.8
HOLD_SECONDS = 1.2
JOIN_SECONDS = 1.5
SMALLEST_ZOOM, LARGEST_ZOOM = 1.4, 2.2
ROOM = 0.3


def recorder(settings: dict) -> Path:
    if WINDOWS:
        raise Refused(ON_WINDOWS)
    place = Path(settings.get("recorder") or INSTALLED).expanduser()
    if not place.exists():
        raise Refused(f"There is no narro recorder at {place}. Build it with desktop/recorder/build.sh and put its place in the config as \"recorder\".")
    return place


def launch(settings: dict, *words) -> None:
    """Through `open`, so that the permission asked for is the recorder's own; a plain program has its caller's."""
    place = recorder(settings)
    if place.suffix == ".app":
        subprocess.run(["open", "-n", "-g", "-a", str(place), "--args", *words], check=True, stdin=subprocess.DEVNULL)
    else:
        subprocess.Popen([str(place), *words], stdin=subprocess.DEVNULL, start_new_session=True)


def wait_for(answer, seconds: float):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = answer()
        if found:
            return found
        time.sleep(0.05)
    raise Refused("The narro recorder did not answer. Try again; if it stays silent, build it again with desktop/recorder/build.sh.")


def choices(settings: dict) -> dict:
    """The displays and windows that can be recorded, front to back."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "choices.json"
        launch(settings, "list", "--out", str(out))
        wait_for(out.exists, ANSWER_SECONDS)
        found = json.loads(out.read_text())
    if not found["allowed"]:
        raise Refused(PERMISSION)
    return found


def state(folder: Path) -> dict:
    path = Path(folder) / "state.json"
    if not path.exists():
        return {
            "state": "none",
        }
    told = json.loads(path.read_text())
    if told["state"] == "recording" and not alive(told["pid"]) and json.loads(path.read_text()) == told:
        return {
            "state": "failed",
            "reason": "The recorder stopped before it finished the video.",
        }
    return told


def start(settings: dict, target: dict, folder: Path, sound: bool) -> dict:
    """Records target, {"window": id} or {"display": id}, into folder; returns once the first picture is in."""
    folder = Path(folder).resolve()
    if state(folder)["state"] == "recording":
        raise Refused("It is recording already. Stop that recording first.")
    [kind, number] = next(iter(target.items()), ("", None))
    if len(target) != 1 or kind not in ("window", "display") or not isinstance(number, int):
        raise Refused("Choose one window or one display to record.")
    words = ["record", f"--{kind}", str(number), "--out", str(folder)]
    if sound:
        words.append("--sound")
    choices(settings)
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("stop", "state.json", "pointer.json", "screen.mp4"):
        (folder / name).unlink(missing_ok=True)
    launch(settings, *words)
    wait_for((folder / "state.json").exists, ANSWER_SECONDS)
    return finished(folder)


def stop(settings: dict, folder: Path) -> dict:
    folder = Path(folder)
    if state(folder)["state"] == "none":
        raise Refused("Nothing is being recorded there.")
    (folder / "stop").touch()
    wait_for(lambda: state(folder)["state"] != "recording", FINISH_SECONDS)
    return finished(folder)


def finished(folder: Path) -> dict:
    told = state(folder)
    if told["state"] == "failed":
        raise Refused(f"The recording failed. {told['reason']}")
    return told


def spring(signal: np.ndarray) -> np.ndarray:
    """A critically damped spring following the signal forwards and then backwards, which cancels its lag."""
    reach = np.arange(-STEPS_A_SECOND, STEPS_A_SECOND + 1) * SPRING / STEPS_A_SECOND
    kernel = (1 + np.abs(reach)) * np.exp(-np.abs(reach))
    kernel /= kernel.sum()
    padded = np.pad(signal, STEPS_A_SECOND, mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def bend(path: np.ndarray, anchors: np.ndarray, wanted: np.ndarray) -> np.ndarray:
    """The path moved smoothly, by the spring's own shape, so that it passes through the wanted places at the anchors."""
    distance = np.abs(anchors[:, None] - anchors[None, :]) * SPRING / STEPS_A_SECOND
    pushes = np.zeros_like(path)
    pushes[anchors] = np.linalg.solve((1 + distance) * np.exp(-distance), wanted - path[anchors])
    reach = np.arange(-STEPS_A_SECOND, STEPS_A_SECOND + 1) * SPRING / STEPS_A_SECOND
    shape = (1 + np.abs(reach)) * np.exp(-np.abs(reach))
    moved = path.copy()
    for axis in range(2):
        moved[:, axis] += np.convolve(pushes[:, axis], shape)[STEPS_A_SECOND:-STEPS_A_SECOND]
    return moved


def simplify(times: np.ndarray, places: np.ndarray, kept: set) -> list:
    """The fewest points, by halving at the worst one, whose straight lines stay within PATH_ERROR of the path at every moment."""
    ends = sorted(kept | {0, len(times) - 1})
    spans = list(zip(ends, ends[1:]))
    while spans:
        first, last = spans.pop()
        share = (times[first:last + 1] - times[first]) / (times[last] - times[first])
        line = places[first] + share[:, None] * (places[last] - places[first])
        errors = np.abs(places[first:last + 1] - line).max(axis=1)
        worst = first + int(errors.argmax())
        if errors.max() > PATH_ERROR and first < worst < last:
            kept.add(worst)
            spans += [(first, worst), (worst, last)]
    return sorted(kept | set(ends))


def read_clicks(buttons: list, seconds: float) -> list:
    """Each press inside the picture with the moment it was let go."""
    clicks = []
    pressed = None
    for change in sorted(buttons, key=lambda change: change["t"]):
        if change["down"]:
            pressed = {
                "t": change["t"],
                "x": change["x"],
                "y": change["y"],
                "until": seconds,
            }
            if 0 <= change["t"] <= seconds and 0 <= change["x"] <= 1 and 0 <= change["y"] <= 1:
                clicks.append(pressed)
        elif pressed:
            pressed["until"] = min(change["t"], seconds)
            pressed = None
    return clicks


def make_zooms(times: np.ndarray, places: np.ndarray, clicks: list, seconds: float) -> list:
    groups = []
    for click in clicks:
        held = places[(times >= click["t"]) & (times <= click["until"])]
        touched = np.clip(np.vstack([held, [[click["x"], click["y"]]]]), 0, 1)
        low, high = touched.min(axis=0), touched.max(axis=0)
        if groups:
            group = groups[-1]
            pause = click["t"] - LEAD_SECONDS - (group["until"] + HOLD_SECONDS)
            both = np.minimum(low, group["low"]), np.maximum(high, group["high"])
            if pause < JOIN_SECONDS and (both[1] - both[0]).max() + ROOM <= 1 / SMALLEST_ZOOM:
                group["low"], group["high"] = both
                group["until"] = click["until"]
                continue
        groups.append({
            "t": click["t"],
            "until": click["until"],
            "low": low,
            "high": high,
        })
    zooms = []
    for index, group in enumerate(groups):
        spread = float((group["high"] - group["low"]).max())
        scale = round(min(LARGEST_ZOOM, max(SMALLEST_ZOOM, 1 / (spread + ROOM))), 4)
        middle = np.clip((group["low"] + group["high"]) / 2, 0.5 / scale, 1 - 0.5 / scale)
        begin = max(0, group["t"] - LEAD_SECONDS)
        if index:
            before = groups[index - 1]["until"]
            if begin - (before + HOLD_SECONDS) < JOIN_SECONDS:
                begin = max(begin, (before + group["t"]) / 2)
                zooms[-1]["end"] = round(begin, 4)
        zooms.append({
            "start": round(begin, 4),
            "end": round(min(seconds, group["until"] + HOLD_SECONDS), 4),
            "x": round(float(middle[0]), 4),
            "y": round(float(middle[1]), 4),
            "scale": scale,
            "whole": spread <= 1 / SMALLEST_ZOOM,
        })
    shown = []
    for zoom in zooms:
        if zoom.pop("whole"):
            shown.append(zoom)
    return shown


def tidy(pointer: dict, seconds: float) -> dict:
    """The recorder's log as a screen layer's path, clicks and zooms.

    The path stays within PATH_ERROR of the smoothed one, and is exactly where each button went down and up. Zooms that touch, one's end being the next one's start, are one camera move from place to place. A drag too wide for the smallest zoom gets none.
    """
    if not pointer["samples"]:
        return {
            "path": [],
            "clicks": [],
            "zooms": [],
        }
    raw = np.array(pointer["samples"], dtype=float)
    raw[:, 1:] = np.clip(raw[:, 1:], *FARTHEST)
    clicks = read_clicks(pointer["buttons"], seconds)
    times = np.arange(max(2, int(seconds * STEPS_A_SECOND) + 1)) / STEPS_A_SECOND
    steps = np.column_stack([np.interp(times, raw[:, 0], raw[:, 1]), np.interp(times, raw[:, 0], raw[:, 2])])
    places = np.column_stack([spring(steps[:, 0]), spring(steps[:, 1])])

    anchors = {}
    kept = set()
    for click in clicks:
        moments = np.append(np.arange(click["t"], click["until"], DRAG_STEP_SECONDS), click["until"])
        for moment in moments:
            step = min(len(times) - 1, round(moment * STEPS_A_SECOND))
            place = [np.interp(moment, raw[:, 0], raw[:, 1]), np.interp(moment, raw[:, 0], raw[:, 2])]
            if moment == click["t"]:
                place = [click["x"], click["y"]]
            if moment in (click["t"], click["until"]):
                if step in kept:
                    continue
                kept.add(step)
                times[step] = moment
            anchors[step] = place
    if anchors:
        order = np.array(sorted(anchors))
        wanted = []
        for step in order:
            wanted.append(anchors[step])
        places = bend(places, order, np.array(wanted))

    path = []
    for step in simplify(times, places, kept):
        path.append([round(float(times[step]), 4), round(float(places[step, 0]), 4), round(float(places[step, 1]), 4)])
    for click in clicks:
        for name in click:
            click[name] = round(float(click[name]), 4)
    return {
        "path": path,
        "clicks": clicks,
        "zooms": make_zooms(raw[:, 0], raw[:, 1:], clicks, seconds),
    }


def begin(settings: dict, studio, slug: str, target: dict, sound: bool) -> dict:
    return start(settings, target, studio.folder(slug) / "recording", sound)


def finish(settings: dict, studio, slug: str) -> dict:
    """The recording as the video's own media, with the pointer's path, its clicks and the zooms to them."""
    from . import render, trace
    folder = studio.folder(slug) / "recording"
    stop(settings, folder)
    facts = render.media_facts(settings, folder / "screen.mp4")
    tidied = tidy(json.loads((folder / "pointer.json").read_text()), facts["duration"])
    media = studio.folder(slug) / "script" / "media"
    media.mkdir(parents=True, exist_ok=True)
    count = 1
    while (media / f"recording-{count}.mp4").exists():
        count += 1
    (folder / "screen.mp4").replace(media / f"recording-{count}.mp4")
    trace.keep(studio, trace.place_of(media / f"recording-{count}.mp4"), "recording", media / f"recording-{count}.mp4", by="person")
    return facts | tidied | {
        "src": f"media/recording-{count}.mp4",
    }
