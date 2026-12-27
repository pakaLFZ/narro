"""narro: make a video as a film of layers with the person, render it, and work through their notes on it."""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import bank, skill, trace
from .config import ConfigError, load
from .film import RATES
from .store import SLUG, Refused, Studio, new_id, now

START_SECONDS = 10
BEATS_A_LINE = 12


def kept_server(settings: dict) -> dict:
    path = Path(settings["studio"]) / ".server.json"
    return json.loads(path.read_text()) if path.exists() else {}


def address(settings: dict):
    kept = kept_server(settings)
    if not kept:
        return None
    return f"http://127.0.0.1:{kept['port']}/{kept['secret']}/"


def request(url: str, body=None, timeout=5):
    data = None if body is None else json.dumps(body).encode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=timeout)


def running(settings: dict):
    url = address(settings)
    if not url:
        return None
    try:
        request(url + "api/videos").close()
        return url
    except OSError:
        return None


def tell(settings: dict, event: dict) -> None:
    """The open page hears of a change at once; with no server there is no page to tell."""
    url = address(settings)
    if url:
        try:
            request(url + "tell", event).close()
        except OSError:
            pass


def changed(settings: dict, slug: str) -> None:
    tell(settings, {
        "type": "changed",
        "slug": slug,
    })


def start(settings: dict) -> str:
    from .server import build_mark
    url = running(settings)
    if url:
        kept = kept_server(settings)
        if kept.get("build") == build_mark():
            return url
        # The server that answered to its own secret is from before an update; the page reconnects to the new one by itself.
        os.kill(kept["pid"], signal.SIGTERM)
        deadline = time.monotonic() + START_SECONDS
        while running(settings):
            if time.monotonic() > deadline:
                raise Refused(f"The old server, process {kept['pid']}, did not stop.")
            time.sleep(0.05)
    log = open(Path(settings["studio"]) / ".server.log", "a")
    process = subprocess.Popen([sys.executable, "-m", "narro.cli", "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline and process.poll() is None:
        url = running(settings)
        if url:
            return url
        time.sleep(0.1)
    raise Refused(f"The reviewer did not start; {log.name} says why. If port {settings['port']} is taken, change \"port\" in the config.")


def clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{seconds % 60:05.2f}"


def as_typed(slug: str) -> str:
    """This very command, to make the same thing again for whichever film holds the record."""
    verb, *words = sys.argv[1:]
    words[words.index(slug)] = "{video}"
    return shlex.join(["narro", verb, *words]).replace("'{video}'", "{video}", 1)


class Reasons:
    """Why something could not be shown, in full the first time only: one mistake in film.json is in the way of every note."""
    def __init__(self):
        self.given = []

    def tell(self, reason: Exception) -> str:
        says = " ".join(str(reason).split())[:600] or type(reason).__name__
        if says in self.given:
            return "the same reason as above"
        self.given.append(says)
        return says


def print_sources(studio: Studio, slug: str, note: dict, reasons: Reasons) -> None:
    """The record of what the person points at, or, when no layer is named, of what stood on the picture then."""
    live = set()
    try:
        for entry in trace.entries(studio, slug, note["v"]):
            record = entry["record"]
            if note.get("layer") and entry["layer"] == note["layer"]:
                print("\n".join(trace.tell(entry, "  ")))
                live.add(record["id"] if record else None)
            elif not note.get("layer") and record and entry["start"] is not None and note["frame"] is not None and not entry["hidden"]:
                if entry["start"] <= note["frame"] / studio.version(slug, note["v"])["fps"] < entry["end"]:
                    print(f"  shown then: {entry['layer']}, {entry['file'] or 'drawn by the layer'}, {trace.made_by(record)}")
    except Exception as reason:
        print(f"  what it is made from cannot be looked up: {reasons.tell(reason)}")
    for source in note.get("sources", []):
        if source["id"] not in live:
            print(f"  when they wrote this it was {trace.made_by(source)}")


def print_moment(settings: dict, studio: Studio, slug: str, note: dict) -> None:
    """When the note is, and the picture of that moment. Whatever fails here is told by print_notes, in place of what is missing."""
    from . import render as engine
    try:
        version = studio.version(slug, note["v"])
    except Exception:
        print(f"  at frame {note['frame']}{' to ' + str(note['end']) if note['end'] else ''}")
        raise
    seconds = note["frame"] / version["fps"]
    until = f" to {clock(note['end'] / version['fps'])} (frame {note['end']})" if note["end"] else ""
    print(f"  at {clock(seconds)} (frame {note['frame']}){until}")
    for scene in version["scenes"]:
        if scene["start"] <= seconds < scene["start"] + scene["duration"]:
            print(f"  scene: {scene['name']}")
    folder = studio.version_folder(slug, note["v"])
    picture = studio.folder(slug) / "stills" / f"note-{note['id'][:8]}.png"
    if not note["v"]:
        with tempfile.TemporaryDirectory(dir=studio.root) as temporary:
            [seen] = engine.glimpse(settings, studio, slug, [round(min(seconds, (version["frames"] - 1) / version["fps"]), 3)], Path(temporary))
            picture.parent.mkdir(exist_ok=True)
            seen.replace(picture)
        engine.draw_marks(picture, note["drawing"])
    elif not picture.exists():
        engine.still(settings, folder / "video.mp4", version, note["frame"], picture, note["drawing"])
    print(f"  frame{' with their drawing' if note['drawing'] else ''}: {picture}")
    near = engine.close_up(picture, note.get("region"), note.get("point"))
    if near:
        print(f"  what they point at: {near}")


def print_attached(studio: Studio, slug: str, said: dict, indent: str) -> None:
    for file in said.get("files", []):
        try:
            print(f"{indent}attached: {studio.attachment(slug, file['file'])}")
        except Refused:
            print(f"{indent}attached, but the file is gone: {file['name']}")


def print_notes(settings: dict, studio: Studio, slug: str, everything: bool) -> None:
    """Every note with its words, whatever fails around them. They count as read once all are printed, as of the moment the list was read, so one sent meanwhile is still to come."""
    seen = now()
    talk = studio.read_talk(slug)
    reasons = Reasons()
    if talk["approved"]:
        print(f"The person approved version {talk['approved']}.")
    shown = 0
    for note in talk["notes"]:
        if not everything and (note["status"] != "open" or not note["sent"]):
            continue
        shown += 1
        print(f"\n[{note['id'][:8]}] {note['status']}, by {note['by']}, on {'version ' + str(note['v']) if note['v'] else 'the film in the editor'}")
        if note.get("layer"):
            print(f"  layer: {note['layer']}")
        if note["frame"] is None:
            print("  about the whole video")
        else:
            try:
                print_moment(settings, studio, slug, note)
            except Exception as reason:
                print(f"  no picture of it: {reasons.tell(reason)}")
            if note.get("place"):
                print(f"  place: {note['place']}")
        print_sources(studio, slug, note, reasons)
        silent = "" if note["files"] else "no words: look at what they marked in the picture"
        print(f"  {note['text'] or silent}")
        print_attached(studio, slug, note, "  ")
        for reply in note["replies"]:
            print(f"    {reply['by']}: {reply['text']}")
            print_attached(studio, slug, reply, "    ")
    if not shown:
        print("No open notes.")
    sys.stdout.flush()
    with studio.talk(slug) as talk:
        talk["read"] = max(seen, talk["read"] or "")


def wait(settings: dict, studio: Studio, slug) -> None:
    """Blocks on the server's stream until the person presses Send; no polling."""
    url = start(settings)
    names = [slug] if slug else [video["slug"] for video in studio.list()]
    with request(url + "wait", timeout=None) as stream:
        for name in names:
            if studio.unread(name):
                print(f"{name}: the person sent notes. Read them with: narro notes {name}")
                return
        for line in stream:
            if not line.startswith(b"data: "):
                continue
            event = json.loads(line[6:])
            if event.get("type") == "sent" and slug in {None, event["slug"]}:
                print(f"{event['slug']}: the person sent notes. Read them with: narro notes {event['slug']}")
                return
    raise Refused("The reviewer stopped while waiting. `narro wait` starts it again.")


def set_up(settings: dict) -> None:
    """Gets the browser that draws the frames, for the app that holds everything else. What stands at "chrome" is a line that starts it, so its place stays the same when the browser is a newer one."""
    from . import render as engine
    place = Path(settings["chrome"])
    if place.is_file():
        return
    environ = os.environ | {
        "PATH": f"{settings['node_bin']}:{os.environ['PATH']}",
        "HYPERFRAMES_NO_TELEMETRY": "1",
        "DO_NOT_TRACK": "1",
    }
    command = [engine.engine_command(settings), "browser"]
    got = subprocess.run([*command, "ensure"], env=environ, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    told = subprocess.run([*command, "path"], env=environ, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    browser = Path(told.stdout.strip().split("\n")[-1])
    if told.returncode or not browser.is_file():
        raise Refused(f"The browser that draws the frames did not come:\n{(got.stdout + got.stderr)[-800:]}")
    part = place.with_suffix(".part")
    part.write_text(f"#!/bin/sh\nexec {shlex.quote(str(browser))} \"$@\"\n")
    part.chmod(0o755)
    part.replace(place)


def stop(settings: dict) -> None:
    if running(settings):
        os.kill(kept_server(settings)["pid"], signal.SIGTERM)


def doctor(settings: dict) -> None:
    from . import render as engine
    checks = {
        "engine": Path(engine.engine_command(settings)),
        "node": Path(settings["node_bin"]) / "node",
        "ffmpeg": Path(settings["ffmpeg_bin"]) / "ffmpeg",
        "ffprobe": Path(settings["ffmpeg_bin"]) / "ffprobe",
        "chrome": Path(settings["chrome"]),
        "studio": Path(settings["studio"]),
    }
    broken = False
    for name, path in checks.items():
        broken |= not path.exists()
        print(f"{'ok     ' if path.exists() else 'missing'} {name}: {path}")
    print(f"reviewer: {'running' if running(settings) else 'not running'}")
    if broken:
        raise Refused("Correct the missing paths in the config.")


def takes_source(verb) -> None:
    verb.add_argument("--script", help="the script that made it; a copy goes into the film's folder")
    verb.add_argument("--data", nargs="+", action="extend", default=[], metavar="FILE", help="the files it is drawn from; a file of up to 5 MB is copied into the film's folder, a larger one stays where it is and is known by name and sha256")


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="narro", usage=f"narro VERB [options]\n{skill.FIRST}", description=__doc__)
    verbs = top.add_subparsers(dest="verb", required=True, prog="narro")
    verbs.add_parser("skill", help="what an agent needs to use narro: the start with its topics, one topic, or all").add_argument("topic", nargs="?")
    verb = verbs.add_parser("new", help="start a video from the starter film")
    verb.add_argument("slug")
    verb.add_argument("--title", required=True)
    verb.add_argument("--shape", default="vertical", help="vertical (RedNote, Instagram, X), portrait, feed, square or wide; for a poster also link (the picture of a link), a4 and a3")
    verb.add_argument("--fps", type=int, choices=RATES, help="frames a second; left out, 30 or the template's own")
    verb.add_argument("--template", help="start from a kept template, with its own shape")
    verb.add_argument("--poster", action="store_true", help="a poster, or several pages of one, instead of a video")
    verb.add_argument("--folder", help="put it in this folder of the list, made if it is new; it starts in the folder's style unless a template is named")
    bank.add_verb(verbs)
    verb = verbs.add_parser("study", help="measure a video: cuts, shots, pace, colours, sound and beat, with pictures of every shot")
    verb.add_argument("video", help="a file, a video's name, or name@3 for version 3")
    verb = verbs.add_parser("review", help="what to look at in a finished video: repeated and odd frames, sudden changes, empty stretches, and each comment beside the same moment now")
    verb.add_argument("video", help="a file, a video's name, or name@3 for version 3")
    verb = verbs.add_parser("frames", help="every frame between two moments, on one picture")
    verb.add_argument("video", help="a file, a video's name, or name@3 for version 3")
    verb.add_argument("--from", dest="begin", type=float, required=True)
    verb.add_argument("--to", type=float, required=True)
    verb = verbs.add_parser("compare", help="two videos side by side, and frame by frame when they have the same shape")
    verb.add_argument("first")
    verb.add_argument("second")
    verb = verbs.add_parser("template", help="keep a video as a start for others")
    does = verb.add_subparsers(dest="does", required=True)
    does.add_parser("list")
    keep = does.add_parser("save")
    keep.add_argument("slug")
    keep.add_argument("label")
    keep.add_argument("--says", default="", help="what it is for")
    does.add_parser("drop").add_argument("name")
    verb = verbs.add_parser("style", help="the look of a folder: every new film or poster in it starts with its background, logo, colours and text styles")
    does = verb.add_subparsers(dest="does", required=True)
    does.add_parser("list")
    tells = does.add_parser("show")
    tells.add_argument("folder")
    tells.add_argument("--shape", help="the measures for this shape; left out, for each shape the style has its own for")
    keep = does.add_parser("save", help="give a folder the style in a file, in place of the one it has")
    keep.add_argument("folder")
    keep.add_argument("file", type=Path, help="the style as JSON, with its logo in a media folder beside it")
    does.add_parser("drop").add_argument("folder")
    verb = verbs.add_parser("demo", help="play steps on a web page in a hidden browser and put the recording in the film, with a pointer and zooms; done over, it replaces what the same file of steps made before")
    verb.add_argument("slug")
    verb.add_argument("steps", help="a JSON file of steps")
    verb.add_argument("--into", help="the screen layer to fill; left out, the one these steps made before, or a new one")
    verb.add_argument("--at", type=float, default=0, help="the second of the film a new layer starts at")
    verb.add_argument("--size", default="1280x800", help="the page's size, such as 1280x800 or 390x844")
    verb.add_argument("--captions", action="store_true", help="put what the steps say in a captions layer")
    verb = verbs.add_parser("record", help="play steps in an app that is running, slowed down while it is filmed and at its true speed in the film; the rest is as with demo")
    verb.add_argument("slug")
    verb.add_argument("steps", help="a JSON file of steps, as for demo but without \"open\"")
    verb.add_argument("--page", type=int, required=True, metavar="PORT", help="the app's debugging port: it was started with --remote-debugging-port=PORT")
    verb.add_argument("--window", help="words of the page's title or address, when the app has several")
    verb.add_argument("--slow", type=float, default=6, help="how many times slower the app runs while it is filmed, 1 to 16")
    verb.add_argument("--into", help="the screen layer to fill; left out, the one these steps made before, or a new one")
    verb.add_argument("--at", type=float, default=0, help="the second of the film a new layer starts at")
    verb.add_argument("--captions", action="store_true", help="put what the steps say in a captions layer")
    verb = verbs.add_parser("clip", help="join numbered pictures into a clip in the video's media folder, at a steady speed of movement if asked")
    verb.add_argument("slug")
    verb.add_argument("folder", type=Path, nargs="+", help="a folder of PNG or JPEG pictures of one size, numbered in their names; several are joined one after the other")
    verb.add_argument("--fps", type=int, choices=RATES, required=True)
    verb.add_argument("--name", required=True, help="the clip becomes media/NAME.mp4, in place of one already there")
    verb.add_argument("--along", type=Path, action="append", default=[], help="a file with one number for each picture, how far the movement is there; pictures are picked so that it grows at a steady speed. Once for all folders, or once for each")
    verb.add_argument("--seconds", type=float, help="how long each folder's movement lasts; left out, a frame for each picture")
    verb.add_argument("--soft", type=float, default=0.4, help="the seconds a steady movement takes to come up to its speed, and to stop")
    verb.add_argument("--rest", type=float, default=0, help="seconds each folder's first picture stands still")
    verb.add_argument("--hold", type=float, default=0, help="seconds each folder's last picture stands still")
    verb.add_argument("--fade", type=float, default=0, help="seconds one folder fades into the next, within its rest")
    verb.add_argument("--crop", help="the part to keep, before any turn: 1080x1080 around the middle, or 1080x1080+60+0 from the top left")
    verb.add_argument("--turn", choices=["left", "right"], help="a quarter turn of the finished picture")
    takes_source(verb)
    verb = verbs.add_parser("beats", help="the beats of the film's music, and how far each scene and layer begins from the nearest strong one")
    verb.add_argument("slug")
    verb.add_argument("--snap", action="store_true", help="move each scene's start to the nearest strong beat; without --write it only says what would change")
    verb.add_argument("--most", type=float, default=0.6, help="the most seconds a scene's start may move")
    verb.add_argument("--write", action="store_true", help="with --snap, change the film")
    verb = verbs.add_parser("scene", help="make a scene longer or shorter, and move everything after it along")
    verb.add_argument("slug")
    verb.add_argument("name", help="the scene's name, as `narro check` prints it")
    verb.add_argument("--length", type=float, required=True, help="the seconds it is to last")
    verb = verbs.add_parser("move", help="put a video in a folder of the list, or take it out")
    verb.add_argument("slug")
    verb.add_argument("folder", nargs="?", help="left out, the video goes back to the list itself")
    verb = verbs.add_parser("media", help="the studio's one library of pictures, videos, sounds, fonts and texts: what comes in and what is finished goes here, never to Downloads")
    does = verb.add_subparsers(dest="does", required=True)
    tells = does.add_parser("list", help="what there is: in the library, or with --all also what the videos gave and are made of")
    tells.add_argument("words", nargs="*", help="only what has these words in its name, folder or video")
    tells.add_argument("--folder", help="only this folder of the library, and what is in it")
    tells.add_argument("--kind", choices=["image", "video", "audio", "font", "document"])
    tells.add_argument("--all", action="store_true")
    keep = does.add_parser("add", help="put copies of files in the library, from anywhere or from a video")
    keep.add_argument("files", nargs="+", help="paths, or names that `narro media list --all` shows")
    keep.add_argument("--folder", help="as cavitas or cavitas/launch; made if it is new")
    takes = does.add_parser("use", help="give a video a copy of a file, and print the src for its layer")
    takes.add_argument("slug")
    takes.add_argument("file", help="a name that `narro media list --all` shows")
    goes = does.add_parser("move", help="put a file of the library in another folder")
    goes.add_argument("file")
    goes.add_argument("folder", nargs="?", help="left out, the library itself")
    does.add_parser("path", help="where a file is on this Mac").add_argument("file")
    does.add_parser("drop", help="put a file of the library in the studio's bin").add_argument("file")
    verb = verbs.add_parser("add", help="give a video a file from anywhere, with the script and the data it was made from, and print the src for its layer; done again after a redraw, it goes in place of the one before")
    verb.add_argument("slug")
    verb.add_argument("file", nargs="?", help="a picture, clip, sound or font; one that is in the video's media folder already stays there")
    verb.add_argument("--layer", help="in place of a file: a layer that draws itself, such as html, or words that come from data")
    takes_source(verb)
    verb.add_argument("--command", help="the command that makes it again, as it is run from this folder")
    verb.add_argument("--app", help="the program it came from, such as folio or canvae")
    verb.add_argument("--item", help="what it is there, such as talk/s004/fig:a or board/page/card")
    verb.add_argument("--address", help="the web address it was fetched from")
    verb.add_argument("--title", help="what it shows, in words to find it by")
    verb = verbs.add_parser("trace", help="what made each picture, clip and sound of a film, the line that makes it again, and what has changed since")
    verb.add_argument("video", help="a video's name, name@3 for version 3, or an MP4 that narro exported, wherever it is now")
    verb.add_argument("layer", nargs="?", help="a layer's id, or a file such as media/chart.png; left out, all of them")
    verb.add_argument("--json", action="store_true")
    verb = verbs.add_parser("find", help="where a number, words, a data file or a script is, over all films: the layer and the seconds it is shown")
    verb.add_argument("words", nargs="+", help="all of them have to be met; 0.674 also finds a 0.67412 that rounds to it")
    verb.add_argument("--in", dest="slug", help="only this video")
    verb.add_argument("--most", type=int, default=20, help="answers to print")
    verb.add_argument("--json", action="store_true")
    verb = verbs.add_parser("taste", help="what the person likes and avoids; read it before making anything")
    does = verb.add_subparsers(dest="does")
    keep = does.add_parser("add")
    keep.add_argument("says")
    keep.add_argument("--avoid", action="store_true", help="something to stay away from")
    keep.add_argument("--said", default="", help="the person's own words")
    keep.add_argument("--from", dest="source", default="", help="the video it came from")
    does.add_parser("drop").add_argument("id")
    verbs.add_parser("check", help="read film.json and music.json and say what is wrong").add_argument("slug")
    verb = verbs.add_parser("music", help="give the video music: a style composed to fit it, or a track of your own")
    verb.add_argument("slug")
    verb.add_argument("--style", help="bright, calm, lofi, drive, bold or playful")
    verb.add_argument("--take", type=int, default=1, help="another number, another tune")
    verb.add_argument("--file", help="a track to use instead")
    verb.add_argument("--address", help="with --file, the web address the track came from")
    verb.add_argument("--from", dest="begin", type=float, default=0, help="seconds into the track to start at")
    verb.add_argument("--level", type=float, default=0, help="decibels louder or softer")
    verb.add_argument("--write", action="store_true", help="write every section out, to change its chords, layers and melody")
    verb.add_argument("--off", action="store_true")
    verb = verbs.add_parser("voice", help="speak a line and put it in the film as a voice layer")
    verb.add_argument("slug")
    verb.add_argument("text")
    verb.add_argument("--at", type=float, default=0)
    verb.add_argument("--voice", default="af_heart", help="a voice `narro voices` lists, by its id or its name")
    verb.add_argument("--captions", action="store_true", help="put the words in a captions layer, timed to the voice")
    verb = verbs.add_parser("voices", help="the voices to speak with, the person's own from ElevenLabs first")
    does = verb.add_subparsers(dest="does")
    does.add_parser("connect", help="for the person: type the ElevenLabs key, which goes into the keychain")
    does.add_parser("disconnect")
    verb = verbs.add_parser("export", help="the files to upload, checked for each app")
    verb.add_argument("slug")
    verb.add_argument("--version", type=int)
    verb.add_argument("--cover", type=float, default=0, help="the second to take the cover picture from")
    verb.add_argument("--plain", action="store_true", help="leave out of the MP4 the names and sha256 of what its pictures were made from")
    verb = verbs.add_parser("comments", help="a version's comments as files: a table for a spreadsheet, and markers for DaVinci Resolve and Premiere Pro")
    verb.add_argument("slug")
    verb.add_argument("--version", type=int, help="left out, the newest; 0 is the film as it is in the editor")
    verb = verbs.add_parser("render", help="render the script as the next version")
    verb.add_argument("slug")
    verb.add_argument("--summary", required=True, help="what this version changes, shown to the person")
    verb.add_argument("--draft", action="store_true", help="faster, lower quality")
    verb.add_argument("--whole", action="store_true", help="draw every frame again, also those an earlier version has")
    verb = verbs.add_parser("look", help="frames of a version in one picture, for the agent's own check")
    verb.add_argument("slug")
    verb.add_argument("--at", required=True, help="seconds, separated by commas")
    verb.add_argument("--version", type=int, help="a rendered version; left out, the film as it is now, without a render")
    verb.add_argument("--out", type=Path, help="the picture to write; left out, one in the video's stills folder, in place of the last")
    verb = verbs.add_parser("notes", help="the person's open notes, each with its frame as a picture")
    verb.add_argument("slug")
    verb.add_argument("--all", action="store_true")
    verb.add_argument("--context", action="store_true", help="first the film itself, for an agent that joins it: scenes, what is shown when, the data behind it, versions, and what was asked before")
    verb = verbs.add_parser("reply", help="answer a note")
    verb.add_argument("slug")
    verb.add_argument("note")
    verb.add_argument("text")
    verb.add_argument("--fixed", action="store_true", help="fixed in the newest version; only the person marks it done")
    verb = verbs.add_parser("ask", help="pin a question for the person to a moment")
    verb.add_argument("slug")
    verb.add_argument("text")
    verb.add_argument("--at", type=float, help="seconds; left out, it is about the whole video")
    verb = verbs.add_parser("wait", help="block until the person sends notes")
    verb.add_argument("slug", nargs="?")
    verbs.add_parser("list", help="every video")
    verbs.add_parser("open", help="open the reviewer on the person's screen").add_argument("slug", nargs="?")
    verbs.add_parser("link", help="print the reviewer's address").add_argument("slug", nargs="?")
    verbs.add_parser("serve", help="run the reviewer in the foreground")
    verbs.add_parser("setup", help="get the browser that draws the frames")
    verbs.add_parser("stop", help="stop the reviewer")
    verbs.add_parser("doctor", help="check the paths in the config")
    return top


def set_music(args, settings: dict, studio: Studio) -> None:
    from . import film as films
    from . import sound
    script = studio.folder(args.slug) / "script"
    film = studio.film(args.slug)
    if args.off:
        score = None
    elif args.file:
        source = Path(args.file)
        (script / "music").mkdir(exist_ok=True)
        target = script / "music" / source.name
        if source.resolve() != target.resolve():
            target.write_bytes(source.read_bytes())
        if args.address:
            trace.keep(studio, trace.place_of(target), "address", target, was=source, address=trace.clean_address(args.address))
        else:
            trace.carry(studio, source, target)
        score = {
            "file": f"music/{source.name}",
            "start": args.begin,
            "level": args.level,
        }
    else:
        score = {
            "style": args.style or "bright",
            "seed": args.take,
            "level": args.level,
        }
    before = sound.read_score(script)
    if score and before and before.get("hits"):
        score["hits"] = before["hits"]
    if score and args.write and "style" in score:
        newest = film or studio.version(args.slug)
        score = sound.resolve(score, newest["duration"], films.scenes_of(film) if film else newest["scenes"])
    studio.set_music(args.slug, score)
    changed(settings, args.slug)
    print("No music." if score is None else script / "music.json")


def tell_beats(args, settings: dict, studio: Studio) -> None:
    from . import beats as pulse
    from . import film as films
    from . import sound
    film = studio.film(args.slug)
    script = studio.folder(args.slug) / "script"
    score = sound.read_score(script)
    if film is None or score is None:
        raise Refused(f"{args.slug} has no {'layers' if film is None else 'music'}, so there is nothing to compare.")
    found = pulse.track_beats(settings, script, score, film["duration"], films.scenes_of(film))
    if args.snap:
        return snap_scenes(args, settings, studio, film, score, found)
    if args.write:
        raise Refused("--write goes with --snap.")
    told = pulse.distances(film, found)
    gaps = []
    for index in range(1, len(found)):
        gaps.append(found[index][0] - found[index - 1][0])
    print(f"{len(found)} beats, {min(gaps):.2f} to {max(gaps):.2f} s apart. * is a strong one.")
    for index in range(0, len(found), BEATS_A_LINE):
        print(" ".join(f"{moment:7.2f}{'*' if strong else ' '}" for moment, strong in found[index : index + BEATS_A_LINE]))
    print("\nstart, distance to the nearest strong beat, and that beat; what begins with its scene is not repeated")
    for kind, name, start, beat in told:
        print(f"{'' if kind == 'scene' else '    '}{start:7.2f} s  {start - beat:+.2f} s  {beat:7.2f}  {kind} {name}")


def snap_scenes(args, settings: dict, studio: Studio, film: dict, score: dict, beats: list) -> None:
    from . import film as films
    from . import render as engine
    from .beats import snap
    if "file" not in score and "bpm" not in score:
        raise Refused("This music is composed to fit the scenes, so its beats move when they do. Put a \"bpm\" in music.json to hold them.")
    holds = {}
    for layer in film["layers"]:
        clip = studio.folder(args.slug) / "script" / layer.get("src", "-")
        if films.moving_picture(layer) and clip.exists():
            holds[layer["id"]] = (engine.media_facts(settings, clip)["duration"] - layer["from"]) / layer.get("speed", 1)
    hits = score.get("hits", [])
    edits, moved, told, notes = snap(film, hits, beats, args.most, holds)
    print("scene's start, where it goes, and what is left to the strong beat")
    for name, was, now, beat, says in told:
        print(f"{was:7.2f} s  {now:7.2f} s  {round(now - beat, 2) + 0.0:+.2f} s  {name}{': ' if says else ''}{'; '.join(says)}")
    for note in notes:
        print(note)
    length = films.change(film, edits)["duration"]
    print(f"The film lasts {length:g} s, {length - film['duration']:+.2f} s.")
    if not args.write:
        print("Nothing is changed yet. Add --write to do it.")
    elif edits:
        studio.edit(args.slug, edits)
        if hits:
            studio.set_music(args.slug, dict(score, hits=moved))
        changed(settings, args.slug)


def change_scene(args, settings: dict, studio: Studio) -> None:
    from . import film as films
    from . import render as engine
    from . import sound
    from .retime import resize
    film = studio.film(args.slug)
    if film is None:
        raise Refused(f"{args.slug} is a page of its own, so its scenes are changed in its script.")
    script = studio.folder(args.slug) / "script"
    score = sound.read_score(script)
    sound.resolve(score, film["duration"], films.scenes_of(film))
    hits = score.get("hits", []) if score else []
    edits, moved, met = resize(film, hits, args.name, args.length)
    studio.edit(args.slug, edits)
    if hits:
        studio.set_music(args.slug, dict(score, hits=moved))
    changed(settings, args.slug)
    film = studio.film(args.slug)
    for scene in films.scenes_of(film):
        print(f"{scene['start']:6.2f} s  {scene['name']}, {scene['duration']:g} s")
    for says, layers in (
        ("shown until the scene's new end", met["longer"]),
        ("ran across the scene's end, so longer or shorter", met["stretched"]),
        ("ran across the scene's end, so cut in two there", met["cut"]),
        ("lay in the time taken out, so removed", met["removed"]),
        ("locked, so not moved", met["locked"]),
    ):
        if layers:
            print(f"{says}: {', '.join(layers)}")
    for layer in film["layers"]:
        if layer["id"] in met["longer"] and films.moving_picture(layer) and (script / layer["src"]).exists():
            left = engine.media_facts(settings, script / layer["src"])["duration"] - layer["from"] - (layer["end"] - layer["start"]) * layer.get("speed", 1)
            if left < -1 / film["fps"]:
                print(f"{layer['id']} has no pictures for its last {-left:.2f} s: make {layer['src']} longer, or end the layer sooner")
    if score and score.get("sections"):
        print("The music is written out in sections, which do not follow the scenes: change their beats in music.json.")


def find_video(settings: dict, studio: Studio, asked: str) -> Path:
    path = Path(asked).expanduser()
    if path.is_file():
        return path
    slug, _, number = asked.partition("@")
    if number and not number.isdigit():
        raise Refused(f"{asked}: a version is a number, as in {slug}@3.")
    version = studio.version(slug, int(number) if number else None)
    if not version["v"]:
        raise Refused(f"{slug} has no version yet. `narro render {slug}` makes one.")
    return studio.version_folder(slug, version["v"]) / "video.mp4"


def earlier_take(settings: dict, studio: Studio, slug: str, name: str, into) -> tuple:
    """The screen layer to fill and the seconds of the take it holds, when the same file of steps made it."""
    from .render import media_facts
    film = studio.film(slug)
    if film is None:
        raise Refused("This video is a page of its own, so it takes no layers.")
    held = {}
    for layer in film["layers"]:
        if layer["type"] == "screen" and layer["src"].startswith(f"media/{name}"):
            held[layer["id"]] = studio.folder(slug) / "script" / layer["src"]
    if not into and len(held) > 1:
        raise Refused(f"These steps are in {len(held)} layers of {slug}: {', '.join(held)}. Say which to fill with --into.")
    into = into or next(iter(held), None)
    was = held.get(into)
    return into, media_facts(settings, was)["duration"] if was and was.exists() else None


def study_room(studio: Studio, *asked) -> Path:
    from .library import room
    names = []
    for each in asked:
        name = Path(each).stem if Path(each).is_file() else each
        names.append(re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[-60:] or "video")
    folder = room(studio) / "studies" / "-to-".join(names)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def tell_kept_taste(studio: Studio) -> None:
    from .library import tell_taste
    said = tell_taste(studio)
    if said:
        print(f"\nThe person's taste:\n{said}")


def tell_style(studio: Studio, folder: str, shape=None) -> None:
    from . import library, styles
    folder = library.folder_name(studio, folder)
    style = library.style_of(studio, folder)
    if style is None:
        raise Refused(f"The folder {folder} has no style. `narro style list` shows those that have one.")
    print(f"The style of {folder}, {library.style_folder(studio, folder) / 'style.json'}\n{styles.tell(style, shape)}")


def tell_media(args, settings: dict, studio: Studio) -> None:
    from . import media
    if args.does == "list":
        inside = args.folder.strip("/") if args.folder else None
        if inside:
            media.folder_at(studio, inside)
        shown = 0
        for each in media.everything(studio)["files"]:
            about = f"{each['id']} {each['video'] or ''}".casefold()
            if each["place"] != "library" and (inside or not args.all):
                continue
            if inside and not f"{each['folder']}/".startswith(f"{inside}/"):
                continue
            if args.kind and each["kind"] != args.kind or not all(word.casefold() in about for word in args.words):
                continue
            shown += 1
            print(f"{each['id']}  {each['kind']}, {trace.size_of(each['bytes'])}")
        if not shown:
            print("Nothing like that. `narro media list --all` shows also what the videos gave and are made of." if not args.all else "Nothing like that.")
        return
    if args.does == "path":
        print(media.find(studio, args.file))
        return
    if args.does == "use":
        path = media.use(studio, args.slug, args.file)
        print(f"media/{path.name}")
        return
    if args.does == "add":
        for name in args.files:
            path = Path(name).expanduser()
            if not path.is_file():
                path = media.find(studio, name)
            print(media.add(studio, path, args.folder).relative_to(studio.root))
    elif args.does == "move":
        print(media.move(studio, args.file, args.folder).relative_to(studio.root))
    else:
        media.drop(studio, args.file)
    tell(settings, {"type": "media"})


def add_source(args, settings: dict, studio: Studio) -> None:
    """A file, or a layer that draws itself, with what made it."""
    from . import media
    if bool(args.file) == bool(args.layer):
        raise Refused("Name a file to take in, or with --layer a layer that draws itself.")
    if args.item and not args.app:
        raise Refused("--item goes with --app, the program it is in.")
    app = {
        "name": args.app,
        "item": trace.travelling(args.item or "", Path.cwd(), {}),
    }
    made = {
        "script": args.script,
        "data": args.data,
        "command": args.command,
        "app": app if args.app else None,
        "address": trace.clean_address(args.address) if args.address else None,
        "title": args.title,
    }
    if args.file:
        path, record = media.take(studio, args.slug, Path(args.file), **made)
        place = trace.place_of(path)
        print(f"media/{path.name}")
    else:
        film = studio.film(args.slug)
        layer = None
        for each in film["layers"] if film else []:
            if each["id"] == args.layer:
                layer = each
        if not layer:
            raise Refused(f"There is no layer {args.layer} in {args.slug}. `narro check {args.slug}` lists the layers.")
        if not (args.script or args.data or args.app or args.address):
            raise Refused("Say what the layer comes from: --script, --data, --app or --address.")
        place = trace.place_of_layer(studio.folder(args.slug) / "script", args.layer)
        kind = "script" if args.script else "app" if args.app else "address" if args.address else "data"
        record = trace.keep(studio, place, kind, layer=layer, **made)
        print(f"layer {args.layer}")
    print(trace.made_by(record))
    if record.get("kept"):
        print(f"kept with the film: {', '.join(record['kept'].values())}")
    for name in trace.home_named_in(place, record):
        print(f"{name} names your home folder, and its copy goes where the film goes.")
    if record["kind"] == "script" and not record.get("command"):
        print("No command is recorded, so nothing can say how to make it again: --command \"python chart.py\"")
    if record["kind"] in trace.UNTRACED:
        print("Untraced: give --script and --data, or --app, or --address.")
    changed(settings, args.slug)


def tell_sealed(args, path: Path) -> None:
    """What an exported MP4 says of itself, without the film it came from."""
    said = trace.sealed(path)
    if not said:
        raise Refused(f"{path.name} does not say what it was made from. narro writes that into the MP4s it exports; an app that a video went through may have taken it out.")
    found = []
    for entry in said["shown"]:
        if not args.layer or args.layer in {entry.get("layer"), entry.get("file")}:
            found.append(entry)
    if not found:
        raise Refused(f"{path.name} says nothing of {args.layer}.")
    if args.json:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return
    for entry in found:
        print("\n".join(trace.tell_sealed(entry)))


def tell_trace(args, studio: Studio) -> None:
    path = Path(args.video).expanduser()
    if path.is_file() and path.suffix.lower() == ".mp4":
        return tell_sealed(args, path)
    slug, _, number = args.video.partition("@")
    if number and not number.isdigit():
        raise Refused(f"{args.video}: a version is a number, as in {slug}@3.")
    if number:
        studio.version(slug, int(number))
    found = trace.entries(studio, slug, int(number) if number else None)
    if args.layer:
        found = [entry for entry in found if args.layer in {entry["layer"], entry["file"]}]
        film = trace.film_of(studio, slug, int(number) if number else None)
        layers = {layer["id"] for layer in film["layers"]} if film else set()
        if not found and args.layer in layers:
            raise Refused(f"{args.layer} shows no file, and nothing says what its content comes from. `narro add {slug} --layer {args.layer} --data FILE` keeps it.")
        if not found:
            raise Refused(f"There is no layer or file {args.layer} in {args.video}. `narro trace {args.video}` lists them.")
    if args.json:
        print(json.dumps(found, indent=1, ensure_ascii=False))
        return
    for entry in found:
        print("\n".join(trace.tell(entry)))
    if not found:
        print("No layer shows a file, and none has a record of its own.")


def tell_found(args, studio: Studio) -> None:
    from . import find
    found = find.look(studio, args.words, args.slug)
    if args.json:
        answer = {
            "found": found[: args.most],
            "more": max(0, len(found) - args.most),
        }
        print(json.dumps(answer, indent=1, ensure_ascii=False))
        return
    for hit in found[: args.most]:
        print(find.tell(hit))
    if len(found) > args.most:
        print(f"{len(found) - args.most} more: --most {len(found)}, or another word.")
    if not found:
        print("Nothing like that.")


def run(args, settings: dict) -> None:
    from . import render as engine
    studio = Studio(settings["studio"])
    if args.verb == "bank":
        return bank.run(args, studio.root)
    if args.verb == "new":
        from . import library
        film = library.begin(studio, args.slug, args.title, args.shape, "poster" if args.poster else "video", args.template, args.folder)
        if args.fps:
            studio.edit(args.slug, [{
                "do": "film",
                "set": {
                    "fps": args.fps,
                },
            }])
        print(film)
        tell(settings, {"type": "library"})
        tell(settings, {"type": "videos"})
        if library.style_for(studio, args.slug):
            print()
            tell_style(studio, args.folder, studio.film(args.slug)["shape"])
        tell_kept_taste(studio)
    elif args.verb == "study":
        from . import study
        video = find_video(settings, studio, args.video)
        print(study.tell_study(study.study(settings, video, study_room(studio, args.video))))
        written = video.parent / "version.json"
        if written.exists():
            print("Its scenes as written, for changes too soft to count as cuts:")
            for scene in json.loads(written.read_text())["scenes"]:
                print(f"  {scene['start']:6.2f} s  {scene['name']}, {scene['duration']:g} s")
    elif args.verb == "review":
        from . import review
        video = find_video(settings, studio, args.video)
        slug = "" if Path(args.video).expanduser().is_file() else args.video.partition("@")[0]
        version = studio.version(slug, int(video.parent.name[1:])) if slug else None
        print(review.tell(review.review(settings, video, study_room(studio, args.video), studio, slug, version)))
    elif args.verb == "frames":
        from . import study
        video = find_video(settings, studio, args.video)
        print(study.frames(settings, video, args.begin, args.to, study_room(studio, args.video) / f"frames-{args.begin:g}-{args.to:g}.png"))
    elif args.verb == "compare":
        from . import study
        first, second = find_video(settings, studio, args.first), find_video(settings, studio, args.second)
        print(study.tell_compare(study.compare(settings, first, second, study_room(studio, args.first, args.second))))
    elif args.verb == "template":
        from . import library
        if args.does == "save":
            print(library.save_template(studio, args.slug, args.label, args.says))
        elif args.does == "drop":
            library.drop_template(studio, args.name)
        else:
            for each in library.templates(studio):
                print(f"{each['name']}: {each['label']}, {each['film']['kind']}, {each['film']['shape']}, {each['film']['duration']:g} {'pages' if each['film']['kind'] == 'poster' else 's'}{'. ' + each['says'] if each['says'] else ''}")
        tell(settings, {"type": "library"})
    elif args.verb == "media":
        tell_media(args, settings, studio)
    elif args.verb == "add":
        add_source(args, settings, studio)
    elif args.verb == "trace":
        tell_trace(args, studio)
    elif args.verb == "find":
        tell_found(args, studio)
    elif args.verb == "style":
        from . import library
        if args.does == "list":
            print("\n".join(library.styled(studio)) or "No folder has a style yet. `narro style save FOLDER FILE.json` gives it one.")
        elif args.does == "show":
            tell_style(studio, args.folder, args.shape)
        elif args.does == "save":
            tell_style(studio, library.save_style(studio, args.folder, args.file.expanduser()))
        else:
            library.drop_style(studio, library.folder_name(studio, args.folder))
        if args.does in {"save", "drop"}:
            tell(settings, {"type": "library"})
    elif args.verb in {"demo", "record"}:
        from . import demo, live
        width, _, height = getattr(args, "size", "0x0").partition("x")
        if not width.isdigit() or not height.isdigit():
            raise Refused("--size is a width and a height, such as 1280x800.")
        media = studio.folder(args.slug) / "script" / "media"
        media.mkdir(exist_ok=True)
        steps = demo.read_steps(args.steps, args.verb == "demo")
        name = demo.name_of(args.steps)
        into, was = earlier_take(settings, studio, args.slug, name, args.into)
        take = f"{name}{new_id()[:6]}"
        if args.verb == "record":
            made = live.film_app(settings, args.page, steps, media, take, args.slow, args.window)
        else:
            made = demo.play(settings, steps, media, take, (int(width), int(height)))
        try:
            layer = studio.fill_screen(args.slug, made, into, args.at, args.captions, was)
            opens, pages = demo.opened(steps)
            clip = media / Path(made["src"]).name
            trace.keep(studio, trace.place_of(clip), "steps", clip, script=args.steps, data=pages, command=as_typed(args.slug), opens=opens)
        finally:
            used = engine.named_media(studio.film(args.slug))
            for take in media.glob(f"{name}*.mp4"):
                if f"media/{take.name}" not in used:
                    take.unlink()
                    trace.forget(take)
        print(f"{layer['id']}: {layer['start']:g} to {layer['end']:g} s, {len(layer['clicks'])} clicks, {len(layer['zooms'])} zooms")
        if made.get("says"):
            print(made["says"])
    elif args.verb == "clip":
        if not SLUG.match(args.name):
            raise Refused("A clip's name is lower-case letters, digits and hyphens, without .mp4.")
        media = studio.folder(args.slug) / "script" / "media"
        media.mkdir(exist_ok=True)
        from .clip import join_pictures, numbered
        says = join_pictures(settings, args.folder, args.fps, media / f"{args.name}.mp4", args.crop, args.turn, alongs=args.along, seconds=args.seconds, soft=args.soft, rest=args.rest, hold=args.hold, fade=args.fade)
        clip = media / f"{args.name}.mp4"
        pictures = []
        for folder in args.folder:
            pictures.append(f"{len(numbered(folder))} pictures of {folder.resolve().name}")
        trace.keep(studio, trace.place_of(clip), "script" if args.script else "pictures", clip, script=args.script, data=[*args.data, *args.along], command=as_typed(args.slug), pictures=", ".join(pictures))
        print(clip, *says, sep="\n")
    elif args.verb == "beats":
        tell_beats(args, settings, studio)
    elif args.verb == "scene":
        change_scene(args, settings, studio)
    elif args.verb == "move":
        from .library import move
        move(studio, args.slug, args.folder)
        tell(settings, {"type": "library"})
        tell(settings, {"type": "videos"})
    elif args.verb == "taste":
        from . import library
        if args.does == "add":
            print(library.add_taste(studio, args.says, args.avoid, args.said, args.source)["id"])
        elif args.does == "drop":
            library.drop_taste(studio, args.id)
        else:
            print(library.tell_taste(studio) or "Nothing kept yet. `narro taste add` keeps what the person says they like.")
        tell(settings, {"type": "library"})
    elif args.verb == "check":
        from . import film as films
        from . import sound
        film = studio.film(args.slug)
        if film is None:
            raise Refused(f"{args.slug} is a page of its own; `narro render` checks it.")
        engine.used_media(film, studio.folder(args.slug) / "script")
        score = sound.resolve(sound.read_score(studio.folder(args.slug) / "script"), film["duration"], films.scenes_of(film))
        for scene in films.scenes_of(film):
            print(f"{scene['start']:6.2f} s  {scene['name']}, {scene['duration']:g} s")
        for layer in film["layers"]:
            print(f"  {layer['start']:6.2f} to {layer['end']:.2f}  {layer['type']:8} {layer['id']}{'  hidden' if layer.get('hidden') else ''}{'  past the end' if layer['start'] >= film['duration'] else ''}")
        if score and "bpm" in score:
            print(f"music: {score['style']}, {score['bpm']:g} bpm, {score['key']}, a beat every {60 / score['bpm']:.3f} s")
        for line in trace.notes(args.slug, trace.entries(studio, args.slug)):
            print(line)
        from . import library, styles
        try:
            style = library.style_for(studio, args.slug)
            for line in styles.strays(film, style) if style else []:
                print(line)
        except Refused as reason:
            print(reason)
    elif args.verb == "music":
        set_music(args, settings, studio)
    elif args.verb == "voices":
        from . import voice as voices
        if args.does == "connect":
            import getpass
            voices.keep_key(settings, getpass.getpass("ElevenLabs API key: "))
        elif args.does == "disconnect":
            voices.forget_key()
        offered = voices.offered(settings)
        for title, group in (("Your own", offered["mine"]), ("ElevenLabs", offered["eleven"]), ("On this machine", offered["local"])):
            for each in group:
                print(f"{title}: {each['name']}  {each['id']}")
        if offered["trouble"]:
            print(offered["trouble"])
        elif not offered["connected"]:
            print("ElevenLabs is not connected. The person connects it in the editor, under Music, Voice.")
    elif args.verb == "voice":
        from . import film as films
        from . import voice as voices
        chosen = voices.find(settings, args.voice)
        media = studio.folder(args.slug) / "script" / "media"
        media.mkdir(exist_ok=True)
        name = f"voice-{new_id()[:6]}"
        spoken = media / f"{name}.{'mp3' if chosen.startswith('eleven:') else 'wav'}"
        lines = voices.speak(settings, args.text, chosen, spoken)
        trace.keep(studio, trace.place_of(spoken), "voice", spoken, voice=chosen, words=args.text)
        length = engine.media_facts(settings, spoken)["duration"]
        film = studio.film(args.slug)
        layer = {
            "id": name,
            "name": args.text[:40],
            "type": "audio",
            "start": args.at,
            "end": round(args.at + length, 3),
            "src": f"media/{spoken.name}",
            "voice": True,
        }
        edits = [{
            "do": "add",
            "layer": layer,
            "at": len(film["layers"]),
        }]
        if args.captions:
            edits.append({
                "do": "add",
                "layer": films.spoken_captions(film, layer, lines),
                "at": 0,
            })
        studio.edit(args.slug, edits)
        print(f"{name}: {args.at:g} to {layer['end']:g} s")
    elif args.verb == "export":
        made = engine.export(settings, studio, args.slug, args.version, args.cover, args.plain)
        for check in made["checks"]:
            print(f"{check['place']}: {check['says']}")
        for path in made["files"]:
            print(path)
        film = studio.film(args.slug)
        if film and film["kind"] == "video" and args.version is None and studio.version(args.slug).get("revision") != studio.revision(args.slug):
            print(f"The film has changed since that version. `narro render {args.slug}` makes a new one to export.")
    elif args.verb == "comments":
        from . import comments
        made = comments.export(settings, studio, args.slug, args.version)
        print(f"{made['comments']} comments on version {made['v']}")
        for path in made["files"]:
            print(path)
    elif args.verb == "render":
        from . import film as films
        def progress(percent):
            tell(settings, {
                "type": "render",
                "slug": args.slug,
                "percent": percent,
            })
        try:
            version = engine.render(settings, studio, args.slug, args.summary, args.draft, progress, args.whole)
        finally:
            progress(None)
        changed(settings, args.slug)
        if version["reused"]:
            print(f"Only the sound changed, so the picture is version {version['reused']}'s.")
        elif version["whole"]:
            print(f"The whole film was drawn, because {version['whole']}.")
        for scene, drawn in zip(version["scenes"], version["drawn"]):
            frames = films.frame_at(version, scene["start"] + scene["duration"]) - films.frame_at(version, scene["start"])
            print(f"{scene['name']}: {f'drew {drawn} of {frames} frames' if drawn else 'as before'}")
        print(f"Version {version['v']}: {version['duration']:.2f} s, {version['frames']} frames at {version['fps']:g} fps, {version['width']}x{version['height']}")
        print(studio.version_folder(args.slug, version["v"]) / "video.mp4")
    elif args.verb == "look":
        moments = [float(moment) for moment in args.at.split(",")]
        target = studio.folder(args.slug) / "stills" / f"look-{'v' + format(args.version, '03d') if args.version else 'now'}.png"
        target.parent.mkdir(exist_ok=True)
        if args.out:
            target = args.out.expanduser()
        with tempfile.TemporaryDirectory(dir=studio.root) as temporary:
            pictures = []
            if args.version:
                version = studio.version(args.slug, args.version)
                video = studio.version_folder(args.slug, version["v"]) / "video.mp4"
                for index, seconds in enumerate(moments):
                    path = engine.still(settings, video, version, round(seconds * version["fps"]), Path(temporary) / f"{index}.png")
                    pictures.append((seconds, path))
            else:
                pictures = list(zip(moments, engine.glimpse(settings, studio, args.slug, moments, Path(temporary))))
            print(engine.sheet(pictures, target))
    elif args.verb == "notes":
        if args.context:
            from . import find
            try:
                print(find.tell_film(studio, args.slug))
            except Refused as reason:
                print(f"The film cannot be told: {reason}")
        print_notes(settings, studio, args.slug, args.all)
        tell_kept_taste(studio)
    elif args.verb == "reply":
        with studio.talk(args.slug) as talk:
            note = studio.find_note(talk, args.note)
            studio.add_reply(talk, args.slug, "agent", {
                "id": new_id(),
                "note": note["id"],
                "text": args.text,
            })
            if args.fixed:
                newest = studio.version(args.slug)["v"] if note["v"] else (studio.versions(args.slug) or [{"v": 0}])[-1]["v"]
                if note["v"] and newest <= note["v"]:
                    raise Refused(f"The note is on version {note['v']}, the newest. Render the fix first, then mark it fixed.")
                note["status"] = "fixed"
                note["fixed_in"] = newest
        changed(settings, args.slug)
    elif args.verb == "ask":
        version = studio.version(args.slug, None if studio.versions(args.slug) else 0)
        with studio.talk(args.slug) as talk:
            studio.add_note(talk, args.slug, "agent", {
                "id": new_id(),
                "v": version["v"],
                "frame": None if args.at is None else round(args.at * version["fps"]),
                "text": args.text,
            })
        changed(settings, args.slug)
    elif args.verb == "wait":
        wait(settings, studio, args.slug)
        print("Guide: narro skill", file=sys.stderr)
    elif args.verb == "list":
        for video in studio.list():
            print(f"{video['slug']}  {video['title']}")
    elif args.verb in {"open", "link"}:
        if args.slug:
            studio.folder(args.slug)
        url = start(settings) + (f"v/{args.slug}" if args.slug else "")
        if args.verb == "link" or not settings["open_command"]:
            print(url)
        else:
            sys.exit(subprocess.run([*settings["open_command"], url]).returncode)
    elif args.verb == "serve":
        from .server import serve
        serve(settings)
    elif args.verb == "setup":
        set_up(settings)
    elif args.verb == "stop":
        stop(settings)
    elif args.verb == "doctor":
        doctor(settings)


def main() -> None:
    args = parser().parse_args()
    try:
        if args.verb == "skill":
            print(skill.text(args.topic), end="")
        else:
            run(args, load())
    except (Refused, ConfigError) as reason:
        sys.exit(f"{reason}{skill.pointer(args.verb)}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
