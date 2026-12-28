"""The editor's server: loopback only, every address behind one secret, video served in ranges."""
import hashlib
import json
import mimetypes
import os
import queue
import re
import secrets
import subprocess
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import film as films
from . import comments, library, media, music, render, sound, stills, styles, voice
from .clips import AT_ONCE, KINDS, LATER, Clips, clips_in, mark_of
from .store import MAX_ATTACHMENT, Refused, Studio, clean_text
from .system import WINDOWS, open_to_send, replace
from .trace import keep, place_of

WEB = Path(__file__).parent / "web"
MAX_BODY = 4_000_000
CHUNK = 262_144
HEARTBEAT_SECONDS = 20
SEE_THROUGH = {".svg", ".png", ".gif", ".webp"}
SMALL_ENOUGH = 400_000
MAX_MEDIA = 8_000_000_000
WATCH_SECONDS = 0.4
IDLE_SECONDS = 3
SETTLED_SECONDS = 3
RECENT_SECONDS = 24 * 3600
# Windows takes these from its registry, where another program may have written something else.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def build_mark() -> str:
    """Changes with the package's own files, so a server left running from before an update is replaced."""
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            facts = path.stat()
            digest.update(f"{path.name} {facts.st_size} {facts.st_mtime_ns}".encode())
    return digest.hexdigest()[:16]


def server_file(studio_root) -> Path:
    return Path(studio_root) / ".server.json"


def keep_secret(studio_root, port: int) -> str:
    """Keeps the secret of the last server, so that open pages find this one. The file appears whole: others read it meanwhile."""
    path = server_file(studio_root)
    try:
        secret = json.loads(path.read_text())["secret"]
    except (FileNotFoundError, ValueError):
        secret = secrets.token_urlsafe(18)
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    part.unlink(missing_ok=True)
    descriptor = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as file:
        json.dump({
            "secret": secret,
            "port": port,
            "pid": os.getpid(),
            "build": build_mark(),
        }, file)
    replace(part, path)
    return secret


class Hub:
    """Who is listening. A page hears every change; an agent waits for the person to send."""

    def __init__(self):
        self.lock = threading.Lock()
        self.listeners = {}

    def join(self, role: str) -> queue.Queue:
        inbox = queue.Queue()
        with self.lock:
            self.listeners[inbox] = role
        self.tell(self.presence())
        return inbox

    def leave(self, inbox) -> None:
        with self.lock:
            self.listeners.pop(inbox, None)
        self.tell(self.presence())

    def presence(self) -> dict:
        with self.lock:
            listening = "agent" in self.listeners.values()
        return {
            "type": "presence",
            "listening": listening,
        }

    def tell(self, event: dict) -> None:
        with self.lock:
            inboxes = list(self.listeners)
        for inbox in inboxes:
            inbox.put(event)


    def watched(self) -> bool:
        with self.lock:
            return "page" in self.listeners.values()


