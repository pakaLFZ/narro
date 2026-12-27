"""One library for the studio's media, so nothing has to pass through the Downloads folder.

studio/media/                 what is kept for every video, in plain folders that the Finder shows as they are
studio/<slug>/exports/        what the videos and posters gave: listed here too, as finished
studio/<slug>/script/media/   what each video is made of: listed here too, as in the video

A file is named by its place in the studio. A video takes a copy of what it uses, so it stays whole when the library changes; on a Mac's own disk the copy takes no room.
"""
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import trace
from .store import SLUG, Refused, Studio
from .system import NOT_IN_NAMES, allowed_name

SHELF = "media"
KINDS = {
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
    ".webp": "image",
    ".gif": "image",
    ".svg": "image",
    ".mp4": "video",
    ".mov": "video",
    ".m4v": "video",
    ".webm": "video",
    ".mp3": "audio",
    ".m4a": "audio",
    ".wav": "audio",
    ".aac": "audio",
    ".flac": "audio",
    ".aiff": "audio",
    ".ogg": "audio",
    ".woff2": "font",
    ".ttf": "font",
    ".otf": "font",
}
DOCUMENTS = {".pdf", ".md", ".txt", ".srt", ".vtt", ".csv"}
MOST_DEEP = 6


def kind_of(path: Path):
    suffix = path.suffix.lower()
    return "document" if suffix in DOCUMENTS else KINDS.get(suffix)


def shelf(studio: Studio) -> Path:
    folder = studio.root / SHELF
    folder.mkdir(exist_ok=True)
    return folder


def clean_name(name: str) -> str:
    """A name as a person would type it, without what a file's name cannot hold."""
    name = unicodedata.normalize("NFC", str(name))
    name = re.sub(NOT_IN_NAMES, " ", name)
    name = allowed_name(" ".join(name.split()).lstrip(".").strip())
    if not name:
        raise Refused("Give it a name.")
    return name[:120]


def folder_at(studio: Studio, name, make: bool = False) -> Path:
    """A folder of the library by its name, as "cavitas" or "cavitas/launch"; the library itself without one."""
    parts = []
    for part in str(name or "").split("/"):
        if part.strip():
            parts.append(clean_name(part))
    if len(parts) > MOST_DEEP:
        raise Refused(f"Folders go at most {MOST_DEEP} deep.")
    folder = shelf(studio).joinpath(*parts)
    if make:
        folder.mkdir(parents=True, exist_ok=True)
    elif not folder.is_dir():
        raise Refused(f"There is no folder {name} in the library.")
    return folder


def free_path(folder: Path, name: str) -> Path:
    """The name given, with a number when something has it already."""
    path, count = folder / name, 1
    while path.exists():
        count += 1
        path = folder / f"{Path(name).stem}-{count}{Path(name).suffix}"
    return path


def alike(folder: Path, source: Path):
    """The file in the folder that is the same through and through, so nothing is kept twice."""
    size = source.stat().st_size
    for path in sorted(folder.iterdir()):
        if path.is_file() and not path.name.startswith(".") and path.suffix.lower() == source.suffix.lower() and path.stat().st_size == size and filecmp.cmp(path, source, shallow=False):
            return path
    return None


def copy(source: Path, target: Path) -> None:
    part = target.with_name(f".{uuid.uuid4().hex[:8]}.part")
    try:
        cloned = sys.platform == "darwin" and subprocess.run(["/bin/cp", "-c", str(source), str(part)], capture_output=True).returncode == 0
        if not cloned:
            shutil.copyfile(source, part)
        os.utime(part)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def told(studio: Studio, path: Path, place: str, title=None) -> dict:
    facts = path.stat()
    inside = path.parent.relative_to(shelf(studio)).as_posix() if place == "library" else ""
    return {
        "id": path.relative_to(studio.root).as_posix(),
        "name": path.name,
        "kind": kind_of(path),
        "place": place,
        "folder": "" if inside == "." else inside,
        "video": title,
        "bytes": facts.st_size,
        "changed": datetime.fromtimestamp(facts.st_mtime, timezone.utc).isoformat(timespec="milliseconds"),
        "mark": facts.st_mtime_ns // 1000000,
    }


