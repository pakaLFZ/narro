"""What made each picture, clip and sound of a film, kept inside the film's folder, so that it goes where the film goes.

studio/<slug>/script/made-from/media/chart.png/record.json   what made media/chart.png
studio/<slug>/script/made-from/media/chart.png/chart.py      that script itself, and the small data beside it
studio/<slug>/script/made-from/layers/bars/record.json       the same for a layer that draws itself, such as html
studio/media/<folder>/.made-from/chart.png/                  the same for a file of the library
studio/.library/origins.json                                 where those files lie on this computer, and the command as it was run here; it never goes with a film

A record holds names only, never a path of this computer. Its "source" has the form folio and canvae use: {"script", "sha256", "inputs": [{"file", "sha256"}]}.
"""
import hashlib
import json
import re
import shutil
import socket
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .store import LAYER_WORDS, Refused, Studio, now, write_json
from .system import locked, quoted, replace

ROOM = "made-from"
SEAL = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/pakaLFZ/narro#trace")
LARGEST_KEPT = 5 * 1024 * 1024
UNTRACED = {"file", "pictures"}
FONTS = (".woff2", ".ttf", ".otf")
SECRET_FIELD = re.compile(r"token|key|sig|secret|password|auth|credential|session|^x-(amz|goog)-", re.IGNORECASE)
SECRET_WORD = re.compile(r"((?:token|api[-_]?key|secret|password)[= ]+)(\"[^\"]*\"|'[^']*'|\S+)", re.IGNORECASE)
WORD = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s\"'=<>|;&()]+")
WINDOWS_PATH = re.compile(r"(?<!\w)[A-Za-z]:[\\/][^\s'\":;,)]*|(?<![\w\\])\\\\[\w.$-]+\\[^\s'\":;,)]*")
HOME_PATHS = {str(Path.home()), Path.home().as_posix(), str(Path.home()).replace("\\", "\\\\")}
FULL_PATH = re.compile(r"(?<![\w.:/~])~?/[^\s'\":;,)]*")


def digest_of(path: Path) -> str:
    facts = Path(path).stat()
    return digest_read(str(path), facts.st_size, facts.st_mtime_ns)


@lru_cache(maxsize=1000)
def digest_read(path: str, size: int, time: int) -> str:
    """Read once for as long as the file stays as it is: several comments may be on one clip."""
    with open(path, "rb") as file:
        digest = hashlib.sha256()
        while piece := file.read(1 << 20):
            digest.update(piece)
    return digest.hexdigest()


def digest_of_layer(layer: dict) -> str:
    """Of what the layer says or draws, not of where it stands."""
    said = {}
    for field in LAYER_WORDS:
        if field in layer:
            said[field] = layer[field]
    return hashlib.sha256(json.dumps(said, sort_keys=True).encode()).hexdigest()


def place_of(file: Path) -> Path:
    """The folder that holds the record of a media file and what made it."""
    room = file.parent
    if room.name in {"media", "music"} and room.parent.name == "script":
        return room.parent / ROOM / room.name / file.name
    return room / f".{ROOM}" / file.name


def place_of_layer(script: Path, layer_id: str) -> Path:
    return script / ROOM / "layers" / layer_id


def read(place: Path):
    """The record there; None when there is none, or none that can be read."""
    try:
        record = json.loads((place / "record.json").read_text())
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) and "kind" in record else None


def origins_file(studio: Studio) -> Path:
    folder = studio.root / ".library"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "origins.json"


def origins(studio: Studio) -> dict:
    path = origins_file(studio)
    return json.loads(path.read_text()) if path.exists() else {}


def keep_origin(studio: Studio, record_id: str, origin: dict) -> None:
    path = origins_file(studio)
    with locked(path.with_name(".origins.lock")):
        write_json(path, origins(studio) | {record_id: origin})


