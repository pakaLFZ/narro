"""What the editor plays for a film's clips: each clip as it was when the page was opened, or a light copy of it made in the background. All of it is kept on disk in the video's .cache. A render always reads the clip itself."""
import ctypes
import itertools
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .render import tool
from .store import Refused
from .system import GENTLY, WINDOWS, nice

COPIED = {".mp4", ".mov", ".m4v"}
KINDS = COPIED | {".webm"}
SECOND = 1_000_000_000
SETTLES_IN = 1 * SECOND
KEPT_FOR = 3600 * SECOND
LONGEST_SIDE = 1280
KEY_FRAME_EVERY = 15
MOST_SPARE = 1_000_000_000
AT_ONCE, LATER = 0, 1
MOST_MEGABITS = 16
FIT = f"scale=w='min({LONGEST_SIDE},iw)':h='min({LONGEST_SIDE},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
RATE = ["-maxrate", f"{MOST_MEGABITS}M", "-bufsize", f"{MOST_MEGABITS}M"]
HARDWARE = ["-c:v", "h264_videotoolbox", "-q:v", "65", *RATE]
SOFTWARE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", *RATE]
ENCODERS = [SOFTWARE] if WINDOWS else [HARDWARE, SOFTWARE]


@dataclass(frozen=True)
class Version:
    """A clip as it was from one moment on, in a file of its own, which costs no room as long as the clip stays the same. An empty file stands for a version no longer kept."""
    path: Path
    mark: str
    seen: int

    @property
    def light(self) -> Path:
        return self.path.with_name(f"light-{self.mark}.mp4")

    def light_by(self, moment: int) -> bool:
        try:
            return self.light.stat().st_mtime_ns <= moment
        except FileNotFoundError:
            return False


def mark_of(clip: Path) -> str:
    facts = clip.stat()
    return f"{clip.name}-{facts.st_size}-{facts.st_mtime_ns}"


def room_of(folder: Path) -> Path:
    """Where what is made from the clips in a video's media folder is kept."""
    return folder.parents[1] / ".cache"


VERSION = re.compile(r"clip-((.+)-\d+-\d+)-(\d+)")
LISTED = {}


def versions(clip: Path) -> list:
    """Every version seen of the clip, the oldest first. The folder is read again only when something was put in it or taken out."""
    room = room_of(clip.parent)
    try:
        changed = room.stat().st_mtime_ns
    except FileNotFoundError:
        return []
    listed = LISTED.get(room)
    if not listed or listed[0] != changed:
        by_name = {}
        for path in room.glob("clip-*"):
            match = VERSION.fullmatch(path.stem)
            if match:
                by_name.setdefault(match[2], []).append(Version(path, match[1], int(match[3])))
        for found in by_name.values():
            found.sort(key=lambda version: version.seen)
        listed = LISTED[room] = (changed, by_name)
    return list(listed[1].get(clip.name, []))


def snapshot(clip: Path, target: Path) -> None:
    """A copy of its own, so that writing over the clip does not reach it: a clone, which macOS and Linux make at once and without room where the disk can, or else a plain copy. On a Mac it is asked of the system itself, as starting a program for each clip of a film keeps the person waiting."""
    if sys.platform == "darwin":
        if ctypes.CDLL(None).clonefile(os.fsencode(clip), os.fsencode(target), 0) == 0:
            return
    elif not WINDOWS and subprocess.run(["cp", "--reflink=auto", str(clip), str(target)], capture_output=True).returncode == 0:
        return
    shutil.copyfile(clip, target)


def clips_in(folder: Path) -> list:
    found = []
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() in KINDS and not path.name.startswith("."):
            found.append(path)
    return found


def see_through(settings: dict, clip: Path) -> bool:
    """Whether the clip has an alpha channel, which every such format names with an a. H.264 would fill what is clear, so it has no light copy."""
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(clip)]
    return "a" in subprocess.run(command, capture_output=True, text=True).stdout


def make_copy(settings: dict, clip: Path, made: Path) -> None:
    if see_through(settings, clip):
        return
    part = made.with_suffix(f".{os.getpid()}.part")
    for encoder in ENCODERS:
        command = [*nice(), tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(clip), "-map", "0:v:0", "-map", "0:a:0?", "-c:a", "aac", "-vf", FIT, *encoder]
        command += ["-g", str(KEY_FRAME_EVERY), "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", str(part)]
        if subprocess.run(command, stdin=subprocess.DEVNULL, **GENTLY).returncode == 0:
            os.utime(part)
            part.replace(made)
            return
    part.unlink(missing_ok=True)


