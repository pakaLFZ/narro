"""A folder's style: its background, colours, text styles, logo and measures as plain data, and the film a new video or poster in that folder starts as. library.py keeps it."""
import math
import re
import shutil
import unicodedata
from pathlib import Path

from . import film as films
from .store import Refused

FIELDS = {"background", "colors", "code", "texts", "logo", "rules", "measures"}
TEXT_FIELDS = {"weight", "line", "spacing", "color", "align", "font"}
MEASURE_FIELDS = {"margin", "top", "logo", "column", "sizes"}
NEEDED_TEXTS = ("title", "say")
LOGOS = (".svg", ".png", ".jpg", ".jpeg", ".webp")
MAX_RULES = 30
SAY = "One line on what this is"
HALF_CAPITAL = 0.357  # half the height of a capital, in ems
BEARING = 0.055  # the room a face leaves at the left of a letter, in ems
CHARACTER = re.compile(r"\s+|[\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]|[^\s\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]+")


def known_fields(value, fields: set, where: str) -> dict:
    if not isinstance(value, dict):
        films.refuse(where, "is an object.")
    for name in value:
        if name not in fields:
            films.refuse(where, f"has no \"{name}\"; it takes {', '.join(sorted(fields))}.")
    return value


def check(style) -> dict:
    """The style with every field valid, or a refusal that names the field and what it takes."""
    try:
        return checked(style)
    except Refused as reason:
        raise Refused(str(reason).replace("film.json", "style.json", 1)) from None


def checked(style) -> dict:
    known_fields(style, FIELDS, "a style")
    background = style.get("background")
    if not isinstance(background, str) or not films.COLOR.match(background):
        films.refuse("background", f"is a colour such as #ffffff, not {background!r}.")
    colors = style.get("colors")
    if not isinstance(colors, dict) or not colors:
        films.refuse("colors", "is an object of names and colours: {\"ink\": \"#0b0c0e\"}.")
    for name, value in colors.items():
        if not isinstance(value, str) or not films.COLOR.match(value):
            films.refuse(f"the colour {name}", f"is a colour such as #0b0c0e, not {value!r}.")
    texts = style.get("texts")
    if not isinstance(texts, dict):
        films.refuse("texts", "is an object of named text styles, with title and say among them.")
    for name in NEEDED_TEXTS:
        if name not in texts:
            films.refuse("texts", f"has no \"{name}\", which a new film starts with.")
    clean = {}
    for name, text in texts.items():
        where = f"the text style {name}"
        known_fields(text, TEXT_FIELDS, where)
        if not isinstance(text.get("color"), str) or text["color"] not in colors:
            films.refuse(f"{where}'s color", f"is the name of a colour here, {', '.join(colors)}, not {text.get('color')!r}.")
        clean[name] = films.check_style(text | {"color": colors[text["color"]]}, "text", where) | {"color": text["color"]}
    code = style.get("code")
    films.check_style({"font": code}, "text", "code")
    rules = style.get("rules", [])
    if not isinstance(rules, list) or len(rules) > MAX_RULES or not all(isinstance(rule, str) and rule.strip() for rule in rules):
        films.refuse("rules", f"is a list of at most {MAX_RULES} sentences.")
    logo = style.get("logo")
    if logo is not None and (not isinstance(logo, str) or not films.MEDIA.match(logo) or not logo.lower().endswith(LOGOS)):
        films.refuse("logo", f"is a picture in the media folder beside style.json, such as media/logo.svg, not {logo!r}.")
    measures = style.get("measures")
    if not isinstance(measures, dict) or not measures:
        films.refuse("measures", "is an object with the measures of one shape or more: {\"wide\": {\"margin\": 80, ...}}.")
    for shape, measure in measures.items():
        films.choice(shape, "a shape in measures", films.PLACES["shapes"])
        size = films.PLACES["shapes"][shape]
        where = f"the measures of {shape}"
        known_fields(measure, MEASURE_FIELDS, where)
        films.number(measure.get("margin"), f"{where}: margin", 0, min(size["width"], size["height"]) / 3)
        films.number(measure.get("top", 0), f"{where}: top", 0, size["height"] / 2)
        films.number(measure.get("column", size["width"]), f"{where}: column", 1, size["width"])
        if logo:
            films.number(measure.get("logo"), f"{where}: logo", 1, size["height"] / 2)
        sizes = known_fields(measure.get("sizes"), set(texts), f"{where}: sizes")
        for name in texts:
            films.number(sizes.get(name), f"{where}: the size of {name}", 4, 2000)
    return style | {"texts": clean}


