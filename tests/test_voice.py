"""ElevenLabs voices, against a stand-in for their server: nothing leaves this machine."""
import base64
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from narro import voice
from narro.store import Refused

KEY = "sk_test_0123456789abcdef"
TEXT = "Hello there. This is my own voice, speaking a little longer."


class StandIn(BaseHTTPRequestHandler):
    seen = []

    def answer(self, value, status=200):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers["xi-api-key"] != KEY:
            return self.answer({"detail": {"message": "Invalid API key"}}, 401)
        if "next_page_token=two" in self.path:
            return self.answer({"voices": [{"voice_id": "cloneclone1", "name": "Me", "category": "cloned"}], "has_more": False})
        return self.answer({"voices": [{"voice_id": "premade0001", "name": "Rachel", "category": "premade"}], "has_more": True, "next_page_token": "two"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        StandIn.seen.append((self.path, body))
        if self.path == "/v1/voices/add":
            return self.answer({"voice_id": "newclone001", "requires_verification": True})
        text = json.loads(body)["text"]
        if text == "too much":
            return self.answer({"detail": {"message": "This request exceeds your quota."}}, 400)
        times = [index * 0.1 for index in range(len(text))]
        return self.answer({
            "audio_base64": base64.b64encode(b"sound").decode(),
            "alignment": {
                "characters": list(text),
                "character_start_times_seconds": times,
                "character_end_times_seconds": [time + 0.1 for time in times],
            },
        })

    def log_message(self, *_):
        pass


@pytest.fixture
def eleven(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), StandIn)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ELEVENLABS_API_KEY", KEY)
    StandIn.seen.clear()
    yield {"elevenlabs_url": f"http://127.0.0.1:{server.server_port}"}
    server.shutdown()


def test_the_persons_own_voice_comes_first(eleven):
    offered = voice.offered(eleven)
    assert offered["connected"] and offered["mine"] == [{"id": "eleven:cloneclone1", "name": "Me"}]
    assert [each["name"] for each in offered["eleven"]] == ["Rachel"]
    assert voice.find(eleven, "me") == "eleven:cloneclone1"
    with pytest.raises(Refused, match="no voice Nobody"):
        voice.find(eleven, "Nobody")


def test_it_speaks_with_captions_timed_to_the_voice(eleven, tmp_path):
    lines = voice.speak(eleven, TEXT, "eleven:cloneclone1", tmp_path / "said.mp3")
    assert (tmp_path / "said.mp3").read_bytes() == b"sound"
    [(path, body)] = StandIn.seen
    assert path.startswith("/v1/text-to-speech/cloneclone1/with-timestamps") and json.loads(body)["model_id"] == voice.MODEL
    assert " ".join(line["text"] for line in lines) == TEXT
    assert lines[0]["text"] == "Hello there."
    for line in lines:
        assert len(line["text"]) <= voice.LINE_LETTERS
        assert line["start"] == pytest.approx(TEXT.index(line["text"]) * 0.1)
    with pytest.raises(Refused, match="exceeds your quota"):
        voice.speak(eleven, "too much", "eleven:cloneclone1", tmp_path / "no.mp3")


def test_a_clone_needs_leave(eleven):
    with pytest.raises(Refused, match="its speaker agreed"):
        voice.clone(eleven, "Me", b"sound", "me.wav", False)
    assert StandIn.seen == []
    made = voice.clone(eleven, "Me", b"sound", "me.wav", True)
    assert made == {"id": "eleven:newclone001", "verify": True}
    assert b"sound" in StandIn.seen[0][1] and b'filename="me.wav"' in StandIn.seen[0][1]


def test_a_wrong_key_is_refused_in_words(eleven, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk_wrong_0123456789abc")
    assert "the key is wrong" in voice.offered(eleven)["trouble"]


@pytest.mark.skipif(sys.platform not in {"darwin", "win32"}, reason="needs a keychain or the Credential Manager")
def test_the_key_stays_in_the_keychain(eleven, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    monkeypatch.setattr(voice, "SERVICE", "narro-elevenlabs-test")
    try:
        voice.keep_key(eleven, KEY)
        assert voice.read_key() == KEY
    finally:
        voice.forget_key()
    assert voice.read_key() == ""
