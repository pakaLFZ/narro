"""A version's comments as files a person can take elsewhere: a table for a spreadsheet, and markers for DaVinci Resolve and for Premiere Pro."""
import csv
import re
from pathlib import Path
from xml.etree import ElementTree

from .render import exports_folder
from .store import Refused, Studio

COLUMNS = ["Number", "Status", "From", "To", "First frame", "End frame", "Scene", "By", "Comment", "Answers", "Place", "Layer", "Files", "Written"]
RESOLVE_COLOURS = {
    "open": "ResolveColorBlue",
    "fixed": "ResolveColorCyan",
    "done": "ResolveColorGreen",
}
RESOLVE_STARTS_AT = 3600
READ_AS_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def timecode(frame: int, fps: float, begin: int = 0) -> str:
    rate = round(fps)
    seconds, frames = divmod(frame + begin * rate, rate)
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}:{frames:02d}"


def one_line(text: str) -> str:
    return " ".join(re.sub(r"[\x00-\x1f]", " ", text).split())


def said_by(entries: list) -> str:
    lines = []
    for entry in entries:
        lines.append(f"{entry['by']}: {one_line(entry['text']) or ('a file' if entry.get('files') else 'a mark, without words')}")
    return "\n".join(lines)


def whole_talk(note: dict) -> str:
    return said_by([note, *note["replies"]])


def cell(value) -> str:
    """Text a spreadsheet would run as a formula gets an apostrophe in front, so it is shown as written."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(READ_AS_FORMULA) else text


def write_table(path: Path, notes: list, version: dict) -> None:
    # Excel reads UTF-8 only when the file says so at its start.
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        table = csv.writer(file)
        table.writerow(COLUMNS)
        for number, note in enumerate(notes, 1):
            begin, end, scene = "", "", ""
            if note["frame"] is not None:
                begin = f"page {int(note['frame'] / version['fps']) + 1}" if version.get("pages") else timecode(note["frame"], version["fps"])
                end = timecode(note["end"], version["fps"]) if note["end"] else ""
                for each in version["scenes"]:
                    if each["start"] <= note["frame"] / version["fps"] < each["start"] + each["duration"]:
                        scene = each["name"]
            files = []
            for file_of_note in note.get("files", []):
                files.append(file_of_note["name"])
            row = [number, note["status"], begin, end, note["frame"], note["end"], scene, note["by"], note["text"]]
            row += [said_by(note["replies"]), note.get("place"), note.get("layer"), ", ".join(files), note["created"]]
            cells = []
            for value in row:
                cells.append(cell(value))
            table.writerow(cells)


def write_resolve(path: Path, notes: list, version: dict, title: str) -> None:
    """The marker list DaVinci Resolve reads: an event of one frame for each comment, and under it the marker's colour, words and length in frames."""
    lines = [f"TITLE: {one_line(title)}", "FCM: NON-DROP FRAME", ""]
    for number, note in enumerate(notes, 1):
        first = note["frame"] or 0
        begin = timecode(first, version["fps"], RESOLVE_STARTS_AT)
        end = timecode(first + 1, version["fps"], RESOLVE_STARTS_AT)
        words = one_line(whole_talk(note)).replace("|", "/")
        if note["frame"] is None:
            words = f"Whole video, {words}"
        length = note["end"] - first if note["end"] else 1
        lines.append(f"{number:03d}  001      V     C        {begin} {end} {begin} {end}")
        lines.append(f" |C:{RESOLVE_COLOURS[note['status']]} |M:{words} |D:{length}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def add(parent, name: str, text=None):
    child = ElementTree.SubElement(parent, name)
    if text is not None:
        child.text = str(text)
    return child


def add_rate(parent, fps: float) -> None:
    rate = add(parent, "rate")
    add(rate, "timebase", round(fps))
    add(rate, "ntsc", "FALSE" if fps == round(fps) else "TRUE")


def write_sequence(path: Path, notes: list, version: dict, title: str) -> None:
    """An empty sequence of the version's size, rate and length with a marker for each comment, in the Final Cut Pro 7 XML that Premiere Pro and DaVinci Resolve import."""
    document = ElementTree.Element("xmeml", version="5")
    sequence = add(document, "sequence")
    add(sequence, "name", title)
    add(sequence, "duration", version["frames"])
    add_rate(sequence, version["fps"])
    start = add(sequence, "timecode")
    add_rate(start, version["fps"])
    add(start, "string", timecode(0, version["fps"]))
    add(start, "frame", 0)
    add(start, "displayformat", "NDF")
    video = add(add(sequence, "media"), "video")
    facts = add(add(video, "format"), "samplecharacteristics")
    add(facts, "width", version["width"])
    add(facts, "height", version["height"])
    add(video, "track")
    for number, note in enumerate(notes, 1):
        marker = add(sequence, "marker")
        add(marker, "name", f"{number}, {note['status']}" + (", whole video" if note["frame"] is None else ""))
        add(marker, "comment", whole_talk(note))
        add(marker, "in", note["frame"] or 0)
        add(marker, "out", note["end"] or -1)
    ElementTree.indent(document)
    path.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n{ElementTree.tostring(document, encoding="unicode")}\n', encoding="utf-8")


def export(settings: dict, studio: Studio, slug: str, number: int | None = None) -> dict:
    """The files, for one version; version 0 is the film as it is being worked on. A poster has no timeline, so it gets the table alone."""
    film = studio.film_or_none(slug)
    pages = bool(film) and film["kind"] == "poster"
    version = studio.version(slug, 0 if pages else number)
    if version["v"] == 0:
        version = version | {
            "width": film["width"],
            "height": film["height"],
            "pages": pages,
        }
    notes = []
    elsewhere = set()
    for note in studio.read_talk(slug)["notes"]:
        if note["v"] == version["v"]:
            notes.append(note)
        else:
            elsewhere.add(str(note["v"]))
    if not notes:
        said = f" There are some on version {', '.join(sorted(elsewhere, key=int))}." if elsewhere else ""
        raise Refused(f"Version {version['v']} has no comments.{said}")
    notes.sort(key=lambda note: (note["frame"] is not None, note["frame"] or 0, note["created"]))
    name = f"{slug}-v{version['v']}-comments"
    title = f"{studio.state(slug)['title']}, version {version['v']}"
    folder = exports_folder(settings, studio, slug)
    files = [folder / f"{name}.csv"]
    write_table(files[0], notes, version)
    if not pages:
        files += [folder / f"{name}.edl", folder / f"{name}.xml"]
        write_resolve(files[1], notes, version, title)
        write_sequence(files[2], notes, version, title)
    paths = []
    for path in files:
        paths.append(str(path))
    return {
        "v": version["v"],
        "comments": len(notes),
        "files": paths,
    }
