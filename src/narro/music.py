"""The score: what the music plays, as data an agent writes and changes. synth.py turns it into sound."""
import random
import re

from .store import Refused

NOTES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
SHARPS = {
    "C#": "Db",
    "D#": "Eb",
    "F#": "Gb",
    "G#": "Ab",
    "A#": "Bb",
}
QUALITIES = {
    "": [0, 4, 7],
    "m": [0, 3, 7],
    "7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],
    "m9": [0, 3, 7, 10, 14],
    "maj9": [0, 4, 7, 11, 14],
    "add9": [0, 4, 7, 14],
    "sus2": [0, 2, 7],
    "sus4": [0, 5, 7],
    "5": [0, 7, 12],
    "dim": [0, 3, 6],
}
LAYERS = ["drums", "bass", "chords", "arp", "lead"]
HITS = ["whoosh", "pop", "click", "riser", "impact"]
MAX_SECONDS = 600
BEATS_A_BAR = 4
MIN_SECTION_BEATS = 2

# Each progression is (semitones above the key, chord quality), one chord a bar.
STYLES = {
    "bright": {
        "label": "Bright",
        "says": "Plucks and claps, upbeat",
        "bpm": [108, 124],
        "keys": ["C", "D", "F", "G"],
        "progressions": [
            [(0, "add9"), (7, ""), (9, "m7"), (5, "add9")],
            [(5, "add9"), (0, ""), (7, "sus4"), (9, "m7")],
        ],
    },
    "calm": {
        "label": "Calm",
        "says": "Soft pads and keys, slow",
        "bpm": [68, 88],
        "keys": ["C", "Eb", "F", "Ab"],
        "progressions": [
            [(0, "maj9"), (9, "m7"), (5, "maj9"), (7, "sus4")],
            [(5, "maj9"), (0, "add9"), (2, "m7"), (0, "maj7")],
        ],
    },
    "lofi": {
        "label": "Lo-fi",
        "says": "Warm keys, dusty swung beat",
        "bpm": [72, 90],
        "keys": ["C", "Eb", "F", "Bb"],
        "progressions": [
            [(2, "m9"), (7, "7"), (0, "maj9"), (9, "m7")],
            [(5, "maj7"), (4, "m7"), (2, "m9"), (0, "maj9")],
        ],
    },
    "drive": {
        "label": "Drive",
        "says": "Pulsing synths, four to the floor",
        "bpm": [116, 130],
        "keys": ["A", "D", "E", "G"],
        "minor": True,
        "progressions": [
            [(0, "m"), (8, ""), (3, ""), (10, "")],
            [(0, "m7"), (3, "add9"), (8, "maj7"), (10, "")],
        ],
    },
    "bold": {
        "label": "Bold",
        "says": "Deep bass, half-time drums",
        "bpm": [132, 150],
        "keys": ["C", "D", "F", "G"],
        "minor": True,
        "progressions": [
            [(0, "m"), (0, "m"), (8, ""), (7, "m")],
            [(0, "m"), (3, ""), (8, ""), (10, "")],
        ],
    },
    "playful": {
        "label": "Playful",
        "says": "Marimba and snaps, bouncy",
        "bpm": [100, 118],
        "keys": ["C", "F", "G", "Bb"],
        "progressions": [
            [(0, ""), (9, "m"), (5, ""), (7, "")],
            [(0, ""), (5, ""), (0, ""), (7, "7")],
        ],
    },
}


def parse_note(name: str) -> int:
    """A pitch such as Eb4 as its MIDI number."""
    match = re.fullmatch(r"([A-G][b#]?)(-?\d)", name)
    if not match or SHARPS.get(match[1], match[1]) not in NOTES:
        raise Refused(f"\"{name}\" is not a note. Write a letter, b or # if any, and an octave: C4, Eb5, F#3.")
    return NOTES.index(SHARPS.get(match[1], match[1])) + 12 * (int(match[2]) + 1)


