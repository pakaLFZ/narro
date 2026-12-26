"""Light copies of a film's clips for the editor to play, made one at a time in the background and kept on disk. A render always reads the clip itself."""
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from .render import tool

KINDS = {".mp4", ".mov", ".m4v"}
LONGEST_SIDE = 1280
KEY_FRAME_EVERY = 15
MOST_MEGABITS = 16
FIT = f"scale=w='min({LONGEST_SIDE},iw)':h='min({LONGEST_SIDE},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
RATE = ["-maxrate", f"{MOST_MEGABITS}M", "-bufsize", f"{MOST_MEGABITS}M"]
HARDWARE = ["-c:v", "h264_videotoolbox", "-q:v", "65", *RATE]
SOFTWARE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", *RATE]


def copy_of(clip: Path) -> Path:
    """Where the clip's light copy is kept. A clip that changes gets another name, so an old copy is never played for it."""
    facts = clip.stat()
    return clip.parents[2] / ".cache" / f"light-{clip.name}-{facts.st_size}-{facts.st_mtime_ns}.mp4"


def ready_by(clip: Path, moment: int) -> bool:
    try:
        return copy_of(clip).stat().st_mtime_ns <= moment
    except FileNotFoundError:
        return False


def see_through(settings: dict, clip: Path) -> bool:
    """Whether the clip has an alpha channel, which every such format names with an a. H.264 would fill what is clear, so it has no light copy."""
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(clip)]
    return "a" in subprocess.run(command, capture_output=True, text=True).stdout


def make_copy(settings: dict, clip: Path) -> None:
    if see_through(settings, clip):
        return
    made = copy_of(clip)
    made.parent.mkdir(exist_ok=True)
    for old in made.parent.glob(f"light-{clip.name}-*"):
        old.unlink()
    part = made.with_suffix(f".{os.getpid()}.part")
    for encoder in (HARDWARE, SOFTWARE):
        command = ["nice", tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(clip), "-map", "0:v:0", "-map", "0:a:0?", "-c:a", "aac", "-vf", FIT, *encoder]
        command += ["-g", str(KEY_FRAME_EVERY), "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", str(part)]
        if subprocess.run(command, stdin=subprocess.DEVNULL).returncode == 0:
            os.utime(part)
            part.replace(made)
            return
    part.unlink(missing_ok=True)


class Clips:
    """Answers at once with what there is to play, and makes the copy that is missing. A page is known by the moment it was opened and keeps the files it began with, so that one address never changes from the clip to its copy halfway through."""

    def __init__(self, settings: dict):
        self.settings = settings
        self.started = time.time_ns()
        self.waiting = queue.Queue()
        self.lock = threading.Lock()
        self.asked = set()
        self.making = set()
        threading.Thread(target=self.work, daemon=True).start()

    def playable(self, clip: Path, opened: int | None) -> Path:
        """What a page opened at that moment plays; None is a page that asked for full quality."""
        if opened is None or clip.suffix.lower() not in KINDS or not clip.exists():
            return clip
        if ready_by(clip, opened):
            return copy_of(clip)
        self.ask(clip)
        return clip

    def ask(self, clip: Path) -> None:
        made = copy_of(clip)
        with self.lock:
            if made in self.asked or made.exists():
                return
            self.asked.add(made)
            self.making.add(clip)
        self.waiting.put(clip)

    def work(self) -> None:
        while True:
            clip = self.waiting.get()
            try:
                make_copy(self.settings, clip)
            except OSError as reason:
                print(f"No light copy of {clip.name}: {reason}", flush=True)
            finally:
                self.making.discard(clip)

    def news(self, folder: Path, opened: int | None) -> dict:
        """What a page plays for each clip, and what has changed since it was opened: the clips with a copy made after that, and whether more are on their way."""
        making = set(self.making)
        now = time.time_ns()
        playing = {}
        made = []
        for clip in sorted(folder.glob("*")):
            if clip.suffix.lower() not in KINDS:
                continue
            src = f"{folder.name}/{clip.name}"
            light = opened is not None and ready_by(clip, opened)
            playing[src] = "copy" if light else "original"
            if opened is not None and not light and ready_by(clip, now):
                made.append(src)
        return {
            "now": str(now),
            "making": any(clip.parent == folder for clip in making),
            "made": made,
            "playing": playing,
        }