class Larder:
    """What a film needs to play at once: its sound mixed, and light copies of its clips. Each is made as soon as the film has settled, so that nobody waits for it when the film is opened."""

    def __init__(self, settings: dict, studio: Studio):
        self.settings = settings
        self.studio = studio
        self.clips = Clips(settings)
        self.lock = threading.Lock()
        self.mixing = {}
        self.asked = queue.Queue()
        threading.Thread(target=self.work, daemon=True).start()

    def score(self, slug: str, film: dict):
        return sound.resolve(sound.read_score(self.studio.folder(slug) / "script"), film["duration"], films.scenes_of(film))

    def heard(self, slug: str) -> dict:
        """What the film sounds like now: the mix's name to fetch it by, and the score laid out for the timeline."""
        film = self.studio.film(slug)
        if film is None:
            return {"sound": None, "score": None}
        score = self.score(slug, film)
        return {
            "sound": sound.digest(self.studio.folder(slug) / "script", film, score, film["duration"]),
            "score": score,
        }

    def mixed(self, slug: str, name: str, hurry: bool = True) -> Path:
        cache = self.studio.folder(slug) / ".cache"
        path = cache / f"sound-{name}.wav"
        with self.lock:
            alone = self.mixing.setdefault(path, threading.Lock())
        with alone:
            if path.exists():
                return path
            film = self.studio.film(slug)
            script = self.studio.folder(slug) / "script"
            score = self.score(slug, film)
            if name != sound.digest(script, film, score, film["duration"]):
                raise Refused("The film has changed since that mix.")
            return sound.mixed_apart(self.settings, cache, script, film, score, film["duration"], hurry)

    def played(self, film) -> list:
        """The files of the film's clips, the first seen first."""
        names = []
        for layer in sorted(film["layers"] if film else [], key=lambda layer: layer["start"]):
            if films.moving_picture(layer) and not layer.get("hidden") and layer["src"] not in names:
                names.append(layer["src"])
        return [Path(name).name for name in names]

    def mix(self, slug: str, film, when: int) -> None:
        if film and film["kind"] != "poster":
            self.mixed(slug, self.heard(slug)["sound"], when == AT_ONCE)

    def copy(self, slug: str, film, when: int) -> None:
        media = self.studio.folder(slug) / "script" / "media"
        names = self.played(film)
        self.clips.prepare(media, names, when)
        self.clips.tidy(media, names)

    def open(self, slug: str) -> int:
        """The moment by which a page opened now is known. What its film lacks is made before all else: first the sound, which play waits for, then the copies."""
        opened = self.clips.open(self.studio.folder(slug) / "script" / "media")
        self.clips.hold(1)
        threading.Thread(target=self.stock, args=(slug, AT_ONCE), daemon=True).start()
        return opened

    def stock(self, slug: str, when: int) -> None:
        try:
            try:
                film = self.studio.film(slug)
                self.mix(slug, film, when)
            finally:
                if when == AT_ONCE:
                    self.clips.hold(-1)
            self.copy(slug, film, when)
        except (Refused, OSError) as reason:
            print(f"{slug} is not made ready: {reason}", flush=True)

    def work(self) -> None:
        while True:
            slug = self.asked.get()
            self.clips.rest()
            self.stock(slug, LATER)


def watch(studio: Studio, hub: Hub, larder: Larder) -> None:
    """Tells the open page when the agent has written a film, its music or one of its clips, and has a film that has settled made ready to play. Costs a few stats a video, and rarely while no page is open."""
    before = {}
    clips_before = {}
    settling = {}
    looked = -IDLE_SECONDS
    while True:
        if not hub.watched() and time.monotonic() - looked < IDLE_SECONDS:
            time.sleep(WATCH_SECONDS)
            continue
        looked = time.monotonic()
        for slug, since in list(settling.items()):
            if time.monotonic() - since > SETTLED_SECONDS:
                del settling[slug]
                larder.asked.put(slug)
        for path in studio.root.glob("*/script"):
            marks = []
            for name in ("film.json", "music.json"):
                try:
                    marks.append((path / name).stat().st_mtime_ns)
                except OSError:
                    marks.append(0)
            slug = path.parent.name
            if before.get(slug, marks) != marks or slug not in before and max(marks) > time.time_ns() - RECENT_SECONDS * 1_000_000_000:
                settling[slug] = time.monotonic()
            if before.get(slug, marks) != marks:
                hub.tell({
                    "type": "film",
                    "slug": slug,
                })
            before[slug] = marks
            clip_marks = []
            for clip in clips_in(path / "media"):
                try:
                    clip_marks.append(mark_of(clip))
                except OSError:
                    clip_marks.append(None)
            if clips_before.get(slug, clip_marks) != clip_marks:
                settling[slug] = time.monotonic()
                hub.tell({
                    "type": "clips",
                    "slug": slug,
                })
            clips_before[slug] = clip_marks
        time.sleep(WATCH_SECONDS)


