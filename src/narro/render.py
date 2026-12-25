"""Script to MP4 through HyperFrames, and pictures of frames through ffmpeg."""
import json
import os
import re
import shutil
import subprocess
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image, ImageDraw

from .store import Refused, Studio, now, write_json

STRIP_PICTURES = 24
PROGRESS = "@hf-progress "


def environment(settings: dict) -> dict:
    return os.environ | {
        "PATH": f"{settings['node_bin']}:{settings['ffmpeg_bin']}:{os.environ['PATH']}",
        "HYPERFRAMES_FFMPEG_PATH": tool(settings, "ffmpeg"),
        "HYPERFRAMES_FFPROBE_PATH": tool(settings, "ffprobe"),
        "HYPERFRAMES_BROWSER_PATH": settings["chrome"],
        "PRODUCER_HEADLESS_SHELL_PATH": settings["chrome"],
        "HYPERFRAMES_NO_TELEMETRY": "1",
        "DO_NOT_TRACK": "1",
        "HYPERFRAMES_NO_UPDATE_CHECK": "1",
        "HYPERFRAMES_SKIP_SKILLS": "1",
    }


def engine_command(settings: dict) -> str:
    return str(Path(settings["engine"]) / "node_modules" / ".bin" / "hyperframes")


def tool(settings: dict, name: str) -> str:
    return str(Path(settings["ffmpeg_bin"]) / name)


class SceneReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scenes = []

    def handle_starttag(self, tag, attrs):
        named = dict(attrs)
        if named.get("data-scene") and named.get("data-start") and named.get("data-duration"):
            self.scenes.append({
                "name": named["data-scene"],
                "start": float(named["data-start"]),
                "duration": float(named["data-duration"]),
            })


def read_scenes(script: Path) -> list:
    reader = SceneReader()
    reader.feed((script / "index.html").read_text())
    return sorted(reader.scenes, key=lambda scene: scene["start"])


def probe(settings: dict, video: Path) -> dict:
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=width,height,r_frame_rate,nb_read_packets", "-of", "json", str(video)]
    stream = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)["streams"][0]
    fps = float(Fraction(stream["r_frame_rate"]))
    frames = int(stream["nb_read_packets"])
    return {
        "width": stream["width"],
        "height": stream["height"],
        "fps": fps,
        "frames": frames,
        "duration": frames / fps,
    }


def make_strip(settings: dict, video: Path, facts: dict, target: Path) -> None:
    rate = STRIP_PICTURES / facts["duration"]
    filters = f"fps={rate:.6f}:round=up,scale=-2:90,tile={STRIP_PICTURES}x1"
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(video), "-vf", filters, "-frames:v", "1", "-q:v", "4", str(target)], check=True)


