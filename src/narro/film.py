"""film.json: a video as layers with keyframes, or a poster, which is the same layers holding still, each second of it a page. The agent writes the file, the person changes it in the editor, and web/stage.js draws it, in the editor and in the render alike."""
import copy
import html
import json
import math
import re
from pathlib import Path

from .store import Refused

PLACES = json.loads((Path(__file__).parent / "places.json").read_text())
STAGE = Path(__file__).parent / "web" / "stage.js"
LAYER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
COLOR = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
MEDIA = re.compile(r"^media/[A-Za-z0-9][A-Za-z0-9._-]*$")
TYPES = {"text", "shape", "image", "video", "audio", "captions", "html", "screen", "cursor"}
MOVING = {
    "x": [-10000, 10000],
    "y": [-10000, 10000],
    "scale": [0, 50],
    "rotation": [-36000, 36000],
    "opacity": [0, 1],
    "blur": [0, 200],
}
EASES = ["linear", "in", "out", "inout", "back", "bounce", "elastic", "hold"]
ENTRANCES = ["fade", "rise", "drop", "left", "right", "pop", "zoom", "blur", "wipe", "words", "type"]
LOOPS = ["float", "pulse", "wiggle", "spin", "drift"]
FITS = ["cover", "contain"]
FRAMES = ["none", "window", "browser", "phone"]
POINTERS = ["arrow", "hand", "dot", "none"]
MOVING_PICTURES = (".mp4", ".mov", ".m4v", ".webm")
MAX_POINTS = 20000
ALIGNS = ["left", "center", "right"]
MAX_SECONDS = 600
MAX_LAYERS = 300
MAX_KEYS = 500
MAX_PAGES = 30
KINDS = ["video", "poster"]
RATES = [24, 25, 30, 50, 60]

# What each type takes beside the shared fields: name -> (kind, default, low, high).
STYLE = {
    "text": {
        "size": ("number", 96, 4, 2000),
        "weight": ("number", 700, 100, 900),
        "color": ("color", "#111111"),
        "align": ("choice", "center", ALIGNS),
        "width": ("number", 840, 1, 10000),
        "line": ("number", 1.12, 0.5, 4),
        "spacing": ("number", -0.02, -0.5, 2),
        "fill": ("color", None),
        "padding": ("number", 0, 0, 1000),
        "radius": ("number", 0, 0, 5000),
        "stroke": ("color", None),
        "stroke_width": ("number", 0, 0, 200),
        "shadow": ("number", 0, 0, 200),
        "shadow_strength": ("number", 0.45, 0, 1),
        "font": ("font", None),
    },
    "shape": {
        "form": ("choice", "rect", ["rect", "ellipse"]),
        "width": ("number", 400, 1, 10000),
        "height": ("number", 400, 1, 10000),
        "fill": ("color", "#111111"),
        "radius": ("number", 0, 0, 5000),
        "stroke": ("color", None),
        "stroke_width": ("number", 0, 0, 500),
        "shadow": ("number", 0, 0, 200),
        "shadow_strength": ("number", 0.35, 0, 1),
    },
    "image": {
        "width": ("number", 800, 1, 10000),
        "height": ("number", 800, 1, 10000),
        "fit": ("choice", "cover", FITS),
        "radius": ("number", 0, 0, 5000),
        "shadow": ("number", 0, 0, 200),
        "shadow_strength": ("number", 0.35, 0, 1),
    },
    "audio": {},
    "html": {
        "width": ("number", 800, 1, 10000),
        "height": ("number", 800, 1, 10000),
    },
}
STYLE["video"] = STYLE["image"]
STYLE["screen"] = {
    "width": ("number", 900, 1, 10000),
    "height": ("number", 600, 1, 10000),
    "radius": ("number", 24, 0, 5000),
    "shadow": ("number", 60, 0, 200),
    "shadow_strength": ("number", 0.35, 0, 1),
    "frame": ("choice", "window", FRAMES),
    "fill": ("color", "#f3f3f2"),
    "pointer": ("choice", "arrow", POINTERS),
    "pointer_size": ("number", 1, 0.2, 8),
    "pointer_color": ("color", "#111111"),
    "click_color": ("color", "#0a84ff"),
}
STYLE["cursor"] = {
    "pointer": ("choice", "arrow", POINTERS),
    "size": ("number", 110, 4, 2000),
    "color": ("color", "#111111"),
    "click_color": ("color", "#0a84ff"),
}
STYLE["captions"] = STYLE["text"] | {
    "highlight": ("color", "#ffd60a"),
}


