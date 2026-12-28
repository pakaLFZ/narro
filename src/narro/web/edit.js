/* The picture being worked on: played with its sound, and changed by hand on the frame. */
import { $, api, el, freely, iconButton, openMenu, post, row, toast, within } from "./ui.js";
import { chooseMedia } from "./media.js";
import { drawInk, setTool, toolButtons, undoMark, writing } from "./comment.js";
import { canRedo, canUndo, change, desk, freeId, gesture, isPoster, layerOf, onChange, pick, pickedLayers, redo, settle, short, tell, toFrame, undo, upload, valued } from "./film.js";

const PULL = 7;
const HANDLE = 9;
const TURN_AWAY = 26;
const TWICE_MS = 400;
const SVG = "http://www.w3.org/2000/svg";
const hand = $("hand");
export let stage = null;
let scale = 1;
let guides = [];
let over = null;
let last = { id: null, at: 0 };

/* Pointer drags listen on the window, so what is dragged may be drawn again under the pointer. */
export function drag(event, { move, end, still }) {
  const from = [event.clientX, event.clientY];
  let moved = false;
  const onMove = (next) => {
    if (!moved && Math.hypot(next.clientX - from[0], next.clientY - from[1]) < 3) return;
    moved = true;
    move(next.clientX - from[0], next.clientY - from[1], next);
  };
  const stop = (next) => {
    removeEventListener("pointermove", onMove);
    removeEventListener("pointerup", stop);
    removeEventListener("pointercancel", stop);
    if (moved) end?.(next);
    else still?.(next);
  };
  addEventListener("pointermove", onMove);
  addEventListener("pointerup", stop);
  addEventListener("pointercancel", stop);
}

/* ---- the clock and the sound */
let speaker = null;
let voice = null;
/* When the voice began on the speaker's own clock, and where in the film. */
let voiceFrom = 0;
let voiceAt = 0;
let begun = 0;
let from = 0;
/* The picture moves: from when picture and sound have set off until pause. */
let rolling = false;
let looked = 0;
let lastReached = 0;
/* How long play waits for the Mac to open its sound output. */
const SPEAKER_WAIT = 600;
const LOOK_AGAIN = 500;
const MOST_APART = 0.12;
const ASK_AGAIN = 1000;
const MOST_ASKED = 5;
export const PEAK_SECONDS = 0.005;
export const heard = { name: null, ready: false, buffer: null, peaks: [] };
const decoded = (bytes) => new OfflineAudioContext(2, 48000, 48000).decodeAudioData(bytes).catch(() => null);
/* The loudest sample in each few milliseconds, to draw a sound from. */
function peaksOf(buffer) {
  const samples = buffer.getChannelData(0);
  const size = Math.round(PEAK_SECONDS * buffer.sampleRate);
  const peaks = [];
  for (let at = 0; at + size <= samples.length; at += size) {
    let top = 0;
    for (let index = at; index < at + size; index += 4) top = Math.max(top, Math.abs(samples[index]));
    peaks.push(top);
  }
  return peaks;
}
/* The sound inside a layer's own file, read once. */
const own = new Map();
export function peaksIn(layer) {
  if (!runs(layer) || !layer.volume) return null;
  const place = api(`stage/${desk.slug}/${layer.src}`);
  if (!own.has(place)) {
    own.set(place, null);
    fetch(place).then((answer) => answer.arrayBuffer()).then(decoded).then((buffer) => {
      if (!buffer) return;
      own.set(place, peaksOf(buffer));
      tell("sound");
    }).catch(() => own.delete(place));
  }
  return own.get(place);
}
export function forgetPeaks() {
  own.clear();
  tell("sound");
}

/* The film's mix. It is asked for until it comes, or until the film sounds otherwise; the one before it plays on meanwhile. */
async function hear() {
  const { slug, sound: name } = desk;
  if (!name || name === heard.name) return;
  heard.name = name;
  const wanted = () => desk.slug === slug && heard.name === name;
  for (let asked = 1; ; asked += 1) {
    const mix = await fetchMix(slug, name).catch(() => null);
    if (!wanted()) return;
    if (mix) {
      Object.assign(heard, { ready: true, buffer: mix.buffer, peaks: mix.buffer ? peaksOf(mix.buffer) : [] });
      break;
    }
    if (asked === MOST_ASKED) {
      Object.assign(heard, { name: null, ready: true });
      toast("The film's sound could not be made, so it plays without it.");
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, ASK_AGAIN * asked));
    if (!wanted()) return;
  }
  if (desk.waiting) begin();
  else if (rolling) sing();
  tell("sound");
}
/* An empty answer is a silent film. */
async function fetchMix(slug, name) {
  const answer = await fetch(api(`api/v/${slug}/sound/${name}.wav`));
  if (!answer.ok) return null;
  const bytes = await answer.arrayBuffer();
  if (!bytes.byteLength) return { buffer: null };
  const buffer = await decoded(bytes);
  return buffer && { buffer };
}

export function hush() {
  Object.assign(heard, { name: null, ready: false, buffer: null, peaks: [] });
}

/* Each time the film is played it opens the sound output anew: one kept from before may have been stopped by the Mac, as by sleep or other headphones, and would stay silent. */
function openSpeaker() {
  shutSpeaker();
  lastReached = 0;
  speaker = new AudioContext();
  return Promise.race([speaker.resume(), new Promise((resolve) => setTimeout(resolve, SPEAKER_WAIT))]).catch(() => {});
}
function shutSpeaker() {
  voice = null;
  if (speaker && speaker.state !== "closed") speaker.close().catch(() => {});
  speaker = null;
}

function sing() {
  voice?.stop();
  voice = null;
  const at = clockNow();
  if (!heard.buffer || speaker?.state !== "running" || at >= heard.buffer.duration) return;
  voice = speaker.createBufferSource();
  voice.buffer = heard.buffer;
  voice.connect(speaker.destination);
  voice.start(0, at);
  voiceFrom = speaker.currentTime;
  voiceAt = at;
}

/* While the picture moves, its sound has to move with it. When the Mac stopped the output, or it runs apart from the picture, it is opened again where the film is now. */
function listen() {
  if (performance.now() - looked < LOOK_AGAIN) return;
  looked = performance.now();
  const at = clockNow();
  if (!heard.buffer || at >= heard.buffer.duration) return;
  const reached = speaker?.state === "running" ? speaker.currentTime : 0;
  const alive = reached > lastReached;
  lastReached = reached;
  if (alive && voice && Math.abs(voiceAt + reached - voiceFrom - at) < MOST_APART) return;
  if (alive) return sing();
  const turn = plays;
  looked += SPEAKER_WAIT;
  openSpeaker().then(() => turn === plays && rolling && sing());
}

const clockNow = () => from + (performance.now() - begun) / 1000;
const lastFrame = () => desk.film.duration - 1 / desk.film.fps;
/* What is played: the marked stretch while playing again and again, the whole film otherwise. */
const played = () => (desk.looping && desk.stretch) || { start: 0, end: desk.film.duration };

export function play() {
  if (!desk.film || isPoster()) return;
  if (desk.playing) return pause();
  desk.playing = true;
  desk.waiting = Boolean(desk.sound) && !heard.ready;
  hear();
  if (!desk.waiting) begin();
  tell("playing");
}

/* Picture and sound set off together, once the sound is there and its output is open. */
let plays = 0;
async function begin() {
  const turn = (plays += 1);
  desk.waiting = false;
  stage?.ready();
  if (heard.buffer) await openSpeaker();
  if (turn !== plays || !desk.playing || !desk.film) return;
  const { start, end } = played();
  from = desk.now >= Math.min(end, lastFrame()) - 1e-6 || desk.now < start ? start : desk.now;
  begun = looked = performance.now();
  rolling = true;
  sing();
  tell("playing");
  requestAnimationFrame(() => tick(turn));
}