def render(settings: dict, studio: Studio, slug: str, summary: str, draft: bool = False, progress=lambda percent: None) -> dict:
    folder = studio.folder(slug)
    script = folder / "script"
    if not (script / "index.html").exists():
        raise Refused(f"{script}/index.html is missing.")
    lint = subprocess.run([engine_command(settings), "lint", str(script)], env=environment(settings), capture_output=True, text=True)
    if lint.returncode:
        raise Refused(f"The script has errors:\n{lint.stdout}{lint.stderr}")
    versions = studio.versions(slug)
    number = versions[-1]["v"] + 1 if versions else 1
    target = studio.version_folder(slug, number)
    if target.exists():
        raise Refused(f"{target} exists without a finished version: another render is running, or one was killed. Delete that folder if none is running.")
    target.mkdir()
    try:
        shutil.copytree(script, target / "script", ignore=shutil.ignore_patterns(".hyperframes", "renders"))
        video = target / "video.mp4"
        command = ["nice", "-n", "10", engine_command(settings), "render", str(target / "script"), "-o", str(video), "--workers", str(settings["workers"]), "--quality", "draft" if draft else "looks", "--keyframe-interval", "0.5", "--no-best-effort"]
        process = subprocess.Popen(command, env=environment(settings), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        log = []
        shown = -1
        for line in process.stdout:
            log.append(line)
            if line.startswith(PROGRESS):
                percent = int(json.loads(line[len(PROGRESS):]).get("pct", 0))
                if percent != shown:
                    shown = percent
                    progress(percent)
        if process.wait() or not video.exists():
            raise Refused("The render failed:\n" + "".join(log[-30:]))
        shutil.rmtree(target / "script" / ".hyperframes", ignore_errors=True)
        facts = probe(settings, video)
        make_strip(settings, video, facts, target / "strip.jpg")
        version = {
            "v": number,
            "summary": summary,
            "draft": draft,
            "created": now(),
            "scenes": read_scenes(target / "script"),
        } | facts
        write_json(target / "version.json", version)
        return version
    except BaseException:
        shutil.rmtree(target)
        raise


def still(settings: dict, video: Path, facts: dict, frame: int, target: Path, drawing=()) -> Path:
    """Exactly that frame, with a note's drawing on it."""
    frame = max(0, min(facts["frames"] - 1, frame))
    seconds = max(0, (frame - 0.5) / facts["fps"])
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", "-ss", f"{seconds:.6f}", "-i", str(video), "-frames:v", "1", str(target)], check=True)
    if drawing:
        picture = Image.open(target).convert("RGB")
        pen = ImageDraw.Draw(picture)
        width = max(3, picture.width // 320)
        for shape in drawing:
            points = [(x * picture.width, y * picture.height) for x, y in shape["points"]]
            if shape["type"] == "box":
                (ax, ay), (bx, by) = points[0], points[-1]
                pen.rectangle([min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)], outline=shape["color"], width=width)
            elif shape["type"] == "arrow":
                (ax, ay), (bx, by) = points[0], points[-1]
                pen.line([(ax, ay), (bx, by)], fill=shape["color"], width=width)
                length = max(1, ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5)
                ux, uy = (bx - ax) / length, (by - ay) / length
                head = width * 5
                left = (bx - head * ux + head * 0.6 * uy, by - head * uy - head * 0.6 * ux)
                right = (bx - head * ux - head * 0.6 * uy, by - head * uy + head * 0.6 * ux)
                pen.polygon([(bx, by), left, right], fill=shape["color"])
            else:
                pen.line(points, fill=shape["color"], width=width, joint="curve")
        picture.save(target)
    return target


def sheet(pictures: list, target: Path, columns: int = 3, width: int = 640) -> Path:
    """Several frames in one picture, each with its time written under it."""
    small = []
    for seconds, path in pictures:
        picture = Image.open(path).convert("RGB")
        small.append((seconds, picture.resize((width, round(picture.height * width / picture.width)))))
    cell = max(picture.height for _, picture in small) + 18
    rows = -(-len(small) // columns)
    page = Image.new("RGB", (width * min(columns, len(small)), cell * rows), "white")
    pen = ImageDraw.Draw(page)
    for index, (seconds, picture) in enumerate(small):
        x, y = width * (index % columns), cell * (index // columns)
        page.paste(picture, (x, y))
        pen.text((x + 4, y + cell - 15), f"{seconds:.2f} s", fill="black")
    page.save(target)
    return target


def new_script(settings: dict, folder: Path, title: str) -> Path:
    here = Path(__file__).parent / "template"
    modules = Path(settings["engine"]) / "node_modules"
    script = folder / "script"
    safe_title = re.sub(r"[<>&\"]", "", title)
    (script / "index.html").write_text((here / "index.html").read_text().replace("{{title}}", safe_title).replace("{{id}}", folder.name))
    shutil.copy(modules / "gsap" / "dist" / "gsap.min.js", script)
    shutil.copy(modules / "@fontsource-variable" / "inter" / "files" / "inter-latin-wght-normal.woff2", script / "inter.woff2")
    return script / "index.html"
