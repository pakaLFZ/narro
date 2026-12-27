"""Voices: Kokoro's, spoken on this machine, and the person's own from ElevenLabs, a clone of their voice among them. The key stays in the system's keychain; only the words to speak are sent, and only for an ElevenLabs voice."""
import base64
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .store import Refused
from .system import WINDOWS

if WINDOWS:
    from . import credentials

LOCAL = {
    "af_heart": "Heart, American",
    "am_michael": "Michael, American",
    "bf_emma": "Emma, British",
    "bm_george": "George, British",
    "zf_xiaobei": "Xiaobei, Chinese",
    "zm_yunxi": "Yunxi, Chinese",
}
SERVICE = "narro-elevenlabs"
ADDRESS = "https://api.elevenlabs.io"
MODEL = "eleven_v4"
OWN = {"cloned", "professional", "generated"}
MAX_SAMPLE = 25_000_000
LINE_LETTERS = 30


def read_key() -> str:
    if os.environ.get("ELEVENLABS_API_KEY"):
        return os.environ["ELEVENLABS_API_KEY"]
    if WINDOWS:
        return credentials.read(SERVICE)
    if not shutil.which("security"):
        return ""
    found = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-w"], capture_output=True, text=True)
    return found.stdout.strip()


def keep_key(settings: dict, key: str) -> None:
    """Checked with ElevenLabs, then put in the keychain. It is passed on standard input, so it never shows among the running commands."""
    key = key.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,200}", key):
        raise Refused("That is not an ElevenLabs API key. It is one word of letters and digits.")
    ask(settings, "/v2/voices?page_size=1", key=key)
    if WINDOWS:
        credentials.keep(SERVICE, "elevenlabs", key)
    elif shutil.which("security"):
        order = f"add-generic-password -U -s {SERVICE} -a elevenlabs -w {key}\n"
        subprocess.run(["security", "-i"], input=order, capture_output=True, text=True)
    else:
        raise Refused("There is no keychain here. Set ELEVENLABS_API_KEY for narro instead.")
    if read_key() != key:
        raise Refused("The keychain did not take the key.")


def forget_key() -> None:
    if WINDOWS:
        return credentials.forget(SERVICE)
    subprocess.run(["security", "delete-generic-password", "-s", SERVICE], capture_output=True)


def ask(settings: dict, path: str, body=None, kind: str = "application/json", key: str = "") -> dict:
    key = key or read_key()
    if not key:
        raise Refused("ElevenLabs is not connected. Press Connect ElevenLabs under Voice, or run `narro voices connect`.")
    request = urllib.request.Request(settings.get("elevenlabs_url", ADDRESS) + path, data=body, headers={
        "xi-api-key": key,
        "Content-Type": kind,
    })
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as reason:
        raise Refused(f"ElevenLabs refused: {reason_of(reason)}")
    except (urllib.error.URLError, TimeoutError) as reason:
        raise Refused(f"ElevenLabs did not answer: {getattr(reason, 'reason', reason)}.")


def reason_of(reason: urllib.error.HTTPError) -> str:
    if reason.code == 401:
        return "the key is wrong, or may not do this. A key for narro needs Text to Speech and reading Voices."
    try:
        detail = json.loads(reason.read()).get("detail")
        if isinstance(detail, dict):
            return str(detail.get("message") or detail)[:300]
        return str(detail)[:300]
    except (json.JSONDecodeError, AttributeError):
        return f"error {reason.code}."


def offered(settings: dict) -> dict:
    """Every voice to choose from, the person's own first."""
    mine, others = [], []
    trouble = None
    if read_key():
        try:
            token = ""
            while True:
                page = ask(settings, f"/v2/voices?page_size=100&include_total_count=false{token}")
                for each in page["voices"]:
                    voice = {
                        "id": f"eleven:{each['voice_id']}",
                        "name": each.get("name") or each["voice_id"],
                    }
                    if each.get("category") in OWN:
                        mine.append(voice)
                    else:
                        others.append(voice)
                if not page.get("has_more") or not page.get("next_page_token"):
                    break
                token = "&next_page_token=" + urllib.parse.quote(page["next_page_token"])
        except Refused as reason:
            trouble = str(reason)
    local = []
    here = LOCAL if importlib.util.find_spec("kokoro_onnx") else {}
    for name, label in here.items():
        local.append({
            "id": name,
            "name": label,
        })
    return {
        "connected": bool(read_key()),
        "trouble": trouble,
        "mine": mine,
        "eleven": others,
        "local": local,
    }