class Clips:
    """Answers at once with what there is to play, and makes the light copy that is missing. A page is known by the moment it was opened and keeps the files there were then, so that one address never changes its file: not when a copy is made, and not when the clip is replaced."""

    def __init__(self, settings: dict):
        self.settings = settings
        self.waiting = queue.PriorityQueue()
        self.count = itertools.count()
        self.lock = threading.Lock()
        self.calm = threading.Condition()
        self.busier = 0
        self.asked = {}
        self.making = set()
        threading.Thread(target=self.work, daemon=True).start()

    def notice(self, clip: Path) -> bool:
        """Keeps the clip as it is now if it has changed. False while something is still writing it."""
        try:
            return self.keep(clip)
        except FileNotFoundError:
            return False

    def keep(self, clip: Path) -> bool:
        with self.lock:
            mark = mark_of(clip)
            known = versions(clip)
            if known and known[-1].mark == mark:
                return True
            if known and 0 <= time.time_ns() - clip.stat().st_mtime_ns < SETTLES_IN:
                return False
            room = room_of(clip.parent)
            room.mkdir(exist_ok=True)
            part = room / f"part-{clip.name}"
            part.unlink(missing_ok=True)
            snapshot(clip, part)
            if known and mark_of(clip) != mark:
                return False
            part.replace(room / f"clip-{mark}-{time.time_ns()}{clip.suffix}")
            return True

    def open(self, folder: Path) -> int:
        """The moment by which a page opened now is known."""
        for clip in clips_in(folder):
            self.notice(clip)
        return time.time_ns()

    def playable(self, clip: Path, opened: int, full: bool = False) -> Path:
        """What a page opened at that moment plays, in full quality if it asked for that."""
        if clip.suffix.lower() not in KINDS:
            return clip
        played = self.chosen(clip, opened, full)
        known = versions(clip)
        if known and played == known[-1].path and not full:
            self.ask(clip, known[-1], AT_ONCE)
        return played

    def prepare(self, folder: Path, names: list, when: int) -> None:
        """Has the light copies of a film's clips made, in the order they are given, before anyone asks to play them."""
        for name in names:
            clip = folder / name
            if self.notice(clip):
                self.ask(clip, versions(clip)[-1], when)

    def hold(self, by: int) -> None:
        """While something the person waits for is being made, held once more, no copy is begun."""
        with self.calm:
            self.busier += by
            self.calm.notify_all()

    def rest(self) -> None:
        """Waits until nothing is made that the person waits for."""
        with self.calm:
            self.calm.wait_for(lambda: not self.busier)

    def chosen(self, clip: Path, opened: int, full: bool) -> Path:
        """The version there was at that moment; of a clip added since, the first. The light copy, if it was there as well."""
        known = versions(clip)
        if not known and clip.exists():
            self.notice(clip)
            known = versions(clip)
        if not known:
            return clip
        chosen = known[0]
        for version in known:
            if version.seen <= opened:
                chosen = version
        if not chosen.path.stat().st_size:
            raise Refused(f"{clip.name} has been replaced since this page was opened.")
        return chosen.light if chosen.light_by(opened) and not full else chosen.path

    def ask(self, clip: Path, version: Version, when: int) -> None:
        """One asked for at once goes before those made ahead, also when it already waits among them."""
        if clip.suffix.lower() not in COPIED or version.light.exists():
            return
        with self.lock:
            if self.asked.get(version.mark, LATER + 1) <= when:
                return
            self.asked[version.mark] = when
            self.making.add(version)
        self.waiting.put((when, next(self.count), clip, version))

    def work(self) -> None:
        while True:
            _, _, clip, version = self.waiting.get()
            self.rest()
            if version.light.exists():
                self.making.discard(version)
                continue
            try:
                self.clear(clip)
                if versions(clip)[-1] == version:
                    make_copy(self.settings, version.path, version.light)
                else:
                    self.asked.pop(version.mark, None)
            except OSError as reason:
                print(f"No light copy of {clip.name}: {reason}", flush=True)
            finally:
                self.making.discard(version)

    def clear(self, clip: Path) -> None:
        """Empties the versions that were replaced long ago, and removes light copies of none that is kept."""
        with self.lock:
            known = versions(clip)
            kept = set()
            for version, later in zip(known, [*known[1:], None]):
                if later and later.seen < time.time_ns() - KEPT_FOR:
                    version.path.write_bytes(b"")
                else:
                    kept.add(version.light)
            for light in room_of(clip.parent).glob(f"light-{clip.name}-*"):
                if light not in kept:
                    light.unlink()

    def tidy(self, folder: Path, names: list) -> None:
        """Light copies of clips the film no longer uses are kept up to a limit, the newest longest. Those made a short while ago stay, as an open page may play them."""
        used = set()
        for name in names:
            for version in versions(folder / name):
                used.add(version.light)
        spare = []
        for light in room_of(folder).glob("light-*"):
            facts = light.stat()
            if light not in used and light.suffix != ".part":
                spare.append((facts.st_mtime_ns, facts.st_size, light))
        room = 0
        for made, size, light in sorted(spare, reverse=True):
            room += size
            if room > MOST_SPARE and made < time.time_ns() - KEPT_FOR:
                light.unlink(missing_ok=True)
                self.asked.pop(light.stem.removeprefix("light-"), None)

    def news(self, folder: Path, opened: int, full: bool) -> dict:
        """What a page plays for each clip, which of them a page opened now would play from another file, and whether there is more to come."""
        coming = False
        for clip in clips_in(folder):
            coming = not self.notice(clip) or coming
        for version in set(self.making):
            coming = coming or version.path.parent == room_of(folder)
        now = time.time_ns()
        playing = {}
        newer = []
        for clip in clips_in(folder):
            src = f"{folder.name}/{clip.name}"
            latest = self.chosen(clip, now, full)
            try:
                played = self.chosen(clip, opened, full)
            except Refused:
                played = None
            playing[src] = "copy" if played and played.name.startswith("light-") else "original"
            if played != latest:
                newer.append(src)
        return {
            "now": f"{now}{'f' if full else ''}",
            "coming": coming,
            "newer": newer,
            "playing": playing,
        }