def media_of(style: dict) -> list:
    """The files the style brings along: its logo, and faces that are files."""
    named = [style.get("logo"), style.get("code")]
    for text in style["texts"].values():
        named.append(text.get("font"))
    found = []
    for name in named:
        if name and name.startswith("media/") and name not in found:
            found.append(name)
    return found


def measures_for(style: dict, shape: str) -> dict:
    """The style's own measures of a shape, or those of the nearest shape by its proportions, scaled by the square root of the areas and kept clear of what lies over that shape's edges."""
    films.choice(shape, "shape", films.PLACES["shapes"])
    shapes = films.PLACES["shapes"]
    size = shapes[shape]
    safe = size["safe"]

    def apart(other: str) -> float:
        return abs(math.log(shapes[other]["width"] / shapes[other]["height"] / (size["width"] / size["height"])))

    near = shape if shape in style["measures"] else min(style["measures"], key=apart)
    own = near == shape
    given = style["measures"][near]
    scale = math.sqrt(size["width"] * size["height"] / (shapes[near]["width"] * shapes[near]["height"]))
    margin = round(given["margin"] * scale)
    top = round(given.get("top", given["margin"]) * scale)
    left = margin if own else max(margin, safe["left"])
    right = size["width"] - (margin if own else max(margin, safe["right"]))
    sizes = {}
    for name, value in given["sizes"].items():
        sizes[name] = round(value * scale)
    return {
        "from": near,
        "left": left,
        "right": right,
        "top": top if own else max(top, safe["top"]),
        "bottom": size["height"] - max(margin, safe["bottom"]),
        "logo": round(given["logo"] * scale) if style.get("logo") else 0,
        "column": min(round(given.get("column", size["width"]) * scale), right - left),
        "sizes": sizes,
    }


def text_style(style: dict, name: str, measures: dict) -> dict:
    """A named text style as a text layer's own style."""
    text = style["texts"][name]
    return text | {
        "size": measures["sizes"][name],
        "color": style["colors"][text["color"]],
    }


def bearing(look: dict) -> float:
    """How far a flush left text goes out to the left, so that its letters and not its box stand on the margin."""
    return look["size"] * BEARING if look.get("align") == "left" else 0


def width_of(text: str, spacing: float) -> float:
    """About how wide a line is, in ems and rather too wide than too narrow: the page that measures it is not open here."""
    width = 0
    for letter in text:
        if unicodedata.east_asian_width(letter) in "WF":
            width += 1
        elif letter in "mwMW@%&":
            width += 0.9
        elif letter.isupper():
            width += 0.72
        elif letter in "iljtfr .,;:'!|()-":
            width += 0.36
        else:
            width += 0.58
        width += spacing
    return width


def broken(text: str, room: float, spacing: float) -> list:
    lines, line = [], ""
    for piece in CHARACTER.findall(text):
        if line and width_of(line + piece.rstrip(), spacing) > room:
            lines.append(line.rstrip())
            line = ""
        line = (line + piece).lstrip()
    return [*lines, line.rstrip()]


def broken_evenly(text: str, room: float, spacing: float) -> list:
    """As few lines as fit the room, about equally long."""
    lines = broken(text, room, spacing)
    while room > 1:
        room -= 0.25
        tighter = broken(text, room, spacing)
        if len(tighter) > len(lines) or max(width_of(line, spacing) for line in tighter) > room:
            break
        lines = tighter
    return lines


def starter(style: dict, title: str, shape: str, kind: str) -> dict:
    """The logo at the top left, the title flush left under it, and one line of text. A title too long for its size takes the next room or size of the style that holds it."""
    measures = measures_for(style, shape)
    end = 1 if kind == "poster" else 10
    left, across = measures["left"], measures["right"] - measures["left"]
    say = text_style(style, "say", measures)
    title = " ".join(title.split())
    capitals = measures["top"] + round(measures["logo"] * 1.5)
    for name, width in (("title", measures["column"]), ("title", across), ("say", across)):
        big = text_style(style, name, measures)
        spacing = big.get("spacing", films.STYLE["text"]["spacing"][1])
        height = big["size"] * big.get("line", films.STYLE["text"]["line"][1])
        lines = broken_evenly(title, width / big["size"], spacing)
        under = capitals + height * (len(lines) - 1) + big["size"] * HALF_CAPITAL * 2 + say["size"]
        longest = max(width_of(line, spacing) for line in lines) * big["size"]
        if longest <= width and under + say["size"] <= measures["bottom"]:
            break

    def text_layer(name: str, text: str, look: dict, first: float) -> dict:
        """The capitals of the first line begin at `first`, and its letters on the margin."""
        height = look["size"] * look.get("line", films.STYLE["text"]["line"][1])
        middle = first + look["size"] * HALF_CAPITAL + height * text.count("\n") / 2
        return {
            "id": name,
            "name": name.capitalize(),
            "type": "text",
            "start": 0,
            "end": end,
            "x": round(left + across / 2 - bearing(look), 1),
            "y": round(middle, 1),
            "text": text,
            "style": look | {"width": across},
        }

    layers = [text_layer("title", "\n".join(lines), big, capitals), text_layer("say", SAY, say, under)]
    if style.get("logo"):
        layers.append({
            "id": "logo",
            "name": "Logo",
            "type": "image",
            "start": 0,
            "end": end,
            "x": left + measures["logo"] / 2,
            "y": measures["top"] + measures["logo"] / 2,
            "src": style["logo"],
            "style": {
                "width": measures["logo"],
                "height": measures["logo"],
                "fit": "contain",
            },
        })
    opening = {
        "name": "Opening",
        "start": 0,
    }
    return {
        "kind": kind,
        "shape": shape,
        "duration": end,
        "background": style["background"],
        "scenes": [] if kind == "poster" else [opening],
        "layers": layers,
    }


