"""Time put into a film at a moment, or taken out, in every layer at once: the rules of retime() in web/edit.js, for the agent."""
import copy
import re

from . import film as films
from .store import Refused

SHORTEST_SCENE = 0.1


def short(seconds: float) -> float:
    return round(seconds, 3)


def begun_later(layer: dict, start: float) -> dict:
    """What changes in a layer that begins later, with everything timed inside it kept at its place in the film."""
    shift = start - layer["start"]
    changes = {}
    if "from" in layer:
        changes["from"] = short(max(0, layer["from"] + shift * layer.get("speed", 1)))
    if "keys" in layer:
        changes["keys"] = {}
        for name, keys in layer["keys"].items():
            changes["keys"][name] = []
            for key in keys:
                changes["keys"][name].append(dict(key, t=short(key["t"] - shift)))
    if layer["type"] == "cursor":
        changes["clicks"] = []
        for click in layer["clicks"]:
            if click["until"] > shift:
                changes["clicks"].append(dict(click, t=short(max(0, click["t"] - shift)), until=short(click["until"] - shift)))
    if "lines" in layer:
        changes["lines"] = []
        for line in layer["lines"]:
            if line["end"] > shift:
                changes["lines"].append(dict(line, start=short(max(0, line["start"] - shift)), end=short(line["end"] - shift)))
    return changes


def times_inside(layer: dict, moved, gone) -> dict:
    """What is timed inside a layer that runs across, at its new moments; what lay in the time taken out goes."""
    changes = {}
    for name, keys in layer.get("keys", {}).items():
        left = []
        for key in keys:
            if not gone(key["t"]) and not (left and left[-1]["t"] == moved(key["t"])):
                left.append(dict(key, t=moved(key["t"])))
        changes[f"keys.{name}"] = left or None
        if not left:
            changes[name] = keys[0]["v"]
    if "lines" in layer:
        changes["lines"] = []
        for line in layer["lines"]:
            if moved(line["end"]) > moved(line["start"]):
                changes["lines"].append(dict(line, start=moved(line["start"]), end=moved(line["end"])))
    if "clicks" in layer:
        changes["clicks"] = []
        for click in layer["clicks"]:
            if moved(click["until"]) > moved(click["t"]):
                changes["clicks"].append(dict(click, t=moved(click["t"]), until=moved(click["until"])))
    return changes


def retime(film: dict, hits: list, at: float, by: float) -> tuple:
    """The edits that put `by` seconds in at a moment, or take them out after it when below 0; the hits of the music; and the layers met by what became of them. A locked layer stays. A sound or a video that runs across is cut in two there; anything else that runs across gets longer or shorter."""
    until = at + max(0, -by)
    near = 0.5 / film["fps"]
    if not 0.5 <= film["duration"] + by <= films.MAX_SECONDS:
        raise Refused(f"The film would last {film['duration'] + by:g} s; it lasts 0.5 to {films.MAX_SECONDS}.")

    def moved(moment: float) -> float:
        return moment + by if moment >= until else min(moment, at)

    def edit(name: str, changes: dict) -> None:
        edits.append(dict(do="layer", id=name, set=changes))

    edits = []
    met = dict(stretched=[], cut=[], removed=[], locked=[])
    grown = copy.deepcopy(film)
    for index, layer in reversed(list(enumerate(film["layers"]))):
        name, start, end = layer["id"], layer["start"], layer["end"]
        if end <= at + near:
            continue
        if layer.get("locked"):
            met["locked"].append(name)
        elif start >= until - near:
            edit(name, dict(start=short(start + by), end=short(end + by)))
        elif start >= at - near and end <= until + near:
            met["removed"].append(name)
            edits.append(dict(do="remove", id=name))
        elif start >= at - near:
            edit(name, dict(begun_later(layer, until), start=short(at), end=short(end + by)))
        elif end <= until + near:
            edit(name, dict(end=short(at)))
        elif "from" in layer:
            met["cut"].append(name)
            second = dict(layer, **begun_later(layer, until))
            second.update(id=films.free_id(grown, re.sub(r"-\d+$", "", name)), start=short(until + by), end=short(end + by))
            second.pop("in", None)
            grown["layers"].append(second)
            edit(name, dict(end=short(at), out=None))
            edits.append(dict(do="add", at=index, layer=second))
        else:
            met["stretched"].append(name)
            inside = times_inside(layer, lambda moment: short(moved(moment + start) - start), lambda moment: at + near < moment + start < until - near)
            edit(name, dict(inside, end=short(end + by)))

    scenes = []
    for index, scene in enumerate(film["scenes"]):
        ends = film["scenes"][index + 1]["start"] if index + 1 < len(film["scenes"]) else film["duration"]
        if scene["start"] < at - near or ends > until + near:
            scenes.append(dict(scene, start=short(moved(scene["start"])) if scene["start"] else 0))
    edits.append(dict(do="film", set=dict(duration=short(film["duration"] + by), scenes=scenes)))
    kept = []
    for hit in hits:
        if hit["at"] <= at or hit["at"] >= until:
            kept.append(dict(hit, at=short(moved(hit["at"]))))
    return edits, kept, met


