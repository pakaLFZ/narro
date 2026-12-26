"""Numbered pictures as one clip: each once, or picked so that the movement they show has a steady speed, several folders one after the other."""
import math
import os
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

from .render import BT709, tool
from .store import Refused

SOFT_SECONDS = 0.4
UNEVEN = 0.02
TIE = 1e-9
CROP = re.compile(r"(\d+)x(\d+)(?:\+(\d+)\+(\d+))?")
TURNS = {
    "left": Image.Transpose.ROTATE_90,
    "right": Image.Transpose.ROTATE_270,
}


def numbered(folder: Path) -> list:
    """The pictures of a folder in the order of the last number in their names."""
    found = {}
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            continue
        digits = re.findall(r"\d+", path.stem)
        if not digits:
            raise Refused(f"{path.name} has no number in its name, so its place is not known. Number it, or take it out of {folder}.")
        number = int(digits[-1])
        if number in found:
            raise Refused(f"{found[number].name} and {path.name} have the same number, {number}. Keep one of them in {folder}.")
        found[number] = path
    if not found:
        raise Refused(f"There are no PNG or JPEG pictures in {folder}.")
    paths = []
    for number in sorted(found):
        paths.append(found[number])
    return paths


def one_size(paths: list) -> tuple:
    size = None
    for path in paths:
        try:
            with Image.open(path) as picture:
                size = size or picture.size
                if picture.size != size:
                    raise Refused(f"{path.name} is {picture.width} x {picture.height}, but {paths[0].name} is {size[0]} x {size[1]}. A clip's pictures all have one size.")
        except UnidentifiedImageError:
            raise Refused(f"{path.name} is not a picture. Draw it again, or take it out of {path.parent}.")
    return size


def cut_out(crop: str, size: tuple) -> tuple:
    """The box of WIDTHxHEIGHT+X+Y, or of WIDTHxHEIGHT around the middle."""
    asked = CROP.fullmatch(crop)
    if not asked:
        raise Refused(f"--crop is WIDTHxHEIGHT around the middle, or WIDTHxHEIGHT+X+Y from the top left, such as 1080x1080+60+0, not {crop}.")
    width, height = int(asked[1]), int(asked[2])
    left = (size[0] - width) // 2 if asked[3] is None else int(asked[3])
    top = (size[1] - height) // 2 if asked[4] is None else int(asked[4])
    if not width or not height or left < 0 or top < 0 or left + width > size[0] or top + height > size[1]:
        raise Refused(f"--crop {crop} reaches outside the pictures, which are {size[0]} x {size[1]}.")
    return left, top, left + width, top + height


def read_along(path: Path, pictures: list) -> np.ndarray:
    """How far the movement is at each picture: one number for each, which never goes back."""
    if not path.is_file():
        raise Refused(f"There is no file of numbers at {path}.")
    numbers = []
    for word in re.split(r"[\s,;\[\]]+", path.read_text(encoding="utf-8")):
        if not word:
            continue
        try:
            numbers.append(float(word))
        except ValueError:
            raise Refused(f"{path.name} holds \"{word[:40]}\", which is not a number. It takes one number for each picture and nothing else.")
    if len(numbers) != len(pictures):
        raise Refused(f"{path.name} has {len(numbers)} numbers for the {len(pictures)} pictures of {pictures[0].parent}. It takes one for each picture.")
    along = np.array(numbers)
    if not np.isfinite(along).all():
        raise Refused(f"{path.name} holds a number that is not finite.")
    back = np.flatnonzero(np.diff(along) < 0)
    if len(back):
        raise Refused(f"{path.name} goes back at {pictures[back[0] + 1].name}, from {along[back[0]]:g} to {along[back[0] + 1]:g}. The numbers say how far the movement is, so they only grow.")
    if along[-1] == along[0]:
        raise Refused(f"{path.name} does not grow, so nothing moves.")
    return along


def steady(along: np.ndarray, count: int, soft: int) -> np.ndarray:
    """Which picture each of count frames shows, so that along grows by the same step from frame to frame, apart from the first and last soft ones, where the speed comes up and goes down."""
    steps = np.arange(count - 1) + 0.5
    share = np.clip(np.minimum(steps, count - 1 - steps) / max(0.5, min(soft, (count - 1) / 2)), 0, 1)
    gone = np.append(0, np.cumsum(share))
    wanted = along[0] + (along[-1] - along[0]) * gone / gone[-1]
    after = np.searchsorted(along, wanted).clip(1, len(along) - 1)
    shown = after - (wanted - along[after - 1] <= along[after] - wanted + TIE * (along[-1] - along[0]))
    shown[0], shown[-1] = 0, len(along) - 1
    return shown