export function pause() {
  if (!desk.playing) return;
  desk.playing = desk.waiting = rolling = false;
  plays += 1;
  shutSpeaker();
  desk.now = Math.min(lastFrame(), toFrame(desk.now));
  tell("playing");
  show();
}

function tick(turn) {
  if (turn !== plays || !desk.playing || !desk.film) return;
  desk.now = clockNow();
  const { start, end } = played();
  if (desk.now >= end || desk.now < start) {
    if (!desk.looping) return pause();
    from = desk.now = start;
    begun = performance.now();
    sing();
  }
  listen();
  show();
  requestAnimationFrame(() => tick(turn));
}

export function seek(seconds) {
  if (!desk.film) return;
  desk.now = isPoster() ? within(Math.floor(seconds), 0, desk.film.duration - 1) + 0.5 : within(toFrame(seconds), 0, lastFrame());
  if (rolling) {
    from = desk.now;
    begun = performance.now();
    sing();
  }
  show();
}

/* ---- a marked stretch of time, to play again and again, to look at closely or to take out */
export function mark(stretch) {
  if (stretch && stretch.end - stretch.start < 0.9 / desk.film.fps) return;
  desk.stretch = stretch && { start: short(stretch.start), end: short(stretch.end) };
  tell("stretch");
}
export function markHere(edge) {
  const { duration } = desk.film;
  const { start, end } = desk.stretch ?? { start: 0, end: duration };
  const at = toFrame(desk.now);
  if (edge === "start") mark({ start: at, end: end > at ? end : duration });
  else mark({ start: start < at ? start : 0, end: at >= lastFrame() - 1e-6 ? duration : at });
}

/* The next moment, or the one before, where something begins or ends, or where a chosen layer has a keyframe. */
export function jump(way) {
  const places = [0, desk.film.duration];
  for (const scene of desk.film.scenes) places.push(scene.start);
  for (const layer of desk.film.layers) places.push(layer.start, layer.end);
  for (const layer of pickedLayers()) for (const keys of Object.values(layer.keys ?? {})) for (const key of keys) places.push(layer.start + key.t);
  const near = 0.5 / desk.film.fps;
  const there = places.filter((at) => (way > 0 ? at > desk.now + near : at < desk.now - near));
  if (!there.length) return;
  pause();
  seek(way > 0 ? Math.min(...there) : Math.max(...there));
}

function show() {
  stage?.paint(desk.now);
  stage?.follow(rolling);
  drawHand();
  tell("time");
}

/* ---- the frame */
let shownSlug = null;
let reopening = 0;
export function stageFor(slug) {
  if (shownSlug === slug) return;
  shownSlug = slug;
  emptyStage();
  stage = null;
  openPicture(slug, 3000);
}
/* Nothing of a film that is left is kept, neither its clips nor their connections. Its page stays, to be drawn on again. */
export const emptyStage = () => stage?.clear();
/* The page of the picture is asked for again when it did not come, as when the server was away, or when another came instead. It replaces the one before it: a page of its own in the history would take the next Back for itself, and leave the film without a place to be drawn. */
const MOST_PATIENCE = 12000;
function openPicture(slug, patience) {
  const frame = $("film");
  const again = () => {
    clearTimeout(reopening);
    reopening = setTimeout(() => shownSlug === slug && !stage && openPicture(slug, Math.min(MOST_PATIENCE, patience * 2)), patience);
  };
  again();
  frame.onload = () => {
    stage = frame.contentDocument?.getElementById("stage") ? frame.contentWindow.Stage : null;
    if (!stage) return again();
    frame.contentDocument.fonts.load('700 40px "Inter Variable"').finally(remount);
    remount();
  };
  frame.contentWindow.location.replace(api(`stage/${slug}/`));
}

function remount() {
  if (!stage || !desk.film || desk.typing || shownSlug !== desk.slug) return;
  stage.mount($("film").contentDocument.getElementById("stage"), desk.film);
  if (!desk.playing) desk.now = isPoster() ? Math.min(Math.floor(desk.now), desk.film.duration - 1) + 0.5 : Math.min(desk.now, lastFrame());
  fit();
}

export function fit() {
  if (!desk.film || !stage) return;
  const room = $("scene").getBoundingClientRect();
  if (!room.width) return;
  const { width, height } = desk.film;
  scale = Math.min(room.width / width, room.height / height);
  Object.assign($("board").style, { width: `${width * scale}px`, height: `${height * scale}px` });
  Object.assign($("film").style, { width: `${width}px`, height: `${height}px`, transform: `scale(${scale})` });
  show();
}
new ResizeObserver(() => requestAnimationFrame(fit)).observe($("scene"));

const seenAt = (layer) => layer.type !== "audio" && !layer.hidden && desk.now >= layer.start - 1e-6 && desk.now < layer.end - 1e-6;
const turned = (x, y, degrees) => {
  const angle = (degrees * Math.PI) / 180;
  return [x * Math.cos(angle) - y * Math.sin(angle), x * Math.sin(angle) + y * Math.cos(angle)];
};

/* The layers seen now, from the top, as boxes from 0 to 1 of the frame, for a comment to say where it is. */
export function boxesNow() {
  if (!desk.film || !stage) return [];
  const { width, height } = desk.film;
  const found = [];
  for (const layer of desk.film.layers) {
    const box = seenAt(layer) && boxOf(layer);
    if (!box) continue;
    const spots = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([across, down]) => corner(box, across, down));
    const left = Math.min(...spots.map(([x]) => x));
    const top = Math.min(...spots.map(([, y]) => y));
    found.push({ id: layer.id, box: [left / width, top / height, (Math.max(...spots.map(([x]) => x)) - left) / width, (Math.max(...spots.map(([, y]) => y)) - top) / height] });
  }
  return found;
}

/* A layer's box on the frame now: middle, size and turn. */
export function boxOf(layer) {
  const size = stage?.sizeOf(layer.id);
  if (!size) return null;
  const state = stage.stateOf(layer, desk.now);
  return { x: state.x, y: state.y, width: size.width * state.scale, height: size.height * state.scale, turn: state.rotation, scale: state.scale };
}
const corner = (box, across, down) => {
  const [x, y] = turned((across * box.width) / 2, (down * box.height) / 2, box.turn);
  return [box.x + x, box.y + y];
};

const spot = (event) => {
  const box = hand.getBoundingClientRect();
  return [(event.clientX - box.left) / scale, (event.clientY - box.top) / scale];
};
function holds(layer, [x, y]) {
  const box = boxOf(layer);
  if (!box) return false;
  const [across, down] = turned(x - box.x, y - box.y, -box.turn);
  const slack = 4 / scale;
  return Math.abs(across) <= box.width / 2 + slack && Math.abs(down) <= box.height / 2 + slack;
}
const under = (point) => desk.film.layers.find((layer) => seenAt(layer) && !layer.locked && holds(layer, point)) ?? null;

function shape(kind, props) {
  const node = document.createElementNS(SVG, kind);
  for (const [name, value] of Object.entries(props)) node.setAttribute(name, value);
  return node;
}
const outline = (box, kind) => shape("polygon", { class: kind, points: [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([across, down]) => corner(box, across, down).join(",")).join(" ") });

