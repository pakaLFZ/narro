"""Videos, versions and the conversation about them, as plain files.

studio/<slug>/video.json        title
studio/<slug>/script/           the script being worked on (index.html and its files)
studio/<slug>/versions/v001/    video.mp4, strip.jpg, version.json and a copy of the script that made it
studio/<slug>/talk.json         notes, replies, approval; written by the server and the CLI under one lock
"""
import fcntl
import json
import os
import re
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
MAX_POINTS = 4000
MAX_SHAPES = 50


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
        cleaned.append({
            "type": shape["type"],
            "color": shape["color"],
            "points": kept,
        })
    return cleaned


class Studio:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def folder(self, slug: str) -> Path:
        if not SLUG.match(slug or ""):
            raise Refused("A video's name is lower-case letters, digits and hyphens.")
        folder = self.root / slug
        if not (folder / "video.json").exists():
            raise Refused(f"No video named {slug}. `rushes list` shows them; `rushes new {slug}` starts one.")
        return folder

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

    def versions(self, slug: str) -> list:
        found = []
        for path in sorted((self.folder(slug) / "versions").glob("v*/version.json")):
            found.append(json.loads(path.read_text()))
        return found

    def version(self, slug: str, number: int | None = None) -> dict:
        versions = self.versions(slug)
        if not versions:
            raise Refused(f"{slug} has no version yet. `rushes render {slug}` makes one.")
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
        return {
            "slug": slug,
            "title": json.loads((folder / "video.json").read_text())["title"],
            "versions": self.versions(slug),
            "notes": talk["notes"],
            "approved": talk["approved"],
        }

    def list(self) -> list:
        found = []
        for path in self.root.glob("*/video.json"):
            slug = path.parent.name
            video = json.loads(path.read_text())
            versions = self.versions(slug)
            found.append({
                "slug": slug,
                "title": video["title"],
                "changed": versions[-1]["created"] if versions else video["created"],
                "ready": bool(versions),
            })
        found.sort(key=lambda video: video["changed"], reverse=True)
        return found

    def find_note(self, talk: dict, note_id: str) -> dict:
        matches = []
        for note in talk["notes"]:
            if note["id"].startswith(note_id):
                matches.append(note)
        if len(matches) != 1:
            raise Refused(f"{len(matches)} notes start with {note_id}. `rushes notes` prints each note's id.")
        return matches[0]

    def add_note(self, talk: dict, slug: str, by: str, op: dict) -> None:
        note_id = clean_id(op.get("id"))
        for note in talk["notes"]:
            if note["id"] == note_id:
                return
        version = self.version(slug, op.get("v"))
        start = clean_frame(op.get("frame"), version["frames"])
        end = clean_frame(op.get("end"), version["frames"])
        if start is None or end is None or end <= start:
            end = None
        talk["notes"].append({
            "id": note_id,
            "by": by,
            "v": version["v"],
            "frame": start,
            "end": end,
            "text": clean_text(op.get("text")),
            "drawing": clean_drawing(op.get("drawing", [])) if start is not None else [],
            "status": "open",
            "fixed_in": None,
            "replies": [],
            "sent": by == "agent",
            "created": now(),
        })

    def add_reply(self, talk: dict, by: str, op: dict) -> None:
        reply_id = clean_id(op.get("id"))
        note = self.find_note(talk, clean_id(op.get("note")))
        for reply in note["replies"]:
            if reply["id"] == reply_id:
                return
        note["replies"].append({
            "id": reply_id,
            "by": by,
            "text": clean_text(op.get("text")),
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
                self.add_reply(talk, "person", op)
            elif kind == "status":
                if op.get("status") not in {"open", "done"}:
                    raise Refused("A person sets a note to open or done.")
                note = self.find_note(talk, clean_id(op.get("note")))
                if note["status"] != op["status"]:
                    note["status"] = op["status"]
                    if op["status"] == "open":
                        note["sent"] = False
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
