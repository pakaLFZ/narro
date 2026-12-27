"""One mix for the editor and the render: voices, sounds and video sound from the film's layers, with the music under them."""
import hashlib
import io
import json
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import music
from .render import tool
from .store import Refused
from .synth import RATE, perform
from .system import GENTLY, nice

TARGET_LUFS = -14
CEILING_DB = -1.5
UNDER_VOICE_DB = -9
UNDER_SOUND_DB = -5
DUCK_DB = -5
KEEP_MIXES = 8
# The loudness filter works through a sound in stretches: one transform over a whole film takes seconds. Its answer to a click is over well within the edge.
STRETCH = 1 << 18
EDGE = 1 << 14
WORKERS = 4


def db(value: float) -> float:
    return 10 ** (value / 20)


def decode(settings: dict, path: Path, start: float, length: float, speed: float = 1) -> np.ndarray:
    """A part of any audio or video file as stereo samples, played faster or slower at the same pitch; a file without sound gives silence."""
    count = round(length * RATE)
    command = [tool(settings, "ffmpeg"), "-v", "error", "-ss", f"{start:.4f}", "-t", f"{length * speed:.4f}", "-i", str(path), "-map", "0:a:0?", *([] if speed == 1 else ["-af", f"atempo={speed}"]), "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"]
    result = subprocess.run(command, capture_output=True)
    sound = np.zeros((2, count), np.float32)
    samples = np.frombuffer(result.stdout[: len(result.stdout) // 8 * 8], np.float32).reshape(-1, 2).T[:, :count]
    sound[:, : samples.shape[1]] = samples
    return sound


def weigh(sound: np.ndarray) -> np.ndarray:
    """The sound as the ear weighs it (K-weighting)."""
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(STRETCH, 1 / RATE) / RATE)
    shelf = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z**2) / (1 - 1.69065929318241 * z + 0.73248077421585 * z**2)
    high = (1 - 2 * z + z**2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z**2)
    gain = np.abs(shelf * high).astype(np.float32)
    count = sound.shape[1]
    weighted = np.empty((2, count), np.float32)
    inside = STRETCH - 2 * EDGE

    def weigh_from(at: int) -> None:
        first = max(0, at - EDGE)
        piece = sound[:, first : at + inside + EDGE]
        lead = first - (at - EDGE)
        stretch = np.zeros((2, STRETCH), np.float32)
        stretch[:, lead : lead + piece.shape[1]] = piece
        done = np.fft.irfft(np.fft.rfft(stretch) * gain, STRETCH)
        length = min(inside, count - at)
        weighted[:, at : at + length] = done[:, EDGE : EDGE + length]

    # The stretches do not depend on one another, and numpy lets others work while it transforms.
    with ThreadPoolExecutor(WORKERS) as workers:
        list(workers.map(weigh_from, range(0, count, inside)))
    return weighted


def loudness(sound: np.ndarray) -> float:
    """Integrated loudness in LUFS (ITU-R BS.1770: K-weighting, 400 ms blocks, two gates)."""
    count = sound.shape[1]
    block, hop = int(0.4 * RATE), int(0.1 * RATE)
    if count < block:
        return -70.0
    weighted = weigh(sound)
    sums = np.concatenate([np.zeros((2, 1)), np.cumsum(weighted**2, axis=1, dtype=np.float64)], axis=1)
    starts = np.arange(0, count - block + 1, hop)
    power = ((sums[:, starts + block] - sums[:, starts]) / block).sum(axis=0)
    levels = -0.691 + 10 * np.log10(np.maximum(power, 1e-12))
    loud = power[levels > -70]
    if not len(loud):
        return -70.0
    gate = -0.691 + 10 * np.log10(loud.mean()) - 10
    loud = power[(levels > -70) & (levels > gate)]
    return float(-0.691 + 10 * np.log10(loud.mean()))


def bring_to(sound: np.ndarray, target: float) -> np.ndarray:
    level = loudness(sound)
    return sound * db(min(40, target - level)) if level > -60 else sound


