"""What to look at in a finished video before the person does: frames that repeat while something moves, frames unlike both their neighbours, sudden changes that are no cut, empty stretches, and each comment beside the same moment now.

A frame is judged in tiles, so that a small moving part of a still picture counts. The repeated and the odd frame follow ffmpeg's mpdecimate and VMAF's motion (https://ffmpeg.org/ffmpeg-filters.html#mpdecimate, https://github.com/Netflix/vmaf): the mean absolute difference from the frame before.
"""
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import render, study
from .store import Refused, write_json

WIDTH = 384
TILES = (18, 32)
AROUND_SECONDS = 0.1
MOVING = 0.4
SAME_SHARE = 0.25
LONGEST_STOP_SECONDS = 0.2
SIDE = 4
UNSTEADY = 4
FEWEST_TILES = 3
ODD_LEVELS = 4
JUMP_LEVELS = 6
JUMP_TIMES = 6
EMPTY_CONTRAST = 0.6
EMPTY_SECONDS = 0.3
JOIN_SECONDS = 0.25
MOST_SHOWN = 12
SAYS = {
    "repeats": "stands still for {count} of {of} frames while it should move",
    "odd frame": "one frame unlike the frames before and after it",
    "jump": "changes at once where no scene begins: a click, or a fault",
    "empty": "nothing to see for {seconds:.1f} s",
}


