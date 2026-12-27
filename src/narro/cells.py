"""A film's picture in cells, the frames from one keyframe to the next. Each cell has a digest of everything that can change it, so a render draws only the cells no earlier version has and joins them without encoding anything again."""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image

from . import film as films
from . import render as engine
from .store import Refused, Studio

# What lets an html layer move by a clock of its own or change other layers, by the field it is written in.
REACHES_OUT = {
    "html": re.compile(r"<style|<link|<script|<iframe|<video|<animate|<set\b|animation|transition|media-", re.I),
    "css": re.compile(r"@|animation|transition|media-", re.I),
    "motion": re.compile(r"document|window|globalThis|parent|closest|animate\(|gsap\.(?!timeline|utils|parseEase)|\.(to|from|fromTo|set)\(\s*[\"'`\[]"),
}
NEAR = 1.5


def file_digest(path: Path) -> str:
    facts = path.stat()
    return digest_of(path, facts.st_size, facts.st_mtime_ns)


@lru_cache(maxsize=512)
def digest_of(path: Path, size: int, changed: int) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def moves_alone(path: Path) -> bool:
    if path.suffix.lower() == ".svg":
        return bool(REACHES_OUT["html"].search(path.read_text(errors="replace")))
    if path.suffix.lower() not in {".gif", ".webp", ".png"}:
        return False
    with Image.open(path) as picture:
        return getattr(picture, "is_animated", False)


def why_whole(film: dict, folder: Path) -> str:
    """What makes this film's cells depend on one another, in words; nothing for most films."""
    owners = {}
    for layer in film["layers"]:
        if layer["type"] != "html":
            continue
        for field, reach in REACHES_OUT.items():
            if reach.search(layer[field]):
                return f"the {field} of layer \"{layer['id']}\" may move by itself or reach other layers"
        for name in re.findall(r"\bid=[\"']?([^\"'\s>]+)", layer["html"]):
            if owners.setdefault(name, layer["id"]) != layer["id"]:
                return f"layers \"{owners[name]}\" and \"{layer['id']}\" both have an element with the id \"{name}\""
    for name in engine.used_media(film, folder):
        if moves_alone(folder / name):
            return f"{name} may move by itself"
    return ""


def maker_digest(settings: dict, folder: Path, draft: bool) -> str:
    """What draws and encodes: the engine and its settings, the browser, ffmpeg, and the files every page loads."""
    digest = hashlib.sha256(" ".join([platform.platform(), *engine.engine_options(draft, True)]).encode())
    for path in (Path(settings["engine"]) / "package-lock.json", Path(engine.browser(settings)), Path(engine.tool(settings, "ffmpeg")), folder / "stage.js", folder / "gsap.min.js", folder / "inter.woff2"):
        digest.update(file_digest(path).encode())
    return digest.hexdigest()


def cell_digest(film: dict, folder: Path, maker: str, first: int, frames: int) -> str:
    shown = films.part(film, first, frames)
    digest = hashlib.sha256(maker.encode())
    digest.update(films.page(films.from_zero(shown, first), "").encode())
    for name in sorted(engine.named_media(shown)):
        digest.update(file_digest(folder / name).encode())
    return digest.hexdigest()