/* While the film plays the hand stays as it is, so it is not drawn again with every frame. */
let still = null;
export function drawHand() {
  if (!desk.film || !stage) {
    still = null;
    return hand.replaceChildren();
  }
  const { width, height } = desk.film;
  const now = desk.playing && !guides.length ? `${width} ${height} ${desk.film.shape} ${document.body.dataset.guides}` : null;
  if (now && now === still) return;
  still = now;
  const svg = shape("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  const safe = desk.choices?.shapes[desk.film.shape].safe;
  if (safe && document.body.dataset.guides === "on") svg.append(shape("rect", { class: "safe", x: safe.left, y: safe.top, width: width - safe.left - safe.right, height: height - safe.top - safe.bottom }));
  if (!desk.playing && !desk.typing) {
    if (over && !desk.picked.includes(over)) {
      const layer = layerOf(over);
      const box = layer && seenAt(layer) && boxOf(layer);
      if (box) svg.append(outline(box, "over"));
    }
    const layers = pickedLayers().filter(seenAt);
    for (const layer of layers) {
      const box = boxOf(layer);
      if (!box) continue;
      if (layer.keys?.x || layer.keys?.y) drawPath(svg, layer);
      svg.append(outline(box, "picked"));
      if (layers.length === 1 && !layer.locked) drawHandles(svg, layer, box);
      if (layers.length === 1 && layer.type === "screen" && !layer.locked && layer.style?.pointer !== "none") drawPointerHandle(svg, layer, box);
    }
  }
  for (const [axis, at] of guides) svg.append(axis === "x" ? shape("line", { class: "guide", x1: at, x2: at, y1: 0, y2: height }) : shape("line", { class: "guide", y1: at, y2: at, x1: 0, x2: width }));
  hand.replaceChildren(svg);
}

function drawPath(svg, layer) {
  const points = [];
  const length = layer.end - layer.start;
  for (let index = 0; index <= 60; index += 1) {
    const t = (length * index) / 60;
    points.push(`${stage.valueOf(layer, "x", t)},${stage.valueOf(layer, "y", t)}`);
  }
  svg.append(shape("polyline", { class: "path", points: points.join(" ") }));
  const times = new Set([...(layer.keys.x ?? []), ...(layer.keys.y ?? [])].map((key) => key.t));
  for (const t of times) svg.append(shape("circle", { class: "stop", cx: stage.valueOf(layer, "x", t), cy: stage.valueOf(layer, "y", t), r: 3.5 / scale }));
}

const SIDES = [[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, 0], [1, 0], [0, -1], [0, 1]];
function drawHandles(svg, layer, box) {
  const size = HANDLE / scale;
  for (const [across, down] of SIDES) {
    const side = !across || !down;
    if (side && (layer.type === "text" || layer.type === "captions") && down) continue;
    if (side && Math.min(box.width, box.height) * scale < 44) continue;
    const [x, y] = corner(box, across, down);
    const node = shape("rect", { class: "handle", x: x - size / 2, y: y - size / 2, width: size, height: size, rx: size / 4, "data-side": `${across} ${down}`, transform: `rotate(${box.turn} ${x} ${y})` });
    node.style.cursor = side ? (across ? "ew-resize" : "ns-resize") : across === down ? "nwse-resize" : "nesw-resize";
    svg.append(node);
  }
  const [x, y] = corner({ ...box, height: box.height + (TURN_AWAY * 2) / scale }, 0, -1);
  svg.append(shape("circle", { class: "handle turn", cx: x, cy: y, r: size / 1.7, "data-turn": "" }));
}

/* The pointer on a screen: dragged on the picture, it glides to that place by this moment. */
function drawPointerHandle(svg, layer, box) {
  const shown = stage.screenOf(layer, desk.now);
  const [px, py] = shown.point ?? [0.5, 0.5];
  const { view, wide, high, left, top } = shown;
  const across = left + ((px - view.left) * wide) / view.wide - layerSize(layer, "width") / 2;
  const down = top + ((py - view.top) * high) / view.wide - layerSize(layer, "height") / 2;
  const [x, y] = turned(across * box.scale, down * box.scale, box.turn);
  svg.append(shape("circle", { class: `handle point ${shown.point ? "" : "unset"}`, cx: box.x + x, cy: box.y + y, r: 9 / scale, "data-point": "" }));
}
const layerSize = (layer, name) => stage.sizeOf(layer.id)[name];
function movePointer(layer) {
  const first = structuredClone(layer);
  const box = boxOf(layer);
  const { m, view, wide, high, left, top } = stage.screenOf(layer, desk.now);
  const at = short(m);
  const work = gesture();
  return { move(_dx, _dy, next) {
    const [x, y] = spot(next);
    const [across, down] = turned(x - box.x, y - box.y, -box.turn);
    const px = short(within(((across / box.scale + layerSize(layer, "width") / 2 - left) / wide) * view.wide + view.left, 0, 1));
    const py = short(within(((down / box.scale + layerSize(layer, "height") / 2 - top) / high) * view.wide + view.top, 0, 1));
    const near = 0.5 / desk.film.fps;
    const path = (first.path ?? []).filter((point) => Math.abs(point[0] - at) > near);
    if (!path.length && at > near) path.push([0, 0.5, 0.92]);
    path.push([at, px, py, 1]);
    path.sort((a, b) => a[0] - b[0]);
    const clicks = (first.clicks ?? []).map((click) => (Math.abs(click.t - at) <= near ? { ...click, x: px, y: py } : click));
    work.set([{ do: "layer", id: layer.id, set: { path, clicks } }]);
  }, end: () => work.done(), still: () => work.cancel() };
}

/* ---- moving, sizing, turning */
function lines(axis, moved) {
  const { width, height } = desk.film;
  const long = axis === "x" ? width : height;
  const safe = desk.choices.shapes[desk.film.shape].safe;
  const found = [0, long / 2, long, axis === "x" ? safe.left : safe.top, long - (axis === "x" ? safe.right : safe.bottom)];
  for (const layer of desk.film.layers) {
    if (moved.has(layer.id) || !seenAt(layer)) continue;
    const box = boxOf(layer);
    if (!box) continue;
    const half = (axis === "x" ? box.width : box.height) / 2;
    found.push(box[axis] - half, box[axis], box[axis] + half);
  }
  return found;
}
function pull(places, targets) {
  let best = null;
  for (const at of places) {
    for (const target of targets) {
      const away = target - at;
      if (Math.abs(away) < PULL / scale && (!best || Math.abs(away) < Math.abs(best.away))) best = { away, target };
    }
  }
  return best;
}

function dragLayers(event, ids) {
  const layers = ids.map(layerOf).filter((layer) => layer && !layer.locked && layer.type !== "audio");
  const starts = layers.map((layer) => ({ layer: structuredClone(layer), box: boxOf(layer), x: stage.valueOf(layer, "x", desk.now - layer.start), y: stage.valueOf(layer, "y", desk.now - layer.start) })).filter((each) => each.box);
  if (!starts.length) return;
  const left = Math.min(...starts.map(({ box }) => box.x - box.width / 2));
  const right = Math.max(...starts.map(({ box }) => box.x + box.width / 2));
  const top = Math.min(...starts.map(({ box }) => box.y - box.height / 2));
  const bottom = Math.max(...starts.map(({ box }) => box.y + box.height / 2));
  const moved = new Set(ids);
  const targets = { x: lines("x", moved), y: lines("y", moved) };
  const work = gesture();
  return { move(dx, dy, next) {
    let across = dx / scale;
    let down = dy / scale;
    if (next.shiftKey) {
      if (Math.abs(across) > Math.abs(down)) down = 0;
      else across = 0;
    }
    guides = [];
    if (desk.snapping && !freely(next)) {
      const x = pull([left + across, (left + right) / 2 + across, right + across], targets.x);
      const y = pull([top + down, (top + bottom) / 2 + down, bottom + down], targets.y);
      if (x) { across += x.away; guides.push(["x", x.target]); }
      if (y) { down += y.away; guides.push(["y", y.target]); }
    }
    work.set(starts.map(({ layer, x, y }) => ({ do: "layer", id: layer.id, set: { ...valued(stage, layer, "x", x + across), ...valued(stage, layer, "y", y + down) } })));
  }, end() {
    guides = [];
    work.done();
  } };
}

function sizeLayer(across, down, layer) {
  const first = structuredClone(layer);
  const box = boxOf(layer);
  const size = stage.sizeOf(layer.id);
  const t = desk.now - layer.start;
  const own = { x: stage.valueOf(first, "x", t), y: stage.valueOf(first, "y", t), scale: stage.valueOf(first, "scale", t) };
  const [ax, ay] = corner(box, -across, -down);
  const written = layer.type === "text" || layer.type === "captions";
  const byScale = Boolean(across && down && (first.keys?.scale || desk.recording));
  const work = gesture();
  return { move(_dx, _dy, next) {
    const [x, y] = spot(next);
    const [wide, high] = turned(x - ax, y - ay, -box.turn);
    let width = across ? Math.max(8, (across * wide) / box.scale) : size.width;
    let height = down ? Math.max(8, (down * high) / box.scale) : size.height;
    const both = across && down;
    const free = layer.type === "shape" || layer.type === "html";
    if (both && (written || byScale || free === next.shiftKey)) {
      const grow = Math.max(width / size.width, height / size.height);
      width = size.width * grow;
      height = size.height * grow;
    }
    const grow = width / size.width;
    const set = {};
    if (byScale) {
      Object.assign(set, valued(stage, first, "scale", own.scale * grow));
    } else if (written) {
      set["style.width"] = Math.round(width);
      if (both) {
        set["style.size"] = short(within((first.style.size ?? 96) * grow, 4, 2000));
        for (const name of ["padding", "radius", "stroke_width"]) if (first.style[name]) set[`style.${name}`] = short(first.style[name] * grow);
      }
    } else {
      set["style.width"] = Math.round(width);
      set["style.height"] = Math.round(height);
    }
    const [mx, my] = turned((across * width * box.scale) / 2, (down * height * box.scale) / 2, box.turn);
    Object.assign(set, valued(stage, first, "x", own.x + ax + mx - box.x), valued(stage, first, "y", own.y + ay + my - box.y));
    work.set([{ do: "layer", id: layer.id, set }]);
  }, end: () => work.done(), still: () => work.cancel() };
}

function turnLayer(layer) {
  const first = structuredClone(layer);
  const box = boxOf(layer);
  const own = stage.valueOf(first, "rotation", desk.now - layer.start);
  const work = gesture();
  return { move(_dx, _dy, next) {
    const [x, y] = spot(next);
    let angle = (Math.atan2(y - box.y, x - box.x) * 180) / Math.PI + 90 - box.turn + own;
    const round = next.shiftKey ? 15 : 90;
    const near = Math.round(angle / round) * round;
    if (next.shiftKey || Math.abs(angle - near) < 3) angle = near;
    angle = own + ((((angle - own) % 360) + 540) % 360) - 180;
    work.set([{ do: "layer", id: layer.id, set: valued(stage, first, "rotation", angle) }]);
  }, end: () => work.done(), still: () => work.cancel() };
}

hand.addEventListener("pointerdown", (event) => {
  if (!desk.film || !stage || event.button || document.body.classList.contains("cinema")) return;
  event.preventDefault();
  if (document.activeElement !== document.body) document.activeElement?.blur();
  pause();
  const [one] = pickedLayers();
  if (event.target.dataset?.side) {
    const [across, down] = event.target.dataset.side.split(" ").map(Number);
    return drag(event, sizeLayer(across, down, one));
  }
  if (event.target.dataset?.turn !== undefined) return drag(event, turnLayer(one));
  if (event.target.dataset?.point !== undefined) return drag(event, movePointer(one));
  const point = spot(event);
  const top = under(point);
  // The frame is drawn again at every press, so the browser's own double click never comes.
  const again = top && last.id === top.id && event.timeStamp - last.at < TWICE_MS;
  last = { id: top?.id, at: again ? 0 : event.timeStamp };
  if (again && top.type === "text") return addEventListener("pointerup", () => type(top.id), { once: true });
  if (event.shiftKey) {
    if (top) pick(desk.picked.includes(top.id) ? desk.picked.filter((id) => id !== top.id) : [...desk.picked, top.id]);
    return;
  }
  const kept = pickedLayers().find((layer) => seenAt(layer) && !layer.locked && holds(layer, point));
  if (!kept) pick(top ? [top.id] : []);
  if (!top && !kept) return;
  const moves = dragLayers(event, desk.picked);
  if (moves) drag(event, { ...moves, still: () => { moves.end(); if (top) pick([top.id]); } });
});
hand.addEventListener("pointermove", (event) => {
  if (event.buttons || !desk.film || !stage || desk.playing) return;
  const next = under(spot(event))?.id ?? null;
  if (next === over) return;
  over = next;
  drawHand();
});
hand.addEventListener("pointerleave", () => {
  over = null;
  drawHand();
});
/* Typing on the frame itself. */
export function type(id) {
  const layer = layerOf(id);
  if (!layer || desk.typing || !stage) return;
  pause();
  if (!seenAt(layer)) seek(layer.start + Math.min((layer.in?.seconds ?? 0) + 0.05, (layer.end - layer.start) / 2));
  desk.typing = true;
  const node = stage.open(id);
  const inside = $("film").contentDocument;
  node.contentEditable = "plaintext-only";
  Object.assign(node.style, { outline: "none", opacity: 1, clipPath: "", filter: "", cursor: "text" });
  $("board").classList.add("typing");
  $("film").contentWindow.focus();
  node.focus();
  inside.getSelection().selectAllChildren(node);
  drawHand();
  const finish = () => {
    if (!desk.typing) return;
    desk.typing = false;
    inside.removeEventListener("pointerdown", away, true);
    removeEventListener("pointerdown", finish, true);
    $("board").classList.remove("typing");
    node.contentEditable = "false";
    node.style.cursor = "";
    const text = node.innerText.replace(/\n$/, "");
    window.focus();
    if (text !== layer.text) change([{ do: "layer", id, set: { text } }]);
    else remount();
    settle();
  };
  const away = (event) => !node.contains(event.target) && finish();
  inside.addEventListener("pointerdown", away, true);
  addEventListener("pointerdown", finish, true);
  node.addEventListener("keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Escape" || (event.key === "Enter" && (event.metaKey || event.ctrlKey))) finish();
  });
}

