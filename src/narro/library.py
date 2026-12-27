"""What is kept from one video to the next: templates to start from, a style for each folder, and the person's taste in their own words. The agent and the person read and change the same lists."""
import fcntl
import json
import re
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import film as films
from . import styles, trace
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


def keep_ours(studio: Studio, path: Path, item: str) -> None:
    app = {
        "name": "narro",
        "item": item,
    }
    trace.keep(studio, trace.place_of(path), "app", path, app=app)


def start_from(studio: Studio, slug: str, title: str, name: str) -> Path:
    source = template_folder(studio, name)
    script = studio.create(slug, title) / "script"
    shutil.copytree(source, script, dirs_exist_ok=True, ignore=shutil.ignore_patterns("template.json"))
    if source.parent == BUILT_IN:
        for path in sorted((script / "media").glob("*")):
            keep_ours(studio, path, f"the template {name}")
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
    if style_folder(studio, name).exists():
        if new_name:
            style_folder(studio, name).rename(style_folder(studio, new_name))
        else:
            drop_style(studio, name)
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


def style_folder(studio: Studio, folder: str) -> Path:
    """Where a folder's style lies: under the folder's own name, made fit to be a file's."""
    name = folder.replace("%", "%25").replace("/", "%2F")
    if name.startswith("."):
        name = f"%2E{name[1:]}"
    return room(studio) / "styles" / name


def styled(studio: Studio) -> list:
    """The folders that hold a style."""
    found = []
    for folder in folders(studio):
        if (style_folder(studio, folder) / "style.json").exists():
            found.append(folder)
    return found


def read_style(path: Path) -> dict:
    try:
        return styles.check(json.loads(path.read_text()))
    except (json.JSONDecodeError, UnicodeDecodeError) as reason:
        raise Refused(f"{path.name} is not JSON: {reason}")
    except OSError as reason:
        raise Refused(f"{path} cannot be read: {reason.strerror}.")


def style_of(studio: Studio, folder) -> dict | None:
    """The folder's style, checked; None for a folder without one, and outside any folder."""
    if folder not in styled(studio):
        return None
    return read_style(style_folder(studio, folder) / "style.json")


def style_for(studio: Studio, slug: str) -> dict | None:
    """The style of the folder a video is in."""
    return style_of(studio, json.loads((studio.folder(slug) / "video.json").read_text()).get("folder"))


def save_style(studio: Studio, folder: str, source: Path) -> str:
    """A style from a file, with the logo beside it, for a folder, which is made if it is new. The style it had goes to the bin."""
    style = read_style(source)
    folder = folder_name(studio, folder)
    place = style_folder(studio, folder)
    fresh = room(studio) / f".style-{uuid.uuid4().hex[:6]}"
    fresh.mkdir()
    try:
        styles.copy_media(style, source.parent, fresh)
        write_json(fresh / "style.json", style)
        place.parent.mkdir(exist_ok=True)
        if place.exists():
            drop_style(studio, folder)
        fresh.rename(place)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    keep_folders(studio, {*folders(studio), folder})
    return folder


def drop_style(studio: Studio, folder: str) -> None:
    """Into the studio's own bin, from which it can be put back."""
    place = style_folder(studio, folder)
    if not place.exists():
        raise Refused(f"The folder {folder} has no style. `narro style list` shows those that have one.")
    trash = studio.root / ".trash"
    trash.mkdir(exist_ok=True)
    place.rename(trash / f"style-{place.name}-{uuid.uuid4().hex[:6]}")


def begin(studio: Studio, slug: str, title: str, shape: str = "vertical", kind: str = "video", template=None, folder=None, empty: bool = False) -> Path:
    """A new video or poster, however it is asked for: from the template chosen, else in the style of its folder, else narro's own starter."""
    folder = folder_name(studio, folder) if folder else None
    style = style_of(studio, folder)
    if template:
        path = start_from(studio, slug, title, template)
    elif style:
        path = studio.start(slug, title, shape, kind, empty, styles.starter(style, title, shape, kind))
        styles.copy_media(style, style_folder(studio, folder), path.parent)
        for name in styles.media_of(style):
            keep_ours(studio, path.parent / name, f"the style of {folder}")
    else:
        path = studio.start(slug, title, shape, kind, empty)
    if folder:
        move(studio, slug, folder)
    return path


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