def receive(stream, length: int, part: Path) -> None:
    with open(part, "wb") as file:
        while length:
            piece = stream.read(min(CHUNK, length))
            if not piece:
                raise Refused("The file did not arrive whole.")
            file.write(piece)
            length -= len(piece)


def facts_of(settings: dict, path: Path, src: str) -> dict:
    """What the editor needs to make a layer of a file in a video."""
    suffix = Path(src).suffix.lower()
    kind = media.KINDS[suffix]
    facts = {} if kind == "font" or suffix == ".svg" else render.media_facts(settings, path)
    return facts | {
        "src": src,
        "kind": kind,
    }


def save_media(settings: dict, studio: Studio, slug: str, name: str, stream, length: int, room: str = "media") -> dict:
    """A file dropped on the editor, kept beside the film under a name nothing else has."""
    asked, name = Path(name).name, media.film_name(name)
    suffix = Path(name).suffix
    if suffix not in media.KINDS:
        raise Refused(f"narro takes pictures, videos, sounds and fonts, not {suffix or 'files without an ending'}.")
    folder = studio.folder(slug) / "script" / room
    folder.mkdir(parents=True, exist_ok=True)
    path = media.free_path(folder, name)
    part = folder / f".{path.name}.part"
    try:
        receive(stream, length, part)
        made = facts_of(settings, part, f"{room}/{path.name}")
        part.replace(path)
        keep(studio, place_of(path), "given", path, by="person", name=asked)
    finally:
        part.unlink(missing_ok=True)
    return made


def shelve(studio: Studio, name: str, folder, stream, length: int) -> dict:
    """A file dropped on the library."""
    name = media.clean_name(name)
    if not media.kind_of(Path(name)):
        raise Refused(f"The library keeps pictures, videos, sounds, fonts and texts, not {Path(name).suffix or 'files without an ending'}.")
    room = media.folder_at(studio, folder, make=True)
    part = room / f".{secrets.token_hex(4)}.part"
    try:
        receive(stream, length, part)
        path = media.free_path(room, name)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return media.told(studio, path, "library")


class Kitchen:
    """Renders asked for from the page, one at a time, with the page told how far each is."""

    def __init__(self, settings: dict, studio: Studio, hub: Hub):
        self.settings = settings
        self.studio = studio
        self.hub = hub
        self.lock = threading.Lock()

    def start(self, slug: str, summary: str) -> None:
        render.browser(self.settings)
        if not self.lock.acquire(blocking=False):
            raise Refused("A render is already running.")
        threading.Thread(target=self.cook, args=(slug, summary), daemon=True).start()

    def cook(self, slug: str, summary: str) -> None:
        def progress(percent):
            self.hub.tell({
                "type": "render",
                "slug": slug,
                "percent": percent,
            })
        failure = None
        try:
            progress(0)
            render.render(self.settings, self.studio, slug, summary, False, progress)
        except Refused as reason:
            failure = str(reason)
        except Exception as reason:
            traceback.print_exc()
            failure = f"The render failed: {reason}"
        finally:
            self.lock.release()
        progress(None)
        self.hub.tell({
            "type": "changed",
            "slug": slug,
            "rendered": failure is None,
            "failure": failure,
        })


