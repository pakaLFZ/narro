"""rushes: write a video as a script, render it, and work through the person's notes on it."""
import argparse
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import render as engine
from . import server as reviewer
from .config import ConfigError, load
from .store import Refused, Studio, new_id, now

START_SECONDS = 10


def address(settings: dict):
    path = reviewer.server_file(settings["studio"])
    if not path.exists():
        return None
    kept = json.loads(path.read_text())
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
    url = running(settings)
    if url:
        return url
    log = open(Path(settings["studio"]) / ".server.log", "a")
    process = subprocess.Popen([sys.executable, "-m", "rushes.cli", "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline and process.poll() is None:
        url = running(settings)
        if url:
            return url
        time.sleep(0.1)
    raise Refused(f"The reviewer did not start; {log.name} says why. If port {settings['port']} is taken, change \"port\" in the config.")


def clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{seconds % 60:05.2f}"


def print_notes(settings: dict, studio: Studio, slug: str, everything: bool) -> None:
    with studio.talk(slug) as talk:
        talk["read"] = now()
    if talk["approved"]:
        print(f"The person approved version {talk['approved']}.")
    shown = 0
    for note in talk["notes"]:
        if not everything and (note["status"] != "open" or not note["sent"]):
            continue
        shown += 1
        version = studio.version(slug, note["v"])
        print(f"\n[{note['id'][:8]}] {note['status']}, by {note['by']}, on version {note['v']}")
        if note["frame"] is None:
            print("  about the whole video")
        else:
            seconds = note["frame"] / version["fps"]
            until = f" to {clock(note['end'] / version['fps'])} (frame {note['end']})" if note["end"] else ""
            print(f"  at {clock(seconds)} (frame {note['frame']}){until}")
            for scene in version["scenes"]:
                if scene["start"] <= seconds < scene["start"] + scene["duration"]:
                    print(f"  scene: {scene['name']}")
            folder = studio.version_folder(slug, note["v"])
            picture = studio.folder(slug) / "stills" / f"note-{note['id'][:8]}.png"
            if not picture.exists():
                engine.still(settings, folder / "video.mp4", version, note["frame"], picture, note["drawing"])
            print(f"  frame{' with their drawing' if note['drawing'] else ''}: {picture}")
        print(f"  {note['text']}")
        for reply in note["replies"]:
            print(f"    {reply['by']}: {reply['text']}")
    if not shown:
        print("No open notes.")


def wait(settings: dict, studio: Studio, slug) -> None:
    """Blocks on the server's stream until the person presses Send; no polling."""
    url = start(settings)
    names = [slug] if slug else [video["slug"] for video in studio.list()]
    with request(url + "wait", timeout=None) as stream:
        for name in names:
            if studio.unread(name):
                print(f"{name}: the person sent notes. Read them with: rushes notes {name}")
                return
        for line in stream:
            if not line.startswith(b"data: "):
                continue
            event = json.loads(line[6:])
            if event.get("type") == "sent" and slug in {None, event["slug"]}:
                print(f"{event['slug']}: the person sent notes. Read them with: rushes notes {event['slug']}")
                return
    raise Refused("The reviewer stopped while waiting. `rushes wait` starts it again.")


def doctor(settings: dict) -> None:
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


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="rushes", description=__doc__)
    verbs = top.add_subparsers(dest="verb", required=True)
    verb = verbs.add_parser("new", help="start a video from the starter script")
    verb.add_argument("slug")
    verb.add_argument("--title", required=True)
    verb = verbs.add_parser("render", help="render the script as the next version")
    verb.add_argument("slug")
    verb.add_argument("--summary", required=True, help="what this version changes, shown to the person")
    verb.add_argument("--draft", action="store_true", help="faster, lower quality")
    verb = verbs.add_parser("look", help="frames of a version in one picture, for the agent's own check")
    verb.add_argument("slug")
    verb.add_argument("--at", required=True, help="seconds, separated by commas")
    verb.add_argument("--version", type=int)
    verb = verbs.add_parser("notes", help="the person's open notes, each with its frame as a picture")
    verb.add_argument("slug")
    verb.add_argument("--all", action="store_true")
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
    verbs.add_parser("doctor", help="check the paths in the config")
    return top


def run(args, settings: dict) -> None:
    studio = Studio(settings["studio"])
    if args.verb == "new":
        folder = studio.create(args.slug, args.title)
        print(engine.new_script(settings, folder, args.title))
    elif args.verb == "render":
        def progress(percent):
            tell(settings, {
                "type": "render",
                "slug": args.slug,
                "percent": percent,
            })
        try:
            version = engine.render(settings, studio, args.slug, args.summary, args.draft, progress)
        finally:
            progress(None)
        changed(settings, args.slug)
        print(f"Version {version['v']}: {version['duration']:.2f} s, {version['frames']} frames at {version['fps']:g} fps, {version['width']}x{version['height']}")
        print(studio.version_folder(args.slug, version["v"]) / "video.mp4")
    elif args.verb == "look":
        version = studio.version(args.slug, args.version)
        video = studio.version_folder(args.slug, version["v"]) / "video.mp4"
        target = studio.folder(args.slug) / "stills" / f"look-v{version['v']:03d}.png"
        with tempfile.TemporaryDirectory() as temporary:
            pictures = []
            for index, moment in enumerate(args.at.split(",")):
                seconds = float(moment)
                path = engine.still(settings, video, version, round(seconds * version["fps"]), Path(temporary) / f"{index}.png")
                pictures.append((seconds, path))
            target.parent.mkdir(exist_ok=True)
            print(engine.sheet(pictures, target))
    elif args.verb == "notes":
        print_notes(settings, studio, args.slug, args.all)
    elif args.verb == "reply":
        with studio.talk(args.slug) as talk:
            note = studio.find_note(talk, args.note)
            studio.add_reply(talk, "agent", {
                "id": new_id(),
                "note": note["id"],
                "text": args.text,
            })
            if args.fixed:
                newest = studio.version(args.slug)["v"]
                if newest <= note["v"]:
                    raise Refused(f"The note is on version {note['v']}, the newest. Render the fix first, then mark it fixed.")
                note["status"] = "fixed"
                note["fixed_in"] = newest
        changed(settings, args.slug)
    elif args.verb == "ask":
        version = studio.version(args.slug)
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
        reviewer.serve(settings)
    elif args.verb == "doctor":
        doctor(settings)


def main() -> None:
    args = parser().parse_args()
    try:
        run(args, load())
    except (Refused, ConfigError) as reason:
        sys.exit(str(reason))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