def refuse(where: str, what: str):
    raise Refused(f"film.json: {where} {what}")


def number(value, where: str, low: float, high: float):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        refuse(where, f"is a number from {low:g} to {high:g}, not {value!r}.")
    return value


def choice(value, where: str, options):
    if value not in options:
        refuse(where, f"is one of {', '.join(sorted(options))}, not {value!r}.")
    return value


def check_style(style, kind: str, where: str) -> dict:
    if not isinstance(style, dict):
        refuse(where, "has a \"style\" object.")
    known = STYLE[kind]
    for name in style:
        if name not in known:
            refuse(where, f"has no style \"{name}\"; {kind} takes {', '.join(known) or 'none'}.")
    checked = {}
    for name, value in style.items():
        rule = known[name]
        here = f"{where}'s {name}"
        if value is None:
            continue
        if rule[0] == "number":
            checked[name] = number(value, here, rule[2], rule[3])
        elif rule[0] == "choice":
            checked[name] = choice(value, here, rule[2])
        elif rule[0] == "color":
            if not isinstance(value, str) or not COLOR.match(value):
                refuse(here, f"is a colour such as #ff5a7a, not {value!r}.")
            checked[name] = value
        else:
            if not isinstance(value, str) or not re.fullmatch(r"[\w .-]{1,60}|media/[\w.-]{1,80}", value):
                refuse(here, "is a font's name, or a font file such as media/title.woff2.")
            checked[name] = value
    return checked


def check_keys(keys, where: str) -> dict:
    if not isinstance(keys, dict):
        refuse(where, "has \"keys\" as an object: {\"x\": [{\"t\": 0, \"v\": 100}]}.")
    checked = {}
    for name, marks in keys.items():
        choice(name, f"a keyed property of {where}", MOVING)
        if not isinstance(marks, list) or len(marks) > MAX_KEYS:
            refuse(where, f"has at most {MAX_KEYS} keyframes on {name}, as a list.")
        kept = {}
        for mark in marks:
            if not isinstance(mark, dict):
                refuse(where, f"has keyframes on {name} such as {{\"t\": 0.5, \"v\": 100, \"ease\": \"out\"}}.")
            here = f"a keyframe of {where}'s {name}"
            t = round(number(mark.get("t"), f"{here}: t", -MAX_SECONDS, MAX_SECONDS), 4)
            key = {
                "t": t,
                "v": number(mark.get("v"), f"{here}: v", *MOVING[name]),
            }
            if mark.get("ease", "inout") != "inout":
                key["ease"] = choice(mark["ease"], f"{here}: ease", EASES)
            kept[t] = key
        if kept:
            checked[name] = [kept[t] for t in sorted(kept)]
    return checked


def check_move(move, where: str, kinds: list) -> dict:
    if not isinstance(move, dict):
        refuse(where, f"is an object such as {{\"kind\": \"{kinds[0]}\", \"seconds\": 0.5}}.")
    checked = {
        "kind": choice(move.get("kind"), f"{where}: kind", kinds),
        "seconds": number(move.get("seconds", 0.5), f"{where}: seconds", 0.02, 60),
    }
    if "amount" in move:
        checked["amount"] = number(move["amount"], f"{where}: amount", 0, 5)
    return checked


def check_path(path, where: str) -> list:
    """The pointer's way over the picture: [seconds, x, y], x and y from 0 to 1. A fourth value of 1 makes it glide there from the point before, as a hand does."""
    if not isinstance(path, list) or len(path) > MAX_POINTS:
        refuse(where, f"has a \"path\" of at most {MAX_POINTS} points such as [0.5, 0.4, 0.6].")
    checked = []
    for point in path:
        if not isinstance(point, list) or len(point) not in {3, 4}:
            refuse(where, f"has a path of points such as [0.5, 0.4, 0.6], not {str(point)[:60]}.")
        t = number(point[0], f"{where}: a path point's time", 0, 36000)
        if checked and t <= checked[-1][0]:
            refuse(where, f"has path points in the order of their times; {t:g} s comes after {checked[-1][0]:g} s.")
        kept = [t, number(point[1], f"{where}: a path point's x", -2, 3), number(point[2], f"{where}: a path point's y", -2, 3)]
        if len(point) == 4 and point[3]:
            kept.append(1)
        checked.append(kept)
    return checked


