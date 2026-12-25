"""The score as sound. Every instrument is computed here, so the music has no sample, no licence and no waiting for a model; the same score gives the same samples."""
import random

import numpy as np

from .music import BEATS_A_BAR, parse_chord, parse_melody, parse_note

RATE = 48000
STEPS = 4
MAX_PARTIAL = 9000
RING_SECONDS = 1.6
FADE_SECONDS = 0.5

# x is a full hit, o a soft one; sixteen steps a bar.
BANDS = {
    "bright": {
        "drums": {
            "kick": "x...x...x...x...",
            "clap": "....x.......x...",
            "hat": "..x...x...x...x.",
            "shaker": "o.ooo.ooo.ooo.oo",
        },
        "bass": ("round", "x..x..x...x..x..", 0.9),
        "chords": ("pluck", "x..x..x...x..x..", 0.6),
        "arp": ("pluck", 2, 0.32),
        "lead": ("bell", 0.55),
        "pump": 0.35,
        "room": 0.22,
        "swing": 0,
    },
    "calm": {
        "drums": {
            "kick": "x.........o.....",
            "rim": "........o.......",
            "shaker": "o...o...o...o...",
        },
        "bass": ("round", "x...............", 0.7),
        "chords": ("pad", "x...............", 0.75),
        "arp": ("keys", 2, 0.3),
        "lead": ("keys", 0.6),
        "pump": 0,
        "room": 0.45,
        "swing": 0,
    },
    "lofi": {
        "drums": {
            "kick": "x.....x...x.....",
            "snare": "....x.......x...",
            "hat": "x.o.x.o.x.o.x.oo",
        },
        "bass": ("round", "x.....x...x...o.", 0.95),
        "chords": ("keys", "x.........o.....", 0.85),
        "arp": ("keys", 4, 0.22),
        "lead": ("bell", 0.42),
        "pump": 0.2,
        "room": 0.25,
        "swing": 0.32,
        "dust": 0.006,
    },
    "drive": {
        "drums": {
            "kick": "x...x...x...x...",
            "clap": "....x.......x...",
            "hat": "..x...x...x...x.",
            "shaker": "oooooooooooooooo",
        },
        "bass": ("saw", "x.xxx.xxx.xxx.xx", 0.6),
        "chords": ("pad", "x...............", 0.6),
        "arp": ("pluck", 1, 0.42),
        "lead": ("lead", 0.42),
        "pump": 0.6,
        "room": 0.25,
        "swing": 0,
    },
    "bold": {
        "drums": {
            "kick": "x.....x.....x...",
            "snare": "........x.......",
            "clap": "........x.......",
            "hat": "x.x.x.x.x.x.xooo",
        },
        "bass": ("sub", "x.....x.....x...", 1.1),
        "chords": ("keys", "x...............", 0.55),
        "arp": ("bell", 4, 0.3),
        "lead": ("bell", 0.5),
        "pump": 0.25,
        "room": 0.3,
        "swing": 0,
    },
    "playful": {
        "drums": {
            "kick": "x.......x.o.....",
            "snap": "....x.......x...",
            "shaker": "x.oox.oox.oox.oo",
        },
        "bass": ("round", "x...x...x...x...", 0.85),
        "chords": ("wood", "..x...x...x...x.", 0.6),
        "arp": ("wood", 2, 0.34),
        "lead": ("wood", 0.75),
        "pump": 0.1,
        "room": 0.2,
        "swing": 0.12,
    },
}
DRUM_LEVEL = {
    "kick": 0.95,
    "snare": 0.5,
    "clap": 0.42,
    "snap": 0.45,
    "rim": 0.3,
    "hat": 0.2,
    "shaker": 0.1,
}
MOTIFS = [
    [(0, 1), (1, 0.5), (1.5, 1), (3, 1)],
    [(0, 0.5), (0.5, 0.5), (1.5, 0.5), (2, 1.5)],
    [(0, 1.5), (1.5, 0.5), (2, 1), (3.5, 0.5)],
    [(0.5, 0.5), (1, 1), (2.5, 0.5), (3, 1)],
]