/* ---- adding */
const middle = () => {
  const { width, height, shape: name } = desk.film;
  const { safe } = desk.choices.shapes[name];
  return { x: (safe.left + width - safe.right) / 2, y: Math.round((safe.top + height - safe.bottom) / 2), width: width - safe.left - safe.right, height: height - safe.top - safe.bottom };
};
const LASTS = 3;
function span(seconds = LASTS) {
  if (isPoster()) return { start: Math.floor(desk.now), end: Math.floor(desk.now) + 1 };
  const start = short(Math.min(toFrame(desk.now), Math.max(0, desk.film.duration - 0.5)));
  return { start, end: short(Math.max(start + 0.2, Math.min(desk.film.duration, start + seconds))) };
}
function dark(colour = desk.film.background) {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(colour.slice(at, at + 2), 16));
  return 0.3 * r + 0.59 * g + 0.11 * b < 128;
}

export function add(layer, more = []) {
  change([...more, { do: "add", at: layer.type === "audio" ? desk.film.layers.length : 0, layer }]);
  pick([layer.id]);
}
/* In a folder with a style, a text is the style's title; where its colour would not show on the backdrop, it takes the style's own backdrop for one. */
export function addText() {
  const place = middle();
  const { title, x, background } = desk.style ?? {};
  const style = title ? { ...title, color: dark() === dark(title.color) ? background : title.color } : { size: Math.round(desk.film.width / 11), weight: 800, width: place.width, color: dark() ? "#ffffff" : "#111111" };
  const id = freeId("text");
  add({ id, name: "Text", type: "text", ...span(), x: x ?? place.x, y: place.y, text: "Your text", style, ...(isPoster() ? {} : { in: { kind: "rise", seconds: 0.5 } }) });
  type(id);
}
export function addShape(form) {
  const place = middle();
  const side = Math.round(desk.film.width / 3);
  add({ id: freeId(form === "ellipse" ? "circle" : "box"), name: form === "ellipse" ? "Circle" : "Box", type: "shape", ...span(), x: place.x, y: place.y, style: { form, width: side, height: side, fill: dark() ? "#ffffff" : "#111111", ...(form === "rect" ? { radius: Math.round(side / 12) } : {}) } });
}
export function addCaptions() {
  const place = middle();
  const { start, end } = span(desk.film.duration);
  add({ id: freeId("captions"), name: "Captions", type: "captions", start, end, x: place.x, y: Math.round(place.y + place.height * 0.36), lines: [{ start: 0, end: short(Math.min(2, end - start)), text: "Your first caption" }], style: { size: Math.round(desk.film.width / 17), weight: 800, width: place.width, color: "#ffffff", stroke: "#000000", stroke_width: 10 } });
}
export function addHtml() {
  const place = middle();
  add({ id: freeId("html"), name: "HTML", type: "html", ...span(), x: place.x, y: place.y, html: "<div class=\"note\">HTML</div>", css: ".note { font: 700 90px \"Inter Variable\"; color: #888888; }", motion: "", style: { width: place.width, height: Math.round(place.width / 2) } });
}
/* ---- demos: a screen in its window, and a cursor that can take any layer along */
const barOf = (frame, width) => (frame === "window" || frame === "browser" ? Math.round(Math.max(24, width * 0.04)) : 0);
export function screenHeight(frame, width, ratio) {
  const edge = frame === "phone" ? Math.round(width * 0.035) : 0;
  return Math.round(barOf(frame, width) + edge * 2 + (width - edge * 2) / ratio);
}
/* The view goes to each place something is pressed. Presses close in time share one view, as wide as they are apart; soon after one another, it pans. */
export function zoomsFor(clicks, until) {
  const zooms = [];
  for (const click of clicks) {
    if (click.x === undefined) continue;
    const last = zooms.at(-1);
    const start = Math.max(0, click.t - 0.9);
    const end = Math.min(until, click.until + 1.4);
    if (last && start <= last.end) {
      last.end = end;
      last.at.push(click);
      continue;
    }
    if (last && start - last.end < 1.5) last.end = start;
    zooms.push({ start, end, at: [click] });
  }
  return zooms.map(({ start, end, at }) => {
    const xs = at.map((click) => click.x);
    const ys = at.map((click) => click.y);
    const spread = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
    return { start: short(start), end: short(end), x: short((Math.max(...xs) + Math.min(...xs)) / 2), y: short((Math.max(...ys) + Math.min(...ys)) / 2), scale: short(within(1 / (spread + 0.52), 1.2, 1.9)) };
  }).filter((zoom) => zoom.end - zoom.start > 0.3);
}
export function addScreen(made, name = "Screen") {
  const phone = made.width < made.height;
  const place = middle();
  const ratio = short(made.width / made.height);
  const frame = phone ? "phone" : "window";
  const width = Math.round(phone ? Math.min(place.width, place.height * ratio) : Math.min(desk.film.width * 0.9, place.width * 1.15, desk.film.height * 0.8 * ratio));
  const lasting = span(made.duration || desk.film.duration);
  const more = [];
  if (made.duration && lasting.start + made.duration > desk.film.duration) {
    lasting.end = short(Math.min(600, lasting.start + made.duration));
    more.push({ do: "film", set: { duration: lasting.end } });
  }
  add({ id: freeId("screen"), name, type: "screen", src: made.src, ratio, ...lasting, x: Math.round(desk.film.width / 2), y: place.y, path: made.path ?? [], clicks: made.clicks ?? [], zooms: made.zooms ?? [], volume: made.sound ? 1 : 0, style: { frame, width, height: screenHeight(frame, width, ratio), radius: Math.round(width * (phone ? 0.12 : 0.018)) } }, more);
}
export function asScreen(layer) {
  const media = stage.node(layer.id).querySelector("img, video");
  const ratio = short((media.naturalWidth || media.videoWidth || 16) / (media.naturalHeight || media.videoHeight || 10));
  const width = layer.style.width ?? 800;
  const frame = ratio < 0.8 ? "phone" : "window";
  const set = { type: "screen", ratio, "style.fit": null, "style.frame": frame, "style.height": screenHeight(frame, width, ratio), "style.radius": Math.round(width * (frame === "phone" ? 0.12 : 0.018)) };
  change([{ do: "layer", id: layer.id, set }]);
}
export function addCursor() {
  const place = middle();
  add({ id: freeId("cursor"), name: "Cursor", type: "cursor", ...span(desk.film.duration), x: place.x, y: place.y, clicks: [], style: { size: Math.round(desk.film.width / 10) } });
}
/* A cursor comes in, takes hold of the layer where its motion begins, lets go where it ends, and leaves. */
export function dragWithCursor(layer) {
  const xs = layer.keys?.x ?? [];
  const ys = layer.keys?.y ?? [];
  const times = [...new Set([...xs, ...ys].map((key) => key.t))].sort((a, b) => a - b);
  if (times.length < 2) return toast("Give it two places first: press record, move the playhead, then move the layer.");
  const come = 0.7;
  const begins = short(Math.max(0, layer.start + times[0] - come));
  const shift = layer.start - begins;
  const ends = short(Math.min(desk.film.duration, layer.start + times.at(-1) + come));
  const size = Math.round(desk.film.width / 10);
  const box = stage.sizeOf(layer.id);
  const grip = [Math.min(box.width / 4, size / 2), Math.min(box.height / 4, size / 2)];
  const keys = {};
  for (const [name, own, off, away] of [["x", xs, grip[0], size * 2], ["y", ys, grip[1], size * 2.4]]) {
    const moved = own.length ? own.map((key) => ({ ...key, t: short(key.t + shift), v: short(key.v + off) })) : [{ t: short(times[0] + shift), v: short(stage.valueOf(layer, name, 0) + off) }];
    keys[name] = [];
    if (moved[0].t > 0.1) keys[name].push({ t: 0, v: short(moved[0].v + away), ease: "inout" });
    keys[name].push(...moved, { t: short(ends - begins), v: short(moved.at(-1).v + away) });
  }
  const cursor = { id: freeId("cursor"), name: `Cursor on ${layer.name}`.slice(0, 80), type: "cursor", start: begins, end: ends, keys, clicks: [{ t: short(times[0] + shift), until: short(times.at(-1) + shift) }], style: { size } };
  change([{ do: "add", at: Math.max(0, desk.film.layers.indexOf(layer)), layer: cursor }]);
  pick([cursor.id]);
}

