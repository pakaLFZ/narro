"""What can be measured in a finished video, and where two videos differ. It does not read words or judge style: whoever asks does that by looking at the sheets.

Cuts follow PySceneDetect's AdaptiveDetector (https://www.scenedetect.com/docs/head/api/detectors.html): a frame's change against the average change of its neighbours.
Tempo follows Ellis (https://www.ee.columbia.edu/~dpwe/talks/ellis-coversong-mirex06-poster.pdf): the autocorrelation of onset strength, weighted towards 120 bpm.
"""
import json
import re
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .render import media_facts, tool
from .store import Refused, write_json

VERSION = 1
CHUNK = 64

MEASURE_WIDTH = 96
CUT_RATIO = 3
CUT_NEIGHBOUR_SECONDS = 1 / 15
WHOLE_PICTURE_CHANGE = 15
SMALLEST_CUT_CHANGE = 0.4
REPLACED_DETAIL = 0.25
FAINTEST_DETAIL = 12
STILL_LEVELS = 4
COLOR_STEP = 4
COLOR_REACH = 40
COLORS = 5
SMALLEST_COLOR_SHARE = 0.02

SOUND_RATE = 16000
HOP = 160
WINDOW = 512
SLOWEST, FASTEST = 50, 200
USUAL_BPM = 120
SHORTEST_MUSIC = 6
WEAKEST_TEMPO = 0.2
QUIETEST_LUFS = -60
ON_BEAT_SECONDS = 0.07

COMPARE_WIDTH = 90
AREA = 10
SPOT_PERCENT = 10
AREA_PERCENT = 2.5
SAME_SPAN_SECONDS = 0.1
DIFFERENCE_ROWS = 8
DIFFERENCE_GAIN = 3

SHEET_SIDE = 1600
WIDEST_CELL = 520
LABEL_HEIGHT = 18
GAP = 6
SHOTS_A_SHEET = 24
MOST_FRAMES = 60
TOLD_SHOTS = 24


def read_facts(settings: dict, video: Path) -> tuple:
    """The picture's facts, and the time of every frame as the file states it, so a variable frame rate is measured too."""
    if not video.is_file():
        raise Refused(f"There is no video at {video}. Check the path.")
    media = media_facts(settings, video)
    if "width" not in media:
        raise Refused(f"{video.name} has no picture. Give a video file.")
    command = [tool(settings, "ffprobe"), "-v", "error", "-select_streams", "V:0", "-show_entries", "packet=pts_time,dts_time,flags:format=start_time", "-of", "json", str(video)]
    found = json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)
    begin = float(found["format"].get("start_time", 0))
    times = []
    for packet in found["packets"]:
        if "D" not in packet["flags"]:
            times.append(float(packet.get("pts_time", packet.get("dts_time", 0))) - begin)
    if len(times) < 2 or max(times) <= min(times):
        raise Refused(f"{video.name} is a single picture. Give a video with at least two frames.")
    times = np.sort(times)
    fps = (len(times) - 1) / (times[-1] - times[0])
    shape = Fraction(media["width"], media["height"]).limit_denominator(21)
    facts = {
        "width": media["width"],
        "height": media["height"],
        "shape": f"{shape.numerator}:{shape.denominator}",
        "ratio": round(media["width"] / media["height"], 4),
        "fps": round(float(fps), 3),
        "frames": len(times),
        "duration": round(float(times[-1] + 1 / fps), 3),
    }
    return facts, times, media["sound"]


