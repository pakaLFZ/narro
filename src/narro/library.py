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


BUILT_IN = Path(__file__).parent / "templates"


def template_folder(studio: Studio, name: str) -> Path:
    """The person's own template, or one that comes with narro."""
    folder = room(studio) / "templates" / name
    if NAME.match(name) and not folder.exists():
        folder = BUILT_IN / name
    if not NAME.match(name) or not (folder / "template.json").exists():
        raise Refused(f"There is no template {name}. `narro template list` shows them.")
    return folder


def templates(studio: Studio) -> list:
    found = []
    own = sorted((room(studio) / "templates").glob("*/template.json"))
    names = {path.parent.name for path in own}
    paths = [*own]
    for path in sorted(BUILT_IN.glob("*/template.json")):
        if path.parent.name not in names:
            paths.append(path)
    for path in paths:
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
    if folder.parent == BUILT_IN:
        raise Refused(f"{name} comes with narro and stays.")
    trash = studio.root / ".trash"
    trash.mkdir(exist_ok=True)
    folder.rename(trash / f"template-{name}-{uuid.uuid4().hex[:6]}")


def folders(studio: Studio) -> list:
    """Every folder, the empty ones too, by name."""
    path = room(studio) / "folders.json"
    names = set(json.loads(path.read_text()) if path.exists() else [])
    for video in studio.root.glob("*/video.json"):
        folder = json.loads(video.read_text()).get("folder")
        if folder and not video.parent.name.startswith("."):
            names.add(folder)
    return sorted(names, key=str.casefold)


def folder_name(studio: Studio, name: str) -> str:
    """The name as typed; one that differs only in case is the folder already there."""
    name = " ".join(clean_text(name).split())[:60]
    for each in folders(studio):
        if each.casefold() == name.casefold():
            return each
    return name


def keep_folders(studio: Studio, names) -> None:
    write_json(room(studio) / "folders.json", sorted(names, key=str.casefold))


def add_folder(studio: Studio, name: str) -> str:
    made = folder_name(studio, name)
    if made in folders(studio):
        raise Refused(f"There is a folder {made} already.")
    keep_folders(studio, [*folders(studio), made])
    return made


def move(studio: Studio, slug: str, folder) -> None:
    """Into a folder, made if it is new, or out of any with None. Nothing else about the video changes."""
    path = studio.folder(slug) / "video.json"
    facts = json.loads(path.read_text())
    facts.pop("folder", None)
    if folder:
        facts["folder"] = folder_name(studio, folder)
        keep_folders(studio, {*folders(studio), facts["folder"]})
    write_json(path, facts)


def change_folder(studio: Studio, name: str, new_name=None) -> None:
    """Renames a folder, or with no new name takes it away and puts what it held back in the list."""
    if name not in folders(studio):
        raise Refused(f"There is no folder {name}.")
    if new_name:
        new_name = " ".join(clean_text(new_name).split())[:60]
        if new_name.casefold() != name.casefold() and folder_name(studio, new_name) in folders(studio):
            raise Refused(f"There is a folder {new_name} already.")
    left = [each for each in folders(studio) if each != name]
    for path in studio.root.glob("*/video.json"):
        facts = json.loads(path.read_text())
        if facts.get("folder") != name:
            continue
        facts.pop("folder")
        if new_name:
            facts["folder"] = new_name
        write_json(path, facts)
    keep_folders(studio, [*left, new_name] if new_name else left)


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