export function addVoice(made, text) {
  const start = short(toFrame(desk.now));
  const end = short(start + made.duration);
  const more = end > desk.film.duration ? [{ do: "film", set: { duration: short(Math.ceil(end * 2) / 2) } }] : [];
  add({ id: freeId("voice"), name: text.slice(0, 40), type: "audio", src: made.src, voice: true, start, end }, more);
  return start;
}
/* The words on the picture, timed to the voice that said them. */
export function captionVoice(start, made) {
  const place = middle();
  add({ id: freeId("captions"), name: "Captions", type: "captions", start, end: short(start + made.duration), x: place.x, y: Math.round(place.y + place.height * 0.36), lines: made.lines, style: { size: Math.round(desk.film.width / 17), weight: 800, width: place.width, color: "#ffffff", stroke: "#000000", stroke_width: 10 } });
}

export async function addFiles(files, at) {
  for (const file of files) {
    toast(`Adding ${file.name || "picture"}…`);
    try {
      placeFile(await upload(file), file.name || "Picture", at);
    } catch (reason) {
      toast(reason.message);
    }
  }
}
/* A file the video has now, as a layer. */
function placeFile(made, called, at) {
  const place = middle();
  const name = called.replace(/\.[^.]+$/, "").slice(0, 60);
  if (made.kind === "font") {
    const [layer] = pickedLayers().filter((each) => each.type === "text" || each.type === "captions");
    if (layer) change([{ do: "layer", id: layer.id, set: { "style.font": made.src } }]);
    toast(layer ? "Font set." : "Choose a text layer first, then add the font again.");
    return;
  }
  if (isPoster() && made.kind !== "image") {
    toast("A poster takes pictures and fonts.");
    return;
  }
  const lasting = span(made.kind === "image" ? LASTS : made.duration);
  const more = [];
  if (made.kind === "video" && lasting.start + made.duration > desk.film.duration) {
    const until = Math.min(600, lasting.start + made.duration);
    lasting.end = short(until);
    more.push({ do: "film", set: { duration: short(until) } });
  }
  const layer = { id: freeId(made.kind), name, type: made.kind, src: made.src, ...lasting };
  if (made.kind === "audio") {
    layer.voice = undefined;
  } else {
    const wide = made.width || 800;
    const high = made.height || 800;
    const whole = made.kind === "video" && Math.abs(wide / high - desk.film.width / desk.film.height) < 0.25;
    const grow = whole ? Math.max(desk.film.width / wide, desk.film.height / high) : Math.min(place.width / wide, (desk.film.height * 0.6) / high);
    Object.assign(layer, { x: whole ? desk.film.width / 2 : at?.[0] ?? place.x, y: whole ? desk.film.height / 2 : at?.[1] ?? place.y, style: { width: Math.round(wide * grow), height: Math.round(high * grow) } });
    if (whole) Object.assign(layer.style, { width: desk.film.width, height: desk.film.height });
    if (made.kind === "video") layer.volume = made.sound ? 1 : 0;
  }
  add(layer, more);
  $("toast").hidden = true;
}
/* A file of the library: the video takes a copy, or uses the one it has. */
export const addKept = (at) => chooseMedia({ kinds: isPoster() ? ["image", "font"] : ["image", "video", "audio", "font"], pick: async (file) => {
  try {
    placeFile(await post(`api/v/${desk.slug}/use`, { id: file.id }), file.name, at);
  } catch (reason) {
    toast(reason.message);
  }
} });
$("file").addEventListener("change", () => {
  addFiles([...$("file").files]);
  $("file").value = "";
});
export const choose = () => $("file").click();
$("scene").addEventListener("dragover", (event) => {
  event.preventDefault();
  $("board").classList.add("drop");
});
for (const kind of ["dragleave", "drop"]) $("scene").addEventListener(kind, () => $("board").classList.remove("drop"));
$("scene").addEventListener("drop", (event) => {
  event.preventDefault();
  if (desk.film) addFiles([...event.dataTransfer.files], spot(event));
});