def tiles_of(difference: np.ndarray) -> np.ndarray:
    """The mean of each tile, for a stack of frames."""
    count, height, width = difference.shape
    down, across = TILES
    trimmed = difference[:, : height // down * down, : width // across * across]
    return trimmed.reshape(count, down, height // down, across, width // across).mean(axis=(2, 4)).reshape(count, -1)


def watch(settings: dict, video: Path, ratio: float) -> tuple:
    """For each frame and tile the change from the frame before, and from the one before that; and each frame's contrast."""
    size = (WIDTH, max(TILES[0], round(WIDTH / ratio)))
    one, two, contrast = [], [], []
    before = None
    for frames in study.stream(settings, video, size):
        grey = frames @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        joined = np.concatenate([np.repeat(grey[:1], 2, axis=0) if before is None else before, grey])
        before = joined[-2:]
        one.append(tiles_of(np.abs(joined[2:] - joined[1:-1])))
        two.append(tiles_of(np.abs(joined[2:] - joined[:-2])))
        contrast.append(grey.std(axis=(1, 2)))
    return np.concatenate(one), np.concatenate(two), np.concatenate(contrast)


def usual(change: np.ndarray, reach: int) -> np.ndarray:
    """How much each tile changes around a frame, the frame itself left out."""
    total = np.cumsum(np.concatenate([np.zeros((1, change.shape[1]), np.float64), change]), axis=0)
    numbers = np.arange(len(change))
    first, last = np.maximum(numbers - reach, 0), np.minimum(numbers + reach + 1, len(change))
    return (total[last] - total[first] - change) / np.maximum(last - first - 1, 1)[:, None]


def runs_of(flagged: np.ndarray, join: int) -> list:
    """The flagged frames, in runs with no gap longer than the join."""
    runs = []
    for frame in np.flatnonzero(flagged).tolist():
        if runs and frame - runs[-1][-1] <= join:
            runs[-1].append(frame)
        else:
            runs.append([frame])
    return runs


def stands_between(most: np.ndarray, run: list) -> bool:
    """Whether the picture moves steadily both before and after the run, so that the stop is no start, end, click or typed letter. The frame right after may catch up in one step. Beside a single repeated frame every other one may repeat as well, as in a clip of half the rate."""
    sides = []
    for side in (most[max(0, run[0] - SIDE) : run[0]], most[run[-1] + 2 : run[-1] + 2 + SIDE]):
        steps = side[side > MOVING]
        if len(steps) < (SIDE / 2 if len(run) == 1 else SIDE - 1) or steps.max() > UNSTEADY * np.median(steps):
            return False
        sides.append(np.median(steps))
    return bool((most[run] < SAME_SHARE * min(sides)).all())


def find_faults(one: np.ndarray, two: np.ndarray, contrast: np.ndarray, cuts: list, fps: float) -> list:
    """Every frame to look at, those close together and of one kind joined."""
    reach = max(2, round(fps * AROUND_SECONDS))
    around = usual(one, reach)
    most = one.max(axis=1)
    held = np.zeros(len(one), bool)
    for run in runs_of(most < SAME_SHARE * usual(most[:, None], SIDE)[:, 0], 1):
        if len(run) <= LONGEST_STOP_SECONDS * fps and stands_between(most, run):
            held[run] = True
    after, across = np.vstack([one[1:], one[-1:]]), np.vstack([two[1:], two[-1:]])
    apart = (np.minimum(one, after) > ODD_LEVELS + 2 * across).any(axis=1)
    jumps = ((one > JUMP_LEVELS) & (one > JUMP_TIMES * around)).sum(axis=1) >= FEWEST_TILES
    near_cut = np.zeros(len(one), bool)
    near_cut[:2] = True
    for cut in cuts:
        near_cut[max(0, cut - 1) : cut + 2] = True
    empty = contrast < EMPTY_CONTRAST
    flags = {
        "repeats": held & ~near_cut,
        "odd frame": apart,
        "jump": jumps & ~near_cut & ~apart & ~np.roll(apart, 1),
        "empty": empty,
    }
    join = max(1, round(fps * JOIN_SECONDS))
    found = []
    for kind, flagged in flags.items():
        for run in runs_of(flagged, join):
            seconds = (run[-1] - run[0] + 1) / fps
            if kind == "empty" and seconds < EMPTY_SECONDS:
                continue
            found.append({
                "kind": kind,
                "frame": run[0],
                "until": run[-1],
                "at": round(run[0] / fps, 3),
                "says": SAYS[kind].format(count=len(run), of=run[-1] - run[0] + 1, seconds=seconds),
            })
    found.sort(key=lambda fault: fault["frame"])
    return found


def fault_sheet(settings: dict, video: Path, times: np.ndarray, faults: list, ratio: float, target: Path):
    """Each fault as the frame before it, itself and the frame after it."""
    shown = faults[:MOST_SHOWN]
    if not shown:
        return None
    numbers, labels = [], []
    for fault in shown:
        for step, name in ((-1, "before"), (0, fault["kind"]), (1, "after")):
            numbers.append(min(len(times) - 1, max(0, fault["frame"] + step)))
            labels.append(f"{fault['at']:.2f} s  {name}")
    columns, size = study.arrange(len(numbers), 3, ratio)
    pictures = {}
    for number, picture in zip(sorted(set(numbers)), study.pull(settings, video, times, sorted(set(numbers)), size)):
        pictures[number] = picture
    cells = []
    for number, label in zip(numbers, labels):
        cells.append((label, pictures[number]))
    return str(study.lay_sheet(cells, columns, size, target))


def same_moment(note: dict, then: dict, now: dict) -> int:
    """The frame that shows now what the note was about: as far into the scene of the same name, or into the video."""
    seconds = note["frame"] / then["fps"]
    for scene in then["scenes"]:
        if scene["start"] <= seconds < scene["start"] + scene["duration"]:
            for other in now["scenes"]:
                if other["name"] == scene["name"]:
                    seconds = other["start"] + min(seconds - scene["start"], other["duration"] - 1 / now["fps"])
                    break
            break
    return max(0, min(now["frames"] - 1, round(seconds * now["fps"])))


def comment_sheet(settings: dict, studio, slug: str, version: dict, target: Path):
    """What each comment on an earlier version pointed at, with its drawing, beside the same moment of this one."""
    cells = []
    with tempfile.TemporaryDirectory(dir=studio.root) as temporary:
        room = Path(temporary)
        for note in studio.read_talk(slug)["notes"]:
            if note["frame"] is None or not 0 < note["v"] < version["v"] or note["status"] == "done":
                continue
            then = studio.version(slug, note["v"])
            frame = same_moment(note, then, version)
            was = render.still(settings, studio.version_folder(slug, note["v"]) / "video.mp4", then, note["frame"], room / "was.png", note["drawing"])
            shown = render.still(settings, studio.version_folder(slug, version["v"]) / "video.mp4", version, frame, room / "now.png")
            for name, path, at in ((f"v{note['v']}", was, note["frame"] / then["fps"]), (f"v{version['v']}", shown, frame / version["fps"])):
                picture = Image.open(path).convert("RGB")
                picture.load()
                cells.append((f"{name} {at:.2f} s  {' '.join(note['text'].split())[:70]}", picture))
    if not cells:
        return None
    columns, size = study.arrange(len(cells), 2, version["width"] / version["height"])
    fitted = []
    for label, picture in cells:
        fitted.append((label, picture.resize(size, Image.LANCZOS)))
    return str(study.lay_sheet(fitted, columns, size, target))


def review(settings: dict, video: Path, room: Path, studio=None, slug: str = "", version=None) -> dict:
    video, room = Path(video), Path(room)
    facts, times, _ = study.read_facts(settings, video)
    room.mkdir(parents=True, exist_ok=True)
    one, two, contrast = watch(settings, video, facts["ratio"])
    if len(one) < 3:
        raise Refused(f"{video.name} has fewer than three frames, so there is nothing to compare.")
    cuts = []
    if version:
        for scene in version["scenes"]:
            cuts.append(round(scene["start"] * version["fps"]))
    else:
        for cut in study.study(settings, video, room)["cuts"]:
            cuts.append(cut["frame"])
    faults = find_faults(one, two, contrast, cuts, facts["fps"])
    found = {
        "video": str(video),
        "seconds": facts["duration"],
        "fps": facts["fps"],
        "faults": faults,
        "sheet": fault_sheet(settings, video, times[: len(one)], faults, facts["ratio"], room / "faults.jpg"),
        "comments": comment_sheet(settings, studio, slug, version, room / "comments.jpg") if version else None,
    }
    write_json(room / "review.json", found)
    return found


def tell(found: dict) -> str:
    lines = [f"{found['seconds']:.2f} s at {found['fps']:g} frames a second, {study.counted(len(found['faults']), 'thing')} to look at."]
    for fault in found["faults"]:
        lines.append(f"  {fault['at']:7.2f} s  {fault['kind']:9s}  {fault['says']}")
    if found["sheet"]:
        lines.append(f"The first {min(MOST_SHOWN, len(found['faults']))}, each before, at and after: {found['sheet']}")
    if found["comments"]:
        lines.append(f"Each comment beside the same moment now: {found['comments']}")
    return "\n".join(lines)
