"""Script to MP4: the picture through HyperFrames, the sound through sound.py, and pictures of frames through ffmpeg."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
from fractions import Fraction
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image, ImageDraw, UnidentifiedImageError

from . import film as films
from .store import Refused, Studio, now, write_json

STRIP_PICTURES = 24
PROGRESS = "@hf-progress "
SOUND_FILES = {"music.json", "music"}
MOST_MEGABITS = 50
LIGHT_MEGABITS = 20
LIGHT = {}
LIGHT_LOCK = threading.Lock()
AAC_RATE = "256k"
BT709 = "out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"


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


def lay_out(settings: dict, film: dict, slug: str, script: Path, target: Path, copy=shutil.copy2, first: int = 0) -> None:
    """The film, or a part of it from its first frame on, as a folder the engine can render: its page, what draws it, and the media its layers use."""
    modules = Path(settings["engine"]) / "node_modules"
    target.mkdir(parents=True, exist_ok=True)
    (target / "index.html").write_text(films.page(film, slug, first))
    shutil.copy(films.STAGE, target / "stage.js")
    shutil.copy(modules / "gsap" / "dist" / "gsap.min.js", target)
    shutil.copy(modules / "@fontsource-variable" / "inter" / "files" / "inter-latin-wght-normal.woff2", target / "inter.woff2")
    for name in used_media(film, script):
        (target / name).parent.mkdir(exist_ok=True)
        copy(script / name, target / name)


def named_media(film: dict) -> set:
    names = set()
    for layer in film["layers"]:
        if "src" in layer:
            names.add(layer["src"])
        font = layer.get("style", {}).get("font", "")
        if font.startswith("media/"):
            names.add(font)
        for text in (layer.get("html", ""), layer.get("css", ""), layer.get("motion", "")):
            names.update(re.findall(r"media/[A-Za-z0-9][A-Za-z0-9._-]*", text))
    return names


def used_media(film: dict, script: Path) -> list:
    names = named_media(film)
    for name in names:
        if not (script / name).exists():
            raise Refused(f"{name} is used by the film but missing from {script}.")
    return sorted(names)


def picture_digest(folder: Path, film) -> str:
    """The same for the same picture. When it matches an earlier version's, only the sound is made again."""
    digest = hashlib.sha256()
    if film:
        film = film | {
            "layers": films.seen(film),
            "scenes": [],
        }
        digest.update(json.dumps(film, sort_keys=True).encode())
        paths = [folder / "stage.js"]
        for name in used_media(film, folder):
            paths.append(folder / name)
    else:
        paths = []
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.relative_to(folder).parts[0] not in SOUND_FILES:
                paths.append(path)
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def engine_options(draft: bool, capped: bool) -> list:
    options = ["--quality", "draft" if draft else "looks", "--keyframe-interval", "0.5", "--no-best-effort"]
    if capped:
        options += ["--max-bitrate", f"{MOST_MEGABITS * 0.75:g}M", "--buffer-size", f"{MOST_MEGABITS * 0.2:g}M"]
    return options


def run_engine(settings: dict, script: Path, target: Path, draft: bool, progress, capped: bool = False) -> None:
    command = ["nice", "-n", "5", engine_command(settings), "render", str(script), "-o", str(target), "--workers", str(settings["workers"]), *engine_options(draft, capped)]
    process = subprocess.Popen(command, env=environment(settings), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    log = []
    shown = -1
    try:
        for line in process.stdout:
            log.append(line)
            if line.startswith(PROGRESS):
                percent = int(json.loads(line[len(PROGRESS):]).get("pct", 0))
                if percent != shown:
                    shown = percent
                    progress(percent)
    except BaseException:
        process.terminate()
        process.wait()
        raise
    if process.wait() or not target.exists():
        raise Refused("The render failed:\n" + "".join(log[-30:]))


def has_sound(settings: dict, video: Path) -> bool:
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(video)]
    return bool(subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip())


def join(settings: dict, picture: Path, sound: bytes, target: Path) -> None:
    """The picture as it is, with the mix beside it; nothing of the picture is encoded again."""
    command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(picture)]
    if sound:
        command += ["-i", "-", "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", AAC_RATE]
    else:
        command += ["-map", "0:v:0"]
    subprocess.run([*command, "-c:v", "copy", "-movflags", "+faststart", str(target)], input=sound, check=True)