def seconds(length: float) -> np.ndarray:
    return np.arange(int(length * RATE), dtype=np.float32) / RATE


def hertz(pitch: float) -> float:
    return 440 * 2 ** ((pitch - 69) / 12)


def noise(length: float, low: float, high: float, seed: int) -> np.ndarray:
    """White noise between two frequencies."""
    count = int(length * RATE)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(count))
    frequency = np.fft.rfftfreq(count, 1 / RATE)
    keep = 1 / (1 + (low / np.maximum(frequency, 1)) ** 6) / (1 + (frequency / high) ** 6)
    sound = np.fft.irfft(spectrum * keep, count)
    return (sound / np.abs(sound).max()).astype(np.float32)


def edges(sound: np.ndarray, attack: float, release: float) -> np.ndarray:
    """No click at either end."""
    rise = min(len(sound), max(1, int(attack * RATE)))
    fall = min(len(sound), max(1, int(release * RATE)))
    sound[:rise] *= np.linspace(0, 1, rise, dtype=np.float32)
    sound[-fall:] *= np.linspace(1, 0, fall, dtype=np.float32)
    return sound


def partials(frequency: float, t: np.ndarray, count: int, strength, decay, detune: float = 1) -> np.ndarray:
    """Sine waves over the note's harmonics, each with its own strength and decay. None lies above what a phone plays or above half the sample rate."""
    sound = np.zeros_like(t)
    for n in range(1, count + 1):
        if frequency * n > MAX_PARTIAL:
            break
        wave = np.sin(2 * np.pi * frequency * detune * n * t + n * 0.7) * strength(n)
        fall = decay(n)
        sound += wave * np.exp(-t * fall) if fall else wave
    return sound


def play_pluck(frequency, length):
    t = seconds(min(length, 0.3) + 0.5)
    return edges(partials(frequency, t, 14, lambda n: 0.6 / n, lambda n: 4 + 2.4 * n), 0.002, 0.08)


def play_bell(frequency, length):
    t = seconds(length + 0.9)
    sound = partials(frequency, t, 3, lambda n: 0.6 / n**2, lambda n: 2.6 * n)
    sound += 0.16 * np.sin(2 * np.pi * frequency * 4.07 * t) * np.exp(-t * 11)
    return edges(sound, 0.002, 0.2)


def play_wood(frequency, length):
    t = seconds(0.6)
    sound = 0.75 * np.sin(2 * np.pi * frequency * t) * np.exp(-t * 8)
    sound += 0.22 * np.sin(2 * np.pi * frequency * 3.93 * t) * np.exp(-t * 24)
    sound += 0.1 * np.sin(2 * np.pi * frequency * 9.4 * t) * np.exp(-t * 60)
    return edges(sound, 0.0015, 0.1)


def play_keys(frequency, length):
    """An electric piano: one sine bending another, less as the note fades."""
    t = seconds(length + 0.5)
    bend = 1.3 * np.exp(-t * 3.5) * np.sin(2 * np.pi * frequency * t)
    sound = 0.6 * np.sin(2 * np.pi * frequency * t + bend) * np.exp(-t * 1.1)
    sound += 0.07 * np.sin(2 * np.pi * frequency * 7 * t) * np.exp(-t * 14)
    sound *= 1 + 0.08 * np.sin(2 * np.pi * 4.6 * t)
    return edges(sound, 0.004, 0.45)


def play_pad(frequency, length):
    t = seconds(length + 0.7)
    sound = np.zeros_like(t)
    for detune in (0.9965, 1, 1.0038):
        sound += partials(frequency, t, 10, lambda n: 0.2 / n * np.exp(-((frequency * n / 1900) ** 2)), lambda n: 0, detune)
    return edges(sound, min(0.18, length / 3), 0.65)