def clean_address(address: str) -> str:
    """The address without a name, a password or a key in it."""
    parts = urlsplit(address)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise Refused(f"An address begins with http:// or https://, not {address[:80]}")
    asked = []
    for name, value in parse_qsl(parts.query, keep_blank_values=True):
        if not SECRET_FIELD.search(name):
            asked.append((name, value))
    return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, urlencode(asked), parts.fragment))


def without_secrets(command: str) -> str:
    return SECRET_WORD.sub(r"\1HIDDEN", re.sub(r"//[^/@\s]+@", "//", command))


def travelling(command: str, folder: Path, names: dict) -> str:
    """The command as it goes with the film: the files it names are the copies beside the record, and nothing in it tells whose computer it was run on."""
    def renamed(found):
        word = found[0].strip("\"'")
        path = Path(word).expanduser() if word else None
        try:
            known = names.get((folder / path).resolve()) if path else None
        except (OSError, ValueError):
            known = None
        if known:
            return quoted(known)
        if path and path.is_absolute() and "\n" not in word:
            return quoted(path.name or "/")
        return found[0]
    command = WORD.sub(renamed, command)
    for home in HOME_PATHS:
        command = command.replace(home, "~")
    command = WINDOWS_PATH.sub(lambda found: PureWindowsPath(found[0]).name or "/", command)
    command = FULL_PATH.sub(lambda found: found[0].rstrip("/").rpartition("/")[2] or "/", command)
    host = socket.gethostname()
    for own, instead in ((Path.home().name, "USER"), (host, "HOST"), (host.partition(".")[0], "HOST")):
        if len(own) > 2:
            command = re.sub(rf"(?<!\w){re.escape(own)}(?!\w)", instead, command)
    return command


def keep(studio: Studio, place: Path, kind: str, file: Path | None = None, layer: dict | None = None, script=None, data=(), command=None, was=None, by: str = "agent", at=None, told=(), **more) -> dict:
    """Writes the record and copies the script and the small data beside it, in place of what was there. `was` is where the file came from, `told` are inputs known by name and digest alone, and `more` goes into the record as it is."""
    place.parent.mkdir(parents=True, exist_ok=True)
    fresh = place.with_name(f".{uuid.uuid4().hex[:8]}.part")
    record = {
        "trace": 1,
        "id": uuid.uuid4().hex,
        "kind": kind,
    }
    if file:
        record |= {
            "file": file.name,
            "sha256": digest_of(file),
            "bytes": file.stat().st_size,
        }
    else:
        record |= {
            "layer": layer["id"],
            "sha256": digest_of_layer(layer),
        }
    record |= {
        "at": at or now(),
        "by": by,
    }
    for name, value in more.items():
        if value:
            record[name] = value
    source, kept, outside, files, names, missing = {}, {}, {}, {}, {}, []
    try:
        fresh.mkdir()
        beside = Path(script).expanduser().resolve().parent if script else None
        for index, given in enumerate([script, *data] if script else data):
            path = Path(given).expanduser().resolve()
            if path.is_dir():
                raise Refused(f"{given} is a folder. Name the files in it, or give the reduced table the picture is drawn from.")
            if not path.is_file():
                raise Refused(f"There is no file {given}.")
            if path in names:
                continue
            inside = path.relative_to(beside) if beside and path.is_relative_to(beside) else Path(path.name)
            target, count = inside, 1
            while target.as_posix() in names.values() or target.as_posix() == "record.json":
                count += 1
                target = inside.with_name(f"{inside.stem}-{count}{inside.suffix}")
            name = target.name if target.name not in files else target.as_posix()
            facts = path.stat()
            digest = digest_of(path)
            names[path] = target.as_posix()
            files[name] = {
                "path": str(path),
                "bytes": facts.st_size,
                "time": facts.st_mtime_ns,
            }
            if facts.st_size <= LARGEST_KEPT:
                (fresh / target).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, fresh / target)
                kept[name] = target.as_posix()
            else:
                outside[name] = facts.st_size
            if script and index == 0:
                source = {
                    "script": name,
                    "sha256": digest,
                    "inputs": [],
                }
            else:
                source.setdefault("inputs", []).append({
                    "file": name,
                    "sha256": digest,
                })
        for each in told:
            source.setdefault("inputs", []).append(each)
        if source:
            record["source"] = record.get("source", {}) | source
        if kept:
            record["kept"] = kept
        if outside:
            record["outside"] = outside
        folder = Path.cwd()
        if command:
            command = without_secrets(command)
            if was:
                names[Path(was).expanduser().resolve()] = file.name
            record["command"] = travelling(command, folder, names)
        write_json(fresh / "record.json", record)
        if place.exists():
            shutil.rmtree(place)
        replace(fresh, place)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    if files or command:
        keep_origin(studio, record["id"], {
            "folder": str(folder),
            "command": command,
            "files": files,
        })
    return record


