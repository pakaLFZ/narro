"""Where the beats of a performance fall when its tempo breathes, which of them are strong, and how far a film's scenes and layers are from them.

The beats are found as in Ellis, Beat Tracking by Dynamic Programming (https://www.ee.columbia.edu/~dpwe/pubs/Ellis07-beattrack.pdf), with a tempo that may change along the way, as in the tempograms of Grosche and Müller (https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S2_TempogramAutocorrelation.html).
"""
import numpy as np

from .store import Refused
from .study import HOP, SHORTEST_MUSIC, SOUND_RATE, onset_strength

SECOND = SOUND_RATE // HOP
BAR = 4
PERIODS = np.geomspace(0.3, 1.2, 97)
USUAL_PERIOD = 0.55
LOOK_SECONDS = 8
LOOK_STEP = SECOND // 2
TEMPO_STIFFNESS = 60
BEAT_STIFFNESS = 60
METERS = (4, 3, 2)
SLIP = 12
BASS_HERTZ = 260
LOWEST_NOTE = 55
NOTES = 30
AROUND = 12
FAINTEST = 0.25
SILENCE = 1e-3
EARLY_SECONDS = 0.007


def best_path(gains: np.ndarray, costs: np.ndarray) -> np.ndarray:
    """The state at each step that gains most in all, where costs[a, b] is what it costs to go from a to b."""
    came = np.zeros(gains.shape, int)
    total = gains[0]
    for step in range(1, len(gains)):
        ways = total[:, None] - costs
        came[step] = ways.argmax(axis=0)
        total = ways.max(axis=0) + gains[step]
    path = [int(total.argmax())]
    for step in range(len(gains) - 1, 0, -1):
        path.append(int(came[step, path[-1]]))
    return np.array(path[::-1])


def find_periods(rises: np.ndarray) -> np.ndarray:
    """The seconds from beat to beat at every hundredth of a second."""
    half = LOOK_SECONDS * SECOND // 2
    shape = np.hanning(2 * half)
    padded = np.pad(rises, half)
    lags = PERIODS * SECOND
    gains = []
    for at in range(0, len(rises), LOOK_STEP):
        piece = padded[at : at + 2 * half] * shape
        repeats = np.fft.irfft(np.abs(np.fft.rfft(piece, 4 * half)) ** 2)[: 2 * half]
        repeats = repeats / max(repeats[0], 1e-9)
        near = np.maximum(np.maximum(repeats[1:-1], repeats[:-2]), repeats[2:])
        places = np.arange(1, len(near) + 1)
        gains.append(np.interp(lags, places, near) + 0.5 * np.interp(2 * lags, places, near))
    gains = np.array(gains) * np.exp(-0.5 * (np.log2(PERIODS / USUAL_PERIOD) / 0.9) ** 2)
    apart = np.log2(PERIODS[:, None] / PERIODS[None, :])
    path = best_path(gains, TEMPO_STIFFNESS * apart**2)
    return np.interp(np.arange(len(rises)), np.arange(len(path)) * LOOK_STEP, PERIODS[path])


def find_beats(rises: np.ndarray, periods: np.ndarray) -> np.ndarray:
    """The hundredths of a second at which beats fall: on onsets, and about a period from one another."""
    total = rises.copy()
    came = np.full(len(rises), -1)
    for at in range(len(rises)):
        period = periods[at] * SECOND
        first, last = max(0, at - round(2 * period)), at - round(period / 2)
        if last <= first:
            continue
        gaps = at - np.arange(first, last)
        ways = total[first:last] - BEAT_STIFFNESS * np.log2(gaps / period) ** 2
        best = int(ways.argmax())
        if ways[best] > 0:
            came[at] = first + best
            total[at] += ways[best]
    tail = max(0, len(rises) - round(1.5 * periods[-1] * SECOND))
    beats = [tail + int(total[tail:].argmax())]
    while came[beats[-1]] >= 0:
        beats.append(int(came[beats[-1]]))
    return np.array(beats[::-1])