def busiest_second(settings: dict, video: Path) -> float:
    """The most a player has to read in one second, in megabits."""
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,size", "-of", "csv=p=0", str(video)]
    seconds = {}
    for line in subprocess.run(command, capture_output=True, text=True, check=True).stdout.splitlines():
        moment, size = line.split(",")[:2]
        second = int(float(moment))
        seconds[second] = seconds.get(second, 0) + int(size)
    return max(seconds.values(), default=0) * 8 / 1e6


def ease_rate(settings: dict, video: Path) -> bool:
    """Fine detail that moves, such as a million atoms, can ask for more than players and apps read smoothly; such a picture is written again within MOST_MEGABITS."""
    if busiest_second(settings, video) <= MOST_MEGABITS:
        return False
    eased = video.with_name("eased.mp4")
    command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(video), "-map", "0", "-c", "copy", "-c:v", "libx264", "-preset", "slow", "-crf", "16"]
    command += ["-maxrate", f"{MOST_MEGABITS * 0.75:g}M", "-bufsize", f"{MOST_MEGABITS * 0.2:g}M", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(eased)]
    subprocess.run(command, check=True)
    eased.replace(video)
    return True


def light_copy(settings: dict, clip: Path, room: Path) -> Path:
    """What the editor plays for a clip: the clip, or for one too heavy to follow while it is edited a smaller copy, made once and kept in the room. A render always reads the clip itself."""
    facts = clip.stat()
    key = f"{clip.stem}-{facts.st_size}-{facts.st_mtime_ns}"
    with LIGHT_LOCK:
        if key not in LIGHT:
            made = room / f"light-{key}.mp4"
            if not made.exists() and busiest_second(settings, clip) <= LIGHT_MEGABITS:
                made = clip
            elif not made.exists():
                room.mkdir(parents=True, exist_ok=True)
                for old in room.glob(f"light-{clip.stem}-*.mp4"):
                    old.unlink()
                part = made.with_suffix(".part.mp4")
                command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(clip), "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-vf", "scale='min(1280,iw)':-2"]
                command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", f"{LIGHT_MEGABITS / 2:g}M", "-bufsize", f"{LIGHT_MEGABITS / 2:g}M", "-g", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(part)]
                subprocess.run(command, check=True)
                part.replace(made)
            LIGHT[key] = made
        return LIGHT[key]


def clear_abandoned(target: Path) -> None:
    """Removes a version folder whose render was killed, so the next render is not refused for ever."""
    mark = target / "render.pid"
    if not mark.exists():
        return
    try:
        os.kill(int(mark.read_text()), 0)
    except (ProcessLookupError, ValueError):
        shutil.rmtree(target)
    except PermissionError:
        pass