def check_clicks(clicks, where: str, placed: bool) -> list:
    if not isinstance(clicks, list) or len(clicks) > MAX_KEYS:
        refuse(where, "has \"clicks\" as a list such as [{\"t\": 1.2, \"until\": 1.3}].")
    checked = []
    for click in clicks:
        if not isinstance(click, dict):
            refuse(where, "has a click that is not an object with \"t\".")
        t = number(click.get("t"), f"{where}: a click's t", 0, 36000)
        kept = {
            "t": t,
            "until": number(click.get("until", t + 0.1), f"{where}: a click's until", t, 36000),
        }
        if placed:
            for name in ("x", "y"):
                if name in click:
                    kept[name] = number(click[name], f"{where}: a click's {name}", -2, 3)
        checked.append(kept)
    checked.sort(key=lambda click: click["t"])
    return checked


def check_zooms(zooms, where: str) -> list:
    if not isinstance(zooms, list) or len(zooms) > MAX_KEYS:
        refuse(where, "has \"zooms\" as a list such as [{\"start\": 1, \"end\": 3, \"x\": 0.4, \"y\": 0.5, \"scale\": 1.8}].")
    checked = []
    for zoom in zooms:
        if not isinstance(zoom, dict):
            refuse(where, "has a zoom that is not an object.")
        start = number(zoom.get("start"), f"{where}: a zoom's start", 0, 36000)
        checked.append({
            "start": start,
            "end": number(zoom.get("end"), f"{where}: a zoom's end", start + 0.05, 36000),
            "x": number(zoom.get("x", 0.5), f"{where}: a zoom's x", 0, 1),
            "y": number(zoom.get("y", 0.5), f"{where}: a zoom's y", 0, 1),
            "scale": number(zoom.get("scale", 1.8), f"{where}: a zoom's scale", 1, 8),
        })
    checked.sort(key=lambda zoom: zoom["start"])
    for index in range(1, len(checked)):
        if checked[index]["start"] < checked[index - 1]["end"] - 1e-6:
            refuse(where, f"has two zooms at once, at {checked[index]['start']:g} s; end the first there.")
    return checked


def moving_picture(layer: dict) -> bool:
    return layer["type"] == "video" or (layer["type"] == "screen" and layer["src"].lower().endswith(MOVING_PICTURES))