def play_lead(frequency, length):
    t = seconds(length + 0.15)
    wobble = t + 0.0009 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1, t * 3) / (2 * np.pi)
    sound = np.zeros_like(t)
    for detune in (0.998, 1.002):
        sound += partials(frequency, wobble, 12, lambda n: 0.3 / n * np.exp(-((frequency * n / 3200) ** 2)), lambda n: 0, detune)
    return edges(sound, 0.012, 0.14)


def play_round(frequency, length):
    """The bass keeps some of its upper harmonics, or a phone's speaker plays nothing of it."""
    t = seconds(length + 0.06)
    return edges(partials(frequency, t, 6, lambda n: [0.7, 0.4, 0.22, 0.12, 0.07, 0.04][n - 1], lambda n: 0.8 * n), 0.005, 0.06)


def play_saw(frequency, length):
    t = seconds(length + 0.03)
    return edges(partials(frequency, t, 18, lambda n: 0.5 / n * np.exp(-((frequency * n / 1100) ** 2)), lambda n: 1.5 + n * 0.5), 0.004, 0.03)


def play_sub(frequency, length):
    t = seconds(length + 0.25)
    phase = 2 * np.pi * frequency * (t + 0.018 * (1 - np.exp(-t * 28)))
    return edges(np.tanh(2.2 * np.sin(phase) * np.exp(-t * 1.6)) * 0.7, 0.003, 0.2)


INSTRUMENTS = {
    "pluck": play_pluck,
    "bell": play_bell,
    "wood": play_wood,
    "keys": play_keys,
    "pad": play_pad,
    "lead": play_lead,
    "round": play_round,
    "saw": play_saw,
    "sub": play_sub,
}


def drum(name: str) -> np.ndarray:
    if name == "kick":
        t = seconds(0.34)
        sound = np.sin(2 * np.pi * (47 * t + 105 * (1 - np.exp(-t * 32)) / 32)) * np.exp(-t * 9.5)
        sound[: int(0.006 * RATE)] += 0.3 * noise(0.006, 1500, 8000, 1)[: int(0.006 * RATE)]
        return edges(np.tanh(1.6 * sound), 0.0008, 0.05)
    if name == "snare":
        t = seconds(0.24)
        sound = 0.55 * np.sin(2 * np.pi * 186 * t) * np.exp(-t * 26) + 0.75 * noise(0.24, 900, 8500, 2) * np.exp(-t * 19)
        return edges(sound, 0.001, 0.04)
    if name == "clap":
        t = seconds(0.26)
        shape = np.exp(-t * 17) * 0.75
        for burst in (0, 0.011, 0.022):
            shape += np.where(t >= burst, np.exp(-np.maximum(0, t - burst) * 190), 0)
        return edges(noise(0.26, 900, 5200, 3) * shape * 0.7, 0.001, 0.05)
    if name == "snap":
        t = seconds(0.14)
        return edges(noise(0.14, 1700, 4200, 4) * np.exp(-t * 48) * 1.1, 0.0008, 0.03)
    if name == "rim":
        t = seconds(0.07)
        return edges(np.sin(2 * np.pi * 820 * t) * np.exp(-t * 85) + 0.4 * noise(0.07, 2000, 7000, 5) * np.exp(-t * 120), 0.0005, 0.02)
    if name == "hat":
        t = seconds(0.075)
        return edges(noise(0.075, 6500, 15000, 6) * np.exp(-t * 62), 0.0008, 0.02)
    t = seconds(0.09)
    return edges(noise(0.09, 4200, 11000, 7) * np.exp(-((t - 0.022) ** 2) / 0.0005), 0.004, 0.02)