def home_named_in(place: Path, record: dict) -> list:
    """The kept files that name this computer's home folder: they are kept as they are, so the person may want to know."""
    found = []
    for name, inside in record.get("kept", {}).items():
        words = (place / inside).read_bytes()
        if any(home.encode() in words for home in HOME_PATHS):
            found.append(name)
    return found


def forget(file: Path) -> None:
    """For a media file that is gone."""
    shutil.rmtree(place_of(file), ignore_errors=True)


def follow(before: Path, after: Path) -> None:
    """A file was moved or renamed, and its record goes with it."""
    old, new = place_of(before), place_of(after)
    if old.is_dir():
        new.parent.mkdir(parents=True, exist_ok=True)
        if new.exists():
            shutil.rmtree(new)
        old.rename(new)


def carry(studio: Studio, before: Path, after: Path) -> None:
    """A copy of a file gets a copy of its record, unless it has one that says more. An export of narro's own says which film it is."""
    record, there = read(place_of(before)), read(place_of(after))
    if there and (there["kind"] not in UNTRACED or not record):
        return
    if record:
        place = place_of(after)
        shutil.copytree(place_of(before), place, dirs_exist_ok=True)
        write_json(place / "record.json", record | {"file": after.name})
        return
    if not before.resolve().is_relative_to(studio.root.resolve()):
        return
    parts = before.resolve().relative_to(studio.root.resolve()).parts
    if len(parts) == 3 and parts[1] == "exports":
        app = {
            "name": "narro",
            "item": f"{parts[0]}, {parts[2]}",
        }
        keep(studio, place_of(after), "app", after, app=app)
    else:
        keep(studio, place_of(after), "file", after, taken="/".join(parts))


def pack(script: Path, target: Path, film: dict, names: list) -> None:
    """The records of what a version shows and plays, so that it still says what made its own pictures when the film has others."""
    wanted = [script / ROOM / "music"]
    for name in names:
        wanted.append(place_of(script / name))
    for layer in film["layers"]:
        wanted.append(place_of_layer(script, layer["id"]))
    for place in wanted:
        if place.is_dir():
            shutil.copytree(place, target / place.relative_to(script), dirs_exist_ok=True)


def beside(file: Path) -> dict:
    """What folio's trace file beside a figure says made it (folio, spec/hooks/provenance.md)."""
    path = file.with_name(f"{file.name}.trace.json")
    try:
        found = json.loads(path.read_text())
        folder = Path(found.get("cwd") or file.parent)
        source = found.get("source") or {}
        inputs = []
        for each in source.get("inputs", []):
            inputs.append((each["path"], each["sha256"]))
        script = source.get("script")
        said = found.get("origin") or {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}
    facts = {
        "app": {
            "name": "folio",
            "item": file.name,
        },
        "data": [],
        "told": [],
    }
    if isinstance(said.get("source"), dict) and not script:
        facts["source"] = said["source"]
    if script and (folder / script).is_file():
        facts["script"] = folder / script
        facts["command"] = source.get("command")
    elif script:
        facts["source"] = {"script": PureWindowsPath(script).name}
    for name, digest in inputs:
        if (folder / name).is_file() and digest_of(folder / name) == digest:
            facts["data"].append(folder / name)
        else:
            facts["told"].append({
                "file": PureWindowsPath(name).name,
                "sha256": digest,
            })
    return facts