def find(settings: dict, asked: str) -> str:
    """A voice by its id, or by its name as the list shows it."""
    if asked in LOCAL or asked.startswith("eleven:") or re.fullmatch(r"[a-z]{2}_[a-z]+", asked):
        return asked
    voices = offered(settings)
    for each in [*voices["mine"], *voices["eleven"], *voices["local"]]:
        if each["name"].casefold() == asked.casefold():
            return each["id"]
    raise Refused(f"There is no voice {asked}. `narro voices` lists them.")


def clone(settings: dict, name: str, sample: bytes, file_name: str, allowed: bool) -> dict:
    """A clone made by ElevenLabs from a recording, only of the person's own voice or one they may use."""
    if not allowed:
        raise Refused("Say first that it is your own voice, or that its speaker agreed.")
    if not name.strip() or not sample or len(sample) > MAX_SAMPLE:
        raise Refused("A clone needs a name and a recording of at most 25 MB; one to two clear minutes are enough.")
    mark = uuid.uuid4().hex
    clean = re.sub(r'[\r\n"]', "", file_name) or "voice.mp3"
    body = (f'--{mark}\r\nContent-Disposition: form-data; name="name"\r\n\r\n{name.strip()[:80]}\r\n--{mark}\r\nContent-Disposition: form-data; name="files"; filename="{clean}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + sample + f"\r\n--{mark}--\r\n".encode()
    made = ask(settings, "/v1/voices/add", body, f"multipart/form-data; boundary={mark}")
    return {
        "id": f"eleven:{made['voice_id']}",
        "verify": bool(made.get("requires_verification")),
    }


def speak(settings: dict, text: str, voice: str, target: Path) -> list:
    """Speaks into target and answers with the lines for captions, timed from its beginning."""
    if voice.startswith("eleven:"):
        return speak_eleven(settings, text, voice.removeprefix("eleven:"), target)
    speak_here(settings, text, voice, target)
    from .render import media_facts
    return share_lines(text, media_facts(settings, target)["duration"])


def speak_eleven(settings: dict, text: str, voice: str, target: Path) -> list:
    if not re.fullmatch(r"[A-Za-z0-9]{8,64}", voice):
        raise Refused("An ElevenLabs voice is written eleven: and its id. `narro voices` lists them.")
    body = json.dumps({
        "text": text,
        "model_id": settings.get("elevenlabs_model", MODEL),
    }).encode()
    made = ask(settings, f"/v1/text-to-speech/{voice}/with-timestamps?output_format=mp3_44100_128", body)
    target.write_bytes(base64.b64decode(made["audio_base64"]))
    timing = made.get("alignment")
    if not timing:
        from .render import media_facts
        return share_lines(text, media_facts(settings, target)["duration"])
    return cut_lines(timing["characters"], timing["character_start_times_seconds"], timing["character_end_times_seconds"])


def cut_lines(letters: list, starts: list, ends: list) -> list:
    """Captions of a few words each, broken at the ends of sentences and never inside a word."""
    lines = []
    words = re.finditer(r"\S+\s*", "".join(letters))
    line = None
    for word in words:
        said = word[0].rstrip()
        first, last = word.start(), word.start() + len(said) - 1
        full = line and len(line["text"]) + 1 + len(said) > LINE_LETTERS
        if line is None or full or re.search(r"[.!?。！？]$", line["text"]):
            line = {
                "start": round(starts[first], 3),
                "end": round(ends[last], 3),
                "text": said,
            }
            lines.append(line)
        else:
            line["text"] += " " + said
            line["end"] = round(ends[last], 3)
    return lines


def share_lines(text: str, seconds: float) -> list:
    """With no timing from the voice, each letter gets an even share of the time."""
    letters = list(text)
    share = seconds / max(1, len(letters))
    starts, ends = [], []
    for index in range(len(letters)):
        starts.append(index * share)
        ends.append((index + 1) * share)
    return cut_lines(letters, starts, ends)


def speak_here(settings: dict, text: str, voice: str, target: Path) -> None:
    """Kokoro, on this machine, through the engine."""
    from .render import engine_command, environment
    if not re.fullmatch(r"[a-z]{2}_[a-z]+", voice):
        raise Refused("A voice is named like af_heart or zf_xiaobei, or eleven: and an id. `narro voices` lists them.")
    environ = environment(settings) | {
        "HYPERFRAMES_PYTHON": sys.executable,
    }
    written = target.with_suffix(".txt")
    written.write_text(text)
    try:
        result = subprocess.run([*engine_command(settings), "tts", "--text-file", str(written), "-v", voice, "-o", str(target)], env=environ, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    finally:
        written.unlink()
    if result.returncode or not target.exists():
        raise Refused(f"No voice was made:\n{(result.stdout + result.stderr)[-800:]}\nIt needs: pip install 'narro[voice]'")
