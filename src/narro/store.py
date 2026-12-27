"""Videos, versions and the conversation about them, as plain files.

studio/<slug>/video.json        title
studio/<slug>/script/           the script being worked on: film.json, music.json, media/ and made-from/ (what made the media, see trace.py), or a page of its own (index.html)
studio/<slug>/versions/v001/    video.mp4, strip.jpg, version.json and a copy of the script that made it
studio/<slug>/talk.json         notes, replies, approval; written by the server and the CLI under one lock
"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ID = re.compile(r"^[A-Za-z0-9-]{6,64}$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
SHAPES = {"pen", "box", "arrow"}
STATUSES = {"open", "fixed", "done"}
MAX_TEXT = 5000
MAX_ATTACHMENT = 25_000_000
ATTACHED = re.compile(r"^[0-9a-f]{8}-[A-Za-z0-9_-]+(\.[a-z0-9.]+)?$")
MAX_POINTS = 4000
MAX_SHAPES = 50
LAYER_WORDS = ("text", "lines", "html", "css", "motion")


class Refused(Exception):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def new_id() -> str:
    return uuid.uuid4().hex


def write_json(path: Path, value) -> None:
    part = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.part")
    part.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    part.replace(path)


def clean_text(value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Refused("The text is empty.")
    if len(value) > MAX_TEXT:
        raise Refused(f"The text is over {MAX_TEXT} characters.")
    return value.strip()


def clean_id(value) -> str:
    if not isinstance(value, str) or not ID.match(value):
        raise Refused("An id is 6 to 64 letters, digits or hyphens.")
    return value


def clean_frame(value, frames: int):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refused("A frame is a whole number.")
    return max(0, min(frames - 1, value))


def clean_drawing(shapes) -> list:
    if not isinstance(shapes, list) or len(shapes) > MAX_SHAPES:
        raise Refused(f"A drawing is a list of at most {MAX_SHAPES} shapes.")
    cleaned = []
    for shape in shapes:
        if not isinstance(shape, dict) or shape.get("type") not in SHAPES or not COLOR.match(str(shape.get("color"))):
            raise Refused("A shape has a type (pen, box, arrow), a #rrggbb color and points.")
        points = shape.get("points")
        if not isinstance(points, list) or not 2 <= len(points) <= MAX_POINTS:
            raise Refused(f"A shape has 2 to {MAX_POINTS} points.")
        kept = []
        for point in points:
            try:
                x, y = float(point[0]), float(point[1])
            except (TypeError, ValueError, IndexError, KeyError):
                raise Refused("A point is [x, y], each from 0 to 1.")
            if not (abs(x) < 10 and abs(y) < 10):
                raise Refused("A point is [x, y], each from 0 to 1.")
            kept.append([round(min(1, max(0, x)), 5), round(min(1, max(0, y)), 5)])
        width = shape.get("width")
        if width is not None and (isinstance(width, bool) or not isinstance(width, (int, float)) or not 0 < width <= 50):
            raise Refused("A shape's width is over 0 and at most 50 thousandths of the picture's longer side.")
        thick = {} if width is None else {"width": width}
        cleaned.append({
            "type": shape["type"],
            "color": shape["color"],
            **thick,
            "points": kept,
        })
    return cleaned


def clean_place(values, count: int, name: str):
    """A box or a point on the frame, each number from 0 to 1; None when there is none."""
    if values is None:
        return None
    if not isinstance(values, list) or len(values) != count:
        raise Refused(f"A comment's {name} is {count} numbers from 0 to 1.")
    kept = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not -1 <= value <= 2:
            raise Refused(f"A comment's {name} is {count} numbers from 0 to 1.")
        kept.append(round(float(value), 5))
    return kept


class Studio:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def folder(self, slug: str) -> Path:
        if not SLUG.match(slug or ""):
            raise Refused("A video's name is lower-case letters, digits and hyphens.")
        folder = self.root / slug
        if not (folder / "video.json").exists():
            raise Refused(f"No video named {slug}. `narro list` shows them; `narro new {slug}` starts one.")
        return folder

    def free_slug(self, title: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "video"
        slug, count = base, 1
        while (self.root / slug).exists():
            count += 1
            slug = f"{base}-{count}"
        return slug

    def film_text(self, slug: str):
        path = self.folder(slug) / "script" / "film.json"
        return path.read_bytes() if path.exists() else None

    def film(self, slug: str):
        """The film being worked on, checked; None for a video written as a page of its own."""
        from . import film as films
        text = self.film_text(slug)
        if text is None:
            return None
        try:
            return films.check(json.loads(text))
        except json.JSONDecodeError as reason:
            raise Refused(f"film.json is not JSON: {reason}")

    def revision(self, slug: str) -> str:
        """Changes whenever the film or its music does, whoever changed it."""
        digest = hashlib.sha256()
        for name in ("film.json", "music.json"):
            path = self.folder(slug) / "script" / name
            digest.update(path.read_bytes() if path.exists() else b"-")
        return digest.hexdigest()[:16]

    @contextmanager
    def film_lock(self, slug: str):
        with open(self.folder(slug) / ".film.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def edit(self, slug: str, edits: list) -> None:
        from . import film as films
        with self.film_lock(slug):
            film = self.film(slug)
            if film is None:
                raise Refused("This video is a page of its own, so it is changed in its script, not here.")
            write_json(self.folder(slug) / "script" / "film.json", films.change(film, edits))

    def fill_screen(self, slug: str, made: dict, into=None, at: float = 0, captions: bool = False, was=None) -> dict:
        """A recording, with its pointer, clicks and zooms, as a screen layer: one that is there, which keeps its place and frame, or a new one. When the layer held an earlier take of the same demo, was seconds long, what was cut off that take stays cut off."""
        from . import film as films
        film = self.film(slug)
        if film is None:
            raise Refused("This video is a page of its own, so it takes no layers.")
        ratio = made["width"] / made["height"]
        old = None
        for layer in film["layers"]:
            if layer["id"] == into:
                old = layer
        if into and (old is None or old["type"] != "screen"):
            raise Refused(f"There is no screen layer {into} in {slug}. `narro check {slug}` lists the layers.")
        start = old["start"] if old else at
        skipped, length = 0, made["duration"]
        if was is not None and old["from"] < length and old["end"] - old["start"] + length - was > 0.1:
            skipped, length = old["from"], old["end"] - old["start"] + length - was
        fresh = {
            "src": made["src"],
            "ratio": round(ratio, 4),
            "from": skipped,
            "path": made["path"],
            "clicks": made["clicks"],
            "zooms": made["zooms"],
            "start": start,
            "end": round(start + length, 3),
        }
        edits = []
        if old:
            # What comes after the screen keeps its distance from it.
            later = fresh["end"] - old["end"]
            for other in film["layers"]:
                if other["id"] != into and other["start"] >= old["end"] - 0.01:
                    edits.append({"do": "layer", "id": other["id"], "set": {"start": round(other["start"] + later, 3), "end": round(other["end"] + later, 3)}})
                elif other["id"] != into and other["end"] >= old["end"] - 0.01:
                    edits.append({"do": "layer", "id": other["id"], "set": {"end": round(other["end"] + later, 3)}})
            scenes = []
            for scene in film["scenes"]:
                scenes.append(scene | {"start": round(scene["start"] + (later if scene["start"] >= old["end"] - 0.01 else 0), 3)})
            film["duration"] = round(film["duration"] + later, 3)
            edits.append({"do": "film", "set": {"duration": film["duration"], "scenes": scenes}})
            style = old["style"]
            style["height"] = films.screen_height(style.get("frame", "window"), style.get("width", 900), ratio)
            layer = old | fresh | {"style": style}
            edits.append({"do": "layer", "id": into, "set": fresh | {"style": style}})
        else:
            layer = films.screen_layer(film, fresh)
            edits.append({"do": "add", "at": 0, "layer": layer})
        if layer["end"] > film["duration"]:
            edits.append({"do": "film", "set": {"duration": layer["end"]}})
        said = []
        moments = made.get("moments", []) if captions else []
        for index, moment in enumerate(moments):
            begin = round(max(0, moment["t"] - skipped), 3)
            until = moments[index + 1]["t"] - skipped if index + 1 < len(moments) else length
            if until <= 0 or begin >= length:
                continue
            said.append({
                "start": begin,
                "end": round(max(until, begin + 0.3), 3),
                "text": moment["say"],
            })
        if said:
            steps = [each for each in film["layers"] if each["id"] == "steps" and each["type"] == "captions"]
            if steps:
                edits.append({"do": "layer", "id": "steps", "set": {"lines": said, "start": layer["start"], "end": layer["end"]}})
            else:
                edits.append({"do": "add", "at": 0, "layer": films.caption_layer(film, layer, said)})
        self.edit(slug, edits)
        return layer

    def set_music(self, slug: str, score) -> None:
        from . import sound
        path = self.folder(slug) / "script" / "music.json"
        with self.film_lock(slug):
            if score is None:
                path.unlink(missing_ok=True)
                return
            film = self.film(slug)
            duration = film["duration"] if film else 60
            sound.resolve(score, duration, [])
            write_json(path, score)

    def rename(self, slug: str, title: str) -> None:
        path = self.folder(slug) / "video.json"
        write_json(path, json.loads(path.read_text()) | {
            "title": clean_text(title)[:120],
        })

    def duplicate(self, slug: str) -> str:
        """A new video with this one's script; versions and notes stay with the old one."""
        title = json.loads((self.folder(slug) / "video.json").read_text())["title"]
        fresh = self.free_slug(f"{slug} copy")
        folder = self.create(fresh, f"{title} copy")
        shutil.copytree(self.folder(slug) / "script", folder / "script", dirs_exist_ok=True)
        return fresh

    def discard(self, slug: str) -> Path:
        """Into the studio's own bin, from which it can be put back."""
        folder = self.folder(slug)
        trash = self.root / ".trash"
        trash.mkdir(exist_ok=True)
        target = trash / f"{slug}-{uuid.uuid4().hex[:6]}"
        folder.rename(target)
        return target

    def create(self, slug: str, title: str) -> Path:
        if not SLUG.match(slug):
            raise Refused("A video's name is lower-case letters, digits and hyphens.")
        folder = self.root / slug
        if folder.exists():
            raise Refused(f"{folder} already exists.")
        (folder / "script").mkdir(parents=True)
        (folder / "versions").mkdir()
        write_json(folder / "video.json", {
            "title": title,
            "created": now(),
        })
        return folder

    def start(self, slug: str, title: str, shape: str, kind: str = "video", empty: bool = False, film: dict | None = None) -> Path:
        """A new film: the starter to write over, narro's own or the one given, or nothing on it."""
        from . import film as films
        film = film or (films.poster_starter(title, shape) if kind == "poster" else films.starter(title, shape))
        if empty:
            film["layers"], film["scenes"] = [], []
        film = films.check(film)
        folder = self.create(slug, title)
        write_json(folder / "script" / "film.json", film)
        (folder / "script" / "media").mkdir()
        return folder / "script" / "film.json"

    def versions(self, slug: str) -> list:
        found = []
        for path in sorted((self.folder(slug) / "versions").glob("v*/version.json")):
            found.append(json.loads(path.read_text()))
        return found

    def draft_facts(self, slug: str) -> dict:
        """Version 0 is the film as it is being worked on, so a note can be written before any render."""
        from . import film as films
        film = self.film(slug)
        if film is None:
            raise Refused(f"{slug} has no version yet. `narro render {slug}` makes one.")
        return {
            "v": 0,
            "fps": film["fps"],
            "frames": round(film["duration"] * film["fps"]),
            "scenes": films.scenes_of(film),
        }

    def version(self, slug: str, number: int | None = None) -> dict:
        if number == 0:
            return self.draft_facts(slug)
        versions = self.versions(slug)
        if not versions:
            raise Refused(f"{slug} has no version yet. `narro render {slug}` makes one.")
        if number is None:
            return versions[-1]
        for version in versions:
            if version["v"] == number:
                return version
        raise Refused(f"{slug} has no version {number}.")

    def version_folder(self, slug: str, number: int) -> Path:
        return self.folder(slug) / "versions" / f"v{number:03d}"

    def read_talk(self, slug: str) -> dict:
        path = self.folder(slug) / "talk.json"
        if path.exists():
            return json.loads(path.read_text())
        return {
            "notes": [],
            "approved": None,
            "sent": None,
            "read": None,
        }

    @contextmanager
    def talk(self, slug: str):
        folder = self.folder(slug)
        with open(folder / ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            talk = self.read_talk(slug)
            yield talk
            write_json(folder / "talk.json", talk)

    def state(self, slug: str) -> dict:
        folder = self.folder(slug)
        talk = self.read_talk(slug)
        state = {
            "slug": slug,
            "title": json.loads((folder / "video.json").read_text())["title"],
            "versions": self.versions(slug),
            "notes": talk["notes"],
            "approved": talk["approved"],
            "film": None,
            "music": None,
            "wrong": None,
            "revision": self.revision(slug),
        }
        try:
            state["film"] = self.film(slug)
        except Refused as reason:
            state["wrong"] = str(reason)
        path = folder / "script" / "music.json"
        try:
            state["music"] = json.loads(path.read_text()) if path.exists() else None
        except json.JSONDecodeError as reason:
            state["wrong"] = f"music.json is not JSON: {reason}"
        return state

    def list(self) -> list:
        found = []
        for path in self.root.glob("*/video.json"):
            slug = path.parent.name
            if not SLUG.match(slug):
                continue
            video = json.loads(path.read_text())
            versions = self.versions(slug)
            film = self.film_or_none(slug)
            found.append({
                "slug": slug,
                "title": video["title"],
                "folder": video.get("folder"),
                "changed": self.changed(slug, versions, video),
                "created": video["created"],
                "ready": bool(versions),
                "kind": film["kind"] if film else "page",
                "film": film,
                "v": versions[-1]["v"] if versions else 0,
                "width": versions[-1]["width"] if versions else 0,
                "height": versions[-1]["height"] if versions else 0,
                "duration": versions[-1]["duration"] if versions else 0,
            })
        found.sort(key=lambda video: video["changed"], reverse=True)
        return found

    def changed(self, slug: str, versions: list, video: dict) -> str:
        """When anything of the video last changed: a render, the film, or its music."""
        latest = versions[-1]["created"] if versions else video["created"]
        for name in ("film.json", "music.json"):
            path = self.folder(slug) / "script" / name
            if path.exists():
                latest = max(latest, datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="microseconds"))
        return latest

    def film_or_none(self, slug: str):
        """The film for the list's picture of it; None while it has a mistake."""
        try:
            return self.film(slug)
        except Refused:
            return None

    def find_note(self, talk: dict, note_id: str) -> dict:
        matches = []
        for note in talk["notes"]:
            if note["id"].startswith(note_id):
                matches.append(note)
        if len(matches) != 1:
            raise Refused(f"{len(matches)} notes start with {note_id}. `narro notes` prints each note's id.")
        return matches[0]

    def keep_attachment(self, slug: str, name: str, body: bytes) -> dict:
        """A file attached to a comment, under a name nothing else has."""
        if not body or len(body) > MAX_ATTACHMENT:
            raise Refused("A file may be at most 25 MB.")
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(name).stem).strip("-_")[:60] or "file"
        suffix = re.sub(r"[^a-z0-9.]", "", Path(name).suffix.lower())[:12]
        folder = self.folder(slug) / "attached"
        folder.mkdir(exist_ok=True)
        path = folder / f"{uuid.uuid4().hex[:8]}-{stem}{suffix}"
        path.write_bytes(body)
        return {
            "file": path.name,
            "name": name[:120],
            "bytes": len(body),
            "image": suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp"},
        }

    def attachment(self, slug: str, name: str) -> Path:
        path = self.folder(slug) / "attached" / name
        if not ATTACHED.match(name) or not path.exists():
            raise Refused("That file is not attached here.")
        return path

    def attached(self, slug: str, names) -> list:
        kept = []
        for name in names or []:
            path = self.attachment(slug, str(name))
            kept.append({
                "file": path.name,
                "name": path.name[9:],
                "bytes": path.stat().st_size,
                "image": path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp"},
            })
        return kept

    def place_notes(self, talk: dict, places) -> None:
        """Comments on the film being worked on, moved along with time taken out of it or put in. One deleted meanwhile is passed over."""
        from . import film as films
        most = films.MAX_SECONDS * max(films.RATES)
        if not isinstance(places, list):
            raise Refused("The places of comments are a list.")
        asked = {}
        for place in places:
            asked[clean_id(place.get("note"))] = (clean_frame(place.get("frame"), most), clean_frame(place.get("end"), most))
        for note in talk["notes"]:
            frame, end = asked.get(note["id"], (None, None))
            if note["v"] == 0 and frame is not None:
                note["frame"] = frame
                note["end"] = end if end is not None and end > frame else None

    def add_note(self, talk: dict, slug: str, by: str, op: dict) -> None:
        from . import film as films
        from . import trace
        note_id = clean_id(op.get("id"))
        for note in talk["notes"]:
            if note["id"] == note_id:
                return
        try:
            version = self.version(slug, op.get("v"))
        except (Refused, ValueError):
            if op.get("v") != 0 or self.film_text(slug) is None:
                raise
            # The page still shows the film from before the mistake in film.json, and what the person says of it is kept.
            version = {
                "v": 0,
                "frames": films.MAX_SECONDS * max(films.RATES),
            }
        start = clean_frame(op.get("frame"), version["frames"])
        end = clean_frame(op.get("end"), version["frames"])
        if start is None or end is None or end <= start:
            end = None
        files = self.attached(slug, op.get("files"))
        region = clean_place(op.get("region"), 4, "region")
        drawing = clean_drawing(op.get("drawing", [])) if start is not None else []
        text = "" if not op.get("text") and (files or region or drawing) else clean_text(op.get("text"))
        layer = str(op["layer"])[:40] if op.get("layer") else None
        # What made the thing pointed at, as it was then: it may be drawn again before anyone reads the comment.
        try:
            sources = trace.records_of(self, slug, version["v"], layer) if layer else []
        except (Refused, ValueError):
            sources = []
        talk["notes"].append({
            "id": note_id,
            "by": by,
            "v": version["v"],
            "frame": start,
            "end": end,
            "text": text,
            "files": files,
            "region": region,
            "point": clean_place(op.get("point"), 2, "point"),
            "place": str(op.get("place") or "")[:1200],
            "drawing": drawing,
            "layer": layer,
            "sources": sources,
            "status": "open",
            "fixed_in": None,
            "replies": [],
            "sent": by == "agent",
            "created": now(),
        })

    def add_reply(self, talk: dict, slug: str, by: str, op: dict) -> None:
        reply_id = clean_id(op.get("id"))
        note = self.find_note(talk, clean_id(op.get("note")))
        for reply in note["replies"]:
            if reply["id"] == reply_id:
                return
        files = self.attached(slug, op.get("files"))
        note["replies"].append({
            "id": reply_id,
            "by": by,
            "text": clean_text(op.get("text")) if op.get("text") or not files else "",
            "files": files,
            "created": now(),
        })
        if by == "person":
            note["sent"] = False
            if note["status"] != "open":
                note["status"] = "open"

    def apply(self, slug: str, op: dict) -> bool:
        """One action by the person. The ids are made in the browser, so an action that arrives twice counts once. True when there is something new for the agent."""
        kind = op.get("kind")
        with self.talk(slug) as talk:
            if kind == "note":
                self.add_note(talk, slug, "person", op)
            elif kind == "reply":
                self.add_reply(talk, slug, "person", op)
            elif kind == "status":
                if op.get("status") not in {"open", "done"}:
                    raise Refused("A person sets a note to open or done.")
                note = self.find_note(talk, clean_id(op.get("note")))
                if note["status"] != op["status"]:
                    note["status"] = op["status"]
                    if op["status"] == "open":
                        note["sent"] = False
            elif kind == "place":
                self.place_notes(talk, op.get("places"))
            elif kind == "delete":
                note_id = clean_id(op.get("note"))
                talk["notes"] = [note for note in talk["notes"] if note["id"] != note_id or note["by"] != "person"]
            elif kind == "approve":
                talk["approved"] = self.version(slug, op.get("v"))["v"] if op.get("v") is not None else None
                if talk["approved"] is not None:
                    talk["sent"] = now()
                    return True
            elif kind == "send":
                waiting = False
                for note in talk["notes"]:
                    if not note["sent"]:
                        note["sent"] = True
                        waiting = True
                if waiting:
                    talk["sent"] = now()
                return waiting
            else:
                raise Refused(f"Unknown action {kind}.")
        return False

    def unread(self, slug: str) -> bool:
        talk = self.read_talk(slug)
        return bool(talk["sent"]) and (not talk["read"] or talk["sent"] > talk["read"])
