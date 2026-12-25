"""film.json: a video as layers with keyframes, or a poster, which is the same layers holding still, each second of it a page. The agent writes the file, the person changes it in the editor, and web/stage.js draws it, in the editor and in the render alike."""
import copy
import html
import json
import re
from pathlib import Path

from .store import Refused

PLACES = json.loads((Path(__file__).parent / "places.json").read_text())
STAGE = Path(__file__).parent / "web" / "stage.js"
LAYER_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
COLOR = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
MEDIA = re.compile(r"^media/[A-Za-z0-9][A-Za-z0-9._-]*$")
TYPES = {"text", "shape", "image", "video", "audio", "captions", "html"}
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
ALIGNS = ["left", "center", "right"]
MAX_SECONDS = 600
MAX_LAYERS = 300
MAX_KEYS = 500
MAX_PAGES = 30
KINDS = ["video", "poster"]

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
    },
    "image": {
        "width": ("number", 800, 1, 10000),
        "height": ("number", 800, 1, 10000),
        "fit": ("choice", "cover", FITS),
        "radius": ("number", 0, 0, 5000),
        "shadow": ("number", 0, 0, 200),
    },
    "audio": {},
    "html": {
        "width": ("number", 800, 1, 10000),
        "height": ("number", 800, 1, 10000),
    },
}
STYLE["video"] = STYLE["image"]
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
    if kind in {"image", "video", "audio"}:
        known |= {"src"}
        if not isinstance(layer.get("src"), str) or not MEDIA.match(layer["src"]):
            refuse(where, "has a \"src\" in the script's media folder, such as media/cat.jpg.")
        checked["src"] = layer["src"]
    if kind in {"video", "audio"}:
        known |= {"from", "volume", "fade"}
        checked["from"] = number(layer.get("from", 0), f"{where}'s from", 0, 36000)
        checked["volume"] = number(layer.get("volume", 1 if kind == "audio" else 0), f"{where}'s volume", 0, 4)
        checked["fade"] = number(layer.get("fade", 0), f"{where}'s fade", 0, 60)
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
            if checked["type"] in {"audio", "video", "captions"}:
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
        "fps": choice(film.get("fps", 30), "fps", {24, 25, 30, 50, 60}),
        "background": background,
        "scenes": scenes,
        "layers": layers,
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


def page(film: dict, slug: str) -> str:
    """The film as the page the engine renders. Its picture layers of video are written out, because the engine reads them before the page runs; stage.js draws the rest."""
    videos = []
    for index, layer in enumerate(film["layers"]):
        if layer["type"] == "video" and not layer.get("hidden") and layer["start"] < film["duration"]:
            length = min(layer["end"], film["duration"]) - layer["start"]
            videos.append(f"<video id=\"media-{layer['id']}\" class=\"clip\" muted playsinline preload=\"auto\" src=\"{html.escape(layer['src'])}\" data-start=\"{layer['start']:g}\" data-duration=\"{length:g}\" data-media-start=\"{layer['from']:g}\" data-track-index=\"{index + 2}\"></video>")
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
<div id="stage" data-composition-id="{html.escape(slug)}" data-start="0" data-duration="{film['duration']:g}" data-fps="{film['fps']}" data-width="{film['width']}" data-height="{film['height']}">
{chr(10).join(videos)}
</div>
<script src="gsap.min.js"></script>
<script src="stage.js"></script>
<script>
const film = {data};
Stage.mount(document.getElementById("stage"), film);
const clock = {{ get t() {{ return this.now ?? 0; }}, set t(value) {{ this.now = value; Stage.paint(value); }} }};
const timeline = gsap.timeline({{ paused: true }});
timeline.fromTo(clock, {{ t: 0 }}, {{ t: film.duration, duration: film.duration, ease: "none" }}, 0);
window.__timelines = {{ "{html.escape(slug)}": timeline }};
Stage.paint(0);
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
