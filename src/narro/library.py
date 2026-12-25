"""What is kept from one video to the next: templates to start from, and the person's taste in their own words. The agent and the person read and change the same lists."""
import fcntl
import json
import re
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import film as films
from .store import Refused, Studio, clean_text, now, write_json

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
MAX_TASTE = 200


def room(studio: Studio) -> Path:
    folder = studio.root / ".library"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def template_folder(studio: Studio, name: str) -> Path:
    folder = room(studio) / "templates" / name
    if not NAME.match(name) or not (folder / "template.json").exists():
        raise Refused(f"There is no template {name}. `narro template list` shows them.")
    return folder


def templates(studio: Studio) -> list:
    found = []
    for path in sorted((room(studio) / "templates").glob("*/template.json")):
        try:
            film = films.check(json.loads((path.parent / "film.json").read_text()))
        except (Refused, json.JSONDecodeError):
            continue
        found.append(json.loads(path.read_text()) | {
            "name": path.parent.name,
            "film": film,
        })
    return found


def save_template(studio: Studio, slug: str, label: str, says: str = "") -> str:
    """A video's film, music and media as a start for others. A template saved again under its name is replaced."""
    film = studio.film(slug)
    if film is None:
        raise Refused(f"{slug} is a page of its own, and a template is a film of layers.")
    label = clean_text(label)[:80]
    name = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:48] or uuid.uuid4().hex[:8]
    folder = room(studio) / "templates" / name
    fresh = folder.with_name(f".{name}-{uuid.uuid4().hex[:6]}")
    script = studio.folder(slug) / "script"
    shutil.copytree(script, fresh)
    write_json(fresh / "template.json", {
        "label": label,
        "says": says.strip()[:300],
        "from": slug,
        "created": now(),
    })
    if folder.exists():
        shutil.rmtree(folder)
    fresh.rename(folder)
    return name


def start_from(studio: Studio, slug: str, title: str, name: str) -> Path:
    source = template_folder(studio, name)
    script = studio.create(slug, title) / "script"
    shutil.copytree(source, script, dirs_exist_ok=True, ignore=shutil.ignore_patterns("template.json"))
    return script / "film.json"


def drop_template(studio: Studio, name: str) -> None:
    folder = template_folder(studio, name)
    trash = studio.root / ".trash"
    trash.mkdir(exist_ok=True)
    folder.rename(trash / f"template-{name}-{uuid.uuid4().hex[:6]}")


def taste(studio: Studio) -> list:
    path = room(studio) / "taste.json"
    return json.loads(path.read_text()) if path.exists() else []


@contextmanager
def changing_taste(studio: Studio):
    folder = room(studio)
    with open(folder / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = taste(studio)
        yield kept
        write_json(folder / "taste.json", kept)


def add_taste(studio: Studio, says: str, avoid: bool = False, said: str = "", source: str = "", by: str = "agent") -> dict:
    entry = {
        "id": uuid.uuid4().hex[:8],
        "says": clean_text(says)[:300],
        "avoid": bool(avoid),
        "said": said.strip()[:500],
        "from": source[:80],
        "by": by,
        "created": now(),
    }
    with changing_taste(studio) as kept:
        if len(kept) >= MAX_TASTE:
            raise Refused(f"Taste holds {MAX_TASTE} entries. Drop or join some first: `narro taste drop ID`.")
        kept.append(entry)
    return entry


def drop_taste(studio: Studio, entry_id: str) -> None:
    with changing_taste(studio) as kept:
        for entry in kept:
            if entry["id"] == entry_id:
                kept.remove(entry)
                return
    raise Refused(f"There is no taste entry {entry_id}. `narro taste` lists them.")


def tell_taste(studio: Studio) -> str:
    lines = []
    for entry in taste(studio):
        lines.append(f"[{entry['id']}] {'avoid' if entry['avoid'] else 'likes'}: {entry['says']}")
        if entry["said"]:
            lines.append(f"    they said: \"{entry['said']}\"{', about ' + entry['from'] if entry['from'] else ''}")
    return "\n".join(lines)