def check_layer(layer, duration: float) -> dict:
    if not isinstance(layer, dict) or not isinstance(layer.get("id"), str) or not LAYER_ID.match(layer["id"]):
        refuse("a layer", f"has an \"id\" of lower-case letters, digits and hyphens: {str(layer)[:80]}")
    where = f"layer \"{layer['id']}\""
    kind = choice(layer.get("type"), f"{where}'s type", TYPES)
    start = number(layer.get("start", 0), f"{where}'s start", 0, MAX_SECONDS)
    end = number(layer.get("end", duration), f"{where}'s end", 0, MAX_SECONDS)
    if end <= start:
        refuse(where, f"ends at {end:g} s, not after its start at {start:g} s.")
    checked = {
        "id": layer["id"],
        "name": str(layer.get("name") or layer["id"])[:80],
        "type": kind,
        "start": round(start, 4),
        "end": round(end, 4),
    }
    for flag in ("hidden", "locked"):
        if layer.get(flag):
            checked[flag] = True
    known = {"id", "name", "type", "start", "end", "hidden", "locked"}
    if kind != "audio":
        known |= {"style", "keys", "in", "out", "loop", *MOVING}
        for name, (low, high) in MOVING.items():
            if name in layer:
                checked[name] = number(layer[name], f"{where}'s {name}", low, high)
        checked["style"] = check_style(layer.get("style", {}), kind, where)
        if layer.get("keys"):
            checked["keys"] = check_keys(layer["keys"], where)
        for side in ("in", "out"):
            if layer.get(side):
                checked[side] = check_move(layer[side], f"{where}'s \"{side}\"", ENTRANCES)
        if layer.get("loop"):
            checked["loop"] = check_move(layer["loop"], f"{where}'s \"loop\"", LOOPS)
    if kind == "text":
        known |= {"text"}
        if not isinstance(layer.get("text"), str) or len(layer["text"]) > 5000:
            refuse(where, "has a \"text\" of at most 5000 characters.")
        checked["text"] = layer["text"]
    if kind in {"image", "video", "audio", "screen"}:
        known |= {"src"}
        if not isinstance(layer.get("src"), str) or not MEDIA.match(layer["src"]):
            refuse(where, "has a \"src\" in the script's media folder, such as media/cat.jpg.")
        checked["src"] = layer["src"]
    if kind in {"video", "audio", "screen"}:
        known |= {"from", "volume", "fade", "speed"}
        checked["from"] = number(layer.get("from", 0), f"{where}'s from", 0, 36000)
        checked["volume"] = number(layer.get("volume", 1 if kind == "audio" else 0), f"{where}'s volume", 0, 4)
        checked["fade"] = number(layer.get("fade", 0), f"{where}'s fade", 0, 60)
        if number(layer.get("speed", 1), f"{where}'s speed", 0.5, 8) != 1:
            checked["speed"] = layer["speed"]
    if kind == "screen":
        known |= {"ratio", "address", "path", "clicks", "zooms"}
        checked["ratio"] = number(layer.get("ratio", 1.6), f"{where}'s ratio, the picture's width over its height,", 0.1, 10)
        if layer.get("address"):
            checked["address"] = str(layer["address"])[:200]
        checked["path"] = check_path(layer.get("path", []), where)
        checked["zooms"] = check_zooms(layer.get("zooms", []), where)
    if kind in {"screen", "cursor"}:
        known |= {"clicks"}
        checked["clicks"] = check_clicks(layer.get("clicks", []), where, kind == "screen")
    if kind == "audio":
        known |= {"voice"}
        if layer.get("voice"):
            checked["voice"] = True
    if kind == "captions":
        known |= {"lines"}
        if not isinstance(layer.get("lines"), list):
            refuse(where, "has \"lines\": [{\"start\": 0, \"end\": 1.5, \"text\": \"...\"}], timed from the layer's start.")
        checked["lines"] = []
        for line in layer["lines"]:
            if not isinstance(line, dict) or not isinstance(line.get("text"), str):
                refuse(where, "has a caption without start, end and text.")
            begins = number(line.get("start"), f"{where}: a caption's start", 0, MAX_SECONDS)
            checked["lines"].append({
                "start": begins,
                "end": number(line.get("end"), f"{where}: a caption's end", begins, MAX_SECONDS),
                "text": line["text"][:500],
            })
    if kind == "html":
        known |= {"html", "css", "motion"}
        for name in ("html", "css", "motion"):
            if name in layer and not isinstance(layer[name], str):
                refuse(where, f"has \"{name}\" as text.")
            checked[name] = layer.get(name, "")
    for name in layer:
        if name not in known:
            refuse(where, f"has no \"{name}\"; {kind} takes {', '.join(sorted(known))}.")
    return checked