/* ---- changing what is chosen */
export function removePicked() {
  if (!desk.picked.length) return;
  const gone = structuredClone(pickedLayers());
  const full = fullScenes();
  const step = change(desk.picked.map((id) => ({ do: "remove", id })));
  pick([]);
  closeOrOffer(full, step, gone);
}
let copied = [];
export const copy = () => (copied = structuredClone(pickedLayers()));
export function paste(layers = copied) {
  if (!layers.length) return;
  const edits = [];
  const ids = [];
  const shift = isPoster() ? Math.floor(desk.now) - layers[0].start : toFrame(desk.now) - Math.min(...layers.map((layer) => layer.start));
  for (const layer of layers.toReversed()) {
    const id = freeId(layer.id.replace(/-\d+$/, ""), ids);
    const fresh = { ...structuredClone(layer), id, start: short(layer.start + shift), end: short(layer.end + shift) };
    ids.push(fresh.id);
    edits.push({ do: "add", at: 0, layer: fresh });
  }
  change(edits);
  pick(ids);
}
export function duplicate() {
  const edits = [];
  const ids = [];
  for (const layer of pickedLayers()) {
    const id = freeId(layer.id.replace(/-\d+$/, ""), ids);
    const fresh = { ...structuredClone(layer), id };
    const step = Math.round(desk.film.width / 36);
    for (const name of ["x", "y"]) if (fresh[name] !== undefined) fresh[name] += step;
    ids.push(id);
    edits.push({ do: "add", at: desk.film.layers.indexOf(layer), layer: fresh });
  }
  change(edits);
  pick(ids);
}