def moved_on(origin: dict, digest: str) -> bool:
    """Whether the file on this computer is another than the one recorded. One of the same size and time is not read again."""
    path = Path(origin["path"])
    try:
        facts = path.stat()
        if facts.st_size == origin["bytes"] and facts.st_mtime_ns == origin["time"]:
            return False
        return facts.st_size != origin["bytes"] or digest_of(path) != digest
    except OSError:
        return False


def changes(studio: Studio, place: Path, record: dict, file: Path | None, layer: dict | None, known: dict) -> list:
    """What is not as it was recorded, each with the words for it."""
    found = []

    def tell(name, says):
        found.append({
            "file": name,
            "says": says,
        })

    if file and not file.exists():
        tell(file.name, "is missing from the film")
    elif file and (file.stat().st_size != record.get("bytes") or digest_of(file) != record["sha256"]):
        tell(file.name, "is not the file that was recorded")
    elif layer and digest_of_layer(layer) != record["sha256"]:
        tell(layer["id"], "says or draws something else than when it was recorded")
    source = record.get("source", {})
    digests = {}
    if "sha256" in source:
        digests[source["script"]] = source["sha256"]
    for each in source.get("inputs", []):
        digests[each["file"]] = each["sha256"]
    files = known.get(record["id"], {}).get("files", {})
    for name, digest in digests.items():
        inside = record.get("kept", {}).get(name)
        if inside and not (place / inside).is_file():
            tell(name, "is missing from the film's folder")
        elif inside and digest_of(place / inside) != digest:
            tell(name, "was changed in the film's folder")
        if name in files and moved_on(files[name], digest):
            tell(name, "has changed since")
    return found


def again(record: dict, place: Path, slug: str, layer_id, known: dict):
    """The line that makes it again: as it was run on this computer while its script is still here, else from the copies in the film. None when no command is recorded."""
    if not record.get("command"):
        return None
    origin = known.get(record["id"], {})
    files = origin.get("files", {})
    here = bool(origin.get("command")) and Path(origin["folder"]).is_dir()
    for each in files.values():
        here = here and Path(each["path"]).exists()
    command = origin["command"] if here else record["command"]
    if not here and record["kind"] == "steps" and layer_id and "--into" not in command:
        command += f" --into {layer_id}"
    folder = Path(origin["folder"]) if here else place
    return f"cd {quoted(folder.as_posix())} && {command.replace('{video}', slug)}"


def script_of(studio: Studio, slug: str, number=None) -> Path:
    return studio.version_folder(slug, number) / "script" if number else studio.folder(slug) / "script"


def film_of(studio: Studio, slug: str, number=None):
    """The film, or that of a version, which was checked when it was rendered; None for a page of its own."""
    if not number:
        return studio.film(slug)
    path = script_of(studio, slug, number) / "film.json"
    return json.loads(path.read_text()) if path.exists() else None


def shown_by(layer: dict) -> list:
    """The media a layer shows or plays, without its faces."""
    from .render import named_media
    names = []
    for name in sorted(named_media({"layers": [layer]})):
        if not name.lower().endswith(FONTS):
            names.append(name)
    return names


