"""The reviewer's server: loopback only, every address behind one secret, video served in ranges."""
import json
import mimetypes
import os
import queue
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .store import Refused, Studio

WEB = Path(__file__).parent / "web"
MAX_BODY = 4_000_000
CHUNK = 262_144
HEARTBEAT_SECONDS = 20


def server_file(studio_root) -> Path:
    return Path(studio_root) / ".server.json"


def keep_secret(studio_root, port: int) -> str:
    path = server_file(studio_root)
    secret = json.loads(path.read_text())["secret"] if path.exists() else secrets.token_urlsafe(18)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as file:
        json.dump({
            "secret": secret,
            "port": port,
            "pid": os.getpid(),
        }, file)
    return secret


class Hub:
    """Who is listening. A page hears every change; an agent waits for the person to send."""

    def __init__(self):
        self.lock = threading.Lock()
        self.listeners = {}

    def join(self, role: str) -> queue.Queue:
        inbox = queue.Queue()
        with self.lock:
            self.listeners[inbox] = role
        self.tell(self.presence())
        return inbox

    def leave(self, inbox) -> None:
        with self.lock:
            self.listeners.pop(inbox, None)
        self.tell(self.presence())

    def presence(self) -> dict:
        with self.lock:
            listening = "agent" in self.listeners.values()
        return {
            "type": "presence",
            "listening": listening,
        }

    def tell(self, event: dict) -> None:
        with self.lock:
            inboxes = list(self.listeners)
        for inbox in inboxes:
            inbox.put(event)


def make_handler(studio: Studio, secret: str, hub: Hub):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def answer(self, status: int, body: bytes, kind: str, cache: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def answer_json(self, value, status: int = 200) -> None:
            self.answer(status, json.dumps(value).encode(), "application/json")

        def route(self):
            path = urlsplit(self.path).path
            first, _, rest = path.lstrip("/").partition("/")
            if not secrets.compare_digest(first.encode(), secret.encode()):
                return None
            return rest

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            rest = self.route()
            if rest is None:
                return self.answer(404, b"Not found", "text/plain")
            try:
                if rest == "events" or rest == "wait":
                    return self.stream("agent" if rest == "wait" else "page")
                if rest == "api/videos":
                    return self.answer_json(studio.list())
                match = re.fullmatch(r"api/v/([a-z0-9-]+)", rest)
                if match:
                    return self.answer_json(studio.state(match[1]))
                match = re.fullmatch(r"media/([a-z0-9-]+)/(\d+)/(video\.mp4|strip\.jpg)", rest)
                if match:
                    return self.file(studio.version_folder(match[1], int(match[2])) / match[3])
                if rest in {"app.css", "app.js"}:
                    return self.answer(200, (WEB / rest).read_bytes(), mimetypes.guess_type(rest)[0] + "; charset=utf-8", "no-cache")
                if rest == "" or re.fullmatch(r"v/[a-z0-9-]+", rest):
                    page = (WEB / "index.html").read_text().replace("{{base}}", f"/{secret}/")
                    return self.answer(200, page.encode(), "text/html; charset=utf-8")
                return self.answer(404, b"Not found", "text/plain")
            except Refused as reason:
                return self.answer_json({"error": str(reason)}, 404)

        def do_POST(self):
            rest = self.route()
            length = int(self.headers.get("Content-Length") or 0)
            if rest is None or length > MAX_BODY:
                self.close_connection = True
                return self.answer(404 if rest is None else 413, b"Refused", "text/plain")
            try:
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise Refused("The body is a JSON object.")
                if rest == "tell":
                    hub.tell(body)
                    return self.answer_json({"ok": True})
                match = re.fullmatch(r"api/v/([a-z0-9-]+)/op", rest)
                if not match:
                    return self.answer(404, b"Not found", "text/plain")
                for_agent = studio.apply(match[1], body)
                hub.tell({
                    "type": "changed",
                    "slug": match[1],
                })
                if for_agent:
                    hub.tell({
                        "type": "sent",
                        "slug": match[1],
                    })
                return self.answer_json({"ok": True})
            except (Refused, json.JSONDecodeError) as reason:
                return self.answer_json({"error": str(reason)}, 400)

        def stream(self, role: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            inbox = hub.join(role)
            try:
                while True:
                    try:
                        line = f"data: {json.dumps(inbox.get(timeout=HEARTBEAT_SECONDS))}\n\n"
                    except queue.Empty:
                        line = ": alive\n\n"
                    self.wfile.write(line.encode())
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                hub.leave(inbox)

        def file(self, path: Path) -> None:
            if not path.exists():
                return self.answer(404, b"Not found", "text/plain")
            size = path.stat().st_size
            start, end, status = 0, size - 1, 200
            asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if asked and (asked[1] or asked[2]):
                if asked[1]:
                    start = int(asked[1])
                    end = min(int(asked[2]), size - 1) if asked[2] else size - 1
                else:
                    start = max(0, size - int(asked[2]))
                status = 206
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            self.send_response(status)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0])
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private, max-age=31536000, immutable")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                with open(path, "rb") as file:
                    file.seek(start)
                    left = end - start + 1
                    while left:
                        piece = file.read(min(CHUNK, left))
                        if not piece:
                            break
                        self.wfile.write(piece)
                        left -= len(piece)
            except OSError:
                self.close_connection = True

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True


def serve(settings: dict) -> None:
    studio = Studio(settings["studio"])
    hub = Hub()
    placeholder = make_handler(studio, secrets.token_urlsafe(18), hub)
    server = Server(("127.0.0.1", settings["port"]), placeholder)
    secret = keep_secret(settings["studio"], settings["port"])
    server.RequestHandlerClass = make_handler(studio, secret, hub)
    print(f"http://127.0.0.1:{settings['port']}/{secret}/", flush=True)
    server.serve_forever()