/* A layer from another start or end, with everything timed inside it kept at its place in the film. */
export function retimed(layer, start, end) {
  const set = { start: short(start), end: short(end) };
  const shift = start - layer.start;
  if (!shift) return set;
  if (layer.from !== undefined) set.from = short(Math.max(0, layer.from + shift * (layer.speed ?? 1)));
  if (layer.keys) {
    set.keys = {};
    for (const [name, keys] of Object.entries(layer.keys)) set.keys[name] = keys.map((key) => ({ ...key, t: short(key.t - shift) }));
  }
  if (layer.type === "cursor" && layer.clicks) {
    set.clicks = [];
    for (const click of layer.clicks) if (click.until - shift > 0) set.clicks.push({ t: short(Math.max(0, click.t - shift)), until: short(click.until - shift) });
  }
  if (layer.lines) {
    set.lines = [];
    for (const line of layer.lines) if (line.end - shift > 0) set.lines.push({ ...line, start: short(Math.max(0, line.start - shift)), end: short(line.end - shift) });
  }
  return set;
}
let splitOff = [];
export function split() {
  const at = toFrame(desk.now);
  const everything = !desk.picked.length;
  const edits = [];
  const ids = [];
  const within = (layer) => at > layer.start + 0.01 && at < layer.end - 0.01;
  const layers = (desk.picked.length ? pickedLayers() : desk.film.layers).filter((layer) => within(layer) && !layer.locked);
  if (!layers.length) return toast("Move the playhead inside a layer to split it.");
  // From the bottom up, so that each new layer still goes in above its own first half.
  for (const layer of layers.toReversed()) {
    const second = { ...structuredClone(layer), id: freeId(layer.id.replace(/-\d+$/, ""), ids) };
    Object.assign(second, retimed(layer, at, layer.end));
    delete second.in;
    ids.push(second.id);
    edits.push({ do: "layer", id: layer.id, set: { end: short(at), out: null } }, { do: "add", at: desk.film.layers.indexOf(layer), layer: second });
  }
  const step = change(edits);
  splitOff = ids;
  pick(ids);
  const index = sceneAt(at);
  if (everything && at - sceneSpan(index)?.start >= SHORTEST_SCENE) toast("Every layer here is cut in two at the playhead.", { label: "End the scene here", pick: () => endScene(index, at, step) });
}
/* The edits that take time out of the film at a moment, or put it in when `by` is above 0, in every row that is not locked, with the music's effects and the comments at their new moments. A sound or a video that runs across is split there; anything else that runs across gets shorter or longer. */
function timed(at, by) {
  const { duration, layers, scenes, fps } = desk.film;
  const until = at + Math.max(0, -by);
  const near = 0.5 / fps;
  const moved = (t) => (t >= until ? t + by : Math.min(t, at));
  const edits = [];
  const ids = [];
  for (const layer of layers.toReversed()) {
    const { id, start, end } = layer;
    if (layer.locked || end <= at + near) continue;
    if (start >= until - near) {
      edits.push({ do: "layer", id, set: { start: short(start + by), end: short(end + by) } });
    } else if (start >= at - near) {
      if (end <= until + near) edits.push({ do: "remove", id });
      else edits.push({ do: "layer", id, set: { ...retimed(layer, until, end), start: short(at), end: short(end + by) } });
    } else if (end <= until + near) {
      edits.push({ do: "layer", id, set: { end: short(at) } });
    } else if (layer.from !== undefined) {
      const second = { ...structuredClone(layer), ...retimed(layer, until, end), id: freeId(id.replace(/-\d+$/, ""), ids), start: short(until + by), end: short(end + by) };
      delete second.in;
      ids.push(second.id);
      edits.push({ do: "layer", id, set: { end: short(at), out: null } }, { do: "add", at: layers.indexOf(layer), layer: second });
    } else {
      edits.push({ do: "layer", id, set: { end: short(end + by), ...timesInside(layer, (t) => short(moved(t + start) - start), (t) => t + start > at + near && t + start < until - near) } });
    }
  }
  const marks = [];
  for (const [index, scene] of scenes.entries()) {
    const ends = scenes[index + 1]?.start ?? duration;
    if (scene.start >= at - near && ends <= until + near) continue;
    marks.push({ ...scene, start: scene.start ? short(moved(scene.start)) : 0 });
  }
  edits.push({ do: "film", set: { duration: short(duration + by), scenes: marks } });
  const hits = [];
  for (const hit of desk.music?.hits ?? []) if (hit.at <= at || hit.at >= until) hits.push({ ...hit, at: short(moved(hit.at)) });
  const last = Math.round((duration + by) * fps) - 1;
  const frameThen = (frame) => (Number.isInteger(frame) ? Math.min(last, Math.round(moved(frame / fps + 1e-6) * fps)) : null);
  const places = { go: [], back: [] };
  for (const { id, frame, end } of desk.notes) {
    const [first, final] = [frameThen(frame), frameThen(end)];
    if (first === frame && final === end) continue;
    places.go.push({ note: id, frame: first, end: final > first ? final : null });
    places.back.push({ note: id, frame, end });
  }
  return { edits, score: desk.music?.hits?.length ? { ...desk.music, hits } : undefined, places: places.go.length ? places : undefined };
}
const fits = (by) => {
  const long = desk.film.duration + by;
  if (long < 0.5) toast("That would leave no film.");
  if (long > LONGEST) toast("A film has at most 10 minutes.");
  return long >= 0.5 && long <= LONGEST;
};
function changeTime(at, { edits, ...more }, says) {
  pause();
  change(edits, more);
  pick([]);
  mark(null);
  seek(at);
  toast(says, { label: "Undo", pick: undo });
}
export function retime(at, by) {
  if (fits(by)) changeTime(at, timed(at, by), `${Math.abs(by).toFixed(2)} s ${by < 0 ? "taken out of" : "put into"} every row.`);
}

/* ---- where a scene begins and ends */
const SHORTEST_SCENE = 0.1;
const LONGEST = 600;
export const sceneAt = (at) => desk.film.scenes.findLastIndex((scene) => scene.start <= at + 1e-6);
export function sceneSpan(index) {
  const { scenes, duration } = desk.film;
  return scenes[index] && { name: scenes[index].name, start: scenes[index].start, end: scenes[index + 1]?.start ?? duration };
}
/* How far a scene's end may go. */
export function endsBetween(index) {
  const { start, end } = sceneSpan(index);
  const { duration } = desk.film;
  return [Math.max(start + SHORTEST_SCENE, end + 0.5 - duration), end + LONGEST - duration];
}
/* What a scene's end at another moment changes, as `narro scene` does it: the time goes in or out at its end, and what is seen until that end is seen until the new one. */
export function sceneTo(index, until) {
  const { layers, fps } = desk.film;
  const { end } = sceneSpan(index);
  const near = 0.5 / fps;
  const by = Math.round((until - end) * fps) / fps;
  if (!by) return { edits: [] };
  const made = timed(end + Math.min(0, by), by);
  if (by > 0) for (const layer of layers) if (layer.type !== "audio" && !layer.locked && layer.start < end && Math.abs(layer.end - end) <= near) made.edits.push({ do: "layer", id: layer.id, set: { end: short(layer.end + by) } });
  return made;
}
/* A layer cut in two gave its way out to its second half, and its way in stayed with the first. The half that is left gets back what went with the other. */
function fadesBack(gone) {
  const near = 0.5 / desk.film.fps;
  const stem = (layer) => layer.id.replace(/-\d+$/, "");
  const edits = [];
  for (const other of gone) {
    for (const layer of desk.film.layers) {
      if (layer.id === other.id || stem(layer) !== stem(other) || layer.type !== other.type) continue;
      if (other.out && !layer.out && Math.abs(layer.end - other.start) <= near) edits.push({ do: "layer", id: layer.id, set: { out: other.out } });
      if (other.in && !layer.in && Math.abs(layer.start - other.end) <= near) edits.push({ do: "layer", id: layer.id, set: { in: other.in } });
    }
  }
  return edits;
}
const goneIn = (edits) => edits.filter((edit) => edit.do === "remove").map((edit) => layerOf(edit.id));
export function endScene(index, until, onto, gone = []) {
  const { name, start, end } = sceneSpan(index);
  const { edits, ...more } = sceneTo(index, until);
  const by = until - end;
  if (!edits.length || until - start < SHORTEST_SCENE || !fits(by)) return;
  changeTime(Math.min(until, end), { edits: [...fadesBack([...goneIn(edits), ...gone]), ...edits], ...more, onto }, `“${name}” ends ${Math.abs(by).toFixed(2)} s ${by < 0 ? "sooner" : "later"}, and what follows moved along.`);
}
export function startScene(index, from) {
  const { name, start, end } = sceneSpan(index);
  if (end - from < SHORTEST_SCENE || from - start < 0.5 / desk.film.fps || !fits(start - from)) return;
  const { edits, ...more } = timed(start, start - from);
  changeTime(start, { edits: [...fadesBack(goneIn(edits)), ...edits], ...more }, `The first ${(from - start).toFixed(2)} s of “${name}” are out, and what follows moved along.`);
}
const insideScene = (index, at) => {
  const span = sceneSpan(index);
  return Boolean(span) && at - span.start >= SHORTEST_SCENE - 1e-6 && span.end - at >= SHORTEST_SCENE - 1e-6;
};
export function cutScene(way) {
  const at = toFrame(desk.now);
  const index = sceneAt(at);
  if (!insideScene(index, at)) return toast("Move the playhead inside a scene first.");
  if (way === "end") endScene(index, at);
  else startScene(index, at);
}
/* Rows for the menus of a scene, when the moment is inside it. */
export const sceneCuts = (index, moment = desk.now) => {
  const at = toFrame(moment);
  if (!insideScene(index, at)) return [];
  return [
    { label: "End the scene here", about: "What follows moves along (W)", divide: true, pick: () => endScene(index, at) },
    { label: "Start the scene here", about: "What follows moves along (Q)", pick: () => startScene(index, at) },
  ];
};