def check(film) -> dict:
    """The film with every field valid, or a refusal that names the layer, the field and what it takes."""
    if not isinstance(film, dict):
        raise Refused("film.json holds one object.")
    kind = choice(film.get("kind", "video"), "kind", KINDS)
    fits = [name for name, size in PLACES["shapes"].items() if kind in size["kinds"]]
    shape = choice(film.get("shape", "vertical"), f"a {kind}'s shape", fits)
    duration = number(film.get("duration"), "duration", 0.5, MAX_SECONDS)
    if kind == "poster":
        duration = int(number(duration, "a poster's duration, its number of pages,", 1, MAX_PAGES))
    background = film.get("background", "#f6f6f5")
    if not isinstance(background, str) or not COLOR.match(background):
        refuse("background", "is a colour such as #f6f6f5.")
    if not isinstance(film.get("layers"), list) or len(film["layers"]) > MAX_LAYERS:
        refuse("layers", f"is a list of at most {MAX_LAYERS}, the first on top.")
    scenes = []
    if not isinstance(film.get("scenes", []), list):
        refuse("scenes", "is a list such as [{\"name\": \"Hook\", \"start\": 0}].")
    for scene in film.get("scenes", []):
        if not isinstance(scene, dict) or not str(scene.get("name", "")).strip():
            refuse("a scene", "has a name and a start: {\"name\": \"Hook\", \"start\": 0}.")
        scenes.append({
            "name": str(scene["name"]).strip()[:80],
            "start": number(scene.get("start"), f"scene \"{scene['name']}\"'s start", 0, MAX_SECONDS),
        })
    scenes.sort(key=lambda scene: scene["start"])
    layers = []
    seen = set()
    for layer in film["layers"]:
        checked = check_layer(layer, duration)
        if checked["id"] in seen:
            refuse("two layers", f"have the id \"{checked['id']}\".")
        seen.add(checked["id"])
        if kind == "poster":
            if checked["type"] in {"audio", "captions"} or moving_picture(checked):
                refuse(f"layer \"{checked['id']}\"", f"is {checked['type']}, which a poster cannot hold.")
            for name in ("keys", "in", "out", "loop"):
                if name in checked:
                    refuse(f"layer \"{checked['id']}\"", f"has \"{name}\", but a poster holds still.")
            checked["start"], checked["end"] = int(checked["start"]), max(int(checked["start"]) + 1, round(checked["end"]))
        layers.append(checked)
    if kind == "poster":
        names = {}
        for scene in scenes:
            names[int(scene["start"])] = scene["name"]
        scenes = []
        for index in range(duration):
            scenes.append({
                "name": names.get(index, f"Page {index + 1}"),
                "start": index,
            })
    return {
        "kind": kind,
        "shape": shape,
        "width": PLACES["shapes"][shape]["width"],
        "height": PLACES["shapes"][shape]["height"],
        "duration": duration,
        "fps": choice(film.get("fps", 30), "fps", RATES),
        "background": background,
        "scenes": scenes,
        "layers": layers,
    }


def screen_height(frame: str, width: float, ratio: float) -> int:
    """The height that shows the whole picture inside its frame; web/stage.js draws the frame by the same numbers."""
    bar = round(max(24, width * 0.04)) if frame in {"window", "browser"} else 0
    edge = round(width * 0.035) if frame == "phone" else 0
    return round(bar + edge * 2 + (width - edge * 2) / ratio)


def free_id(film: dict, stem: str) -> str:
    taken = set()
    for layer in film["layers"]:
        taken.add(layer["id"])
    name, count = stem, 1
    while name in taken:
        count += 1
        name = f"{stem}-{count}"
    return name


def screen_layer(film: dict, fresh: dict) -> dict:
    """A new screen in the middle of the room the apps leave free."""
    safe = PLACES["shapes"][film["shape"]]["safe"]
    ratio = fresh["ratio"]
    phone = ratio < 0.8
    frame = "phone" if phone else "window"
    room = film["height"] - safe["top"] - safe["bottom"]
    width = round(min(film["width"] * (0.5 if phone else 0.9), room * ratio * (1 if phone else 1.1)))
    return fresh | {
        "id": free_id(film, "screen"),
        "name": "Demo",
        "type": "screen",
        "x": film["width"] / 2,
        "y": round(safe["top"] + room / 2),
        "style": {
            "frame": frame,
            "width": width,
            "height": screen_height(frame, width, ratio),
            "radius": round(width * (0.12 if phone else 0.018)),
        },
    }


def caption_layer(film: dict, screen: dict, lines: list) -> dict:
    safe = PLACES["shapes"][film["shape"]]["safe"]
    width = film["width"] - safe["left"] - safe["right"]
    size = round(film["width"] / 18 if film["height"] > film["width"] else film["width"] / 34)
    return {
        "id": free_id(film, "steps"),
        "name": "Steps",
        "type": "captions",
        "start": screen["start"],
        "end": screen["end"],
        "x": safe["left"] + width / 2,
        "y": round(min(film["height"] - safe["bottom"] - size, screen["y"] + screen["style"]["height"] / 2 + size * 1.8)),
        "lines": lines,
        "style": {
            "size": size,
            "weight": 700,
            "width": width,
            "color": "#111111",
            "highlight": "#111111",
        },
    }