def make_handler(settings: dict, studio: Studio, secret: str, hub: Hub, larder: Larder):
    kitchen = Kitchen(settings, studio, hub)
    clips = larder.clips
    modules = Path(settings["engine"]) / "node_modules"
    shared = {
        "stage.js": films.STAGE,
        "gsap.min.js": modules / "gsap" / "dist" / "gsap.min.js",
        "inter.woff2": modules / "@fontsource-variable" / "inter" / "files" / "inter-latin-wght-normal.woff2",
    }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def answer(self, status: int, body: bytes, kind: str, cache: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def answer_json(self, value, status: int = 200) -> None:
            self.answer(status, json.dumps(value).encode(), "application/json")

        def route(self):
            path = urlsplit(self.path).path
            first, _, rest = path.lstrip("/").partition("/")
            if not secrets.compare_digest(first.encode(), secret.encode()):
                return None
            return rest

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            rest = self.route()
            if rest is None:
                return self.answer(404, b"Not found", "text/plain")
            try:
                if rest == "events" or rest == "wait":
                    return self.stream("agent" if rest == "wait" else "page")
                if rest == "api/videos":
                    return self.answer_json(studio.list())
                if rest == "api/library":
                    return self.answer_json({
                        "templates": library.templates(studio),
                        "taste": library.taste(studio),
                        "folders": library.folders(studio),
                        "styled": library.styled(studio),
                    })
                if rest == "api/media":
                    return self.answer_json(media.everything(studio))
                if rest.startswith("kept/"):
                    return self.file(media.find(studio, unquote(rest).removeprefix("kept/")), "no-cache")
                if rest.startswith("small/"):
                    return self.small(media.find(studio, unquote(rest).removeprefix("small/")))
                match = re.fullmatch(r"template/([a-z0-9-]+)/(media/[A-Za-z0-9][A-Za-z0-9._-]*)", unquote(rest))
                if match:
                    return self.file(library.template_folder(studio, match[1]) / match[2], "no-cache")
                if rest == "api/record":
                    from . import record
                    return self.answer_json(record.choices(settings))
                if rest == "api/voices":
                    return self.answer_json(voice.offered(settings))
                if rest == "api/choices":
                    return self.answer_json(choices())
                match = re.fullmatch(r"api/v/([a-z0-9-]+)", rest)
                if match:
                    return self.answer_json(state_of(match[1]))
                match = re.fullmatch(r"api/v/([a-z0-9-]+)/sound/([0-9a-f]{20})\.wav", rest)
                if match:
                    return self.file(larder.mixed(match[1], match[2]))
                match = re.fullmatch(r"attached/([a-z0-9-]+)/([A-Za-z0-9._-]+)", rest)
                if match:
                    return self.file(studio.attachment(match[1], match[2]))
                match = re.fullmatch(r"stage/([a-z0-9-]+)/(.*)", rest)
                if match:
                    return self.stage(match[1], unquote(match[2]))
                match = re.fullmatch(r"still/([a-z0-9-]+)/(media/[A-Za-z0-9][A-Za-z0-9._-]*)/(\d+\.\d{3})\.jpg", unquote(rest))
                if match:
                    folder = studio.folder(match[1])
                    return self.file(stills.still(settings, folder / "script" / match[2], float(match[3]), folder / ".cache"), "no-cache")
                match = re.fullmatch(r"media/([a-z0-9-]+)/(\d+)/(video\.mp4|strip\.jpg)", rest)
                if match:
                    return self.file(studio.version_folder(match[1], int(match[2])) / match[3])
                if rest in shared:
                    return self.answer(200, shared[rest].read_bytes(), mimetypes.guess_type(rest)[0] or "font/woff2", "no-cache")
                if re.fullmatch(r"[a-z]+\.(css|js)", rest) and (WEB / rest).exists():
                    return self.answer(200, (WEB / rest).read_bytes(), mimetypes.guess_type(rest)[0] + "; charset=utf-8", "no-cache")
                if rest == "" or re.fullmatch(r"v/[a-z0-9-]+", rest):
                    page = (WEB / "index.html").read_text().replace("{{base}}", f"/{secret}/")
                    return self.answer(200, page.encode(), "text/html; charset=utf-8")
                return self.answer(404, b"Not found", "text/plain")
            except Refused as reason:
                return self.answer_json({"error": str(reason)}, 404)
            except (BrokenPipeError, ConnectionResetError):
                raise
            except Exception as reason:
                traceback.print_exc()
                return self.answer_json({"error": f"narro failed: {reason}"}, 500)

        def stage(self, slug: str, name: str) -> None:
            """The page the editor draws the film on. The render draws with the same stage.js. The page's address holds the moment it was opened, by which its clips are chosen, or `full` for the clips themselves."""
            media = studio.folder(slug) / "script" / "media"
            known = re.fullmatch(r"(\d+)(f?)/(.*)", name)
            if not known:
                full = name.startswith("full/")
                name = name.removeprefix("full/")
                if name == "" or films.MEDIA.match(name) and Path(name).suffix.lower() in KINDS:
                    return self.send_on(f"{'../' * (full + name.count('/'))}{larder.open(slug)}{'f' if full else ''}/{name}")
                opened = 0
            else:
                opened, full, name = int(known[1]), bool(known[2]), known[3]
            if name == "":
                return self.answer(200, STAGE_PAGE.encode(), "text/html; charset=utf-8")
            if name == "clips":
                return self.answer_json(clips.news(media, opened, full))
            if name in shared:
                return self.answer(200, shared[name].read_bytes(), mimetypes.guess_type(name)[0] or "font/woff2", "no-cache")
            if films.MEDIA.match(name):
                return self.file(clips.playable(media.parent / name, opened, full), "no-cache")
            return self.answer(404, b"Not found", "text/plain")

        def small(self, path: Path) -> None:
            """A picture of a file for the library. Its address changes with the file, so it is asked for once."""
            if media.kind_of(path) == "image" and (path.suffix.lower() in SEE_THROUGH or path.stat().st_size < SMALL_ENOUGH):
                return self.file(path)
            second = render.media_facts(settings, path)["duration"] / 3 if media.kind_of(path) == "video" else 0
            return self.file(stills.still(settings, path, second, library.room(studio) / "stills"))

        def send_on(self, place: str) -> None:
            self.send_response(302)
            self.send_header("Location", place)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self):
            rest = self.route()
            length = int(self.headers.get("Content-Length") or 0)
            match = re.fullmatch(r"api/v/([a-z0-9-]+)/media", rest or "")
            if match and length <= MAX_MEDIA:
                try:
                    asked = parse_qs(urlsplit(self.path).query)
                    room = "music" if asked.get("for") == ["music"] else "media"
                    return self.answer_json(save_media(settings, studio, match[1], asked.get("name", ["file"])[0], self.rfile, length, room))
                except Refused as reason:
                    self.close_connection = True
                    return self.answer_json({"error": str(reason)}, 400)
            if rest == "api/media/add" and length <= MAX_MEDIA:
                asked = parse_qs(urlsplit(self.path).query)
                try:
                    made = shelve(studio, asked.get("name", ["file"])[0], asked.get("folder", [""])[0], self.rfile, length)
                    hub.tell({"type": "media"})
                    return self.answer_json(made)
                except Refused as reason:
                    self.close_connection = True
                    return self.answer_json({"error": str(reason)}, 400)
            match = re.fullmatch(r"api/v/([a-z0-9-]+)/attach", rest or "")
            if match and length <= MAX_ATTACHMENT:
                name = parse_qs(urlsplit(self.path).query).get("name", ["file"])[0]
                sent = self.rfile.read(length)
                try:
                    return self.answer_json(studio.keep_attachment(match[1], name, sent))
                except Refused as reason:
                    return self.answer_json({"error": str(reason)}, 400)
            if rest == "api/voices/clone" and length <= voice.MAX_SAMPLE:
                asked = parse_qs(urlsplit(self.path).query)
                sample = self.rfile.read(length)
                try:
                    return self.answer_json(voice.clone(settings, asked.get("name", [""])[0], sample, asked.get("file", [""])[0], asked.get("allowed") == ["yes"]))
                except Refused as reason:
                    return self.answer_json({"error": str(reason)}, 400)
            if rest is None or length > MAX_BODY:
                self.close_connection = True
                return self.answer(404 if rest is None else 413, b"Refused", "text/plain")
            try:
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise Refused("The body is a JSON object.")
                if rest == "tell":
                    hub.tell(body)
                    return self.answer_json({"ok": True})
                if rest == "api/browser":
                    render.get_browser(settings)
                    return self.answer_json({"ok": True})
                if rest == "api/videos":
                    return self.answer_json(self.begin(body))
                if rest == "api/library":
                    return self.answer_json(self.keep(body))
                if rest == "api/media":
                    return self.answer_json(self.tidy(body))
                if rest == "api/voices":
                    if body.get("do") == "connect":
                        voice.keep_key(settings, str(body.get("key") or ""))
                    else:
                        voice.forget_key()
                    return self.answer_json(voice.offered(settings))
                match = re.fullmatch(r"api/v/([a-z0-9-]+)/(film|music|render|export|comments|voice|rename|duplicate|discard|template|move|record|use)", rest)
                if match:
                    return self.answer_json(self.work(match[1], match[2], body))
                match = re.fullmatch(r"api/v/([a-z0-9-]+)/op", rest)
                if not match:
                    return self.answer(404, b"Not found", "text/plain")
                for_agent = studio.apply(match[1], body)
                hub.tell({
                    "type": "changed",
                    "slug": match[1],
                })
                if for_agent:
                    hub.tell({
                        "type": "sent",
                        "slug": match[1],
                    })
                return self.answer_json({"ok": True})
            except render.NoBrowser as reason:
                return self.answer_json({"error": str(reason), "needs": "browser"}, 400)
            except (Refused, json.JSONDecodeError) as reason:
                return self.answer_json({"error": str(reason)}, 400)
            except (BrokenPipeError, ConnectionResetError):
                raise
            except Exception as reason:
                traceback.print_exc()
                return self.answer_json({"error": f"narro failed: {reason}"}, 500)

        def begin(self, body: dict) -> dict:
            title = clean_text(body.get("title"))[:120]
            slug = studio.free_slug(title)
            library.begin(studio, slug, title, body.get("shape", "vertical"), body.get("kind", "video"), body.get("template"), body.get("folder"), bool(body.get("empty")))
            brief = str(body.get("brief") or "").strip()
            if brief:
                note = {
                    "kind": "note",
                    "id": secrets.token_hex(16),
                    "v": 0,
                    "frame": None,
                    "text": brief,
                }
                studio.apply(slug, note)
                studio.apply(slug, {"kind": "send"})
                hub.tell({
                    "type": "sent",
                    "slug": slug,
                })
            hub.tell({"type": "videos"})
            return {"slug": slug}

        def keep(self, body: dict) -> dict:
            """The person's own hand on what is kept about their taste."""
            if body.get("do") == "add":
                library.add_taste(studio, str(body.get("says") or ""), bool(body.get("avoid")), by="person")
            elif body.get("do") == "drop":
                library.drop_taste(studio, str(body.get("id")))
            elif body.get("do") == "add folder":
                library.add_folder(studio, str(body.get("name") or ""))
            elif body.get("do") == "rename folder":
                library.change_folder(studio, str(body.get("name")), str(body.get("to") or ""))
            elif body.get("do") == "drop folder":
                library.change_folder(studio, str(body.get("name")))
            elif body.get("do") == "drop template":
                library.drop_template(studio, str(body.get("name")))
            else:
                raise Refused("That is not something the library does.")
            hub.tell({"type": "library"})
            return {"ok": True}

        def show(self, path: Path) -> None:
            """A file is shown in its folder, a folder opened. One that is named like an app is shown too, as opening it would start it."""
            command = settings["open_command"] if path.is_dir() and not path.suffix else settings["reveal_command"]
            if command:
                subprocess.Popen([*command, str(path)])

        def tidy(self, body: dict) -> dict:
            """What the person does with the library's files and folders."""
            does, name = body.get("do"), body.get("id")
            made = None
            if does == "show":
                self.show(media.find(studio, name) if name else media.folder_at(studio, body.get("folder")))
                return {"ok": True}
            if does == "keep":
                made = media.add(studio, media.find(studio, name), body.get("folder"))
            elif does == "move":
                made = media.move(studio, name, body.get("folder"))
            elif does == "rename":
                made = media.rename(studio, name, body.get("to"))
            elif does == "drop":
                media.drop(studio, name)
            elif does == "add folder":
                media.folder_at(studio, body.get("name"), make=True)
            elif does == "rename folder":
                media.rename_folder(studio, body.get("name"), body.get("to"))
            elif does == "drop folder":
                media.drop_folder(studio, body.get("name"))
            else:
                raise Refused("That is not something the library does.")
            hub.tell({"type": "media"})
            return media.told(studio, made, "library") if made else {"ok": True}

        def work(self, slug: str, verb: str, body: dict) -> dict:
            if verb == "record":
                from . import record
                if body.get("do") == "start":
                    return record.begin(settings, studio, slug, body.get("target") or {}, bool(body.get("sound")))
                return record.finish(settings, studio, slug)
            if verb == "move":
                library.move(studio, slug, body.get("folder"))
                hub.tell({"type": "library"})
                hub.tell({"type": "videos"})
                return {"ok": True}
            if verb == "use":
                room = "music" if body.get("for") == "music" else "media"
                path = media.use(studio, slug, body.get("id"), room)
                return facts_of(settings, path, f"{room}/{path.name}")
            if verb == "template":
                name = library.save_template(studio, slug, str(body.get("label") or ""))
                hub.tell({"type": "library"})
                return {"name": name}
            if verb == "film":
                studio.edit(slug, body.get("edits"))
                return state_of(slug)
            if verb == "music":
                studio.set_music(slug, body.get("score"))
                return state_of(slug)
            if verb == "render":
                kitchen.start(slug, str(body.get("summary") or "Edited by hand")[:300])
                return {"ok": True}
            if verb == "export":
                made = render.export(settings, studio, slug, body.get("v"), float(body.get("cover") or 0))
                if settings["reveal_command"]:
                    subprocess.Popen([*settings["reveal_command"], made["video"]])
                return made
            if verb == "comments":
                made = comments.export(settings, studio, slug, body.get("v"))
                if settings["reveal_command"]:
                    subprocess.Popen([*settings["reveal_command"], made["files"][0]])
                return made
            if verb == "voice":
                folder = studio.folder(slug) / "script" / "media"
                folder.mkdir(parents=True, exist_ok=True)
                chosen = str(body.get("voice") or "af_heart")
                name = f"voice-{secrets.token_hex(3)}.{'mp3' if chosen.startswith('eleven:') else 'wav'}"
                lines = voice.speak(settings, clean_text(body.get("text")), chosen, folder / name)
                keep(studio, place_of(folder / name), "voice", folder / name, by="person", voice=chosen, words=body["text"])
                return render.media_facts(settings, folder / name) | {
                    "src": f"media/{name}",
                    "kind": "audio",
                    "lines": lines,
                }
            if verb == "rename":
                studio.rename(slug, body.get("title"))
                made = {"slug": slug}
            elif verb == "duplicate":
                made = {"slug": studio.duplicate(slug)}
            else:
                studio.discard(slug)
                made = {"slug": None}
            hub.tell({"type": "videos"})
            return made

        def stream(self, role: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            inbox = hub.join(role)
            try:
                while True:
                    try:
                        line = f"data: {json.dumps(inbox.get(timeout=HEARTBEAT_SECONDS))}\n\n"
                    except queue.Empty:
                        line = ": alive\n\n"
                    self.wfile.write(line.encode())
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                hub.leave(inbox)

        def file(self, path: Path, cache: str = "private, max-age=31536000, immutable") -> None:
            if not path.exists():
                return self.answer(404, b"Not found", "text/plain")
            size = path.stat().st_size
            start, end, status = 0, size - 1, 200
            asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if asked and (asked[1] or asked[2]):
                if asked[1]:
                    start = int(asked[1])
                    end = min(int(asked[2]), size - 1) if asked[2] else size - 1
                else:
                    start = max(0, size - int(asked[2]))
                status = 206
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            self.send_response(status)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", cache)
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with open_to_send(path) as file:
                    file.seek(start)
                    left = end - start + 1
                    while left:
                        piece = file.read(min(CHUNK, left))
                        if not piece:
                            break
                        self.wfile.write(piece)
                        left -= len(piece)
            except OSError:
                self.close_connection = True

    def state_of(slug: str) -> dict:
        state = studio.state(slug) | {"style": None}
        try:
            style = library.style_for(studio, slug)
            if style and state["film"]:
                state["style"] = styles.for_editor(style, state["film"]["shape"])
        except Refused:
            pass  # a mistake in the folder's style is told by New and `narro check`, and keeps no film from opening
        try:
            return state | larder.heard(slug)
        except Refused as reason:
            return state | {
                "wrong": state["wrong"] or str(reason),
                "sound": None,
                "score": None,
            }

    return Handler


def choices() -> dict:
    """What the editor's menus offer, from the same tables the checks use."""
    styles = []
    for name, style in music.STYLES.items():
        styles.append({
            "name": name,
            "label": style["label"],
            "says": style["says"],
        })
    return {
        "shapes": films.PLACES["shapes"],
        "places": films.PLACES["places"],
        "eases": films.EASES,
        "entrances": films.ENTRANCES,
        "loops": films.LOOPS,
        "styles": styles,
        "hits": music.HITS,
    }


STAGE_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><style>
@font-face { font-family: "Inter Variable"; src: url("inter.woff2") format("woff2"); font-weight: 100 900; }
html, body { margin: 0; overflow: hidden; }
#stage { position: relative; overflow: hidden; }
</style></head><body><div id="stage"></div><script src="gsap.min.js"></script><script src="stage.js"></script><script>
/* Goes over to newer files by itself: to a light copy once it is made, and to a clip that has replaced the one played. Each clip's address holds the moment by which its file is known, so a file goes on until its address is changed here. */
let moment = location.pathname.match(/[/](\\d+f?)[/]$/)[1];
let asking = false;
let told = false;
Stage.feedBy((src) => new URL(`../${moment}/${src}`, location.href).href);
async function renew() {
  told = false;
  const news = new Map();
  const askOf = async (each) => {
    if (!news.has(each)) news.set(each, await fetch(`../${each}/clips`).then((answer) => answer.json()));
    return news.get(each);
  };
  await askOf(moment);
  const names = [];
  for (const { src, from } of Stage.playing()) {
    const [, each] = from.match(/[/](\\d+f?)[/]media[/][^/]+$/) ?? [];
    if (each && (await askOf(each)).newer.includes(src)) names.push(src);
  }
  const all = [...news.values()];
  if (all.some(({ newer }) => newer.length)) {
    moment = all.at(-1).now;
    history.replaceState(null, "", `../${moment}/`);
  }
  asking = !Stage.renew(names) || told || all.some(({ coming }) => coming);
  if (asking) soon();
}
const soon = () => setTimeout(() => renew().catch(() => { asking = false; }), 1000);
function lookAgain() {
  told = true;
  if (!asking) soon();
  asking = true;
}
document.addEventListener("loadstart", lookAgain, true);
</script></body></html>
"""


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not WINDOWS


def serve(settings: dict) -> None:
    studio = Studio(settings["studio"])
    hub = Hub()
    larder = Larder(settings, studio)
    placeholder = make_handler(settings, studio, secrets.token_urlsafe(18), hub, larder)
    server = Server(("127.0.0.1", settings["port"]), placeholder)
    secret = keep_secret(settings["studio"], settings["port"])
    server.RequestHandlerClass = make_handler(settings, studio, secret, hub, larder)
    threading.Thread(target=watch, args=(studio, hub, larder), daemon=True).start()
    print(f"http://127.0.0.1:{settings['port']}/{secret}/", flush=True)
    server.serve_forever()