def everything(studio: Studio) -> dict:
    """Every file of the studio's media, newest first, and the library's folders."""
    found, folders = [], []
    root = shelf(studio)
    for parent, inside, names in os.walk(root):
        inside[:] = [name for name in inside if not name.startswith(".")]
        if Path(parent) != root:
            folders.append(Path(parent).relative_to(root).as_posix())
        for name in names:
            path = Path(parent) / name
            if not name.startswith(".") and kind_of(path) and path.is_file():
                found.append(told(studio, path, "library"))
    for video in studio.root.glob("*/video.json"):
        if not SLUG.match(video.parent.name):
            continue
        title = json.loads(video.read_text())["title"]
        for place, room in [("finished", "exports"), ("video", "script/media"), ("video", "script/music")]:
            for path in (video.parent / room).glob("*"):
                if not path.name.startswith(".") and kind_of(path) and path.is_file():
                    found.append(told(studio, path, place, title))
    found.sort(key=lambda each: each["changed"], reverse=True)
    return {
        "files": found,
        "folders": sorted(folders, key=str.casefold),
    }


def find(studio: Studio, name) -> Path:
    """The file with that name in the studio: only one that the library lists."""
    parts = Path(str(name or "")).parts
    known = len(parts) > 1 and not any(part.startswith(".") or part == "/" for part in parts)
    if known and parts[0] != SHELF:
        known = bool(SLUG.match(parts[0])) and (parts[1:-1] in {("exports",), ("script", "media"), ("script", "music")})
    path = studio.root.joinpath(*parts) if known else None
    if path is None or not path.is_file() or not kind_of(path) or not path.resolve().is_relative_to(studio.root.resolve()):
        raise Refused(f"There is no {name} among the media. `narro media list` shows what there is.")
    return path


def kept(studio: Studio, name) -> Path:
    """A file of the library itself, which may be moved, renamed and thrown away. What a video holds is changed in the video."""
    path = find(studio, name)
    if Path(name).parts[0] != SHELF:
        raise Refused(f"{path.name} belongs to a video. Keep a copy in the library to change it here.")
    return path


def add(studio: Studio, source: Path, folder=None, name=None) -> Path:
    """A copy of a file from anywhere, in the library. The same file is not kept twice in one folder."""
    source = Path(source)
    if not source.is_file():
        raise Refused(f"There is no file {source}.")
    name = clean_name(name or source.name)
    if not kind_of(Path(name)):
        raise Refused(f"The library keeps pictures, videos, sounds, fonts and texts, not {Path(name).suffix or 'files without an ending'}.")
    room = folder_at(studio, folder, make=True)
    target = alike(room, source)
    if not target:
        target = free_path(room, name)
        copy(source, target)
    trace.carry(studio, source, target)
    return target


def use(studio: Studio, slug: str, name, room: str = "media") -> Path:
    """A copy of a file for a video to use, or the one it has already."""
    source = find(studio, name)
    if source.suffix.lower() not in KINDS:
        raise Refused(f"A video takes pictures, videos, sounds and fonts, not {source.suffix}.")
    folder = studio.folder(slug) / "script" / room
    folder.mkdir(parents=True, exist_ok=True)
    target = alike(folder, source)
    if not target:
        target = free_path(folder, film_name(source.name))
        copy(source, target)
    trace.carry(studio, source, target)
    return target