def find_strong(accents: np.ndarray) -> tuple:
    """Which beats begin a group of 2, 3 or 4, and the group. The count may slip, at a price, as a player lingers or a beat is missed."""
    best = -np.inf
    for meter in METERS:
        lift = even(accents)
        gains = np.zeros((len(accents), meter))
        gains[:, 0] = lift * (1 - 1 / meter) ** 0.5
        gains[:, 1:] = -lift[:, None] / (meter - 1) * (1 - 1 / meter) ** 0.5
        costs = np.full((meter, meter), float(SLIP))
        for count in range(meter):
            costs[count, (count + 1) % meter] = 0
        path = best_path(gains, costs)
        gained = gains[np.arange(len(path)), path].sum() - SLIP * np.count_nonzero(np.diff(path) % meter != 1 % meter)
        if gained > best:
            best, strong, group = gained, path == 0, meter
    return strong, group


def jumps(samples: np.ndarray, beats: np.ndarray) -> np.ndarray:
    """How much louder it is just after each beat than just before, beside the beats around it."""
    power = np.concatenate([[0], np.cumsum(samples.astype(float) ** 2)])

    def level(begin: float, end: float) -> np.ndarray:
        first = np.clip(((beats + begin) * SOUND_RATE).astype(int), 0, len(samples))
        last = np.clip(((beats + end) * SOUND_RATE).astype(int), 0, len(samples))
        return np.sqrt((power[last] - power[first]) / np.maximum(last - first, 1))

    after = level(0, 0.15)
    rise = np.maximum(after - 0.7 * level(-0.12, -0.02), 0)
    usual = np.convolve(np.pad(after, AROUND, mode="reflect" if len(after) > AROUND else "edge"), np.ones(2 * AROUND + 1) / (2 * AROUND + 1), mode="valid")
    return rise / np.maximum(usual, 1e-9)


def new_notes(samples: np.ndarray, beats: np.ndarray) -> np.ndarray:
    """How much sounds from each beat to the next that did not sound before it, over the semitones of the lower half of a piano, where harmony changes."""
    size = SOUND_RATE
    frequencies = np.fft.rfftfreq(size, 1 / SOUND_RATE)
    edges = np.searchsorted(frequencies, LOWEST_NOTE * 2 ** ((np.arange(NOTES + 1) - 0.5) / 12))
    ends = np.append(beats[1:], beats[-1] + np.diff(beats).mean())
    before = np.zeros(NOTES)
    fresh = []
    for begin, end in zip(beats, ends):
        piece = samples[int((begin + 0.02) * SOUND_RATE) : int(end * SOUND_RATE)][:size]
        if len(piece) < 2:
            fresh.append(0)
            continue
        spectrum = np.abs(np.fft.rfft(piece * np.hanning(len(piece)), size))
        levels = np.log10(np.maximum(np.maximum.reduceat(spectrum, edges)[:-1], spectrum.max() / 100 + 1e-6))
        fresh.append(np.maximum(levels - before, 0).sum())
        before = levels
    fresh[0] = np.median(fresh)
    return np.array(fresh)


def even(values: np.ndarray) -> np.ndarray:
    return (values - values.mean()) / max(values.std(), 1e-9)


def listen(samples: np.ndarray) -> list:
    """Every beat as its second, and whether it is a strong one."""
    if len(samples) < SHORTEST_MUSIC * SOUND_RATE or np.abs(samples).max() < SILENCE:
        raise Refused("The music is too short or too quiet to find beats in.")
    rises = onset_strength(samples)
    rises = np.convolve(rises, np.hanning(7)[1:-1] / np.hanning(7).sum(), mode="same")
    rises = np.minimum(rises / rises.std(), 6)
    beats = find_beats(rises, find_periods(rises))
    beats = beats / SECOND + EARLY_SECONDS
    loud = jumps(samples, beats)
    played = np.flatnonzero(loud > FAINTEST * np.median(loud))
    beats = beats[played[0] : played[-1] + 1]
    spectrum = np.fft.rfft(samples)
    spectrum[round(BASS_HERTZ * len(samples) / SOUND_RATE) :] = 0
    bass = np.fft.irfft(spectrum, len(samples))
    strong, _ = find_strong(even(jumps(samples, beats) + jumps(bass, beats)) + even(new_notes(samples, beats)))
    found = []
    for beat, is_strong in zip(beats, strong):
        found.append((round(float(beat), 3), bool(is_strong)))
    return found


