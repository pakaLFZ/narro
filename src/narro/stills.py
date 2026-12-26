"""One frame of a clip as a small picture, for the scenes at the left of the editor. Each is made once and kept in the video's .cache."""
import subprocess
import threading
from pathlib import Path

from .render import tool
from .store import Refused

MOST_PIXELS = 960
KEPT = 200
LOCK = threading.Lock()


def still(settings: dict, clip: Path, second: float, room: Path) -> Path:
    """The frame a player shows at that second; past the end of the clip, its last one."""
    if not clip.exists():
        raise Refused(f"{clip.name} is not among the video's media.")
    facts = clip.stat()
    made = room / f"still-{clip.name}-{facts.st_size}-{facts.st_mtime_ns}-{second:.3f}.jpg"
    if made.exists():
        return made
    with LOCK:
        if made.exists():
            return made
        room.mkdir(parents=True, exist_ok=True)
        part = room / "part-still.jpg"
        part.unlink(missing_ok=True)
        size = f"scale='min({MOST_PIXELS},iw)':'min({MOST_PIXELS},ih)':force_original_aspect_ratio=decrease"
        # Through RGB with exact rounding: ffmpeg's quick way makes white 253, which shows as an edge on a white film.
        exact = "flags=bicubic+accurate_rnd+full_chroma_int"
        look = f"{size}:{exact},format=gbrp,scale=out_color_matrix=bt601:out_range=full:{exact},format=yuvj444p"
        command = [tool(settings, "ffmpeg"), "-v", "error", "-y"]
        picture = ["-map", "0:v:0", "-vf", look, "-q:v", "3", "-update", "1", str(part)]
        subprocess.run([*command, "-ss", f"{second:.3f}", "-i", str(clip), "-frames:v", "1", *picture], capture_output=True)
        if not part.exists():
            subprocess.run([*command, "-sseof", "-1", "-i", str(clip), *picture], check=True)
        part.replace(made)
        kept = sorted(room.glob("still-*.jpg"), key=lambda each: each.stat().st_mtime)
        for old in kept[:-KEPT]:
            old.unlink()
    return made