def spoken_captions(film: dict, layer: dict, lines: list) -> dict:
    safe = PLACES["shapes"][film["shape"]]["safe"]
    width = film["width"] - safe["left"] - safe["right"]
    return {
        "id": free_id(film, "captions"),
        "name": "Captions",
        "type": "captions",
        "start": layer["start"],
        "end": layer["end"],
        "x": safe["left"] + width / 2,
        "y": round(safe["top"] + (film["height"] - safe["top"] - safe["bottom"]) * 0.86),
        "lines": lines,
        "style": {
            "size": round(film["width"] / 17),
            "weight": 800,
            "width": width,
            "color": "#ffffff",
            "stroke": "#000000",
            "stroke_width": 10,
        },
    }


def scenes_of(film: dict) -> list:
    """Each scene with its length: to the next one's start, or the film's end."""
    found = []
    for index, scene in enumerate(film["scenes"]):
        until = film["scenes"][index + 1]["start"] if index + 1 < len(film["scenes"]) else film["duration"]
        if scene["start"] < film["duration"] and until > scene["start"]:
            found.append({
                "name": scene["name"],
                "start": scene["start"],
                "duration": round(min(until, film["duration"]) - scene["start"], 4),
            })
    return found


def put(target: dict, path: str, value) -> None:
    """Sets "style.color" and the like; None takes the field away."""
    names = path.split(".")
    for name in names[:-1]:
        if not isinstance(target.get(name), dict):
            target[name] = {}
        target = target[name]
    if value is None:
        target.pop(names[-1], None)
    else:
        target[names[-1]] = value


def change(film: dict, edits: list) -> dict:
    """The film after the person's edits. Edits name a layer and a field, so they fit whatever the agent wrote meanwhile."""
    film = copy.deepcopy(film)
    if not isinstance(edits, list) or len(edits) > 2000:
        raise Refused("Edits are a list.")
    for edit in edits:
        kind = edit.get("do") if isinstance(edit, dict) else None
        places = {}
        for index, layer in enumerate(film["layers"]):
            places[layer["id"]] = index
        if kind == "film":
            for path, value in edit.get("set", {}).items():
                put(film, path, value)
        elif kind == "add":
            if edit["layer"].get("id") not in places:
                film["layers"].insert(max(0, int(edit.get("at", 0))), edit["layer"])
        elif edit.get("id") not in places:
            continue  # the agent removed this layer meanwhile
        elif kind == "layer":
            for path, value in edit.get("set", {}).items():
                put(film["layers"][places[edit["id"]]], path, value)
        elif kind == "remove":
            film["layers"].pop(places[edit["id"]])
        elif kind == "move":
            film["layers"].insert(max(0, int(edit["at"])), film["layers"].pop(places[edit["id"]]))
        else:
            raise Refused(f"Unknown edit {kind}.")
    return check(film)


def frame_at(film: dict, seconds: float) -> int:
    """The first frame that shows what begins at that second; at the film's end, how many frames it has."""
    return math.ceil(seconds * film["fps"] - 1e-3)


def seen(film: dict) -> list:
    """The layers that can be in the picture, without the fields that never change it."""
    layers = []
    for layer in film["layers"]:
        if layer["type"] != "audio" and not layer.get("hidden"):
            shown = dict(layer)
            for name in ("name", "locked", "volume", "fade"):
                shown.pop(name, None)
            layers.append(shown)
    return layers


def part(film: dict, first: int, frames: int) -> dict:
    """The film with only what those frames show. The layers keep their times."""
    begin, last, until = first / film["fps"], (first + frames - 1) / film["fps"], (first + frames) / film["fps"]
    layers = []
    for layer in seen(film):
        if layer["end"] <= begin or layer["start"] > last + 2e-6:
            continue
        if layer["type"] == "captions":
            lines = []
            for line in layer["lines"]:
                if layer["start"] + line["end"] > begin - 1e-5 and layer["start"] + line["start"] < last + 1e-5:
                    lines.append(line)
            layer["lines"] = lines
        if layer["type"] in {"text", "shape", "image"} and not {"keys", "in", "out", "loop"} & set(layer):
            layer["start"], layer["end"] = max(layer["start"], begin), min(layer["end"], until)
        layers.append(layer)
    return film | {
        "duration": frames / film["fps"],
        "scenes": [],
        "layers": layers,
    }