/* Until when a scene shows anything. */
function shownUntil(index) {
  const { start, end } = sceneSpan(index);
  let until = start;
  for (const layer of desk.film.layers) if (layer.type !== "audio" && !layer.hidden && layer.start < end - 1e-6 && layer.end > start) until = Math.max(until, Math.min(end, layer.end));
  return until;
}
/* The scenes that show something to their very end. */
export function fullScenes() {
  const full = [];
  if (!isPoster()) for (const index of desk.film.scenes.keys()) if (shownUntil(index) >= sceneSpan(index).end - 0.5 / desk.film.fps) full.push(index);
  return full;
}
/* An edit that left the end of a scene empty offers to close the gap. Taking away just what a split cut off closes it at once, unless something still sounds there. */
export function closeOrOffer(full, step, gone = []) {
  const near = 0.5 / desk.film.fps;
  const opened = full.filter((index) => shownUntil(index) < sceneSpan(index).end - near);
  if (opened.length !== 1 || !step) return;
  const [index] = opened;
  const { name, start, end } = sceneSpan(index);
  const from = shownUntil(index);
  if (from - start < SHORTEST_SCENE) return;
  const cutOff = gone.length && gone.every((layer) => splitOff.includes(layer.id) && Math.abs(layer.start - from) <= near && layer.end <= end + near);
  const sounds = desk.film.layers.some((layer) => layer.start < end - near && layer.end > from + near);
  if (cutOff && !sounds) return endScene(index, from, step, gone);
  toast(`“${name}” shows nothing for its last ${(end - from).toFixed(2)} s now.`, { label: "Close the gap", pick: () => endScene(index, from, step, gone) });
}
/* What is timed inside a layer, at its new moments; what lay in the time taken out goes. */
function timesInside(layer, moved, gone) {
  const set = {};
  for (const [name, keys] of Object.entries(layer.keys ?? {})) {
    const left = [];
    for (const key of keys) if (!gone(key.t) && moved(key.t) !== left.at(-1)?.t) left.push({ ...key, t: moved(key.t) });
    set[`keys.${name}`] = left.length ? left : null;
    if (!left.length) set[name] = keys[0].v;
  }
  if (layer.lines) set.lines = layer.lines.map((line) => ({ ...line, start: moved(line.start), end: moved(line.end) })).filter((line) => line.end > line.start);
  if (layer.clicks) set.clicks = layer.clicks.map((click) => ({ ...click, t: moved(click.t), until: moved(click.until) })).filter((click) => click.until > click.t);
  return set;
}
/* The marked stretch, or the time from the first chosen layer's start to the last one's end. */
export function takeOut() {
  const layers = pickedLayers();
  const { start, end } = desk.stretch ?? { start: Math.min(...layers.map((layer) => layer.start)), end: Math.min(desk.film.duration, Math.max(...layers.map((layer) => layer.end))) };
  if (end > start) retime(start, start - end);
}
export const runs = (layer) => layer.type === "audio" || layer.type === "video" || (layer.type === "screen" && /\.(mp4|mov|m4v|webm)$/i.test(layer.src));
/* The same part of the file played faster or slower, so the layer gets shorter or longer. */
export function paced(layer) {
  const { id, start } = layer;
  const long = (layer.end - start) * (layer.speed ?? 1);
  return (speed) => ({ do: "layer", id, set: { speed: speed === 1 ? null : speed, end: short(toFrame(start + long / speed)) } });
}
export function nudgeTime(frames) {
  const layers = pickedLayers().filter((layer) => !layer.locked);
  const by = Math.max(frames / desk.film.fps, -Math.min(...layers.map((layer) => layer.start)));
  change(layers.map((layer) => ({ do: "layer", id: layer.id, set: { start: short(layer.start + by), end: short(layer.end + by) } })));
}
export function trimTo(edge) {
  if (!desk.picked.length) return toast(edge === "end" ? "Choose a layer to trim, or press W to end the scene here." : "Choose a layer to trim, or press Q to start the scene here.");
  const at = toFrame(desk.now);
  const full = fullScenes();
  const edits = [];
  for (const layer of pickedLayers()) {
    if (edge === "start" && at < layer.end) edits.push({ do: "layer", id: layer.id, set: retimed(layer, at, layer.end) });
    if (edge === "end" && at > layer.start) edits.push({ do: "layer", id: layer.id, set: { end: short(at) } });
  }
  closeOrOffer(full, change(edits));
}
export function nudge(across, down) {
  change(pickedLayers().filter((layer) => layer.type !== "audio" && !layer.locked).map((layer) => {
    const t = desk.now - layer.start;
    const set = {};
    if (across) Object.assign(set, valued(stage, layer, "x", stage.valueOf(layer, "x", t) + across));
    if (down) Object.assign(set, valued(stage, layer, "y", stage.valueOf(layer, "y", t) + down));
    return { do: "layer", id: layer.id, set };
  }));
}
/* A keyframe now for each of these properties, at the value it has. */
export function addKeys(layer, names) {
  const t = short(toFrame(desk.now) - layer.start);
  const set = {};
  for (const name of names) {
    const near = 0.5 / desk.film.fps;
    const keys = (layer.keys?.[name] ?? []).filter((key) => Math.abs(key.t - t) > near);
    keys.push({ t, v: short(stage.valueOf(layer, name, t)) });
    keys.sort((a, b) => a.t - b.t);
    set[`keys.${name}`] = keys;
  }
  change([{ do: "layer", id: layer.id, set }]);
}

/* Choose, comment, take back, then make: the marks of a note stand together, apart from what goes into the film. */
export function drawTools() {
  const hair = () => el("i", { class: "hair" });
  const guidesOn = document.body.dataset.guides === "on";
  const wide = !row.folds;
  const [select, ...marks] = toolButtons(["cursor", "region", "pen", "box", "arrow"]);
  const [eraser] = toolButtons(["eraser"]);
  drawInk();
  $("tools").replaceChildren(select, hair(), ...marks, hair(),
    iconButton("undo", "Undo (⌘Z)", () => undoMark() || undo(), { disabled: !canUndo() && !writing(), "data-tool-button": "" }),
    wide ? iconButton("redo", "Redo (⇧⌘Z)", redo, { disabled: !canRedo() }) : "",
    eraser, hair(),
    iconButton("shapes", "Add a shape, picture, captions, cursor or recording", (event) => openAdds(event.currentTarget)),
    iconButton("text", "Text (T)", () => { setTool("cursor"); addText(); }, { "data-tool-button": "text" }),
    ...(wide ? [hair(),
      iconButton("frame", "Room the apps leave free", toggleGuides, { "aria-pressed": guidesOn }),
      iconButton("magnet", "Snap (N)", toggleSnap, { "aria-pressed": desk.snapping })] : []));
}
function openAdds(anchor) {
  const poster = isPoster();
  const rows = [
    { label: "Box", pick: () => addShape("rect") },
    { label: "Circle", pick: () => addShape("ellipse") },
    { label: poster ? "Picture" : "Picture, video or sound", pick: choose },
    { label: "From the media library", pick: () => addKept() },
    ...(poster ? [] : [{ label: "Captions", pick: addCaptions }]),
    { label: "HTML", pick: addHtml },
    { label: "Cursor", pick: addCursor },
    ...(poster ? [] : [{ label: "Record a window or the screen", pick: () => tell({ record: anchor }) }]),
  ];
  openMenu(anchor, rows.map((row) => ({ ...row, pick: () => { setTool("cursor"); row.pick(); } })));
}
export function toggleGuides() {
  document.body.dataset.guides = document.body.dataset.guides === "on" ? "off" : "on";
  drawTools();
  drawHand();
}
export function toggleSnap() {
  desk.snapping = !desk.snapping;
  drawTools();
}

onChange((what) => {
  if (what === "film") {
    const { stretch, film } = desk;
    if (stretch && stretch.end > film?.duration) desk.stretch = stretch.start < film.duration - 0.1 ? { ...stretch, end: film.duration } : null;
    remount();
    hear();
  }
  if (what === "picked") drawHand();
  if (what === "playing") drawHand();
});