def parse_chord(name: str) -> list:
    """The chord's pitch classes above C, root first."""
    match = re.fullmatch(r"([A-G][b#]?)(.*)", name)
    if not match or match[2] not in QUALITIES or SHARPS.get(match[1], match[1]) not in NOTES:
        raise Refused(f"\"{name}\" is not a chord narro plays. Write a root and one of: {', '.join(QUALITIES)[2:]}, or the root alone for major.")
    root = NOTES.index(SHARPS.get(match[1], match[1]))
    pitches = []
    for step in QUALITIES[match[2]]:
        pitches.append(root + step)
    return pitches


def parse_melody(text: str) -> list:
    """"E5 1, G5 0.5, - 0.5" as (MIDI number or None, beats)."""
    notes = []
    for part in text.split(","):
        words = part.split()
        try:
            name, beats = words[0], float(words[1])
        except (IndexError, ValueError):
            raise Refused(f"\"{part.strip()}\" in a melody is not \"note beats\", such as \"E5 1\" or \"- 0.5\" for a rest.")
        if not 0 < beats <= 64:
            raise Refused(f"\"{part.strip()}\" lasts {beats:g} beats; write more than 0 and at most 64.")
        notes.append((None if name == "-" else parse_note(name), beats))
    return notes


def fit_tempo(style: dict, starts: list, duration: float) -> float:
    """The tempo of the style whose beats, and best of all bars, fall on the scene cuts."""
    low, high = style["bpm"]
    middle = (low + high) / 2
    best = None
    for step in range((high - low) * 4 + 1):
        bpm = low + step / 4
        cost = abs(bpm - middle) / 400
        for moment in [*starts, duration]:
            beats = moment * bpm / 60
            cost += abs(beats - round(beats))
            cost += abs(beats / BEATS_A_BAR - round(beats / BEATS_A_BAR)) / 2
        if best is None or cost < best[0]:
            best = (cost, bpm)
    return best[1]