def from_zero(film: dict, first: int) -> dict:
    """The part with its times counted from its own first frame, so that it reads the same wherever it stands in a film."""
    layers = []
    for layer in film["layers"]:
        layers.append(layer | {
            "start": round(layer["start"] - first / film["fps"], 7),
            "end": round(layer["end"] - first / film["fps"], 7),
        })
    return film | {
        "layers": layers,
    }


def page(film: dict, slug: str, first: int = 0) -> str:
    """The film, or a part of it from its first frame on, as the page the engine renders. Its picture layers of video are written out, because the engine reads them before the page runs; stage.js draws the rest."""
    begin = first / film["fps"]
    videos = []
    for index, layer in enumerate(film["layers"]):
        start = max(0, layer["start"] - begin)
        if moving_picture(layer) and not layer.get("hidden") and start < film["duration"]:
            length = min(layer["end"] - begin, film["duration"]) - start
            skipped = max(0, begin - layer["start"]) * layer.get("speed", 1)
            videos.append(f"<video id=\"media-{layer['id']}\" class=\"clip\" muted playsinline preload=\"auto\" src=\"{html.escape(layer['src'])}\" data-start=\"{start}\" data-duration=\"{length}\" data-media-start=\"{layer['from'] + skipped}\" data-playback-rate=\"{layer.get('speed', 1)}\" data-track-index=\"{index + 2}\"></video>")
    moment = f"Number((({first} + Math.round(value * film.fps)) / film.fps).toFixed(6))" if first else "value"
    data = json.dumps(film, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(slug)}</title>
<style>
@font-face {{ font-family: "Inter Variable"; src: url("inter.woff2") format("woff2"); font-weight: 100 900; }}
body {{ margin: 0; }}
#stage {{ position: relative; overflow: hidden; width: {film['width']}px; height: {film['height']}px; }}
</style>
</head>
<body>
<div id="stage" data-composition-id="{html.escape(slug)}" data-start="0" data-duration="{film['duration']}" data-fps="{film['fps']}" data-width="{film['width']}" data-height="{film['height']}">
{chr(10).join(videos)}
</div>
<script src="gsap.min.js"></script>
<script src="stage.js"></script>
<script>
const film = {data};
Stage.mount(document.getElementById("stage"), film);
const clock = {{ get t() {{ return this.now ?? 0; }}, set t(value) {{ this.now = value; Stage.paint({moment}); }} }};
const timeline = gsap.timeline({{ paused: true }});
timeline.fromTo(clock, {{ t: 0 }}, {{ t: film.duration, duration: film.duration, ease: "none" }}, 0);
window.__timelines = {{ "{html.escape(slug)}": timeline }};
Stage.paint({begin});
</script>
</body>
</html>
"""


def print_page(film: dict) -> str:
    """Every page of a poster under one another, for a PDF whose text stays text."""
    size = PLACES["shapes"][film["shape"]]
    width, height = [f"{side}mm" for side in size["millimetres"]] if "millimetres" in size else [f"{film['width']}px", f"{film['height']}px"]
    data = json.dumps(film, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
@font-face {{ font-family: "Inter Variable"; src: url("inter.woff2") format("woff2"); font-weight: 100 900; }}
@page {{ size: {width} {height}; margin: 0; }}
html, body {{ margin: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.sheet {{ position: relative; width: {width}; height: {height}; overflow: hidden; break-after: page; }}
.sheet:last-child {{ break-after: auto; }}
.sheet > div {{ position: relative; overflow: hidden; transform-origin: 0 0; }}
</style></head><body><script src="gsap.min.js"></script><script src="stage.js"></script><script>
const film = {data};
const only = new URLSearchParams(location.search).get("page");
for (let page = 0; page < film.duration; page += 1) {{
  if (only !== null && page !== Number(only)) continue;
  const sheet = document.createElement("div");
  const stage = document.createElement("div");
  sheet.className = "sheet";
  sheet.append(stage);
  document.body.append(sheet);
  if (only !== null) Object.assign(sheet.style, {{ width: film.width + "px", height: film.height + "px" }});
  else stage.style.transform = `scale(${{sheet.offsetWidth / film.width}})`;
  const drawn = Stage.create();
  drawn.mount(stage, film);
  drawn.paint(page + 0.5);
}}
</script></body></html>
"""