def entries(studio: Studio, slug: str, number=None) -> list:
    """Every layer that shows a file or has a record of its own, the music's file, and the files with a record that nothing shows, in the order of the film."""
    script = script_of(studio, slug, number)
    film = film_of(studio, slug, number)
    known = origins(studio)
    found, shown = [], set()

    def tell(name, layer=None, kind=None):
        place = place_of_layer(script, layer["id"]) if name is None else place_of(script / name)
        record = read(place)
        found.append({
            "video": slug,
            "version": number or 0,
            "layer": layer["id"] if layer else None,
            "type": layer["type"] if layer else kind,
            "start": layer["start"] if layer else None,
            "end": layer["end"] if layer else None,
            "hidden": bool(layer and layer.get("hidden")),
            "file": name,
            "traced": bool(record) and record["kind"] not in UNTRACED,
            "changed": changes(studio, place, record, script / name if name else None, None if name else layer, known) if record else [],
            "again": again(record, place, slug, layer["id"] if layer else None, known) if record else None,
            "folder": str(place) if record else None,
            "record": record,
        })

    for layer in sorted(film["layers"], key=lambda each: each["start"]) if film else []:
        if read(place_of_layer(script, layer["id"])):
            tell(None, layer)
        for name in shown_by(layer):
            shown.add(name)
            tell(name, layer)
    try:
        music = json.loads((script / "music.json").read_text()).get("file")
    except (OSError, ValueError, AttributeError):
        music = None
    if music:
        shown.add(music)
        tell(music, None, "music")
    for path in sorted((script / ROOM).glob("m*/*/record.json")):
        name = path.parent.relative_to(script / ROOM).as_posix()
        if name not in shown and (script / name).is_file():
            tell(name, None, "not shown")
    return found


def records_of(studio: Studio, slug: str, number, layer_id: str) -> list:
    """The records behind one layer, without a look at whether anything changed: what a comment on it takes along."""
    script = script_of(studio, slug, number)
    found = []
    film = film_of(studio, slug, number)
    for layer in film["layers"] if film else []:
        if layer["id"] == layer_id:
            places = [place_of_layer(script, layer_id)]
            for name in shown_by(layer):
                places.append(place_of(script / name))
            for place in places:
                record = read(place)
                if record:
                    found.append(record)
    return found


def day(record: dict) -> str:
    return datetime.fromisoformat(record["at"]).astimezone().strftime("%Y-%m-%d %H:%M")


def size_of(count: int) -> str:
    for unit in ("B", "KB", "MB"):
        if count < 1000:
            return f"{count:.0f} {unit}"
        count /= 1000
    return f"{count:.1f} GB"


def made_by(record: dict, digests: bool = True) -> str:
    """One line on what made it."""
    kind, source = record["kind"], record.get("source", {})
    outside = record.get("outside", {})

    def named(name, digest):
        said = []
        if digests and digest:
            said.append(digest[:12])
        if name in outside:
            said.append(f"{size_of(outside[name])}, not in the film")
        return f"{name} ({', '.join(said)})" if said else name

    app, given = record.get("app") or {}, []
    if app:
        given.append(f"from {app['name']}{', ' + app['item'] if app.get('item') else ''}")
    if source.get("script"):
        given.append(f"{'recorded by the steps in' if kind == 'steps' else 'made by'} {named(source['script'], source.get('sha256'))}")
    if record.get("address"):
        given.append(f"fetched from {record['address']}")
    inputs = []
    for each in source.get("inputs", []):
        inputs.append(named(each["file"], each.get("sha256")))
    if inputs:
        given.append(f"from the data {', '.join(inputs)}")
    if record.get("opens"):
        given.append(f"on {', '.join(record['opens'])}")
    if kind == "pictures":
        given.append(f"joined from {record['pictures']}; nothing says what drew them")
    if kind == "voice":
        given.append(f"spoken by {record['voice']}: \"{record['words']}\"" if "voice" in record else "spoken by a computer's voice")
    if kind == "recording":
        given.append("recorded from the screen by the person")
    if kind == "given":
        given.append(f"given by the person{', as ' + record['name'] if record.get('name') else ''}")
    if kind == "file":
        given.append(f"taken from {record['taken']}; nothing says what made it" if record.get("taken") else "nothing says what made it")
    return ", ".join([*given, day(record)] if "at" in record else given)


def boxes(path: Path) -> list:
    """The boxes an MP4 is made of, from its first byte to its last: (what it is, where it begins, its size). Empty for a file that is not one, or whose boxes do not add up."""
    found, at, whole = [], 0, path.stat().st_size
    with open(path, "rb") as file:
        while at < whole:
            file.seek(at)
            head = file.read(16)
            size, name = int.from_bytes(head[:4], "big"), head[4:8]
            if size == 1:
                size = int.from_bytes(head[8:16], "big")
            if size < 8 or at + size > whole or not found and name != b"ftyp":
                return []
            found.append((name, at, size))
            at += size
    return found