def stream(settings: dict, video: Path, size: tuple, filters: str = "", begin: float = 0, chunk: int = CHUNK):
    """The video's frames at a size, a chunk at a time."""
    width, height = size
    command = [tool(settings, "ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{begin:.6f}", "-i", str(video), "-map", "0:V:0", "-vf", f"{filters}scale={width}:{height}:flags=area", "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    frame = width * height * 3
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=log)
        try:
            while data := process.stdout.read(frame * chunk):
                yield np.frombuffer(data[: len(data) // frame * frame], np.uint8).reshape(-1, height, width, 3)
            if process.wait():
                log.seek(0)
                raise Refused(f"{video.name} could not be read to its end:\n{log.read()[-800:].decode(errors='replace')}")
        finally:
            process.kill()
            process.stdout.close()
            process.wait()


def pull(settings: dict, video: Path, times: np.ndarray, numbers: list, size: tuple):
    """The numbered frames, in rising order, from one pass that starts just before the first of them."""
    first = numbers[0]
    begin = (times[first - 1] + times[first]) / 2 if first else 0
    wanted = []
    for number in sorted(set(numbers)):
        wanted.append(f"eq(n,{number - first})")
    # ffmpeg refuses a long flat sum, so the terms are added in pairs, and the pairs in pairs.
    while len(wanted) > 1:
        paired = []
        for at in range(0, len(wanted), 2):
            paired.append(f"({'+'.join(wanted[at : at + 2])})")
        wanted = paired
    pictures = stream(settings, video, size, f"select='{wanted[0]}',", begin, 1)
    shown, picture = None, None
    for number in numbers:
        if number != shown:
            data = next(pictures, None)
            if data is None:
                raise Refused(f"{video.name} has no readable frame {number}. The file may be damaged.")
            shown, picture = number, Image.fromarray(data[0])
        yield picture


def measure(settings: dict, video: Path, facts: dict) -> dict:
    """One pass at a small size: how much each frame changes, how light it is, and a sample of its colors."""
    size = (MEASURE_WIDTH, max(2, round(MEASURE_WIDTH / facts["ratio"])))
    parts = {
        "change": [],
        "largest": [],
        "replaced": [],
        "light": [],
        "contrast": [],
        "colors": [],
    }
    before = None
    for frames in stream(settings, video, size):
        joined = np.concatenate([frames[:1] if before is None else before, frames]).astype(np.float32)
        before = frames[-1:]
        steps = np.abs(np.diff(joined, axis=0))
        grey = joined @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        detail = np.abs(np.diff(grey, axis=1))[:, :, 1:] + np.abs(np.diff(grey, axis=2))[:, 1:]
        detail[detail < FAINTEST_DETAIL] = 0
        gained = np.diff(detail, axis=0)
        total = detail.sum(axis=(1, 2))
        gone = np.maximum(-gained, 0).sum(axis=(1, 2)) / np.maximum(total[:-1], 1)
        fresh = np.maximum(gained, 0).sum(axis=(1, 2)) / np.maximum(total[1:], 1)
        parts["change"].append(steps.mean(axis=(1, 2, 3)))
        parts["largest"].append(steps.max(axis=(1, 2, 3)))
        parts["replaced"].append(np.minimum(gone, fresh))
        parts["light"].append(grey[1:].mean(axis=(1, 2)))
        parts["contrast"].append(grey[1:].std(axis=(1, 2)))
        parts["colors"].append(frames[:, 2::4, 2::4].copy())
    measured = {}
    for name, chunks in parts.items():
        measured[name] = np.concatenate(chunks)
    return measured


def find_cuts(change: np.ndarray, replaced: np.ndarray, fps: float) -> list:
    """The first frame of each new shot. The change must stand out from its neighbours, and either reach the whole picture or replace most of its detail, as one line of text after another does."""
    reach = max(2, round(fps * CUT_NEIGHBOUR_SECONDS))
    cuts = []
    for frame in range(1, len(change)):
        earlier = change[max(1, frame - reach) : frame]
        later = change[frame + 1 : frame + 1 + reach]
        around = np.concatenate([earlier, later])
        stands_out = change[frame] > earlier.max(initial=0) and change[frame] >= later.max(initial=0) and change[frame] >= CUT_RATIO * around.sum() / max(1, len(around))
        new_picture = change[frame] >= WHOLE_PICTURE_CHANGE or (change[frame] >= SMALLEST_CUT_CHANGE and replaced[frame] >= REPLACED_DETAIL)
        if stands_out and new_picture:
            cuts.append(frame)
    return cuts


def main_colors(samples: np.ndarray) -> list:
    """The colors that cover most, near ones counted together. What is left over is not listed, so the shares may add up to less than 1."""
    pixels = samples.reshape(-1, 3)
    pixels = pixels[:: len(pixels) // 1_000_000 + 1]
    parts = pixels >> COLOR_STEP
    bins = parts[:, 0].astype(int) * 256 + parts[:, 1].astype(int) * 16 + parts[:, 2]
    counts = np.bincount(bins, minlength=4096)
    means = np.zeros((4096, 3))
    for channel in range(3):
        means[:, channel] = np.bincount(bins, pixels[:, channel], 4096) / np.maximum(counts, 1)
    colors = []
    while len(colors) < COLORS:
        middle = means[counts.argmax()]
        near = (np.linalg.norm(means - middle, axis=1) < COLOR_REACH) & (counts > 0)
        share = counts[near].sum() / len(pixels)
        if share < SMALLEST_COLOR_SHARE:
            break
        red, green, blue = np.round(middle).astype(int)
        colors.append({
            "hex": f"#{red:02x}{green:02x}{blue:02x}",
            "share": round(float(share), 3),
        })
        counts[near] = 0
    return sorted(colors, key=lambda color: color["share"], reverse=True)


def percent(levels: float) -> float:
    return round(float(levels) / 255 * 100, 2)


def describe_shots(measured: dict, cuts: list, times: np.ndarray, end: float) -> list:
    shots = []
    starts = [0, *cuts]
    for index, first in enumerate(starts):
        until = starts[index + 1] if index + 1 < len(starts) else len(times)
        start = 0 if first == 0 else times[first]
        stop = times[until] if until < len(times) else end
        change = measured["change"][first + 1 : until]
        largest = measured["largest"][first + 1 : until]
        shots.append({
            "shot": index + 1,
            "start": round(float(start), 3),
            "duration": round(float(stop - start), 3),
            "first_frame": first,
            "last_frame": until - 1,
            "motion_percent": percent(change.mean()) if len(change) else 0.0,
            "still_share": round(float((largest <= STILL_LEVELS).mean()), 3) if len(largest) else 1.0,
            "colors": main_colors(measured["colors"][first:until]),
        })
    return shots


def hear(settings: dict, video: Path) -> tuple:
    """The loudness as narro's own mixes are measured, and the sound in one channel, from the same start as the picture."""
    filters = f"aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,ebur128=framelog=quiet,aresample={SOUND_RATE}"
    command = [tool(settings, "ffmpeg"), "-hide_banner", "-nostats", "-nostdin", "-i", str(video), "-map", "0:a:0", "-af", filters, "-ac", "1", "-f", "f32le", "-"]
    result = subprocess.run(command, capture_output=True)
    said = re.findall(r"I:\s+(\S+) LUFS", result.stderr.decode(errors="replace"))
    if result.returncode or not said:
        raise Refused(f"The sound of {video.name} could not be read:\n{result.stderr[-800:].decode(errors='replace')}")
    return float(said[-1]), np.frombuffer(result.stdout, np.float32)


def onset_strength(samples: np.ndarray) -> np.ndarray:
    """How much louder each hundredth of a second is than the one before it, summed over bands of pitch."""
    edges = np.unique(np.round(np.geomspace(60, 7500, 33) * WINDOW / SOUND_RATE).astype(int))
    pieces = np.lib.stride_tricks.sliding_window_view(np.pad(samples, WINDOW // 2), WINDOW)[::HOP]
    shape = np.hanning(WINDOW).astype(np.float32)
    bands = []
    for at in range(0, len(pieces), 2000):
        power = np.abs(np.fft.rfft(pieces[at : at + 2000] * shape)) ** 2
        bands.append(np.add.reduceat(power, edges, axis=1)[:, :-1])
    bands = np.concatenate(bands)
    levels = np.log10(np.maximum(bands, bands.max() * 1e-7))
    rises = np.maximum(np.diff(levels, axis=0, prepend=levels[:1]), 0).sum(axis=1)
    second = SOUND_RATE // HOP
    usual = np.convolve(np.pad(rises, second // 2, mode="edge"), np.ones(second + 1) / (second + 1), mode="valid")
    return rises - usual


def find_tempo(samples: np.ndarray):
    """One steady tempo and where its beats fall, or None when the sound does not repeat clearly enough."""
    if len(samples) < SHORTEST_MUSIC * SOUND_RATE:
        return None
    rises = onset_strength(samples)
    count = len(rises)
    spectrum = np.fft.rfft(rises, 2 * count)
    repeats = np.fft.irfft(np.abs(spectrum) ** 2)[:count] / np.arange(count, 0, -1)
    if repeats[0] <= 0:
        return None
    repeats /= repeats[0]
    second = SOUND_RATE / HOP
    lags = np.arange(round(60 / FASTEST * second), round(60 / SLOWEST * second) + 1)
    weight = np.exp(-0.5 * np.log2(60 * second / lags / USUAL_BPM) ** 2)
    # A beat repeats after three of itself as well, which half a beat, or one and a half, does less.
    around = np.maximum(np.maximum(repeats[1:-1], repeats[:-2]), repeats[2:])
    steady = np.minimum(around[lags - 1], around[3 * lags - 1])
    lag = lags[(steady * weight).argmax()]
    confidence = float(repeats[lag - 1 : lag + 2].max())
    if confidence < WEAKEST_TEMPO:
        return None
    moments = np.arange(count) / second
    strongest = 0
    for bpm in 60 * second / lag * np.linspace(0.97, 1.03, 241):
        turn = np.exp(-2j * np.pi * moments * bpm / 60)
        strength = abs(rises @ turn) + abs(rises @ turn**2) + abs(rises @ turn**4)
        if strength > strongest:
            strongest, best = strength, bpm
    period = 60 / best
    slots = round(period * second)
    folded = np.bincount((moments / period * slots).round().astype(int) % slots, rises, slots)
    smooth = folded + (np.roll(folded, 1) + np.roll(folded, -1)) / 2
    return {
        "bpm": round(float(best), 2),
        "confidence": round(min(1, confidence), 2),
        "first_beat": round(float(smooth.argmax() / slots * period), 3),
    }


def describe_sound(settings: dict, video: Path, has_track: bool, cuts: list) -> dict:
    sound = {
        "track": has_track,
        "heard": False,
        "lufs": None,
        "tempo": None,
        "cuts_on_beat": None,
        "cuts_on_beat_by_chance": None,
    }
    if not has_track:
        return sound
    level, samples = hear(settings, video)
    if level <= QUIETEST_LUFS:
        return sound
    sound["heard"], sound["lufs"], sound["tempo"] = True, level, find_tempo(samples)
    if sound["tempo"] and cuts:
        period = 60 / sound["tempo"]["bpm"]
        beats = (np.array(cuts) - sound["tempo"]["first_beat"]) / period
        away = np.abs(beats - np.round(beats)) * period
        sound["cuts_on_beat"] = round(float((away <= ON_BEAT_SECONDS).mean()), 3)
        sound["cuts_on_beat_by_chance"] = round(min(1, 2 * ON_BEAT_SECONDS / period), 3)
    return sound


def arrange(count: int, group: int, ratio: float) -> tuple:
    """How many cells a row holds, in whole groups, and a cell's size, so the pictures come out as large as the sheet allows."""
    best = (0, group)
    for columns in range(group, count + group, group):
        rows = -(-count // columns)
        width = min(WIDEST_CELL, SHEET_SIDE // columns - GAP, int((SHEET_SIDE / rows - LABEL_HEIGHT) * ratio))
        best = max(best, (width, columns))
    width, columns = best
    return columns, (max(16, width), max(16, round(width / ratio)))


def lay_sheet(cells: list, columns: int, size: tuple, target: Path) -> Path:
    """Pictures in rows, each with its label under it."""
    width, height = size
    rows = -(-len(cells) // columns)
    page = Image.new("RGB", ((width + GAP) * min(columns, len(cells)), (height + LABEL_HEIGHT) * rows), "white")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(12)
    for index, (label, picture) in enumerate(cells):
        x, y = (width + GAP) * (index % columns), (height + LABEL_HEIGHT) * (index // columns)
        if picture:
            page.paste(picture, (x + (width - picture.width) // 2, y + (height - picture.height) // 2))
        pen.text((x + 3, y + height + 1), label, fill="black", font=font)
    page.save(target, quality=88)
    return target


def shot_sheets(settings: dict, video: Path, times: np.ndarray, shots: list, ratio: float, room: Path) -> list:
    """The first, middle and last frame of each shot."""
    columns, size = arrange(3 * min(len(shots), SHOTS_A_SHEET), 3, ratio)
    numbers = []
    for shot in shots:
        first, last = shot["first_frame"], shot["last_frame"]
        numbers += [first, (first + last) // 2, last]
    pictures = pull(settings, video, times, numbers, size)
    sheets, cells = [], []
    for index, number in enumerate(numbers):
        cells.append((f"{index // 3 + 1}: {times[number]:.2f} s", next(pictures)))
        if len(cells) == 3 * SHOTS_A_SHEET or index + 1 == len(numbers):
            sheets.append(str(lay_sheet(cells, columns, size, room / f"shots-{len(sheets) + 1}.jpg")))
            cells = []
    return sheets


def kept_study(path: Path, source: dict):
    if not path.exists():
        return None
    found = json.loads(path.read_text())
    if found["version"] != VERSION or found["source"] != source:
        return None
    for sheet in found["sheets"]:
        if not Path(sheet).exists():
            return None
    return found


def study(settings: dict, video: Path, room: Path) -> dict:
    """Everything measured in one video, kept in the room until the file or the measuring changes."""
    video, room = Path(video).resolve(), Path(room).resolve()
    if not video.is_file():
        raise Refused(f"There is no video at {video}. Check the path.")
    source = {
        "path": str(video),
        "bytes": video.stat().st_size,
        "modified_ns": video.stat().st_mtime_ns,
    }
    kept = kept_study(room / "study.json", source)
    if kept:
        return kept
    facts, times, has_track = read_facts(settings, video)
    measured = measure(settings, video, facts)
    times = times[: len(measured["change"])]
    facts["frames"] = len(times)
    cuts = find_cuts(measured["change"], measured["replaced"], facts["fps"])
    shots = describe_shots(measured, cuts, times, facts["duration"])
    told_cuts, cut_times, lengths = [], [], []
    for frame in cuts:
        cut_times.append(float(times[frame]))
        told_cuts.append({
            "frame": frame,
            "at": round(float(times[frame]), 3),
        })
    for shot in shots:
        lengths.append(shot["duration"])
    room.mkdir(parents=True, exist_ok=True)
    for old in room.glob("shots-*.jpg"):
        old.unlink()
    found = {
        "version": VERSION,
        "source": source,
        "picture": facts,
        "pace": {
            "shots": len(shots),
            "median_shot": round(float(np.median(lengths)), 3),
            "shortest_shot": min(lengths),
            "first_cut": told_cuts[0]["at"] if cuts else None,
            "cuts_per_10s": round(len(cuts) / facts["duration"] * 10, 2),
        },
        "light": {
            "brightness_percent": percent(measured["light"].mean()),
            "contrast_percent": percent(measured["contrast"].mean()),
        },
        "palette": main_colors(measured["colors"]),
        "sound": describe_sound(settings, video, has_track, cut_times),
        "cuts": told_cuts,
        "shots": shots,
        "sheets": shot_sheets(settings, video, times, shots, facts["ratio"], room),
    }
    write_json(room / "study.json", found)
    return found


def frames(settings: dict, video: Path, start: float, end: float, target: Path) -> Path:
    """Every frame from one moment to another, or 60 of them evenly picked; the labels are the real frame numbers."""
    video, target = Path(video), Path(target)
    facts, times, _ = read_facts(settings, video)
    half = 0.5 / facts["fps"]
    numbers = np.flatnonzero((times >= start - half) & (times < end + half))
    if not len(numbers):
        raise Refused(f"No frame lies between {start:g} s and {end:g} s. {video.name} runs from 0 to {facts['duration']:g} s; give a start before the end.")
    if len(numbers) > MOST_FRAMES:
        numbers = numbers[np.linspace(0, len(numbers) - 1, MOST_FRAMES).round().astype(int)]
    numbers = numbers.tolist()
    columns, size = arrange(len(numbers), 1, facts["ratio"])
    cells = []
    for number, picture in zip(numbers, pull(settings, video, times, numbers, size)):
        cells.append((f"{times[number]:.2f} s  #{number}", picture))
    target.parent.mkdir(parents=True, exist_ok=True)
    return lay_sheet(cells, columns, size, target)


def nearest_frames(times: np.ndarray, moments: np.ndarray) -> np.ndarray:
    after = np.searchsorted(times, moments).clip(1, len(times) - 1)
    return after - (moments - times[after - 1] < times[after] - moments)


def chosen(settings: dict, video: Path, numbers: np.ndarray, size: tuple):
    """The numbered frames, in rising order and with repeats, out of the whole stream."""
    at, begin = 0, 0
    for frames in stream(settings, video, size):
        while at < len(numbers) and numbers[at] < begin + len(frames):
            yield frames[numbers[at] - begin]
            at += 1
        begin += len(frames)
        if at == len(numbers):
            return


def difference_spans(settings: dict, videos: list, times: list, ratio: float) -> tuple:
    """Where the pictures differ at the same moments, at the frames of the video that has fewer a second. A small spot must differ clearly and a larger area only a little, so that a copy saved again at lower quality is not a difference."""
    slower = 0 if np.diff(times[0]).mean() >= np.diff(times[1]).mean() else 1
    step = float(np.diff(times[slower]).mean())
    moments = times[slower][times[slower] < min(times[0][-1], times[1][-1]) + step / 2]
    numbers = [nearest_frames(times[0], moments), nearest_frames(times[1], moments)]
    down = max(1, round(COMPARE_WIDTH / AREA / ratio))
    size = (COMPARE_WIDTH, down * AREA)
    differs, amounts, shares = [], [], []
    for one, other in zip(chosen(settings, videos[0], numbers[0], size), chosen(settings, videos[1], numbers[1], size)):
        apart = (one.astype(np.float32) - other) / 255 * 100
        areas = np.abs(apart.reshape(down, AREA, -1, AREA, 3).mean(axis=(1, 3))).mean(axis=2)
        spots = np.abs(apart).mean(axis=2)
        differs.append(spots.max() >= SPOT_PERCENT or areas.max() >= AREA_PERCENT)
        amounts.append(spots.max())
        shares.append((spots >= AREA_PERCENT).mean())
    amounts = np.array(amounts)
    runs = []
    for index in np.flatnonzero(differs).tolist():
        if runs and moments[index] - moments[runs[-1][1]] <= SAME_SPAN_SECONDS + step / 2:
            runs[-1][1] = index
        else:
            runs.append([index, index])
    spans = []
    for first, last in runs:
        worst = first + int(amounts[first : last + 1].argmax())
        spans.append({
            "start": round(float(moments[first]), 3),
            "end": round(float(moments[last]) + step, 3),
            "first_video_frames": [int(numbers[0][first]), int(numbers[0][last])],
            "second_video_frames": [int(numbers[1][first]), int(numbers[1][last])],
            "largest_difference_percent": round(float(amounts[worst]), 1),
            "area_share": round(float(shares[worst]), 3),
            "at": round(float(moments[worst]), 3),
            "at_frames": [int(numbers[0][worst]), int(numbers[1][worst])],
        })
    return spans, round(float(moments[len(amounts) - 1]) + step, 3)


def difference_sheet(settings: dict, videos: list, times: list, spans: list, ratio: float, target: Path) -> Path:
    """First, second and difference, at the largest moment of the spans that differ most."""
    largest = sorted(spans, key=lambda span: span["largest_difference_percent"], reverse=True)[:DIFFERENCE_ROWS]
    largest.sort(key=lambda span: span["at"])
    columns, size = arrange(3 * len(largest), 3, ratio)
    pulls = []
    for side in range(2):
        numbers = []
        for span in largest:
            numbers.append(span["at_frames"][side])
        pulls.append(pull(settings, videos[side], times[side], numbers, size))
    cells = []
    for span, one, other in zip(largest, *pulls):
        apart = np.abs(np.asarray(one, np.int16) - np.asarray(other, np.int16)) * DIFFERENCE_GAIN
        cells.append((f"first {span['at']:.2f} s", one))
        cells.append((f"second {span['at']:.2f} s", other))
        cells.append((f"difference x{DIFFERENCE_GAIN}", Image.fromarray(apart.clip(0, 255).astype(np.uint8))))
    return lay_sheet(cells, columns, size, target)


def pair_sheets(settings: dict, studies: list, videos: list, times: list, room: Path) -> list:
    """The middle frame of each shot of the first video beside that of the same shot, by order, of the second."""
    ratios = [studies[0]["picture"]["ratio"], studies[1]["picture"]["ratio"]]
    cell_ratio = ratios[0] if same_shape(studies) else 1
    most = max(len(studies[0]["shots"]), len(studies[1]["shots"]))
    columns, (width, height) = arrange(2 * min(most, SHOTS_A_SHEET), 2, cell_ratio)
    sides = []
    for side in range(2):
        numbers = []
        for shot in studies[side]["shots"]:
            numbers.append((shot["first_frame"] + shot["last_frame"]) // 2)
        size = (min(width, round(height * ratios[side])), min(height, round(width / ratios[side])))
        sides.append((numbers, pull(settings, videos[side], times[side], numbers, size)))
    sheets, cells = [], []
    for index in range(most):
        for side, name in enumerate(["first", "second"]):
            numbers, pictures = sides[side]
            if index < len(numbers):
                cells.append((f"{name} {index + 1}: {times[side][numbers[index]]:.2f} s", next(pictures)))
            else:
                cells.append((f"{name}: no shot {index + 1}", None))
        if len(cells) == 2 * SHOTS_A_SHEET or index + 1 == most:
            sheets.append(str(lay_sheet(cells, columns, (width, height), room / f"pairs-{len(sheets) + 1}.jpg")))
            cells = []
    return sheets


def same_shape(studies: list) -> bool:
    return abs(studies[0]["picture"]["ratio"] / studies[1]["picture"]["ratio"] - 1) < 0.01


def main_facts(found: dict) -> dict:
    tempo = found["sound"]["tempo"]
    colors = []
    for color in found["palette"]:
        colors.append(color["hex"])
    return {
        "size": f"{found['picture']['width']}x{found['picture']['height']}",
        "shape": found["picture"]["shape"],
        "fps": found["picture"]["fps"],
        "duration": found["picture"]["duration"],
    } | found["pace"] | found["light"] | {
        "palette": " ".join(colors),
        "lufs": found["sound"]["lufs"],
        "bpm": tempo["bpm"] if tempo else None,
        "cuts_on_beat": found["sound"]["cuts_on_beat"],
        "cuts_on_beat_by_chance": found["sound"]["cuts_on_beat_by_chance"],
    }


def compare(settings: dict, first: Path, second: Path, room: Path) -> dict:
    """The facts of two videos side by side, where their pictures differ when they have the same shape, and their shots in pairs when the shape or the length differs."""
    videos, room = [Path(first).resolve(), Path(second).resolve()], Path(room).resolve()
    studies, times = [], []
    for video, name in zip(videos, ["first", "second"]):
        found = study(settings, video, room / name)
        studies.append(found)
        times.append(read_facts(settings, video)[1][: found["picture"]["frames"]])
    pictures = [studies[0]["picture"], studies[1]["picture"]]
    same_length = abs(pictures[0]["duration"] - pictures[1]["duration"]) < 1 / min(pictures[0]["fps"], pictures[1]["fps"])
    facts = {}
    theirs = main_facts(studies[1])
    for name, value in main_facts(studies[0]).items():
        facts[name] = {
            "first": value,
            "second": theirs[name],
        }
    found = {
        "first": str(videos[0]),
        "second": str(videos[1]),
        "facts": facts,
        "same_shape": same_shape(studies),
        "same_length": same_length,
        "compared_seconds": None,
        "spans": None,
        "sheets": [],
        "shot_sheets": studies[0]["sheets"] + studies[1]["sheets"],
    }
    for old in [*room.glob("pairs-*.jpg"), *room.glob("differences.jpg")]:
        old.unlink()
    if found["same_shape"]:
        ratio = pictures[0]["ratio"]
        found["spans"], found["compared_seconds"] = difference_spans(settings, videos, times, ratio)
        if found["spans"]:
            found["sheets"].append(str(difference_sheet(settings, videos, times, found["spans"], ratio, room / "differences.jpg")))
    if not found["same_shape"] or not same_length:
        found["sheets"] += pair_sheets(settings, studies, videos, times, room)
    write_json(room / "compare.json", found)
    return found


def counted(number: int, thing: str) -> str:
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def tell_colors(colors: list) -> str:
    said = []
    for color in colors:
        said.append(f"{color['hex']} {color['share']:.0%}")
    return ", ".join(said)


def tell_study(found: dict) -> str:
    picture, pace, sound, light = found["picture"], found["pace"], found["sound"], found["light"]
    lines = [
        found["source"]["path"],
        f"Picture: {picture['width']}x{picture['height']} ({picture['shape']}), {picture['fps']:g} fps, {picture['frames']} frames, {picture['duration']:.2f} s",
        f"Pace: {counted(pace['shots'], 'shot')}, median {pace['median_shot']:.2f} s, shortest {pace['shortest_shot']:.2f} s, " + (f"first cut at {pace['first_cut']:.2f} s, {pace['cuts_per_10s']:g} cuts per 10 s" if found["cuts"] else "no hard cut"),
        f"Colors: {tell_colors(found['palette'])}",
        f"Light: brightness {light['brightness_percent']:.0f}%, contrast {light['contrast_percent']:.0f}%",
    ]
    if not sound["heard"]:
        lines.append("Sound: " + ("a track, but silent" if sound["track"] else "none"))
    elif not sound["tempo"]:
        lines.append(f"Sound: {sound['lufs']:.1f} LUFS, no steady tempo found")
    else:
        tempo = sound["tempo"]
        lines.append(f"Sound: {sound['lufs']:.1f} LUFS, {tempo['bpm']:.1f} bpm (confidence {tempo['confidence']:.2f}; half or double is possible), a beat at {tempo['first_beat']:.2f} s")
        if sound["cuts_on_beat"] is not None:
            lines.append(f"Cuts within {ON_BEAT_SECONDS * 1000:.0f} ms of a beat: {sound['cuts_on_beat']:.0%}; by chance {sound['cuts_on_beat_by_chance']:.0%}")
    lines.append("Shots (start, length, change per frame, still frames, colors):")
    for shot in found["shots"][:TOLD_SHOTS]:
        lines.append(f"  {shot['shot']}. {shot['start']:.2f} s, {shot['duration']:.2f} s, {shot['motion_percent']:.2f}%, {shot['still_share']:.0%}, {tell_colors(shot['colors'][:3])}")
    if len(found["shots"]) > TOLD_SHOTS:
        lines.append(f"  and {len(found['shots']) - TOLD_SHOTS} more in study.json")
    lines.append("Words and style are not measured. Look at the sheets (first, middle and last frame of each shot):")
    return "\n".join([*lines, *found["sheets"]])


def tell_compare(found: dict) -> str:
    lines = [f"First: {found['first']}", f"Second: {found['second']}"]
    same = []
    for name, sides in found["facts"].items():
        label = name.replace("_", " ")
        if sides["first"] == sides["second"]:
            same.append(label)
        else:
            lines.append(f"  {label}: {sides['first']} | {sides['second']}")
    if same:
        lines.append(f"  the same: {', '.join(same)}")
    if not found["same_shape"]:
        lines.append("The shapes differ, so the frames were not compared one by one.")
    elif not found["spans"]:
        lines.append(f"No visible difference in the first {found['compared_seconds']:.2f} s, compared frame by frame.")
    else:
        lines.append(f"The picture differs in {counted(len(found['spans']), 'span')} of the first {found['compared_seconds']:.2f} s:")
        for span in found["spans"][:TOLD_SHOTS]:
            lines.append(f"  {span['start']:.2f} to {span['end']:.2f} s, most at {span['at']:.2f} s: {span['largest_difference_percent']:.0f}% in the most changed spot, {span['area_share']:.0%} of the picture")
        if len(found["spans"]) > TOLD_SHOTS:
            lines.append(f"  and {len(found['spans']) - TOLD_SHOTS} more in compare.json")
        if found["facts"]["fps"]["first"] != found["facts"]["fps"]["second"]:
            lines.append("  The frame rates differ, so fast motion can show as a difference.")
    lines.append("Sheets:")
    return "\n".join([*lines, *found["sheets"], *found["shot_sheets"]])