def poster_starter(title: str, shape: str) -> dict:
    size = PLACES["shapes"][shape]
    safe = size["safe"]
    width = size["width"] - safe["left"] - safe["right"]
    big = round(width / 6)
    layers = [
        {
            "id": "title",
            "name": "Title",
            "type": "text",
            "start": 0,
            "end": 1,
            "x": safe["left"] + width / 2,
            "y": round(size["height"] * 0.4),
            "text": title,
            "style": {
                "size": big,
                "weight": 800,
                "width": width,
                "align": "left",
                "line": 1,
                "spacing": -0.04,
            },
        },
        {
            "id": "detail",
            "name": "Detail",
            "type": "text",
            "start": 0,
            "end": 1,
            "x": safe["left"] + width / 2,
            "y": size["height"] - safe["bottom"] - round(big * 0.5),
            "text": "One line on what this is",
            "style": {
                "size": round(big * 0.27),
                "weight": 500,
                "width": width,
                "align": "left",
                "spacing": -0.01,
                "color": "#4d4d4d",
            },
        },
    ]
    return {
        "kind": "poster",
        "shape": shape,
        "duration": 1,
        "background": "#f6f6f5",
        "scenes": [],
        "layers": layers,
    }


def starter(title: str, shape: str) -> dict:
    """A ten-second short to write over: the hook is on screen from the first frame, and the text keeps clear of the apps' own buttons."""
    size = PLACES["shapes"][shape]
    safe = size["safe"]
    left, right = safe["left"], size["width"] - safe["right"]
    top, bottom = safe["top"], size["height"] - safe["bottom"]
    middle_x, middle_y = round((left + right) / 2), round((top + bottom) / 2)
    width = right - left
    big = round(min(width / 6.4, 150))
    layers = []
    layers.append({
        "id": "hook",
        "name": "Hook",
        "type": "text",
        "start": 0,
        "end": 3,
        "x": middle_x,
        "y": middle_y,
        "text": title,
        "style": {
            "size": big,
            "weight": 800,
            "width": width,
            "color": "#ffffff",
        },
        "keys": {
            "scale": [
                {"t": 0, "v": 1.08, "ease": "out"},
                {"t": 0.5, "v": 1},
            ],
        },
        "out": {
            "kind": "rise",
            "seconds": 0.25,
        },
    })
    for index, words in enumerate(["The first thing", "The second thing"]):
        layers.append({
            "id": f"point-{index + 1}",
            "name": f"Point {index + 1}",
            "type": "text",
            "start": 3 + 2.5 * index,
            "end": 5.5 + 2.5 * index,
            "x": middle_x,
            "y": middle_y,
            "text": words,
            "style": {
                "size": round(big * 0.8),
                "weight": 700,
                "width": width,
                "color": "#ffffff",
            },
            "in": {
                "kind": "words",
                "seconds": 0.5,
            },
            "out": {
                "kind": "fade",
                "seconds": 0.2,
            },
        })
    layers.append({
        "id": "close",
        "name": "Close",
        "type": "text",
        "start": 8,
        "end": 10,
        "x": middle_x,
        "y": middle_y,
        "text": "What it comes to",
        "style": {
            "size": round(big * 0.8),
            "weight": 800,
            "width": width,
            "color": "#ffffff",
        },
        "in": {
            "kind": "pop",
            "seconds": 0.4,
        },
    })
    return {
        "shape": shape,
        "duration": 10,
        "fps": 30,
        "background": "#111111",
        "scenes": [
            {"name": "Hook", "start": 0},
            {"name": "Point 1", "start": 3},
            {"name": "Point 2", "start": 5.5},
            {"name": "Close", "start": 8},
        ],
        "layers": layers,
    }