def take(studio: Studio, slug: str, source: Path, **made) -> tuple:
    """A file from anywhere for a video to use, with what made it: `script`, `data`, `command`, `app`, `address`, `title`. One drawn again by the same script, or taken again from the same place, goes in place of the one before; another of the same name goes beside it. A file already in the video's media folder stays where it is."""
    source = Path(source).expanduser()
    if not source.is_file():
        raise Refused(f"There is no file {source}.")
    if source.suffix.lower() not in KINDS:
        raise Refused(f"A video takes pictures, videos, sounds and fonts, not {source.suffix or 'files without an ending'}. The data a picture is drawn from goes with it: --data {source.name}")
    folder = studio.folder(slug) / "script" / "media"
    folder.mkdir(parents=True, exist_ok=True)
    if not any(made.get(name) for name in ("script", "data", "app", "address")):
        said = trace.beside(source)
        for name, value in made.items():
            if value:
                said[name] = value
        made = said
    made_at = datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat(timespec="microseconds")
    if source.resolve().parent == folder.resolve():
        target = source.resolve()
    else:
        target = folder / film_name(source.name)
        before = trace.read(trace.place_of(target)) if target.exists() else None
        if not (before and same_maker(before, made)):
            target = alike(folder, source) or free_path(folder, target.name)
        if not target.exists() or not filecmp.cmp(source, target, shallow=False):
            copy(source, target)
    if made.get("script"):
        kind = "script"
    elif made.get("app"):
        kind = "app"
    elif made.get("address"):
        kind = "address"
    else:
        kind = "data" if made.get("data") else "file"
    if kind == "file" and not made.get("title"):
        trace.carry(studio, source, target)
        kept = trace.read(trace.place_of(target))
        if kept:
            return target, kept
    return target, trace.keep(studio, trace.place_of(target), kind, target, was=source, at=made_at, **made)


def same_maker(record: dict, made: dict) -> bool:
    if made.get("script"):
        return record.get("source", {}).get("script") == Path(made["script"]).name
    if made.get("app"):
        return record.get("app") == made["app"]
    return bool(made.get("address")) and record.get("address") == made["address"]


def film_name(name: str) -> str:
    """The name of a file inside a video: letters, digits and hyphens, as the film's addresses take them."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(name).stem).strip("-_")[:60] or "file"
    return f"{stem}{Path(name).suffix.lower()}"


def move(studio: Studio, name, folder=None) -> Path:
    path = kept(studio, name)
    room = folder_at(studio, folder, make=True)
    if room == path.parent:
        return path
    return renamed(path, free_path(room, path.name))


def renamed(path: Path, target: Path) -> Path:
    path.rename(target)
    trace.follow(path, target)
    return target


def rename(studio: Studio, name, to: str) -> Path:
    """The new name keeps the file's ending."""
    path = kept(studio, name)
    to = clean_name(to)
    if to.lower().endswith(path.suffix.lower()):
        to = to[: -len(path.suffix)].rstrip() or to
    target = path.with_name(f"{to}{path.suffix}")
    if target.name == path.name:
        return path
    if target.exists() and not target.samefile(path):
        raise Refused(f"There is a {target.name} in this folder already.")
    return renamed(path, target)


def rename_folder(studio: Studio, name: str, to: str) -> str:
    folder = folder_at(studio, name)
    if folder == shelf(studio):
        raise Refused("The library itself keeps its name.")
    target = folder.with_name(clean_name(to))
    if target.exists() and not target.samefile(folder):
        raise Refused(f"There is a folder {target.name} already.")
    return folder.rename(target).relative_to(shelf(studio)).as_posix()


def drop(studio: Studio, name) -> Path:
    """Into the studio's own bin, from which it can be put back."""
    path = kept(studio, name)
    return throw(studio, path, f"{path.stem}-{uuid.uuid4().hex[:6]}{path.suffix}")


def drop_folder(studio: Studio, name: str) -> Path:
    folder = folder_at(studio, name)
    if folder == shelf(studio):
        raise Refused("The library itself stays.")
    return throw(studio, folder, f"{folder.name}-{uuid.uuid4().hex[:6]}")


def throw(studio: Studio, path: Path, name: str) -> Path:
    trash = studio.root / ".trash"
    trash.mkdir(exist_ok=True)
    return renamed(path, trash / name)