def resize(film: dict, hits: list, name: str, length: float) -> tuple:
    """As retime(), for a scene that is to last so many seconds. The time goes in or out at the scene's end, by whole frames. What is seen until that end is seen until the new one; a sound keeps its length."""
    if film["kind"] == "poster":
        raise Refused("A poster's pages have no length.")
    scenes = films.scenes_of(film)
    named = [scene for scene in scenes if scene["name"] == name]
    if len(named) != 1:
        raise Refused(f"{len(named) or 'No'} scenes are named \"{name}\". The scenes are {', '.join(scene['name'] for scene in scenes) or 'not written in the film yet'}.")
    [scene] = named
    if not length >= SHORTEST_SCENE:
        raise Refused(f"A scene lasts at least {SHORTEST_SCENE} s. To take it out, choose it in the editor's timeline.")
    end = scene["start"] + scene["duration"]
    by = round((length - scene["duration"]) * film["fps"]) / film["fps"]
    edits, kept, met = retime(film, hits, end + min(0, by), by)
    met["longer"] = []
    for layer in film["layers"]:
        if by > 0 and layer["type"] != "audio" and not layer.get("locked") and layer["start"] < end and abs(layer["end"] - end) <= 0.5 / film["fps"]:
            met["longer"].append(layer["id"])
            edits.append(dict(do="layer", id=layer["id"], set=dict(end=short(layer["end"] + by))))
    return edits, kept, met


def slide(film: dict, hits: list, end: float, by: float, holds: dict) -> tuple:
    """The edits that move all that begins at a scene's end, or later, by a little, and lose nothing: as resize(), but a clip that runs across plays on, as far as it has pictures, and a sound keeps its length. holds has the seconds each clip can show. What begins just before the end and goes on after it moves along, so that it leads in by as much as before. Refuses what would take a layer away or part a voice from its words."""
    near = 0.5 / film["fps"]
    zone = end + min(0, by)
    edits = []
    for layer in film["layers"]:
        name, start, stop = layer["id"], layer["start"], layer["end"]
        if stop <= zone + near and not (by > 0 and abs(stop - end) <= near):
            continue
        if layer.get("locked"):
            continue
        if start >= end - near or (start >= zone - near and stop > end + near):
            edits.append(dict(do="layer", id=name, set=dict(start=short(start + by), end=short(stop + by))))
        elif start >= zone - near:
            raise Refused(f"{name} begins and ends in the {-by:.2f} s that would go")
        elif layer["type"] == "audio":
            if layer.get("voice") and stop > end + near:
                raise Refused(f"{name} speaks across it")
        elif stop < end - near:
            edits.append(dict(do="layer", id=name, set=dict(end=short(zone))))
        else:
            def moved(moment: float) -> float:
                at = moment + start
                return short((at + by if at >= end else min(at, zone)) - start)

            last = min(stop + by, max(stop, start + holds.get(name, films.MAX_SECONDS)))
            changes = times_inside(layer, moved, lambda moment: zone + near < moment + start < end - near) if stop > end + near else {}
            if "from" in layer:
                changes.pop("clicks", None)
            edits.append(dict(do="layer", id=name, set=dict(changes, end=short(last))))
    scenes = []
    for scene in film["scenes"]:
        scenes.append(dict(scene, start=short(scene["start"] + (by if scene["start"] >= end - near else 0))))
    edits.append(dict(do="film", set=dict(duration=short(film["duration"] + by), scenes=scenes)))
    kept = []
    for hit in hits:
        kept.append(dict(hit, at=short(hit["at"] + (by if hit["at"] >= zone else 0))))
    return edits, kept