def unevenness(pictures: list, along: np.ndarray, shown: np.ndarray, soft: int, fps: int) -> str:
    """What to say when the movement at its full speed has steps that differ, and the length or the pictures that would make them one."""
    steps = np.diff(along[shown])[soft:len(shown) - 1 - soft]
    if not len(steps) or np.ptp(steps) <= UNEVEN * steps.mean():
        return ""
    gaps = np.diff(along)
    last = len(along) - 1
    full = len(shown) - 1 - min(soft, (len(shown) - 1) / 2)
    each = max(1, round(last / full))
    says = f"The steps of {pictures[0].parent.name} are uneven at full speed: from {steps.min():.3g} to {steps.max():.3g} a frame."
    again = np.count_nonzero(steps == 0)
    if again:
        widest = int(gaps.argmax())
        says += f" {again} frames repeat a picture; the widest gap is between {pictures[widest].name} and {pictures[widest + 1].name}."
    says += f" {math.ceil(each * full) + 1} pictures evenly spaced in that number would give {each} a frame."
    if last % each == 0 and np.ptp(gaps) <= UNEVEN * gaps.mean():
        says += f" These {last + 1} do so with --seconds {(last // each + soft + 1) / fps:.3f}."
    return says


def whole_frames(seconds: float, fps: int, name: str) -> int:
    if not math.isfinite(seconds) or seconds < 0:
        raise Refused(f"--{name} is a number of seconds, 0 or more.")
    return round(seconds * fps)


def plan(folders: list, fps: int, alongs=(), seconds=None, soft: float = SOFT_SECONDS, rest: float = 0, hold: float = 0, fade: float = 0) -> tuple:
    """Every frame of the clip as (picture, the picture it fades from or None, the new one's share), and what is worth saying about it."""
    if len(alongs) not in {0, 1, len(folders)}:
        raise Refused(f"There are {len(folders)} folders and {len(alongs)} files of numbers. Give --along once for all of them, or once for each.")
    rests, holds, fades, softs = whole_frames(rest, fps, "rest"), whole_frames(hold, fps, "hold"), whole_frames(fade, fps, "fade"), whole_frames(soft, fps, "soft")
    if fades > rests and len(folders) > 1:
        raise Refused(f"The fade happens while the next movement rests at its start, so --rest is at least as long as --fade: --rest {fade:g}.")
    frames = []
    says = []
    for turn, folder in enumerate(folders):
        pictures = numbered(folder)
        shown = np.arange(len(pictures))
        if alongs or seconds is not None:
            along = read_along(alongs[turn % len(alongs)], pictures) if alongs else shown.astype(float)
            count = len(pictures) if seconds is None else whole_frames(seconds, fps, "seconds")
            if count < 2 or len(pictures) < 2:
                raise Refused(f"A movement needs two pictures and two frames; {folder} has {len(pictures)} for {count}.")
            shown = steady(along, count, softs)
            says.append(unevenness(pictures, along, shown, softs, fps))
        before = frames[-1][0] if frames else None
        for index in range(rests):
            share = (index + 1) / fades if before and index + 1 < fades else 1
            frames.append((pictures[0], before if share < 1 else None, share))
        for index in shown:
            frames.append((pictures[index], None, 1))
        for _ in range(holds):
            frames.append((pictures[-1], None, 1))
    return frames, [said for said in says if said]


def join_pictures(settings: dict, folders: list, fps: int, target: Path, crop=None, turn=None, **pace) -> list:
    """The pictures of the folders as an H.264 clip marked bt709; what plan() has to say about it."""
    frames, says = plan(folders, fps, **pace)
    every = []
    for folder in folders:
        every += numbered(folder)
    size = one_size(every)
    box = cut_out(crop, size) if crop else (0, 0, *size)
    wide, high = box[2] - box[0], box[3] - box[1]
    if turn:
        wide, high = high, wide
    if wide % 2 or high % 2:
        raise Refused(f"The pictures are {wide} x {high}; H.264 needs an even number of pixels each way.")

    read = {}

    def pixels(path: Path) -> np.ndarray:
        if path not in read:
            while len(read) > 1:
                read.pop(next(iter(read)))
            with Image.open(path) as picture:
                seen = picture.convert("RGB").crop(box)
            read[path] = np.asarray(seen.transpose(TURNS[turn]) if turn else seen)
        return read[path]

    part = target.with_name(f".{target.stem}-{os.getpid()}.mp4")
    command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{wide}x{high}", "-r", str(fps), "-i", "-"]
    command += ["-vf", f"scale={BT709}", "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-movflags", "+faststart", str(part)]
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as maker:
            for picture, before, share in frames:
                seen = pixels(picture)
                if before:
                    seen = (pixels(before) * (1 - share) + seen * share).round().astype(np.uint8)
                try:
                    maker.stdin.write(seen.tobytes())
                except BrokenPipeError:
                    break
            _, problem = maker.communicate()
        if maker.returncode:
            raise Refused(f"The clip was not made: {problem.decode()[-800:]}")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return says