def hit_sound(name: str) -> tuple:
    """An effect and how long before its moment it starts: a riser and a whoosh lead in, the others begin on it."""
    if name == "whoosh":
        t = seconds(0.7)
        low = noise(0.7, 250, 1200, 11) * np.exp(-((t - 0.3) ** 2) / 0.016)
        high = noise(0.7, 1400, 7000, 12) * np.exp(-((t - 0.36) ** 2) / 0.006)
        return edges(0.55 * low + 0.45 * high, 0.02, 0.1), 0.34
    if name == "riser":
        t = seconds(1.6)
        lift = (t / 1.6) ** 2.6
        tone = np.sin(2 * np.pi * (180 * t + 170 * t**2)) * 0.18
        return edges((0.6 * noise(1.6, 900, 9000, 13) + tone) * lift, 0.05, 0.02), 1.6
    if name == "impact":
        t = seconds(1.5)
        boom = np.sin(2 * np.pi * (42 * t + 60 * (1 - np.exp(-t * 14)) / 14)) * np.exp(-t * 3.6)
        return edges(np.tanh(1.8 * boom) * 0.8 + 0.35 * noise(1.5, 300, 6000, 14) * np.exp(-t * 7), 0.001, 0.4), 0
    if name == "pop":
        t = seconds(0.12)
        return edges(np.sin(2 * np.pi * (420 * t + 2600 * t**2)) * np.exp(-t * 34) * 0.8, 0.002, 0.03), 0
    t = seconds(0.03)
    return edges(noise(0.03, 1800, 6500, 15) * np.exp(-t * 190) * 0.8, 0.0004, 0.01), 0


class Desk:
    """Stereo tracks to mix onto. Each instrument's note is computed once and placed as often as it is played."""

    def __init__(self, count: int):
        self.count = count
        self.drums = np.zeros((2, count), np.float32)
        self.band = np.zeros((2, count), np.float32)
        self.effects = np.zeros((2, count), np.float32)
        self.notes = {}

    def place(self, track: np.ndarray, sound: np.ndarray, at: float, level: float, pan: float = 0) -> None:
        start = round(at * RATE)
        if start < 0:
            sound, start = sound[-start:], 0
        sound = sound[: max(0, self.count - start)]
        track[0, start : start + len(sound)] += sound * (level * (1 - max(0, pan)))
        track[1, start : start + len(sound)] += sound * (level * (1 + min(0, pan)))

    def note(self, instrument: str, pitch: int, at: float, length: float, level: float, pan: float = 0) -> None:
        key = (instrument, pitch, round(length, 3))
        if key not in self.notes:
            self.notes[key] = INSTRUMENTS[instrument](hertz(pitch), length)
        self.place(self.band, self.notes[key], at, level, pan)


def voicing(chord: list, middle: int) -> list:
    """The chord's notes, each in the octave nearest the middle, so one chord moves to the next in small steps."""
    pitches = []
    for pitch in chord:
        pitches.append(middle + (pitch - middle + 6) % 12 - 6)
    return sorted(pitches)


def scale_of(key: str) -> list:
    """The five notes that fit over every chord of the key."""
    root = parse_chord(key)[0]
    steps = [0, 3, 5, 7, 10] if key.endswith("m") else [0, 2, 4, 7, 9]
    pitches = []
    for step in steps:
        pitches.append((root + step) % 12)
    return pitches


def nearest(classes: list, pitch: float) -> int:
    best = None
    for candidate in range(int(pitch) - 7, int(pitch) + 8):
        if candidate % 12 in classes and (best is None or abs(candidate - pitch) < abs(best - pitch)):
            best = candidate
    return best