def seal(video: Path, found: list) -> bool:
    """Writes into an exported MP4 what its pictures were made from: names and sha256 alone, since the film may be posted for anyone. It is one more box at the end, of the kind that ISO 14496-12 keeps for a program's own use and tells players to pass over, so no byte of the picture or the sound changes."""
    shown = []
    for entry in found:
        record = entry["record"]
        if entry["hidden"] or entry["type"] == "not shown":
            continue
        told = {}
        for name in ("layer", "type", "start", "end", "file"):
            if entry[name] is not None:
                told[name] = entry[name]
        if record and entry["traced"]:
            told |= {
                "kind": record["kind"],
                "sha256": record["sha256"],
            }
            for name in ("source", "app", "address"):
                if record.get(name):
                    told[name] = record[name]
        else:
            told["untraced"] = True
        shown.append(told)
    if not any(entry["record"] for entry in found) or not boxes(video):
        return False
    body = json.dumps({
        "trace": 1,
        "from": "narro",
        "shown": shown,
    }, separators=(",", ":")).encode()
    with open(video, "ab") as file:
        file.write((24 + len(body)).to_bytes(4, "big") + b"uuid" + SEAL.bytes + body)
    return True


def sealed(video: Path):
    """What an exported MP4 says its pictures were made from; None when it says nothing."""
    for name, at, size in boxes(video):
        if name == b"uuid" and 24 <= size <= LARGEST_KEPT:
            with open(video, "rb") as file:
                file.seek(at + 8)
                body = file.read(size - 8)
            if body[:16] == SEAL.bytes:
                try:
                    return json.loads(body[16:])
                except ValueError:
                    return None
    return None


def tell_sealed(entry: dict) -> list:
    when = f", {entry['start']:.2f} to {entry['end']:.2f} s" if "start" in entry else ""
    shows = f", {entry['file']}" if "file" in entry and "layer" in entry else ""
    lines = [f"{entry.get('layer') or entry.get('file')} ({entry['type']}){when}{shows}"]
    lines.append("  untraced: nothing says what made it" if entry.get("untraced") else f"  {made_by(entry)}")
    return lines


def tell(entry: dict, indent: str = "") -> list:
    """The lines on one layer or file."""
    name = entry["layer"] or entry["file"]
    when = f", {entry['start']:.2f} to {entry['end']:.2f} s" if entry["start"] is not None else ""
    shows = f", {entry['file']}" if entry["file"] and entry["layer"] else ""
    lines = [f"{indent}{name} ({entry['type']}){when}{shows}{', hidden' if entry['hidden'] else ''}"]
    record = entry["record"]
    if not record:
        lines.append(f"{indent}  untraced: nothing says what made it")
        return lines
    if record.get("title"):
        lines.append(f"{indent}  {record['title']}")
    lines.append(f"{indent}  {'' if entry['traced'] else 'untraced: '}{made_by(record)}")
    for each in entry["changed"]:
        lines.append(f"{indent}  CHANGED: {each['file']} {each['says']}")
    if record.get("kept"):
        lines.append(f"{indent}  kept in {entry['folder']}: {', '.join(record['kept'].values())}")
    if entry["again"]:
        lines.append(f"{indent}  again: {entry['again']}")
    return lines


def notes(slug: str, found: list) -> list:
    """What `narro check` says of it: notes, never a mistake."""
    untraced, lines = [], []
    for entry in found:
        if not entry["traced"] and entry["type"] in {"image", "video", "screen", "html"} and entry["file"] not in untraced:
            untraced.append(entry["file"])
        for each in entry["changed"]:
            line = f"note: {entry['layer'] or entry['file']}: {each['file']} {each['says']}"
            if line not in lines:
                lines.append(line)
    if untraced:
        lines.append(f"note: nothing says what made {', '.join(untraced)}. `narro add {slug} FILE --script S --data D --command C` keeps it with the film.")
    return lines