def for_editor(style: dict, shape: str) -> dict:
    """What the editor offers of the style: its colours, and its title as a text to add."""
    measures = measures_for(style, shape)
    across = measures["right"] - measures["left"]
    title = text_style(style, "title", measures) | {"width": across}
    return {
        "background": style["background"],
        "colors": style["colors"],
        "x": round(measures["left"] + across / 2 - bearing(title), 1),
        "title": title,
    }


def strays(film: dict, style: dict) -> list:
    """The colours, faces and sizes of the film's texts that the style does not have, a line for each kind."""
    allowed = {
        "colours": {style["background"].lower()[:7]},
        "faces": {style.get("code")},
        "sizes": set(measures_for(style, film["shape"])["sizes"].values()),
    }
    for color in style["colors"].values():
        allowed["colours"].add(color.lower()[:7])
    for text in style["texts"].values():
        allowed["faces"].add(text.get("font"))
    found = {
        "colours": {},
        "faces": {},
        "sizes": {},
    }
    for layer in film["layers"]:
        if layer["type"] not in {"text", "captions"}:
            continue
        look = layer["style"]
        used = {
            "colours": look.get("color", films.STYLE["text"]["color"][1]).lower()[:7],
            "faces": look.get("font"),
            "sizes": look.get("size", films.STYLE["text"]["size"][1]),
        }
        for kind, value in used.items():
            if value not in allowed[kind]:
                found[kind].setdefault(value, []).append(layer["id"])
    lines = []
    for kind, values in found.items():
        told = []
        for value, layers in values.items():
            more = f" and {len(layers) - 1} more" if len(layers) > 1 else ""
            told.append(f"{value or 'Inter'} ({layers[0]}{more})")
        if told:
            lines.append(f"{kind} not in the folder's style: {', '.join(told)}")
    return lines


def tell(style: dict, shape: str | None = None) -> str:
    """The style in words, with the measures of one shape, or of each shape it has its own for."""
    lines = [f"background {style['background']}"]
    lines.append("colours: " + ", ".join(f"{name} {value}" for name, value in style["colors"].items()))
    for name, text in style["texts"].items():
        lines.append(f"{name}: {text.get('font') or 'Inter'}, weight {text.get('weight', films.STYLE['text']['weight'][1])}, line {text.get('line', films.STYLE['text']['line'][1])}, spacing {text.get('spacing', films.STYLE['text']['spacing'][1])}, {text['color']}, align {text.get('align', 'center')}")
    if style.get("code"):
        lines.append(f"code: {style['code']}")
    for each in [shape] if shape else style["measures"]:
        size = films.PLACES["shapes"][films.choice(each, "shape", films.PLACES["shapes"])]
        measures = measures_for(style, each)
        source = "" if measures["from"] == each else f", worked out from {measures['from']}"
        lines.append(f"{each}, {size['width']}x{size['height']}{source}: left {measures['left']}, right {measures['right']}, top {measures['top']}, bottom {measures['bottom']}" + (f", logo {measures['logo']}" if style.get("logo") else ""))
        lines.append("  sizes: " + ", ".join(f"{name} {value}" for name, value in measures["sizes"].items()))
    for rule in style.get("rules", []):
        lines.append(f"- {rule}")
    return "\n".join(lines)


def copy_media(style: dict, source: Path, target: Path) -> None:
    for name in media_of(style):
        if not (source / name).is_file():
            raise Refused(f"style.json names {name}, which is not in {source}.")
        (target / "media").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target / name)