def tune(chords: list, beats: int, key: str, chance: random.Random) -> list:
    """A melody that repeats itself: one bar's motif, said again over each chord, answered every second bar."""
    scale = scale_of(key)
    call, answer = chance.choice(MOTIFS), chance.choice(MOTIFS)
    shapes = []
    for _ in range(2):
        shape = [0]
        for _ in range(3):
            shape.append(shape[-1] + chance.choice([-3, -2, 2, 2, 4]))
        shapes.append(shape)
    notes = []
    for bar in range(-(-beats // BEATS_A_BAR)):
        tones = []
        for pitch in chords[bar % len(chords)]:
            tones.append(pitch % 12)
        rhythm, shape = (answer, shapes[1]) if bar % 4 == 3 else (call, shapes[0])
        for index, (beat, length) in enumerate(rhythm):
            fits = tones if beat == int(beat) else scale
            pitch = nearest(fits, 76 + max(-7, min(8, shape[index])))
            at = bar * BEATS_A_BAR + beat
            if at < beats:
                notes.append((at, min(length, beats - at), pitch))
    return notes


def room(length: float = 1.5) -> np.ndarray:
    t = seconds(length)
    shape = np.exp(-t * 4.2)
    shape[: int(0.012 * RATE)] = 0
    echo = np.stack([noise(length, 250, 5200, 21) * shape, noise(length, 250, 5200, 22) * shape])
    return echo / np.sqrt((echo**2).sum(axis=1, keepdims=True))


def convolve(sound: np.ndarray, echo: np.ndarray) -> np.ndarray:
    size = sound.shape[1] + echo.shape[1]
    size = 1 << (size - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(sound, size) * np.fft.rfft(echo, size), size)[:, : sound.shape[1]].astype(np.float32)


def perform(score: dict, duration: float) -> np.ndarray:
    """The checked score as stereo samples exactly as long as the video."""
    band = BANDS[score["style"]]
    chance = random.Random(score["seed"])
    beat = 60 / score["bpm"]
    count = round(duration * RATE)
    loop = score["end"] == "loop"
    desk = Desk(count + (int(2 * RATE) if loop else 0))
    kit = {}
    for name in band["drums"]:
        kit[name] = drum(name)
    kicks = []
    swing = band["swing"] * beat / STEPS
    total = 0
    for section in score["sections"]:
        total += section["beats"]
    # The last beat of a ringing end belongs to the final chord, struck once on the bar that ends the music.
    final = None if loop else max(0, min(total, duration / beat) - RING_SECONDS / beat)
    if final is not None:
        final = float(int(final))
    start = 0
    for number, section in enumerate(score["sections"]):
        play, energy = section["play"], section["energy"]
        chords = []
        for name in section["chords"]:
            chords.append(parse_chord(name))
        stop = start + section["beats"]
        if final is not None:
            stop = min(stop, max(start, final))
        steps = round((stop - start) * STEPS)

        def moment(step):
            return (start + step / STEPS) * beat + (swing if step % 2 else 0)

        if "drums" in play:
            for name, pattern in band["drums"].items():
                for step in range(steps):
                    mark = pattern[step % 16]
                    if mark == "." or (name in {"shaker", "clap"} and energy < 0.5):
                        continue
                    level = DRUM_LEVEL[name] * (1 if mark == "x" else 0.5) * (0.6 + 0.4 * energy) * chance.uniform(0.9, 1)
                    desk.place(desk.drums, kit[name], moment(step), level, 0.25 if name == "hat" else -0.25 if name == "shaker" else 0)
                    if name == "kick":
                        kicks.append(moment(step))
            if number + 1 < len(score["sections"]) and steps >= 8 and score["style"] != "calm":
                roll = kit.get("snare", kit.get("clap", kit.get("snap")))
                for index, step in enumerate(range(steps - 3, steps)):
                    desk.place(desk.drums, roll, moment(step), 0.14 + 0.07 * index)
        if "bass" in play:
            instrument, pattern, level = band["bass"]
            struck = [step for step in range(steps) if pattern[step % 16] != "."]
            for index, step in enumerate(struck):
                until = struck[index + 1] if index + 1 < len(struck) else steps
                chord = chords[(step // 16) % len(chords)]
                pitch = 33 + (chord[0] - 33) % 12
                desk.note(instrument, pitch, moment(step), (until - step) / STEPS * beat * 0.92, 0.42 * level)
        if "chords" in play:
            instrument, pattern, level = band["chords"]
            for step in range(steps):
                if pattern[step % 16] == ".":
                    continue
                rest = 16 - step % 16
                length = min(rest, steps - step) / STEPS * beat if instrument in {"pad", "keys"} else beat / 2
                notes = voicing(chords[(step // 16) % len(chords)], 62)
                for index, pitch in enumerate(notes):
                    strum = 0.012 * index if instrument == "keys" else 0
                    desk.note(instrument, pitch, moment(step) + strum, length, 0.2 * level * (0.7 + 0.3 * energy), -0.3 + 0.6 * index / max(1, len(notes) - 1))
        if "arp" in play:
            instrument, every, level = band["arp"]
            order = [0, 1, 2, 1, 3, 2, 1, 2]
            for index, step in enumerate(range(0, steps, every)):
                notes = voicing(chords[(step // 16) % len(chords)], 74)
                pitch = notes[order[index % 8] % len(notes)]
                desk.note(instrument, pitch, moment(step), every / STEPS * beat, 0.42 * level * (1 if index % 2 == 0 else 0.75), 0.35 if index % 2 else -0.35)
        if "lead" in play or section["lead"]:
            instrument, level = band["lead"]
            if section["lead"]:
                notes, at = [], 0
                for pitch, length in parse_melody(section["lead"]):
                    if pitch is not None:
                        notes.append((at, length, pitch))
                    at += length
            else:
                notes = tune(chords, section["beats"], score["key"], random.Random(score["seed"]))
            for at, length, pitch in notes:
                if at < steps / STEPS:
                    desk.note(instrument, pitch, (start + at) * beat, length * beat * 0.95, 0.42 * level)
        start += section["beats"]
    if final is not None:
        at = final * beat
        last = parse_chord(score["sections"][-1]["chords"][(int(score["sections"][-1]["beats"] - 1) // BEATS_A_BAR) % len(score["sections"][-1]["chords"])])
        home = parse_chord(score["key"]) if score["sections"][-1]["beats"] >= BEATS_A_BAR else last
        instrument = band["chords"][0]
        for index, pitch in enumerate(voicing(home, 62)):
            desk.note(instrument, pitch, at, duration - at, 0.24, -0.3 + 0.3 * index)
            desk.note("bell", pitch + 12, at + 0.02 * index, duration - at, 0.1, 0.3 - 0.3 * index)
        desk.note("round", 33 + (home[0] - 33) % 12, at, duration - at, 0.42)
        if any("drums" in section["play"] for section in score["sections"]):
            desk.place(desk.drums, kit["kick"], at, 0.8)
            kicks.append(at)
    return finish(desk, band, kicks, count, loop) + play_hits(score["hits"], count)


def finish(desk: Desk, band: dict, kicks: list, count: int, loop: bool) -> np.ndarray:
    if band["pump"]:
        # The band steps back at each kick, which is what makes it move.
        duck = np.ones(desk.count, np.float32)
        dip = 1 - band["pump"] * np.exp(-seconds(0.3) * 13)
        for at in kicks:
            start = round(at * RATE)
            part = duck[start : start + len(dip)]
            np.minimum(part, dip[: len(part)], out=part)
        desk.band *= duck
    sound = desk.band + convolve(desk.band, room()) * band["room"] + desk.drums + convolve(desk.drums, room(0.6)) * band["room"] * 0.25
    if "dust" in band:
        sound += noise(desk.count / RATE, 500, 7000, 31)[: desk.count] * band["dust"]
    if loop:
        tail = sound[:, count:].copy()
        sound = sound[:, :count].copy()
        width = min(count, tail.shape[1])
        sound[:, :width] += tail[:, :width]
    else:
        fall = min(count, int(FADE_SECONDS * RATE))
        sound[:, count - fall : count] *= np.linspace(1, 0, fall, dtype=np.float32) ** 1.5
    return np.tanh(sound * 1.1) / 1.1


def play_hits(hits: list, count: int) -> np.ndarray:
    desk = Desk(count)
    for hit in hits:
        sound, lead = hit_sound(hit["sound"])
        desk.place(desk.effects, sound, hit["at"] - lead, 0.5 * 10 ** (hit["level"] / 20))
    return desk.effects