def render(settings: dict, studio: Studio, slug: str, summary: str, draft: bool = False, progress=lambda percent: None, whole: bool = False) -> dict:
    from . import cells as cell
    from . import sound as sounds
    folder = studio.folder(slug)
    script = folder / "script"
    revision = studio.revision(slug)
    film = studio.film(slug)
    if film and film["kind"] == "poster":
        raise Refused("A poster has no versions to render. `narro export` makes its pictures and PDF.")
    if not film:
        if not (script / "index.html").exists():
            raise Refused(f"{script} has neither film.json nor index.html.")
        lint = subprocess.run([engine_command(settings), "lint", str(script)], env=environment(settings), capture_output=True, text=True)
        if lint.returncode:
            raise Refused(f"The script has errors:\n{lint.stdout}{lint.stderr}")
    versions = studio.versions(slug)
    number = versions[-1]["v"] + 1 if versions else 1
    target = studio.version_folder(slug, number)
    clear_abandoned(target)
    try:
        target.mkdir(parents=True)
        (target / "render.pid").write_text(str(os.getpid()))
    except FileExistsError:
        raise Refused(f"{target} exists without a finished version: another render is running, or one was killed. Delete that folder if none is running.")
    try:
        kept = target / "script"
        if film:
            lay_out(settings, film, slug, script, kept)
            write_json(kept / "film.json", film)
            for name in ("music.json", "music"):
                if (script / name).is_dir():
                    shutil.copytree(script / name, kept / name)
                elif (script / name).exists():
                    shutil.copy2(script / name, kept / name)
        else:
            shutil.copytree(script, kept, ignore=shutil.ignore_patterns(".hyperframes", "renders"))
        score = sounds.read_score(kept)
        if film and isinstance(score, dict) and str(score.get("file", "")).startswith("media/"):
            track = kept / score["file"]
            track.parent.mkdir(exist_ok=True)
            if (script / score["file"]).exists() and not track.exists():
                shutil.copy2(script / score["file"], track)
        digest = picture_digest(kept, film)
        earlier = None
        for version in versions:
            if not whole and version.get("picture") == digest and (draft or not version["draft"]):
                earlier = version
        cells, apart, why = [], "", ""
        picture, engine_sound = target / "picture.mp4", None
        if earlier:
            source = studio.version_folder(slug, earlier["v"])
            picture = source / "video.mp4"
            engine_sound = source / "engine.m4a"
            draft = earlier["draft"]
        else:
            if film:
                apart = cell.why_whole(film, kept)
                cells, why = cell.draw(settings, studio, slug, film, kept, picture, draft, [] if whole or apart else versions, progress)
            else:
                run_engine(settings, kept, picture, draft, progress)
            shutil.rmtree(kept / ".hyperframes", ignore_errors=True)
            engine_sound = target / "engine.m4a"
            if not film and has_sound(settings, picture):
                subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", "-i", str(picture), "-map", "0:a:0", "-c", "copy", str(engine_sound)], check=True)
        if not earlier and (ease_rate(settings, picture) or apart):
            cells = []
        facts = probe(settings, picture)
        scenes = films.scenes_of(film) if film else read_scenes(kept)
        resolved = sounds.resolve(score, facts["duration"], scenes)
        sound_digest = sounds.digest(kept, film, resolved, facts["duration"])
        if film:
            mixed = sounds.mix(settings, kept, film, resolved, facts["duration"])
        else:
            mixed = sounds.mix(settings, kept, None, resolved, facts["duration"], engine_sound if engine_sound.exists() else None)
        join(settings, picture, b"" if mixed is None else sounds.wav(mixed), target / "video.mp4")
        if earlier:
            shutil.copy2(source / "strip.jpg", target / "strip.jpg")
            for name in ("engine.m4a", "cells.json"):
                if (source / name).exists():
                    shutil.copy2(source / name, target / name)
        else:
            make_strip(settings, picture, facts, target / "strip.jpg")
            picture.unlink()
        if cells:
            write_json(target / "cells.json", cell.record(cells))
        version = {
            "v": number,
            "summary": summary,
            "draft": draft,
            "created": now(),
            "scenes": scenes,
            "revision": revision,
            "picture": digest,
            "sound": sound_digest,
            "wave": sounds.heard(mixed),
            "reused": earlier["v"] if earlier else None,
            "drawn": cell.drawn_in(film, scenes, cells),
            "whole": apart or why,
        } | facts
        (target / "render.pid").unlink()
        write_json(target / "version.json", version)
        return version
    except BaseException:
        shutil.rmtree(target)
        raise