def plan(style_name: str, duration: float, scenes: list, seed: int = 1, level: float = 0, bpm=None, key_name=None) -> dict:
    """A whole score fitted to the video: one section a scene, cut on the beat."""
    if style_name not in STYLES:
        raise Refused(f"No style named {style_name}. The styles are: {', '.join(STYLES)}.")
    style = STYLES[style_name]
    chance = random.Random(f"{style_name}-{seed}")
    starts = []
    for scene in scenes:
        if scene["start"] > 0 and scene["start"] < duration:
            starts.append(scene["start"])
    bpm = number(bpm, "bpm", 40, 220) if bpm else fit_tempo(style, starts, duration)
    total = max(MIN_SECTION_BEATS, round(duration * bpm / 60))
    cuts = [(0, scenes[0]["name"] if scenes else "Music")]
    for scene in scenes[1:]:
        beat = round(scene["start"] * bpm / 60)
        if beat - cuts[-1][0] >= MIN_SECTION_BEATS and total - beat >= MIN_SECTION_BEATS:
            cuts.append((beat, scene["name"]))
    key = NOTES.index(chance.choice(style["keys"]))
    if key_name:
        key = parse_chord(str(key_name))[0] % 12
    progression = chance.choice(style["progressions"])
    sections = []
    chord_at = 0
    for index, (beat, name) in enumerate(cuts):
        until = cuts[index + 1][0] if index + 1 < len(cuts) else total
        chords = []
        for _ in range(-(-(until - beat) // BEATS_A_BAR)):
            step, quality = progression[chord_at % len(progression)]
            chords.append(NOTES[(key + step) % 12] + quality)
            chord_at += 1
        first, last = index == 0, index == len(cuts) - 1
        if len(cuts) == 1:
            play, energy = LAYERS, 0.85
        elif first:
            play, energy = ["drums", "bass", "chords", "arp"], 0.75
        elif last:
            play, energy = ["drums", "bass", "chords", "lead"], 0.8
        else:
            play, energy = LAYERS, min(1, 0.85 + 0.05 * index)
        sections.append({
            "name": name,
            "beats": until - beat,
            "chords": chords,
            "play": list(play),
            "energy": round(energy, 2),
        })
    return {
        "style": style_name,
        "seed": seed,
        "bpm": bpm,
        "key": NOTES[key] + ("m" if style.get("minor") else ""),
        "level": level,
        "end": "ring",
        "sections": sections,
        "hits": [],
    }


def number(value, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise Refused(f"music.json: {name} is a number from {low:g} to {high:g}, not {value!r}.")
    return value


def check(score: dict) -> dict:
    """The score with its defaults filled in, or a refusal that names what is wrong."""
    if not isinstance(score, dict):
        raise Refused("music.json holds one object.")
    if "file" in score:
        if not isinstance(score["file"], str) or score["file"].startswith("/") or ".." in score["file"].split("/"):
            raise Refused("music.json: \"file\" is the track's path inside the script folder, such as music/track.mp3.")
        return {
            "file": score["file"],
            "start": number(score.get("start", 0), "start", 0, 3600),
            "level": number(score.get("level", 0), "level", -30, 6),
            "hits": check_hits(score.get("hits", [])),
        }
    if score.get("style") not in STYLES:
        raise Refused(f"music.json: \"style\" is one of {', '.join(STYLES)}.")
    if score.get("end", "ring") not in {"ring", "loop"}:
        raise Refused("music.json: \"end\" is ring (the last chord rings out) or loop (the end runs into the start).")
    if not isinstance(score.get("sections"), list) or not score["sections"]:
        raise Refused("music.json: \"sections\" is a list with at least one section. `narro music NAME --style STYLE` writes one.")
    key = str(score.get("key", "C"))
    parse_chord(key)
    bpm = number(score.get("bpm"), "bpm", 40, 220)
    sections = []
    for index, section in enumerate(score["sections"], 1):
        where = f"section {index}"
        if not isinstance(section, dict) or not isinstance(section.get("chords"), list) or not section["chords"]:
            raise Refused(f"music.json: {where} has \"chords\", one a bar, such as [\"C\", \"Am7\"].")
        for chord in section["chords"]:
            parse_chord(str(chord))
        play = section.get("play", LAYERS)
        unknown = set(play) - set(LAYERS)
        if unknown:
            raise Refused(f"music.json: {where} plays {', '.join(sorted(unknown))}; the layers are {', '.join(LAYERS)}.")
        melody = section.get("lead")
        if melody is not None:
            parse_melody(melody)
        sections.append({
            "name": str(section.get("name", where)),
            "beats": int(number(section.get("beats"), f"{where}'s beats", 1, 2000)),
            "chords": [str(chord) for chord in section["chords"]],
            "play": list(play),
            "energy": number(section.get("energy", 0.85), f"{where}'s energy", 0, 1),
            "lead": melody,
        })
    if sum(section["beats"] for section in sections) * 60 / bpm > MAX_SECONDS:
        raise Refused(f"music.json: the sections last over {MAX_SECONDS} seconds.")
    return {
        "style": score["style"],
        "seed": int(number(score.get("seed", 1), "seed", 0, 10**9)),
        "bpm": bpm,
        "key": key,
        "level": number(score.get("level", 0), "level", -30, 6),
        "end": score.get("end", "ring"),
        "sections": sections,
        "hits": check_hits(score.get("hits", [])),
    }


def check_hits(hits: list) -> list:
    checked = []
    if not isinstance(hits, list):
        raise Refused("music.json: \"hits\" is a list such as [{\"at\": 3, \"sound\": \"pop\"}].")
    for hit in hits:
        if not isinstance(hit, dict) or hit.get("sound") not in HITS:
            raise Refused(f"music.json: a hit is {{\"at\": seconds, \"sound\": one of {', '.join(HITS)}}}.")
        checked.append({
            "at": number(hit.get("at"), "a hit's \"at\"", 0, MAX_SECONDS),
            "sound": hit["sound"],
            "level": number(hit.get("level", 0), "a hit's level", -30, 12),
        })
    return checked