def limit(sound: np.ndarray) -> np.ndarray:
    """Turns the loudest moments down smoothly, so no sample passes the ceiling."""
    ceiling = db(CEILING_DB)
    size = int(0.003 * RATE)
    count = sound.shape[1]
    peaks = np.abs(sound).max(axis=0)
    if peaks.max() <= ceiling:
        return sound
    padded = np.zeros(-(-count // size) * size, np.float32)
    padded[:count] = peaks
    need = np.minimum(1, ceiling / np.maximum(padded.reshape(-1, size).max(axis=1), 1e-9))
    wide = np.pad(need, 12, mode="edge")
    low = np.lib.stride_tricks.sliding_window_view(wide, 25).min(axis=1)
    smooth = np.convolve(np.pad(low, 6, mode="edge"), np.ones(13) / 13, mode="valid")
    gain = np.interp(np.arange(count), (np.arange(len(smooth)) + 0.5) * size, np.minimum(smooth, need))
    return np.clip(sound * gain, -ceiling, ceiling).astype(np.float32)


def read_score(script: Path):
    path = script / "music.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as reason:
        raise Refused(f"music.json is not JSON: {reason}")


def resolve(score, duration: float, scenes: list):
    """The score with every section written out. One that names only a style is fitted to the video as it is now."""
    if score is None:
        return None
    if isinstance(score, dict) and "file" not in score and not score.get("sections"):
        planned = music.plan(score.get("style"), duration, scenes, int(score.get("seed", 1)), score.get("level", 0), score.get("bpm"), score.get("key"))
        return music.check(planned | {
            "end": score.get("end", "ring"),
            "hits": score.get("hits", []),
        })
    return music.check(score)


def sounding(film) -> list:
    layers = []
    for layer in film["layers"] if film else []:
        if layer["type"] in {"audio", "video", "screen"} and not layer.get("hidden") and layer["volume"] > 0 and layer["start"] < film["duration"]:
            layers.append(layer)
    return layers


def digest(script: Path, film, score, duration: float) -> str:
    """The same for the same sound, so a mix is made once and a render knows when only the sound changed."""
    parts = [duration, score]
    paths = []
    for layer in sounding(film):
        parts.append([layer["src"], layer["start"], layer["end"], layer["from"], layer["volume"], layer["fade"], layer.get("voice", False), *([layer["speed"]] if "speed" in layer else [])])
        paths.append(layer["src"])
    if score and "file" in score:
        paths.append(score["file"])
    for name in sorted(set(paths)):
        path = script / name
        if not path.exists():
            raise Refused(f"{name} is missing from {script}.")
        facts = path.stat()
        parts.append([name, facts.st_size, facts.st_mtime_ns])
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:20]


def mix(settings: dict, script: Path, film, score, duration: float, engine_sound=None):
    """Everything heard, at the loudness the apps play at. None when the video is silent."""
    count = round(duration * RATE)
    voice = np.zeros((2, count), np.float32)
    other = np.zeros((2, count), np.float32)
    speaks, sounds = False, False
    if engine_sound is not None:
        other += decode(settings, engine_sound, 0, duration)
        sounds = True
    for layer in sounding(film):
        length = min(layer["end"], duration) - layer["start"]
        sound = decode(settings, script / layer["src"], layer["from"], length, layer.get("speed", 1))
        if layer.get("voice"):
            sound = bring_to(sound, TARGET_LUFS - 1)
        fade = min(sound.shape[1] // 2, max(int(0.004 * RATE), int(layer["fade"] * RATE)))
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        sound[:, :fade] *= ramp
        sound[:, -fade:] *= ramp[::-1]
        at = round(layer["start"] * RATE)
        part = (voice if layer.get("voice") else other)[:, at : at + sound.shape[1]]
        part += sound[:, : part.shape[1]] * layer["volume"]
        if layer.get("voice"):
            speaks = True
        else:
            sounds = True
    total = voice + other
    if score is None and not speaks and not sounds:
        return None
    target = TARGET_LUFS
    if score is not None:
        if "file" in score:
            path = script / score["file"]
            band = decode(settings, path, score["start"], duration)
            fall = min(count, int(0.8 * RATE))
            band[:, -fall:] *= np.linspace(1, 0, fall, dtype=np.float32)
            from .synth import play_hits
            band = bring_to(band, TARGET_LUFS) + play_hits(score["hits"], count)
        else:
            band = perform(score, duration)
        band = bring_to(band, TARGET_LUFS)
        under = UNDER_VOICE_DB if speaks else UNDER_SOUND_DB if sounds else 0
        gain = np.full(count, db(under + score["level"]), np.float32)
        if speaks:
            size = int(0.02 * RATE)
            blocks = np.abs(voice[:, : count // size * size]).max(axis=0).reshape(-1, size).max(axis=1)
            talking = np.convolve(blocks > 0.02, np.ones(15), mode="same") > 0
            smooth = np.convolve(np.pad(talking.astype(np.float32), 6, mode="edge"), np.ones(13) / 13, mode="valid")
            gain *= np.interp(np.arange(count), (np.arange(len(smooth)) + 0.5) * size, db(DUCK_DB) ** smooth)
        total = total + band * gain
        if not speaks and not sounds:
            target += min(0, score["level"])
    level = loudness(total)
    if level <= -60:
        return None
    gain = min(40, target - level)
    made = limit(total * db(gain))
    # Turning peaks down takes some loudness away, so it is given back, twice at most.
    for _ in range(2):
        short = target - loudness(made)
        if short < 0.1 or gain >= 40:
            break
        gain += short
        made = limit(total * db(gain))
    return made


def wav(sound: np.ndarray) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as writer:
        writer.setnchannels(2)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes((sound.T * 32767).astype("<i2").tobytes())
    return file.getvalue()


def heard(sound, pictures: int = 400) -> list:
    """The mix's outline, for the timeline."""
    if sound is None:
        return []
    size = max(1, sound.shape[1] // pictures)
    peaks = np.abs(sound[:, : sound.shape[1] // size * size]).max(axis=0).reshape(-1, size).max(axis=1)
    return [round(float(peak), 3) for peak in peaks[:pictures]]


def mixed(settings: dict, cache: Path, script: Path, film, score, duration: float) -> Path:
    """The mix as a file, made once; an empty file stands for silence."""
    name = digest(script, film, score, duration)
    path = cache / f"sound-{name}.wav"
    if not path.exists():
        cache.mkdir(exist_ok=True)
        sound = mix(settings, script, film, score, duration)
        part = path.with_suffix(f".{id(sound)}.part")
        part.write_bytes(b"" if sound is None else wav(sound))
        part.replace(path)
        kept = sorted(cache.glob("sound-*.wav"), key=lambda each: each.stat().st_mtime)
        for old in kept[:-KEEP_MIXES]:
            old.unlink(missing_ok=True)
    return path


def mixed_apart(settings: dict, cache: Path, script: Path, film, score, duration: float, hurry: bool = True) -> Path:
    """The same, made in a process of its own, which gives way to all others when there is no hurry. A mix takes most of a gigabyte, which a server that made it would keep, and holds up everything else the server does meanwhile."""
    path = cache / f"sound-{digest(script, film, score, duration)}.wav"
    if path.exists():
        return path
    asked = {
        "settings": settings,
        "cache": str(cache),
        "script": str(script),
        "film": film,
        "score": score,
        "duration": duration,
    }
    way, pace = ([], {}) if hurry else (nice(), GENTLY)
    result = subprocess.run([*way, sys.executable, "-m", "narro.sound"], input=json.dumps(asked), capture_output=True, text=True, **pace)
    if result.returncode:
        raise Refused(f"The film's sound could not be made: {(result.stderr.strip().splitlines() or ['it was stopped'])[-1]}")
    return path


if __name__ == "__main__":
    asked = json.load(sys.stdin)
    mixed(asked["settings"], Path(asked["cache"]), Path(asked["script"]), asked["film"], asked["score"], asked["duration"])
