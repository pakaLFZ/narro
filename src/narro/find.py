"""One question over a film, or over all of them: where a number, a word, a script or a data file is, which layer shows it and when. And what an agent that joins a film has to know."""
import csv
import html
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import film as films
from . import trace
from .store import SLUG, Refused, Studio

NUMBER = re.compile(r"(?<![A-Za-z\d._])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\d])")
ASKED_NUMBER = re.compile(r"[-+]?(\d{1,3}(,\d{3})+|\d+|(?=\.\d))(\.\d+)?([eE][-+]?\d+)?%?")
TABLES = {".csv": ",", ".tsv": "\t"}
LONGEST_LINE = 160
MOST_IN_A_FILE = 5
MOST_ANSWERED = 12


def value_of(text: str) -> Decimal:
    return Decimal(text.replace(",", "").rstrip("%"))


def numbers_in(text: str, table: bool = False) -> list:
    """The numbers of a text, not those inside a name such as C2H6. In a table a comma parts two cells."""
    found = []
    for piece in text.replace("\u2212", "-").split(",") if table else [text.replace("\u2212", "-")]:
        for match in NUMBER.finditer(piece):
            if any(letter.isdigit() for letter in match[0]):
                found.append((match, value_of(match[0])))
    return found


class Question:
    def __init__(self, words: list):
        self.words, self.numbers = [], []
        for word in " ".join(words).replace("\u2212", "-").split():
            if ASKED_NUMBER.fullmatch(word):
                self.numbers.append((word, value_of(word)))
            else:
                self.words.append(word.casefold())
        if not self.words and not self.numbers:
            raise Refused("Say what to look for: a number, a file's name, words.")

    def number_met(self, asked: str, wanted: Decimal, values: list):
        """0 when it is there, 1 when a number there rounds to it, None otherwise. Without a sign it is met by either."""
        places = -wanted.as_tuple().exponent
        met = None
        for _, value in values:
            value = value if asked[0] in "+-" else abs(value)
            if value == wanted:
                return 0
            if places > 0 and "e" not in asked.lower() and abs(value) < Decimal(10) ** 15 and value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP) == wanted:
                met = 1
        return met

    def met(self, text: str, around: str = "", table: bool = False):
        """How well a text answers: 0, or 1 when only by rounding; None when not. What stands around it, a file's name or a table's head, may hold some of the words, not all."""
        low, wide = text.casefold(), around.casefold()
        here = False
        for word in self.words:
            if word in low:
                here = True
            elif word not in wide:
                return None
        worst = 0
        values = numbers_in(text, table) if self.numbers else []
        for asked, wanted in self.numbers:
            met = self.number_met(asked, wanted, values)
            if met is None:
                return None
            here, worst = True, max(worst, met)
        return worst if here else None

    def cut(self, line: str) -> str:
        """The part of a long line where the answer is."""
        line = " ".join(line.split())
        if len(line) <= LONGEST_LINE:
            return line
        at = -1
        for word in self.words:
            at = max(at, line.casefold().find(word))
        for asked, wanted in self.numbers:
            for match, value in numbers_in(line):
                if at < 0 and self.number_met(asked, wanted, [(match, value)]) is not None:
                    at = match.start()
        first = max(0, min(at - LONGEST_LINE // 2, len(line) - LONGEST_LINE))
        return f"{'…' if first else ''}{line[first:first + LONGEST_LINE]}{'…' if first + LONGEST_LINE < len(line) else ''}"


def text_of(path: Path):
    """What is written in a file; None for one that is not text."""
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    return None if "\0" in text else text


def table_of(path: Path, text: str) -> tuple:
    """The rows of a table with the number of the line each begins on, and its head when the first row has no number in it."""
    rows, began = [], 1
    reader = csv.reader(text.splitlines(keepends=True), delimiter=TABLES[path.suffix.lower()])
    try:
        for row in reader:
            if row:
                rows.append((began, row))
            began = reader.line_num + 1
    except csv.Error:
        return [], []
    head = rows[0][1] if rows and not numbers_in(",".join(rows[0][1]), True) else []
    return head, rows[1:] if head else rows


def lines_met(question: Question, path: Path, name: str) -> list:
    """The lines of a kept file that answer, best first, a table's rows with the name of each column."""
    text = text_of(path)
    if text is None:
        return []
    found = []
    if path.suffix.lower() in TABLES:
        head, rows = table_of(path, text)
        for number, row in rows:
            met = question.met(",".join(row), f"{name} {' '.join(head)}", True)
            if met is None:
                continue
            cells = []
            for index, value in enumerate(row):
                cells.append(f"{head[index].strip()}={value.strip()}" if index < len(head) else value.strip())
            found.append((met, number, question.cut(", ".join(cells))))
    else:
        for number, line in enumerate(text.splitlines(), 1):
            met = question.met(line, name)
            if met is not None:
                found.append((met, number, question.cut(line)))
    found.sort()
    return found


def words_of(layer: dict) -> list:
    """What a layer says, piece by piece, with the seconds of the film each is there."""
    start, end = layer["start"], layer["end"]
    if layer["type"] == "text":
        return [(layer["text"], start, end)]
    if layer["type"] == "captions":
        said = []
        for line in layer["lines"]:
            said.append((line["text"], start + line["start"], start + line["end"]))
        return said
    if layer["type"] == "html":
        said = [(html.unescape(re.sub(r"<[^>]*>", " ", layer["html"])), start, end)]
        for line in f"{layer['css']}\n{layer['motion']}".splitlines():
            said.append((line, start, end))
        return said
    return []


def names_of(record: dict) -> list:
    """What a record names: (what it is, its name)."""
    source, app = record.get("source", {}), record.get("app") or {}
    named = [("title", record.get("title")), ("script", source.get("script")), ("app", " ".join(filter(None, (app.get("name"), app.get("item"))))), ("address", record.get("address")), ("words", record.get("words")), ("file", record.get("name"))]
    for each in source.get("inputs", []):
        named.append(("data", each["file"]))
    for each in record.get("opens", []):
        named.append(("page", each))
    told = []
    for kind, name in named:
        if name:
            told.append((kind, name))
    return told


def look_in(studio: Studio, slug: str, question: Question) -> list:
    found = []
    film = studio.film_or_none(slug)

    def answer(rank, kind, where, text, layers=(), start=None, end=None):
        shown = []
        for layer in layers:
            shown.append({
                "id": layer["id"],
                "type": layer["type"],
                "start": layer["start"],
                "end": layer["end"],
            })
        if shown and start is None:
            start, end = shown[0]["start"], shown[0]["end"]
        found.append({
            "video": slug,
            "kind": kind,
            "where": where,
            "text": text,
            "rounded": rank % 2 == 1,
            "start": start,
            "end": end,
            "layers": shown,
            "rank": rank,
        })

    by_file, places = {}, {}
    script = studio.folder(slug) / "script"
    for layer in film["layers"] if film else []:
        told = False
        for text, start, end in words_of(layer):
            met = question.met(text, f"{layer['id']} {layer['name']}")
            if met is not None:
                told = True
                answer(met, "layer", layer["id"], question.cut(text), [layer], start, end)
        for name in trace.shown_by(layer):
            by_file.setdefault(name, []).append(layer)
            places[name] = trace.place_of(script / name)
        if not told and not question.numbers and question.met(f"{layer['id']} {layer['name']}") is not None:
            answer(0, "layer", layer["id"], layer["name"], [layer])
        if trace.read(trace.place_of_layer(script, layer["id"])):
            by_file[f"layer {layer['id']}"] = [layer]
            places[f"layer {layer['id']}"] = trace.place_of_layer(script, layer["id"])
    for path in (script / trace.ROOM).glob("m*/*/record.json"):
        name = path.parent.relative_to(script / trace.ROOM).as_posix()
        places.setdefault(name, path.parent)
    for name, place in places.items():
        layers, record = by_file.get(name, []), trace.read(place)
        if not name.startswith("layer ") and question.met(name) is not None:
            answer(0, "file", name, name, layers)
        if not record:
            continue
        for kind, told in names_of(record):
            met = question.met(told, record.get("title", ""))
            if met is not None:
                answer(met, kind, name, told, layers)
        source = record.get("source", {}).get("script")
        for kept, inside in record.get("kept", {}).items():
            lines = lines_met(question, place / inside, f"{kept} {record.get('title', '')}")
            for met, number, text in lines[:MOST_IN_A_FILE]:
                answer((4 if kept == source else 2) + met, "script" if kept == source else "data", f"{name} < {kept}:{number}", text, layers)
            if len(lines) > MOST_IN_A_FILE:
                found[-1]["more"] = len(lines) - MOST_IN_A_FILE
    for scene in films.scenes_of(film) if film else []:
        if question.met(scene["name"]) is not None:
            answer(0, "scene", scene["name"], scene["name"], (), scene["start"], scene["start"] + scene["duration"])
    for note in studio.read_talk(slug)["notes"]:
        for said in [note, *note["replies"]]:
            met = question.met(said["text"])
            if met is not None:
                answer(6 + met, "comment", note["id"][:8], f"{said['by']}: {question.cut(said['text'])}")
    return found


def look(studio: Studio, words: list, slug=None) -> list:
    """Every answer, best first: names and what the picture says, then the data, the scripts and the comments; in each, what is there before what only rounds to it."""
    question = Question(words)
    names = [slug] if slug else []
    if not slug:
        for path in sorted(studio.root.glob("*/video.json")):
            if SLUG.match(path.parent.name):
                names.append(path.parent.name)
    found = []
    for name in names:
        studio.folder(name)
        found += look_in(studio, name, question)
    found.sort(key=lambda each: (each["rank"], each["video"], each["start"] if each["start"] is not None else 1e9))
    for each in found:
        each.pop("rank")
    return found


def tell(hit: dict) -> str:
    when = f"{hit['start']:.2f} to {hit['end']:.2f} s" if hit["start"] is not None else "not shown" if hit["kind"] != "comment" else "comment"
    shown = ", ".join(f"{layer['id']} ({layer['type']})" for layer in hit["layers"])
    said = f": {hit['text']}" if hit["text"] != hit["where"] else ""
    more = f"  (and {hit['more']} more lines there)" if hit.get("more") else ""
    return f"{hit['video']}  {when}  {shown + '  ' if shown else ''}{hit['kind']} {hit['where']}{said}{'  (rounds to it)' if hit['rounded'] else ''}{more}"


def peek(path: Path, name: str) -> str:
    """A data file in a few words: a table's columns and how many rows."""
    text = text_of(path) if path.suffix.lower() in TABLES else None
    if text is None:
        return name
    head, rows = table_of(path, text)
    return f"{name} ({', '.join(cell.strip() for cell in head[:8]) + '; ' if head else ''}{len(rows)} rows)"


def tell_film(studio: Studio, slug: str) -> str:
    """The film for an agent that joins it: its scenes, what is shown when, the data behind it, its versions, and what was asked before."""
    facts = json.loads((studio.folder(slug) / "video.json").read_text())
    versions, film = studio.versions(slug), studio.film(slug)
    lines = [f"{facts['title']} ({slug}{', in the folder ' + facts['folder'] if facts.get('folder') else ''})"]
    if film:
        length = f"{film['duration']:g} pages" if film["kind"] == "poster" else f"{film['duration']:g} s, {film['fps']} fps"
        lines[0] += f": {film['kind']}, {film['width']}x{film['height']}, {length}"
        behind = {}
        found = trace.entries(studio, slug)
        for entry in found:
            behind.setdefault(entry["layer"], []).append(entry)
        for index, scene in enumerate(films.scenes_of(film)):
            until = scene["start"] + scene["duration"]
            lines.append(f"\n{scene['start']:6.2f} s  {scene['name']}, {scene['duration']:g} s")
            for layer in sorted(film["layers"], key=lambda each: each["start"]):
                if not (scene["start"] <= layer["start"] < until or index == 0 and layer["start"] < scene["start"]):
                    continue
                said = " / ".join(" ".join(text.split()) for text, _, _ in (words_of(layer)[:1] if layer["type"] == "html" else words_of(layer)))
                lines.append(f"  {layer['start']:6.2f} to {layer['end']:.2f}  {layer['type']} {layer['id']}{'  hidden' if layer.get('hidden') else ''}{'  locked' if layer.get('locked') else ''}{': ' + (said if len(said) <= LONGEST_LINE else said[:LONGEST_LINE] + '…') if said.strip() else ''}")
                for entry in behind.pop(layer["id"], []):
                    lines += tell_behind(entry)
        for entries in behind.values():
            for entry in entries:
                if entry["type"] != "not shown":
                    lines.append(f"  {entry['layer'] or entry['type']}")
                    lines += tell_behind(entry)
        if any(entry["record"] for entry in found):
            lines.append(f"\n`narro trace {slug} LAYER` gives a script and its data; `narro find WORDS --in {slug}` finds a number in them.")
    else:
        lines.append("A page of its own, script/index.html, so it has no layers.")
    if versions:
        lines.append("\nVersions:")
        for version in versions[-MOST_ANSWERED:]:
            lines.append(f"  {version['v']}, {version['created'][:10]}: {version['summary']}")
    answered = []
    for note in studio.read_talk(slug)["notes"]:
        if note["status"] != "open":
            answered.append(f"  [{note['id'][:8]}] {note['status']}{', on ' + note['layer'] if note.get('layer') else ''}: {short(note['text'])}{' -> ' + short(note['replies'][-1]['text']) if note['replies'] else ''}")
    if answered:
        left = len(answered) - MOST_ANSWERED
        lines.append(f"\nAsked before{f', the last {MOST_ANSWERED}; `narro notes {slug} --all` has {left} more' if left > 0 else ''}:")
        lines += answered[-MOST_ANSWERED:]
    return "\n".join(lines)


def short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= LONGEST_LINE else f"{text[:LONGEST_LINE]}…"


def tell_behind(entry: dict) -> list:
    record = entry["record"]
    if not record:
        return [f"           {entry['file']}, untraced"]
    said = record.get("title", "")
    lines = [f"           {entry['file'] + ', ' if entry['file'] else ''}{said + ', ' if said else ''}{trace.made_by(record, False)}"]
    script = record.get("source", {}).get("script")
    for name, inside in record.get("kept", {}).items():
        if name != script:
            lines.append(f"             data: {peek(Path(entry['folder']) / inside, name)}")
    for each in entry["changed"]:
        lines.append(f"             CHANGED: {each['file']} {each['says']}")
    return lines