def glimpse(settings: dict, studio: Studio, slug: str, moments: list, target: Path) -> list:
    """The script as it is now at some moments, without a render."""
    folder = studio.folder(slug)
    film = studio.film(slug)
    room = target / "script"
    if film:
        lay_out(settings, film, slug, folder / "script", room, os.link)
    else:
        shutil.copytree(folder / "script", room)
    asked = ",".join(f"{moment:g}" for moment in moments)
    command = [engine_command(settings), "snapshot", str(room), "--at", asked, "--no-end", "--keep", "-o", str(target / "stills")]
    result = subprocess.run(command, env=environment(settings), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    pictures = []
    for moment in moments:
        path = target / "stills" / f"at-{moment:g}s.png"
        if not path.exists():
            raise Refused(f"No picture of {moment:g} s:\n{(result.stdout + result.stderr)[-1500:]}")
        pictures.append(path)
    return pictures


def photograph(settings: dict, page: Path, target: Path, *options) -> None:
    command = [settings["chrome"], "--headless", "--hide-scrollbars", "--allow-file-access-from-files", "--virtual-time-budget=4000", "--run-all-compositor-stages-before-draw", *options, page]
    result = subprocess.run([str(part) for part in command], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if not target.exists():
        raise Refused(f"{target.name} was not made:\n{result.stderr[-800:]}")


def export_poster(settings: dict, studio: Studio, slug: str, film: dict) -> dict:
    """Each page as a picture at twice its size, and all of them as one PDF."""
    folder = exports_folder(settings, studio, slug)
    room = studio.folder(slug) / ".cache" / f"print-{os.getpid()}"
    shutil.rmtree(room, ignore_errors=True)
    try:
        lay_out(settings, film, slug, studio.folder(slug) / "script", room, os.link)
        page = room / "print.html"
        page.write_text(films.print_page(film))
        pictures = []
        for index in range(film["duration"]):
            picture = folder / (f"{slug}.png" if film["duration"] == 1 else f"{slug}-{index + 1}.png")
            picture.unlink(missing_ok=True)
            photograph(settings, f"{page.as_uri()}?page={index}", picture, f"--window-size={film['width']},{film['height']}", "--force-device-scale-factor=2", f"--screenshot={picture}")
            pictures.append(str(picture))
        document = folder / f"{slug}.pdf"
        document.unlink(missing_ok=True)
        photograph(settings, page.as_uri(), document, "--no-pdf-header-footer", f"--print-to-pdf={document}")
    finally:
        shutil.rmtree(room, ignore_errors=True)
    return {
        "video": pictures[0],
        "files": [*pictures, str(document)],
        "checks": [],
        "draft": False,
    }


def exports_folder(settings: dict, studio: Studio, slug: str) -> Path:
    folder = Path(settings["exports"]) if settings.get("exports") else studio.folder(slug) / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def export(settings: dict, studio: Studio, slug: str, number=None, cover: float = 0) -> dict:
    """The files to upload, and what each app will make of them."""
    film = studio.film(slug)
    if film and film["kind"] == "poster":
        return export_poster(settings, studio, slug, film)
    version = studio.version(slug, number)
    source = studio.version_folder(slug, version["v"]) / "video.mp4"
    folder = exports_folder(settings, studio, slug)
    video = folder / f"{slug}-v{version['v']}.mp4"
    shutil.copy2(source, video)
    picture = folder / f"{slug}-v{version['v']}-cover.jpg"
    seconds = max(0, (min(version["frames"] - 1, round(cover * version["fps"])) - 0.5) / version["fps"])
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", "-ss", f"{seconds:.4f}", "-i", str(source), "-frames:v", "1", "-q:v", "2", str(picture)], check=True)
    shape = None
    for name, size in films.PLACES["shapes"].items():
        if abs(size["width"] / size["height"] - version["width"] / version["height"]) < 0.01:
            shape = name
    checks = []
    for name, place in films.PLACES["places"].items():
        said = []
        if shape not in place["shapes"]:
            better = films.PLACES["shapes"][place["shapes"][0]]["label"]
            said.append(f"shown smaller or cropped; {better} fills the screen")
        if version["duration"] > place.get("seconds", 1e9) or video.stat().st_size / 1e6 > place.get("megabytes", 1e9):
            said.append(place["why"])
        checks.append({
            "place": place["label"],
            "fits": not said,
            "says": "; ".join(said) or "ready",
        })
    return {
        "video": str(video),
        "files": [str(video), str(picture)],
        "checks": checks,
        "draft": version["draft"],
    }


def media_facts(settings: dict, path: Path) -> dict:
    command = [tool(settings, "ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,width,height,disposition:stream_side_data=rotation:format=duration", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise Refused(f"{path.name} is not a picture, video or sound narro can read.")
    found = json.loads(result.stdout)
    facts = {
        "duration": float(found.get("format", {}).get("duration") or 0),
        "sound": False,
    }
    for stream in found.get("streams", []):
        if stream["codec_type"] == "audio":
            facts["sound"] = True
        if stream["codec_type"] == "video" and not stream.get("disposition", {}).get("attached_pic"):
            facts["width"], facts["height"] = stream["width"], stream["height"]
            for side in stream.get("side_data_list", []):
                if abs(side.get("rotation", 0)) % 180 == 90:
                    facts["width"], facts["height"] = stream["height"], stream["width"]
    return facts


def join_pictures(settings: dict, folder: Path, fps: int, target: Path) -> Path:
    """The numbered pictures of a folder, in the order of their numbers, as an H.264 clip marked bt709."""
    numbered = {}
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            continue
        digits = re.findall(r"\d+", path.stem)
        if not digits:
            raise Refused(f"{path.name} has no number in its name, so its place is not known. Number it, or take it out of {folder}.")
        number = int(digits[-1])
        if number in numbered:
            raise Refused(f"{numbered[number].name} and {path.name} have the same number, {number}. Keep one of them in {folder}.")
        numbered[number] = path
    if not numbered:
        raise Refused(f"There are no PNG or JPEG pictures in {folder}.")
    paths = []
    for number in sorted(numbered):
        paths.append(numbered[number])
    size = None
    for path in paths:
        try:
            with Image.open(path) as picture:
                size = size or picture.size
                if picture.size != size:
                    raise Refused(f"{path.name} is {picture.width} x {picture.height}, but {paths[0].name} is {size[0]} x {size[1]}. A clip's pictures all have one size.")
        except UnidentifiedImageError:
            raise Refused(f"{path.name} is not a picture. Draw it again, or take it out of {folder}.")
    if size[0] % 2 or size[1] % 2:
        raise Refused(f"The pictures are {size[0]} x {size[1]}; H.264 needs an even number of pixels each way.")
    part = target.with_name(f".{target.stem}-{os.getpid()}.mp4")
    command = [tool(settings, "ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-"]
    command += ["-vf", f"scale={BT709}", "-c:v", "libx264", "-preset", "fast", "-crf", "12", "-movflags", "+faststart", str(part)]
    try:
        with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as maker:
            for path in paths:
                with Image.open(path) as picture:
                    try:
                        maker.stdin.write(picture.convert("RGB").tobytes())
                    except BrokenPipeError:
                        break
            _, problem = maker.communicate()
        if maker.returncode:
            raise Refused(f"The clip was not made: {problem.decode()[-800:]}")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return target


def still(settings: dict, video: Path, facts: dict, frame: int, target: Path, drawing=()) -> Path:
    """Exactly that frame, with a note's drawing on it."""
    frame = max(0, min(facts["frames"] - 1, frame))
    seconds = max(0, (frame - 0.5) / facts["fps"])
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool(settings, "ffmpeg"), "-v", "error", "-y", "-ss", f"{seconds:.6f}", "-i", str(video), "-frames:v", "1", str(target)], check=True)
    draw_marks(target, drawing)
    return target


def draw_marks(path: Path, drawing) -> None:
    if not drawing:
        return
    picture = Image.open(path).convert("RGB")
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
    picture.save(path)


def close_up(path: Path, region, point):
    """What a comment points at, cut out of its frame with a little around it; None for the whole frame."""
    if not region and not point:
        return None
    picture = Image.open(path).convert("RGB")
    x, y, w, h = region or [point[0] - 0.19, point[1] - 0.2, 0.38, 0.4]
    edge = 0.02 if region else 0
    box = [max(0, x - edge) * picture.width, max(0, y - edge) * picture.height, min(1, x + w + edge) * picture.width, min(1, y + h + edge) * picture.height]
    if box[2] - box[0] < 4 or box[3] - box[1] < 4:
        return None
    cut = picture.crop([round(side) for side in box])
    if point:
        pen = ImageDraw.Draw(cut)
        cx, cy = point[0] * picture.width - box[0], point[1] * picture.height - box[1]
        size = max(8, picture.width // 90)
        pen.ellipse([cx - size, cy - size, cx + size, cy + size], outline="#ff2d55", width=max(3, size // 4))
    target = path.with_name(f"{path.stem}-near.png")
    cut.save(target)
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
    try:
        page.save(target)
    except ValueError:
        raise Refused(f"{target.name} does not end as a picture does. Name it with .png or .jpg.")
    except FileNotFoundError:
        raise Refused(f"There is no folder {target.parent} to write {target.name} in.")
    return target