def cell_lengths(settings: dict, video: Path) -> list:
    command = [engine.tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", str(video)]
    lengths = []
    for flags in subprocess.run(command, capture_output=True, text=True, check=True).stdout.split():
        if flags.startswith("K"):
            lengths.append(0)
        lengths[-1] += 1
    return lengths


def headers(settings: dict, video: Path) -> str:
    command = [engine.tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_data_hash", "sha256", "-show_entries", "stream=extradata_hash,time_base", "-of", "csv=p=0", str(video)]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def find_kept(studio: Studio, slug: str, film: dict, folder: Path, maker: str, versions: list) -> list:
    """The cells earlier versions already have, the newest first, also where a scene has moved."""
    total = films.frame_at(film, film["duration"])
    taken = bytearray(total)
    kept = []
    for version in reversed(versions):
        source = studio.version_folder(slug, version["v"])
        if not (source / "cells.json").exists() or version["fps"] != film["fps"]:
            continue
        cells = json.loads((source / "cells.json").read_text())
        moves = {0: None}
        for before in version["scenes"]:
            for scene in film["scenes"]:
                if scene["name"] == before["name"]:
                    moves[films.frame_at(film, scene["start"]) - films.frame_at(film, before["start"])] = None
        for move in moves:
            begin = 0
            for cell in cells:
                first, frames = begin + move, cell["frames"]
                if first >= 0 and first + frames <= total and not any(taken[first:first + frames]) and cell_digest(film, folder, maker, first, frames) == cell["digest"]:
                    taken[first:first + frames] = b"\1" * frames
                    kept.append({
                        "first": first,
                        "frames": frames,
                        "digest": cell["digest"],
                        "new": False,
                        "video": source / "video.mp4",
                        "begin": begin,
                    })
                begin += frames
    return sorted(kept, key=lambda cell: cell["first"])


def gaps(kept: list, total: int) -> list:
    """The runs of frames nothing is kept for."""
    runs = []
    at = 0
    for cell in [*kept, {"first": total, "frames": 0}]:
        if cell["first"] > at:
            runs.append([at, cell["first"]])
        at = cell["first"] + cell["frames"]
    return runs


def can_begin(film: dict, first: int) -> bool:
    """The engine takes a clip's frames at the film's rate from where a run begins, so with another speed they are the same only a whole number of them after the clip's start."""
    for layer in film["layers"]:
        if films.moving_picture(layer) and not layer.get("hidden"):
            begin = films.frame_at(film, layer["start"])
            passed = (first - begin) * layer.get("speed", 1)
            if begin < first < films.frame_at(film, layer["end"]) and abs(passed - round(passed)) > 1e-6:
                return False
    return True


def plan(film: dict, kept: list, total: int) -> tuple:
    """What stays kept and what is drawn. A run that cannot begin where it does starts a cell earlier, and runs that nearly touch are drawn as one, which is quicker than starting the engine twice."""
    while True:
        runs = gaps(kept, total)
        again = []
        for index, (begin, _) in enumerate(runs):
            if begin and not can_begin(film, begin):
                again.append((begin - 1, begin))
            elif index and begin - runs[index - 1][1] <= NEAR * film["fps"]:
                again.append((runs[index - 1][1], begin))
        if not again:
            return kept, runs
        staying = []
        for cell in kept:
            if not any(begin < cell["first"] + cell["frames"] and cell["first"] < until for begin, until in again):
                staying.append(cell)
        kept = staying


def draw_run(settings: dict, film: dict, slug: str, kept: Path, room: Path, first: int, frames: int, maker: str, draft: bool, progress) -> list:
    engine.lay_out(settings, films.part(film, first, frames), slug, kept, room, os.link, first)
    video = room / "picture.mp4"
    engine.run_engine(settings, room, video, draft, progress, True)
    cells = []
    at = first
    for length in cell_lengths(settings, video):
        cells.append({
            "first": at,
            "frames": length,
            "digest": cell_digest(film, kept, maker, at, length),
            "new": True,
            "video": video,
            "begin": at - first,
        })
        at += length
    if at != first + frames:
        raise Refused(f"The engine drew {at - first} frames instead of {frames}.")
    return cells


def join_cells(settings: dict, cells: list, fps: int, target: Path) -> None:
    """Copies the cells one after another. The half frames keep each cut clear of the frames beside it; every frame then gets its time by its number, and the headers stand once, at the file's start."""
    pieces = []
    for cell in cells:
        if pieces and pieces[-1]["video"] == cell["video"] and pieces[-1]["until"] == cell["begin"]:
            pieces[-1]["until"] += cell["frames"]
        else:
            pieces.append({
                "video": cell["video"],
                "begin": cell["begin"],
                "until": cell["begin"] + cell["frames"],
            })
    lines = ["ffconcat version 1.0"]
    for piece in pieces:
        path = str(piece["video"].resolve()).replace("'", "'\\''")
        lines += [f"file '{path}'", f"inpoint {(piece['begin'] + 0.5) / fps:.6f}", f"outpoint {(piece['until'] - 0.5) / fps:.6f}"]
    listing = target.with_suffix(".txt")
    listing.write_text("\n".join(lines), newline="\n")
    command = [engine.tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-map", "0:v:0", "-c", "copy"]
    command += ["-bsf:v", f"filter_units=remove_types=7-8,setts=ts=N/({fps}*TB):duration=1/({fps}*TB)", str(target)]
    subprocess.run(command, check=True)
    listing.unlink()


def draw(settings: dict, studio: Studio, slug: str, film: dict, script: Path, target: Path, draft: bool, versions: list, progress) -> tuple:
    """Draws what is new and joins it with what is kept. Returns the cells of the picture, and why it was drawn whole after all if a joined one would not do."""
    total = films.frame_at(film, film["duration"])
    maker = maker_digest(settings, script, draft)
    cells, runs = plan(film, find_kept(studio, slug, film, script, maker, versions), total)
    new = sum(end - begin for begin, end in runs)
    done = 0
    rooms = target.parent / "rooms"
    try:
        for begin, end in runs:
            def share(percent):
                progress(int((done + (end - begin) * percent / 100) * 100 / new))
            cells += draw_run(settings, film, slug, script, rooms / str(begin), begin, end - begin, maker, draft, share)
            done += end - begin
        cells.sort(key=lambda cell: cell["first"])
        if len(runs) == 1 and new == total:
            cells[0]["video"].replace(target)
            return cells, ""
        videos = {cell["video"] for cell in cells}
        why = "the earlier version was encoded in another way"
        if len({headers(settings, video) for video in videos}) == 1:
            join_cells(settings, cells, film["fps"], target)
            if engine.probe(settings, target)["frames"] != total:
                why = "a joined picture did not have every frame"
            elif engine.busiest_second(settings, target) > engine.MOST_MEGABITS:
                why = f"a joined picture went over {engine.MOST_MEGABITS} megabits a second"
            else:
                return cells, ""
    finally:
        shutil.rmtree(rooms, ignore_errors=True)
    return draw(settings, studio, slug, film, script, target, draft, [], progress)[0], why


def record(cells: list) -> list:
    kept = []
    for cell in cells:
        kept.append({
            "frames": cell["frames"],
            "digest": cell["digest"],
        })
    return kept


def drawn_in(film, scenes: list, cells: list) -> list:
    """How many frames of each scene were drawn anew."""
    counts = []
    for scene in scenes if cells else []:
        begin, until = films.frame_at(film, scene["start"]), films.frame_at(film, scene["start"] + scene["duration"])
        drawn = 0
        for cell in cells:
            if cell["new"]:
                drawn += max(0, min(until, cell["first"] + cell["frames"]) - max(begin, cell["first"]))
        counts.append(drawn)
    return counts