def track_beats(settings: dict, script, score: dict, duration: float, scenes: list) -> list:
    """The beats under a film, at the film's own seconds."""
    from . import sound
    from .study import hear
    resolved = sound.resolve(score, duration, scenes)
    found = []
    if "file" in resolved:
        path = script / resolved["file"]
        if not path.exists():
            raise Refused(f"{resolved['file']} is missing from {script}.")
        _, samples = hear(settings, path)
        first = max(0, resolved["start"] - LOOK_SECONDS)
        heard = samples[round(first * SOUND_RATE) : round((resolved["start"] + duration + LOOK_SECONDS) * SOUND_RATE)]
        for moment, strong in listen(heard):
            found.append((round(moment + first - resolved["start"], 3), strong))
    else:
        beat = 60 / resolved["bpm"]
        for index in range(int(duration / beat) + 1):
            found.append((round(index * beat, 3), index % BAR == 0))
    within = []
    for moment, strong in found:
        if 0 <= moment <= duration:
            within.append((moment, strong))
    return within


def nearest(moments: np.ndarray, at: float) -> float:
    return float(moments[np.abs(moments - at).argmin()])


def distances(film: dict, beats: list) -> list:
    """Each scene, and each layer that is seen or heard to begin inside one, as (kind, name, its start, the nearest strong beat), in the order of the film."""
    from .film import scenes_of
    strong = np.array([moment for moment, is_strong in beats if is_strong])
    if not len(strong):
        raise Refused("The music has no strong beat within the film.")
    starts = []
    for scene in scenes_of(film):
        starts.append(("scene", scene["name"], scene["start"]))
    begun = {start for _, _, start in starts}
    for layer in film["layers"]:
        if not layer.get("hidden") and layer["start"] < film["duration"] and layer["start"] not in begun:
            starts.append((layer["type"], layer["id"], layer["start"]))
    told = []
    for kind, name, start in sorted(starts, key=lambda each: (each[2], each[0] != "scene")):
        told.append((kind, name, start, nearest(strong, start)))
    return told


def snap(film: dict, hits: list, beats: list, most: float, holds: dict) -> tuple:
    """The edits that move each scene's start, but the first, to the strong beat nearest to it, by whole frames; the hits; and for each scene its name, its start before and after, the beat, and why it did not move; and what to look after in the layers. A start further than most from a strong beat stays where it is."""
    from .film import change, scenes_of
    from .retime import SHORTEST_SCENE, slide
    strong = np.array([moment for moment, is_strong in beats if is_strong])
    if not len(strong):
        raise Refused("The music has no strong beat within the film.")
    was = film
    before = scenes_of(film)
    edits = []
    told = [(before[0]["name"], before[0]["start"], before[0]["start"], nearest(strong, before[0]["start"]), [])] if before else []
    for index in range(1, len(before)):
        name, start = before[index]["name"], before[index]["start"]
        now = scenes_of(film)
        beat = nearest(strong, start)
        says = []
        wanted = beat
        if abs(beat - start) > most:
            wanted = start
            says.append(f"the nearest strong beat is more than {most:g} s away")
        by = round((wanted - now[index]["start"]) * film["fps"]) / film["fps"]
        if by and now[index - 1]["duration"] + by < SHORTEST_SCENE:
            says.append("the scene before it would be gone, so it does not move by itself")
        elif by:
            try:
                fresh, hits = slide(film, hits, now[index]["start"], by, holds)
                film = change(film, fresh)
                edits += fresh
            except Refused as reason:
                says.append(f"{reason}, so it does not move by itself")
        told.append((name, start, scenes_of(film)[index]["start"], beat, says))
    after = scenes_of(film)
    ends = {}
    for old, new in zip(before, after):
        ends[round((old["start"] + old["duration"]) * film["fps"])] = new["start"] + new["duration"], new["name"]
    now = {}
    for layer in film["layers"]:
        now[layer["id"]] = layer
    notes = []
    for layer in was["layers"]:
        end, scene = ends.get(round(layer["end"] * film["fps"]), (0, ""))
        short = end - now[layer["id"]]["end"]
        if layer["id"] in holds and short > 0.5 / film["fps"]:
            notes.append(f"{layer['id']} has no more pictures: it ends {short:.2f} s before {scene} does")
        if layer.get("locked") and edits:
            notes.append(f"{layer['id']} is locked, so it stays at {layer['start']:g} s")
    return edits, hits, told, notes
