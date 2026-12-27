/* The timeline: a row for each layer, its keyframes, the scenes above and the sound below. A poster has its pages here instead. */
import { $, clock, el, fill, freely, icon, iconButton, keeper, openMenu, within } from "./ui.js";
import { beats, change, desk, frameOf, gesture, isPoster, layerOf, onChange, pick, pickedLayers, setMusic, short, tell, toFrame } from "./film.js";
import { PEAK_SECONDS, addKeys, closeOrOffer, drag, duplicate, endsBetween, fullScenes, heard, mark, markHere, paced, pause, peaksIn, play, removePicked, retime, retimed, runs, sceneAt, sceneCuts, sceneTo, seek, split, takeOut } from "./edit.js";
import { FINDER, openInFinder } from "./media.js";

const HEAD = 160;
const PULL = 7;
const TAIL = 40;
const EDGE = 16;
const MARGIN = 24;
const CLOSEST = 1200;
const DOT = 18;
const LINE = 22;
const WORDS = 220;
const FEW = 56;
export const TYPE_ICONS = { text: "text", shape: "box", image: "image", video: "film", audio: "wave", captions: "captions", html: "code", screen: "screen", cursor: "cursor" };
const tracks = $("tracks");
let perSecond = 100;
let fitted = true;
let closer = 0;
let sliding = false;
let last = 0;
export let chosenKey = null;

/* Places are told in seconds, so another scale moves everything without making it again. */
const along = (seconds) => `calc(${seconds} * var(--second))`;

/* ---- how much of the film the rows show: all of it, or a closer look that stays as close when the window changes */
const room = () => (desk.playing ? held.room : tracks.clientWidth - HEAD);
/* Asking the page for a place makes it lay everything out first. So while the film plays, what is asked for with every frame is remembered, and read again only when it changes. */
const held = { room: 0, left: 0 };
const leftNow = () => (desk.playing ? held.left : tracks.scrollLeft);
function look() {
  Object.assign(held, { room: tracks.clientWidth - HEAD, left: tracks.scrollLeft });
}
function scrollTo(left) {
  tracks.scrollLeft = left;
  look();
}
const whole = () => Math.max(0.5, (room() - TAIL) / (desk.film?.duration ?? 10));
const closest = () => Math.max(whole(), CLOSEST);
function measure() {
  if (sliding) return;
  look();
  perSecond = fitted ? whole() : within(perSecond, whole(), closest());
  slider.value = 100 * (Math.log(perSecond / whole()) / Math.log(closest() / whole()) || 0);
  for (const button of document.querySelectorAll("#dock-top [data-zoom]")) button.disabled = button.dataset.zoom === "in" ? perSecond >= closest() - 1e-6 : fitted;
}
const inView = (at) => at * perSecond >= leftNow() - 1 && at * perSecond <= leftNow() + room() + 1;

/* The moment under the pointer stays where it is; without one the playhead does, or the middle when the playhead is out of view. */
function zoomTo(next, around = inView(desk.now) ? desk.now : (tracks.scrollLeft + room() / 2) / perSecond) {
  const before = around * perSecond - tracks.scrollLeft;
  fitted = next <= whole() * 1.001;
  perSecond = next;
  drawTracks();
  scrollTo(around * perSecond - before);
}
export const zoomBy = (times) => desk.film && !isPoster() && zoomTo(perSecond * times);
function lookAt(start, end) {
  zoomTo((room() - 2 * MARGIN) / Math.max(end - start, 0.1));
  scrollTo(start * perSecond - MARGIN);
}
/* What is chosen, else the marked stretch, else the scene at the playhead. */
export function focusOn() {
  const layers = pickedLayers();
  const { scenes, duration } = desk.film;
  if (layers.length) return lookAt(Math.min(...layers.map((layer) => layer.start)), Math.max(...layers.map((layer) => layer.end)));
  if (desk.stretch) return lookAt(desk.stretch.start, desk.stretch.end);
  const start = scenes.findLast((scene) => scene.start <= desk.now + 1e-6)?.start ?? 0;
  lookAt(start, scenes.find((scene) => scene.start > start)?.start ?? duration);
}
/* The whole film, and pressed again, the closer look there was before, around the playhead. */
export function fitAll() {
  if (fitted) {
    zoomTo(closer);
    scrollTo(desk.now * perSecond - room() / 2);
  } else {
    closer = perSecond;
    zoomTo(whole());
  }
}
const slider = el("input", { type: "range", min: 0, max: 100, step: "any", "aria-label": "Zoom of the timeline", oninput: () => zoomTo(whole() * (closest() / whole()) ** (slider.value / 100)), onpointerup: () => slider.blur() });

const dock = keeper();
export function drawDockTop() {
  if (!desk.film || isPoster()) return $("dock-top").replaceChildren();
  const [one] = pickedLayers();
  const keyable = Boolean(one) && one.type !== "audio";
  dock.draw(() => fill($("dock-top"), dock.keep("buttons", [desk.playing, desk.waiting, Boolean(desk.stretch), desk.looping, desk.recording, keyable], () => dockButtons(keyable))));
  measure();
  drawNow();
}
function keyHere() {
  const [one] = pickedLayers();
  addKeys(one, keyedOr(one));
}
const dockButtons = (keyable) => [
    iconButton(desk.playing ? "pause" : "play", desk.playing ? "Pause (Space)" : "Play (Space)", play),
    iconButton("loop", desk.stretch ? "Play the marked part again and again (L)" : "Play again at the end (L)", () => { desk.looping = !desk.looping; drawDockTop(); }, { "aria-pressed": desk.looping }),
    iconButton("expand", "Play full screen (F)", () => tell("cinema")),
    el("div", { class: "time", id: "now", role: "button", tabindex: 0, "aria-label": "Go to a time or frame", "data-tip": "Go to a time (1:05.2), a frame (300f) or so many frames on (+10)", onclick: typeTime, onkeydown: (event) => {
      if (event.key !== "Enter" || event.target !== event.currentTarget) return;
      event.preventDefault();
      event.stopPropagation();
      typeTime();
    } }),
    ...(desk.waiting ? [el("span", { class: "mixing", role: "status" }, "Mixing the sound…")] : []),
    el("div", { class: "space" }),
    iconButton("split", "Split at the playhead (S)", split),
    iconButton("key", "Keyframe here (K)", keyHere, { disabled: !keyable }),
    iconButton("record", desk.recording ? "Stop recording motion" : "Record motion: what you move becomes keyframes", () => { desk.recording = !desk.recording; document.body.classList.toggle("recording", desk.recording); drawDockTop(); }, { "aria-pressed": desk.recording }),
    el("div", { class: "zooms" }, el("i", { class: "hair" }),
      iconButton("minus", "Zoom out (⌘−)", () => zoomBy(1 / 1.5), { "data-zoom": "out" }),
      slider,
      iconButton("plus", "Zoom in (⌘+)", () => zoomBy(1.5), { "data-zoom": "in" }),
      iconButton("zoom", "Zoom to what is chosen, or the scene (Z)", focusOn),
      iconButton("fit", "Show the whole film, and back (⇧Z)", fitAll)),
];
export const keyedOr = (layer) => (layer.keys && Object.keys(layer.keys).length ? Object.keys(layer.keys) : ["x", "y", "scale"]);

/* The moment that words name: "1:05.2" and "12.5" are times, "300f" is a frame, "+10" and "-10" are frames from here. */
function momentOf(words) {
  const [, sign, minutes, number, unit] = words.trim().match(/^([+-])?(?:(\d+):)?(\d+\.?\d*|\.\d+)\s*([fs]?)$/i) ?? [];
  if (!number || (minutes && unit)) return null;
  const { fps } = desk.film;
  const frames = unit.toLowerCase() === "f" || (sign && !minutes && !unit && !number.includes("."));
  const long = frames ? Number(number) / fps : Number(minutes ?? 0) * 60 + Number(number);
  return sign ? toFrame(desk.now) + (sign === "-" ? -long : long) : long;
}
function typeTime() {
  if ($("now").querySelector("input")) return;
  pause();
  const field = el("input", { class: "num-field", value: clock(Math.round(desk.now * desk.film.fps), desk.film.fps), "aria-label": "Time or frame to go to", spellcheck: "false", onblur: () => shut(), onkeydown: (event) => {
    if (event.key !== "Enter" && event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    const moment = event.key === "Enter" ? momentOf(field.value) : null;
    shut();
    if (moment !== null) seek(moment);
  } });
  let open = true;
  const shut = () => {
    if (!open) return;
    open = false;
    $("now").replaceChildren();
    drawNow();
  };
  $("now").replaceChildren(field);
  field.select();
}

export function drawNow() {
  if (!desk.film || isPoster()) return;
  const { fps, duration } = desk.film;
  const time = clock(Math.round(desk.now * fps), fps);
  const whole = ` / ${clock(frameOf(duration), fps)}`;
  if ($("now") && $("now").textContent !== time + whole && !$("now").querySelector("input")) $("now").replaceChildren(el("b", {}, time), whole);
  const head = $("head");
  if (!head) return;
  head.style.transform = `translateX(${desk.now * perSecond}px)`;
  if (desk.now !== last && !sliding && (!desk.playing || inView(last))) follow();
  last = desk.now;
  clearNames();
}
/* The rows go along with the playhead. While playing they turn a page at the edge; someone who scrolled away to look elsewhere is left there until the playhead comes by. */
function follow() {
  const x = desk.now * perSecond - leftNow();
  const far = room() - (desk.playing ? MARGIN : 0);
  if (x < 0 || (x > far && desk.playing)) scrollTo(desk.now * perSecond - MARGIN);
  else if (x > far) scrollTo(desk.now * perSecond - far + MARGIN);
}

/* The playhead lies over every row, the ruler and the music too, but never over the names at the left, however the rows are scrolled. */
function clearNames() {
  const head = $("head");
  if (!head) return;
  const past = desk.now * perSecond - leftNow();
  const seen = past < -1 ? "hidden" : "";
  const cut = past < 5 ? `inset(0 -6px 0 ${-Math.max(0, past) - 0.75}px)` : "";
  if (seen !== headLook.seen) head.style.visibility = headLook.seen = seen;
  if (cut !== headLook.cut) head.style.clipPath = headLook.cut = cut;
}
const headLook = { seen: "", cut: "" };
tracks.addEventListener("scroll", () => {
  look();
  clearNames();
  requestAnimationFrame(drawSeen);
}, { passive: true });

/* A drag along the time. Held at either end of the rows it scrolls them on, and the scale keeps still until it is let go. */
function slide(event, { move, end, still }) {
  const from = tracks.scrollLeft;
  let at = event;
  let frame = 0;
  const go = () => move(at.clientX - event.clientX + tracks.scrollLeft - from, at.clientY - event.clientY, at);
  const creep = () => {
    const box = tracks.getBoundingClientRect();
    const past = Math.max(0, at.clientX - (box.left + tracks.clientWidth - EDGE)) + Math.min(0, at.clientX - (box.left + HEAD + EDGE));
    const before = tracks.scrollLeft;
    if (past * (at.clientX - event.clientX) > 0) tracks.scrollLeft += within(past, -EDGE, EDGE);
    if (tracks.scrollLeft !== before) go();
    frame = requestAnimationFrame(creep);
  };
  const free = () => {
    cancelAnimationFrame(frame);
    sliding = false;
    showPull(null);
  };
  drag(event, { move(_dx, _dy, next) {
    at = next;
    if (!sliding) frame = requestAnimationFrame(creep);
    sliding = true;
    go();
  }, end() {
    free();
    end?.();
    soon();
  }, still() {
    free();
    still?.();
  } });
}

const targetsWithout = (ids) => {
  const found = [0, desk.film.duration, desk.now, ...beats()];
  if (desk.stretch) found.push(desk.stretch.start, desk.stretch.end);
  for (const scene of desk.film.scenes) found.push(scene.start);
  for (const layer of desk.film.layers) if (!ids.includes(layer.id)) found.push(layer.start, layer.end);
  return found;
};
let pull = null;
function showPull(at) {
  pull = at;
  const line = $("pull");
  if (!line) return;
  line.hidden = at === null;
  line.style.left = `${HEAD + at * perSecond}px`;
}
function pulled(places, targets, event) {
  showPull(null);
  if (!desk.snapping || freely(event)) return 0;
  let best = 0;
  let nearest = PULL / perSecond;
  for (const at of places) {
    for (const target of targets) {
      if (Math.abs(target - at) < nearest) {
        nearest = Math.abs(target - at);
        best = target - at;
        showPull(target);
      }
    }
  }
  return best;
}

/* The row follows the pointer and its neighbours slide out of the way; the order changes when it is let go. */
export function sortable(event, row, rows, height, drop, still) {
  const from = rows.indexOf(row);
  let to = from;
  desk.lifting = true;
  row.classList.add("lifted");
  for (const other of rows) if (other !== row) other.classList.add("sliding");
  drag(event, { move(_dx, dy) {
    row.style.transform = `translateY(${dy}px)`;
    to = within(Math.round(from + dy / height), 0, rows.length - 1);
    rows.forEach((other, index) => {
      if (other === row) return;
      const away = index > from && index <= to ? -height : index < from && index >= to ? height : 0;
      other.style.transform = away ? `translateY(${away}px)` : "";
    });
  }, end() {
    desk.lifting = false;
    drop(from, to);
    tell("picked");
  }, still() {
    desk.lifting = false;
    for (const other of rows) other.classList.remove("lifted", "sliding");
    if (still) still();
    else tell("picked");
  } });
}

function dragBar(event, layer, way) {
  event.stopPropagation();
  if (event.button) return;
  pause();
  chosenKey = null;
  if (event.shiftKey) pick(desk.picked.includes(layer.id) ? desk.picked.filter((id) => id !== layer.id) : [...desk.picked, layer.id]);
  else if (!desk.picked.includes(layer.id)) pick([layer.id]);
  if (layer.locked) return;
  const ids = way === "move" && desk.picked.includes(layer.id) ? desk.picked : [layer.id];
  const firsts = ids.map(layerOf).filter((each) => each && !each.locked).map((each) => structuredClone(each));
  const targets = targetsWithout(ids);
  const shortest = 1 / desk.film.fps;
  const full = fullScenes();
  const work = gesture();
  slide(event, { move(dx, _dy, next) {
    let by = dx / perSecond;
    if (way === "move") {
      const places = [];
      for (const each of firsts) places.push(each.start + by, each.end + by);
      by += pulled(places, targets, next);
      by = toFrame(Math.max(by, -Math.min(...firsts.map((each) => each.start))));
      work.set(firsts.map((each) => ({ do: "layer", id: each.id, set: { start: short(each.start + by), end: short(each.end + by) } })));
    } else {
      const [first] = firsts;
      const edge = first[way];
      let at = toFrame(edge + by + pulled([edge + by], targets, next));
      if (way === "start") {
        at = within(at, first.from !== undefined ? Math.max(0, first.start - first.from / (first.speed ?? 1)) : 0, first.end - shortest);
        work.set([{ do: "layer", id: first.id, set: retimed(first, at, first.end) }]);
      } else {
        work.set([{ do: "layer", id: first.id, set: { end: short(within(at, first.start + shortest, 600)) } }]);
      }
    }
  }, end() {
    const step = work.done();
    if (way === "end") closeOrOffer(full, step);
  }, still: () => { work.cancel(); if (!event.shiftKey) pick([layer.id]); } });
}

const timesOf = (layer) => {
  const times = new Set();
  for (const keys of Object.values(layer.keys ?? {})) for (const key of keys) times.add(key.t);
  return [...times].sort((a, b) => a - b);
};
function dragKey(event, layer, t) {
  event.stopPropagation();
  if (event.button) return;
  pause();
  pick([layer.id]);
  chosenKey = { id: layer.id, t };
  const first = structuredClone(layer);
  const targets = targetsWithout([]);
  const work = gesture();
  slide(event, { move(dx, _dy, next) {
    let at = layer.start + t + dx / perSecond;
    at = short(toFrame(at + pulled([at], targets, next)) - first.start);
    const set = {};
    for (const [name, keys] of Object.entries(first.keys)) {
      if (!keys.some((key) => key.t === t)) continue;
      set[`keys.${name}`] = keys.filter((key) => key.t === t || key.t !== at).map((key) => (key.t === t ? { ...key, t: at } : key)).sort((a, b) => a.t - b.t);
    }
    chosenKey = { id: layer.id, t: at };
    work.set([{ do: "layer", id: layer.id, set }]);
  }, end() {
    work.done();
    seek(first.start + chosenKey.t);
  }, still() {
    work.cancel();
    seek(first.start + t);
    drawTracks();
  } });
}
export function removeKey() {
  const layer = chosenKey && layerOf(chosenKey.id);
  if (!layer?.keys) return false;
  const set = {};
  for (const [name, keys] of Object.entries(layer.keys)) {
    const left = keys.filter((key) => key.t !== chosenKey.t);
    if (left.length === keys.length) continue;
    set[`keys.${name}`] = left.length ? left : null;
    if (!left.length) set[name] = keys[0].v;
  }
  chosenKey = null;
  if (!Object.keys(set).length) return false;
  change([{ do: "layer", id: layer.id, set }]);
  return true;
}
export const dropKeyChoice = () => (chosenKey = null);

export function layerHead(layer, rowsOf, height) {
  const flip = (name) => (event) => {
    event.stopPropagation();
    change([{ do: "layer", id: layer.id, set: { [name]: layer[name] ? null : true } }]);
  };
  const row = el("div", { class: "head", onpointerdown: (event) => {
    if (event.button || event.target.closest("button")) return;
    event.preventDefault();
    chosenKey = null;
    if (event.shiftKey) return pick(desk.picked.includes(layer.id) ? desk.picked.filter((id) => id !== layer.id) : [...desk.picked, layer.id]);
    pick([layer.id]);
    const { row: fresh, rows, ids } = rowsOf(layer.id);
    sortable(event, fresh, rows, height, (from, to) => {
      for (const each of rows) {
        each.classList.remove("lifted", "sliding");
        each.style.transform = "";
      }
      if (from === to) return;
      const at = desk.film.layers.findIndex((each) => each.id === ids[to]);
      change([{ do: "move", id: layer.id, at }]);
    });
  } }, icon(TYPE_ICONS[layer.type], 14), el("span", { class: "name" }, layer.type === "text" ? layer.text.split("\n")[0] || layer.name : layer.name),
    el("button", { type: "button", class: `flag ${layer.locked ? "set" : ""}`, "aria-label": layer.locked ? "Unlock" : "Lock", onclick: flip("locked") }, icon(layer.locked ? "lock" : "unlock", 13)),
    el("button", { type: "button", class: `flag ${layer.hidden ? "set" : ""}`, "aria-label": layer.hidden ? "Show" : "Hide", onclick: flip("hidden") }, icon(layer.hidden ? "closed" : "eye", 13)));
  return row;
}

const ROW = 26;
const rowsOf = (id) => {
  const rows = [...tracks.querySelectorAll(".track[data-id]")];
  return { row: rows.find((row) => row.dataset.id === id), rows, ids: rows.map((row) => row.dataset.id) };
};

const SPEEDS = [0.5, 1, 1.5, 2, 3, 4, 8];
function layerMenu(event) {
  const layers = pickedLayers();
  const media = layers.filter((layer) => runs(layer) && !layer.locked);
  const start = Math.min(...layers.map((layer) => layer.start));
  const end = Math.min(desk.film.duration, Math.max(...layers.map((layer) => layer.end)));
  return [
    { label: "Zoom to it", pick: focusOn },
    { label: "Mark its time", pick: () => mark({ start, end }) },
    { label: "Split at the playhead", divide: true, pick: split },
    { label: "Duplicate", pick: duplicate },
    ...(media.length ? [{ label: "Speed", pick: () => openMenu(tracks, SPEEDS.map((speed) => ({ label: `${speed}×`, on: media.every((layer) => (layer.speed ?? 1) === speed), pick: () => change(media.map((layer) => paced(layer)(speed))) })), false, event) }] : []),
    ...(layers.length === 1 && layers[0].src ? [{ label: `Open in ${FINDER}`, pick: () => openInFinder({ id: `${desk.slug}/script/${layers[0].src}` }) }] : []),
    { label: "Delete", divide: true, pick: removePicked },
    { label: "Take its time out of every row", pick: () => { mark(null); takeOut(); } },
  ];
}
function timeMenu(at) {
  const { stretch } = desk;
  if (!stretch) {
    return [
      { label: "Mark from the playhead on", pick: () => markHere("start") },
      { label: "Mark up to the playhead", pick: () => markHere("end") },
      { label: "Put a second in here", divide: true, pick: () => retime(toFrame(at), 1) },
      ...sceneCuts(sceneAt(at), at),
    ];
  }
  return [
    { label: "Zoom to it", pick: () => lookAt(stretch.start, stretch.end) },
    { label: "Unmark", pick: () => mark(null) },
    { label: "Take it out of every row", divide: true, pick: takeOut },
    { label: "Put as much time in before it", pick: () => retime(stretch.start, stretch.end - stretch.start) },
  ];
}

/* A row shows nothing of how its layer looks on the picture, only when it moves there. A layer at another time is the same row, its bar put elsewhere. */
function rowKept(layer) {
  const { start, end, x, y, scale, rotation, opacity, blur, style, path, lines, html, css, motion, keys, ...shown } = layer;
  const shows = [shown, timesOf(layer), desk.picked.includes(layer.id), chosenKey?.id === layer.id && chosenKey.t, Boolean(peaksIn(layer))];
  const row = drawn.keep(`layer ${layer.id}`, shows, () => layerRow(layer), layer);
  const bar = row.querySelector(".bar");
  const place = `left:${along(start)};width:max(4px, ${along(end - start)})`;
  if (bar.getAttribute("style") === place) return row;
  bar.setAttribute("style", place);
  const wave = bar.querySelector(".wave");
  if (wave) {
    Object.assign(wave.sound, { start, end });
    wave.seen = null;
  }
  const times = timesOf(layer);
  bar.querySelectorAll(".diamond").forEach((diamond, index) => diamond.setAttribute("aria-label", `Keyframe at ${(start + times[index]).toFixed(2)} seconds`));
  return row;
}
function layerRow(layer) {
  const on = desk.picked.includes(layer.id);
  const speed = layer.speed ?? 1;
  const name = layer.type === "text" ? layer.text.split("\n")[0] : layer.name;
  const bar = el("div", { class: `bar ${layer.type} ${on ? "on" : ""} ${layer.hidden ? "off" : ""} ${layer.locked ? "locked" : ""}`, onpointerdown: (event) => dragBar(event, layer, event.target.dataset.edge ?? "move"), oncontextmenu: (event) => {
    event.preventDefault();
    if (!on) pick([layer.id]);
    openMenu(event.currentTarget, layerMenu(event), false, event);
  } },
    waveOf(peaksIn(layer), layer.start, layer.end, layer.from, speed),
    el("i", { class: "grip start", "data-edge": "start" }),
    el("span", {}, speed === 1 ? name : `${speed}× ${name}`),
    layer.in ? el("i", { class: "ramp in", style: `width:min(50%, ${along(layer.in.seconds)})` }) : null,
    layer.out ? el("i", { class: "ramp out", style: `width:min(50%, ${along(layer.out.seconds)})` }) : null,
    ...(layer.zooms ?? []).map((zoom) => el("i", { class: "zoomed", style: `left:${along((zoom.start - (layer.from ?? 0)) / speed)};width:${along((zoom.end - zoom.start) / speed)}` })),
    ...(layer.clicks ?? []).map((click) => el("i", { class: "clicked", style: `left:${along((click.t - (layer.type === "screen" ? layer.from ?? 0 : 0)) / speed)};width:max(3px, ${along((click.until - click.t) / speed)})` })),
    ...timesOf(layer).map((t) => el("button", { type: "button", class: `diamond ${chosenKey?.id === layer.id && chosenKey.t === t ? "on" : ""}`, style: `left:${along(t)}`, onpointerdown: (event) => dragKey(event, layer, t) })),
    el("i", { class: "grip end", "data-edge": "end" }));
  return el("div", { class: "track", "data-id": layer.id }, layerHead(layer, rowsOf, ROW), el("div", { class: "lane" }, bar));
}

/* Only what is in view is drawn, so a long film looked at closely stays quick. */
const seenTime = () => [Math.max(0, tracks.scrollLeft / perSecond), Math.min(desk.film.duration, (tracks.scrollLeft + room()) / perSecond)];
function drawTicks() {
  const { duration } = desk.film;
  const step = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((each) => each * perSecond >= 56) ?? 300;
  const [from, until] = seenTime();
  const places = [];
  // The last label gives way to the handle that sets the length.
  for (let count = Math.max(0, Math.floor(from / step) - 1); count * step <= until + 1e-6; count += 1) {
    const at = count * step;
    if ((duration - at) * perSecond > 30 || !at) places.push(at);
  }
  const ticks = $("ticks");
  if (ticks.shown === `${step} ${places}`) return;
  ticks.shown = `${step} ${places}`;
  ticks.replaceChildren(...places.map((at) => el("span", { class: "tick", style: `left:${along(at)}` }, step < 1 ? `${at.toFixed(step === 0.25 ? 2 : 1)}` : `${Math.floor(at / 60)}:${String(Math.round(at % 60)).padStart(2, "0")}`)));
}
function drawSeen() {
  if (!$("ticks")) return;
  drawTicks();
  const seen = [...seenTime(), perSecond, devicePixelRatio, document.documentElement.dataset.theme].join();
  for (const wave of tracks.querySelectorAll(".wave")) {
    if (wave.seen === seen) continue;
    wave.seen = seen;
    drawWave(wave);
  }
}

/* The marked stretch on the ruler: its ends are dragged, and Shift and a drag on the ruler marks a new one. */
function stretchBand() {
  const { start, end } = desk.stretch;
  const grip = (edge) => el("i", { class: `grip ${edge}`, onpointerdown: (event) => {
    event.stopPropagation();
    if (!event.button) markFrom(event, edge === "start" ? end : start, desk.stretch[edge]);
  } });
  return el("div", { class: "stretch", style: `left:${along(start)};width:${along(end - start)}`, role: "group", "aria-label": "Marked stretch" }, grip("start"), grip("end"));
}
function markFrom(event, still, at) {
  const targets = targetsWithout([]).filter((each) => each !== at && each !== still);
  slide(event, { move(dx, _dy, next) {
    let there = at + dx / perSecond;
    there = within(toFrame(there + pulled([there], targets, next)), 0, desk.film.duration);
    mark({ start: Math.min(still, there), end: Math.max(still, there) });
  } });
}

function ruler() {
  const { duration } = desk.film;
  const end = el("i", { class: "finish", style: `left:${along(duration)}`, role: "slider", "aria-label": "Length of the video", "aria-valuenow": duration, onpointerdown: (event) => {
    event.stopPropagation();
    const work = gesture();
    const targets = targetsWithout([]).filter((at) => at !== duration);
    slide(event, { move(dx, _dy, next) {
      let at = duration + dx / perSecond;
      at += pulled([at], targets, next);
      work.set([{ do: "film", set: { duration: short(within(toFrame(at), 0.5, 600)) } }]);
    }, end: () => work.done(), still: () => work.cancel() });
  } });
  return el("div", { class: "track ruler", onpointerdown: scrub, oncontextmenu: (event) => {
    event.preventDefault();
    openMenu(event.currentTarget, timeMenu(timeAt(event)), false, event);
  } }, el("div", { class: "head" }), el("div", { class: "lane" }, el("div", { id: "ticks" }), desk.stretch ? stretchBand() : null, end));
}

function timeAt(event) {
  const box = tracks.getBoundingClientRect();
  return (within(event.clientX - box.left - HEAD, 0, room()) + tracks.scrollLeft) / perSecond;
}
function scrub(event) {
  if (event.button) return;
  event.preventDefault();
  if (event.shiftKey && event.currentTarget !== tracks) {
    const at = toFrame(timeAt(event));
    return markFrom(event, at, at);
  }
  pause();
  seek(timeAt(event));
  slide(event, { move: (_dx, _dy, next) => seek(timeAt(next)) });
}

/* The end of a scene, and the start of the next: what follows moves along, live. */
function dragSceneEnd(event, index) {
  const { scenes, layers, duration } = desk.film;
  const { start } = scenes[index];
  const end = scenes[index + 1]?.start ?? duration;
  const targets = [desk.now, ...beats()];
  for (const layer of layers) for (const at of [layer.start, layer.end]) if (at > start && at < end) targets.push(at);
  const [least, most] = endsBetween(index);
  const work = gesture();
  let made = null;
  pause();
  slide(event, { move(dx, _dy, next) {
    const at = end + dx / perSecond;
    const until = within(toFrame(at + pulled([at], targets, next)), least, most);
    work.set(() => (made = sceneTo(index, until)).edits);
  }, end: () => work.done(made), still: () => work.cancel() });
}

function scenesRow() {
  const { scenes, duration } = desk.film;
  const write = (next) => change([{ do: "film", set: { scenes: next } }]);
  const chips = scenes.map((scene, index) => {
    const until = scenes[index + 1]?.start ?? duration;
    return el("button", { type: "button", class: "chapter", style: `left:${along(scene.start)};width:max(8px, ${along(until - scene.start)} - 2px)`, onpointerdown: (event) => {
      event.stopPropagation();
      if (event.button) return;
      if (event.target.dataset.edge) return dragSceneEnd(event, index);
      const chip = event.currentTarget;
      const work = gesture();
      const targets = [0, desk.now, ...beats(), ...desk.film.layers.flatMap((layer) => [layer.start, layer.end])];
      slide(event, { move(dx, _dy, next) {
        let at = scene.start + dx / perSecond;
        at = within(toFrame(at + pulled([at], targets, next)), index ? scenes[index - 1].start + 0.1 : 0, until - 0.1);
        work.set([{ do: "film", set: { scenes: scenes.map((each) => (each === scene ? { ...each, start: short(at) } : { ...each })) } }]);
      }, end: () => work.done(), still() {
        work.cancel();
        openMenu(chip, [
          { label: "Go to its start", icon: "play", pick: () => seek(scene.start) },
          { label: "Zoom to it", pick: () => lookAt(scene.start, until) },
          { label: "Mark its time", pick: () => mark({ start: scene.start, end: until }) },
          ...sceneCuts(index),
          { label: "Rename", icon: "pen", divide: true, pick: () => rename(scene.name, (name) => write(scenes.map((each) => (each.start === scene.start ? { ...each, name } : each)))) },
          { label: "Remove the scene mark", icon: "trash", pick: () => write(scenes.filter((each) => each.start !== scene.start)) },
        ]);
      } });
    } }, scene.name, el("i", { class: "grip end", "data-edge": "end" }));
  });
  const head = el("div", { class: "head" }, icon("film", 14), el("span", { class: "name" }, "Scenes"), el("button", { type: "button", class: "flag set", "aria-label": "Mark a scene at the playhead", onclick: () => {
    const start = short(toFrame(desk.now));
    if (!scenes.some((each) => each.start === start)) write([...scenes, { name: `Scene ${scenes.length + 1}`, start }].sort((a, b) => a.start - b.start));
  } }, icon("plus", 13)));
  return el("div", { class: "track scenes" }, head, el("div", { class: "lane" }, ...chips));
}

/* A comment's words run on as far as the next one; one that would lie on another goes to a line below it. */
function commentsRow() {
  const { fps, duration } = desk.film;
  const until = frameOf(duration);
  const spots = desk.notes.map((note) => {
    const frame = Math.min(note.frame, until - 1);
    const long = note.end ? ((Math.min(note.end, until) - frame) / fps) * perSecond : 0;
    const left = note.end ? (frame / fps) * perSecond : Math.max(0, ((frame + 0.5) / fps) * perSecond - DOT / 2);
    return { note, left, long, right: left + Math.max(DOT, long) };
  }).sort((a, b) => a.left - b.left);
  const lines = [];
  for (const spot of spots) {
    const line = lines.find((each) => each.at(-1).right <= spot.left);
    if (line) line.push(spot);
    else lines.push([spot]);
  }
  const buttons = lines.flatMap((line, index) => line.map(({ note, left, long }, place) => {
    const room = Math.max(long, Math.min(WORDS, (line[place + 1]?.left ?? duration * perSecond + TAIL) - left - 2));
    const words = note.text || note.files[0]?.name || "Marked";
    return el("button", { type: "button", class: `comment ${note.status}`, style: `left:${left}px;top:${index * LINE + 3}px;min-width:${long}px;max-width:${room}px;--long:${long}px`, "aria-label": `Comment: ${words}`, onclick: () => tell({ note }) }, room < FEW ? null : el("span", {}, words));
  }));
  return el("div", { class: "track comments", style: `height:${lines.length * LINE + 4}px` }, el("div", { class: "head" }, icon("message", 14), el("span", { class: "name" }, "Comments")), el("div", { class: "lane" }, ...buttons));
}

/* A name typed in place of a browser prompt. */
export function rename(name, then, verb = "Rename") {
  const field = el("input", { class: "field", value: name, "aria-label": "Name", maxlength: 80 });
  const dialog = $("dialog");
  dialog.removeAttribute("style");
  dialog.replaceChildren(el("form", { method: "dialog", onsubmit: () => field.value.trim() && then(field.value.trim()) }, field, el("div", { class: "row end" }, el("button", { type: "submit", class: "word solid" }, verb))));
  dialog.showModal();
  field.select();
}

function soundRow() {
  const { score, film } = desk;
  const pieces = [];
  if (score?.sections) {
    let at = 0;
    for (const section of score.sections) {
      const long = (section.beats * 60) / score.bpm;
      if (at < film.duration) pieces.push(el("span", { class: "piece", style: `left:${along(at)};width:${along(Math.min(long, film.duration - at))}` }, section.chords.join(" ")));
      at += long;
    }
  }
  const hits = (desk.music?.hits ?? []).map((hit, index) => el("button", { type: "button", class: "hit", style: `left:${along(hit.at)}`, "aria-label": `${hit.sound} at ${hit.at.toFixed(2)} seconds`, onpointerdown: (event) => {
    event.stopPropagation();
    if (event.button) return;
    const mark = event.currentTarget;
    let at = hit.at;
    const targets = targetsWithout([]);
    slide(event, { move(dx, _dy, next) {
      at = hit.at + dx / perSecond;
      at = within(at + pulled([at], targets, next), 0, film.duration);
      mark.style.left = along(at);
    }, end: () => setMusic({ ...desk.music, hits: desk.music.hits.map((each, place) => (place === index ? { ...each, at: short(at) } : each)) }),
    still: () => openMenu(mark, [{ label: `Remove the ${hit.sound}`, icon: "trash", pick: () => setMusic({ ...desk.music, hits: desk.music.hits.filter((_, place) => place !== index) }) }]) });
  } }, hit.sound));
  const head = el("div", { class: "head", onclick: () => document.dispatchEvent(new CustomEvent("tab", { detail: "music" })) }, icon("music", 14), el("span", { class: "name" }, desk.music ? desk.choices.styles.find((style) => style.name === desk.music.style)?.label ?? "Own track" : "Add music"));
  return el("div", { class: "track sound" }, head, el("div", { class: "lane" }, waveOf(heard.peaks, 0, film.duration), ...pieces, ...hits));
}
/* A sound drawn from `start` to `end` of the film, beginning `from` seconds into it. */
function waveOf(peaks, start, end, from = 0, speed = 1) {
  if (!peaks) return null;
  const canvas = el("canvas", { class: "wave" });
  canvas.sound = { peaks, start, end, from, speed };
  return canvas;
}
function drawWave(canvas) {
  const { peaks, start, end, from, speed } = canvas.sound;
  if (!peaks.length) return;
  const [first, until] = seenTime();
  const begins = Math.max(start, first);
  const wide = Math.max(0, Math.min(end, until) - begins) * perSecond;
  Object.assign(canvas.style, { left: `${(begins - start) * perSecond}px`, width: `${wide}px` });
  Object.assign(canvas, { width: Math.round(wide * devicePixelRatio), height: Math.round(canvas.clientHeight * devicePixelRatio) });
  const pen = canvas.getContext("2d");
  pen.fillStyle = getComputedStyle(canvas).color;
  const step = Math.max(2, Math.round(2 * devicePixelRatio));
  const per = ((step / devicePixelRatio / perSecond) * speed) / PEAK_SECONDS;
  // Each line keeps its place in the film, so the sound does not shimmer while the rows scroll.
  const skipped = (begins * perSecond * devicePixelRatio) % step;
  const base = ((begins - start) * speed + from) / PEAK_SECONDS - (skipped / step) * per;
  for (let count = 0; count * step < canvas.width + step; count += 1) {
    let top = 0;
    for (let index = Math.floor(base + count * per); index < Math.max(base + (count + 1) * per, Math.floor(base + count * per) + 1); index += 1) top = Math.max(top, peaks[index] ?? 0);
    const tall = Math.max(1, top * canvas.height);
    pen.fillRect(count * step - skipped, (canvas.height - tall) / 2, step / 2, tall);
  }
}

const drawn = keeper();
const inner = el("div", { class: "inner" });
const plain = [el("i", { id: "pull" }), el("div", { id: "head", "aria-hidden": "true" })];
const rest = el("div", { class: "track rest" }, el("div", { class: "head" }), el("div", { class: "lane" }));
function clearTracks() {
  drawn.forget();
  inner.replaceChildren();
  tracks.replaceChildren();
}
export function drawTracks() {
  if (!desk.film) return clearTracks();
  document.body.classList.toggle("poster", isPoster());
  if (isPoster()) return clearTracks();
  measure();
  const { scrollLeft, scrollTop } = tracks;
  const wide = desk.film.duration * perSecond;
  const lines = beats().length && perSecond * (60 / desk.score.bpm) > 9 ? `--beat:${(60 / desk.score.bpm) * perSecond}px;` : "--beat:100000px;";
  const { film, stretch, score, music } = desk;
  const style = `width:${HEAD + Math.max(wide + TAIL, tracks.clientWidth - HEAD)}px;--second:${perSecond}px;--wide:${wide}px;${lines}`;
  if (inner.getAttribute("style") !== style) inner.setAttribute("style", style);
  drawn.draw(() => fill(inner, [
    drawn.keep("ruler", [film.duration, stretch], ruler),
    drawn.keep("scenes", [film.scenes, film.duration], scenesRow),
    desk.notes.length ? drawn.keep("comments", [film.duration, film.fps, desk.notes, perSecond], commentsRow) : null,
    ...film.layers.map(rowKept),
    rest,
    drawn.keep("sound", [film.duration, score, music, heard.name, heard.peaks.length], soundRow),
    stretch ? drawn.keep("shade", stretch, () => el("i", { class: "shade", style: `left:calc(${HEAD}px + ${along(stretch.start)});width:${along(stretch.end - stretch.start)}` })) : null,
    ...plain,
  ].filter(Boolean)));
  fill(tracks, [inner]);
  Object.assign(tracks, { scrollLeft, scrollTop });
  showPull(pull);
  drawSeen();
  drawNow();
}

tracks.addEventListener("pointerdown", (event) => {
  if (event.target.classList.contains("lane") && !event.target.closest(".ruler") && !isPoster()) {
    dropKeyChoice();
    if (!event.shiftKey) pick([]);
    scrub(event);
  }
});
tracks.addEventListener("wheel", (event) => {
  if (!(event.ctrlKey || event.metaKey) || !desk.film || isPoster()) return;
  event.preventDefault();
  zoomSoon((turned?.next ?? perSecond) * Math.exp(-within(event.deltaY, -40, 40) * 0.01), event);
}, { passive: false });
/* However fast the wheel or the fingers go, the rows are drawn once a frame. */
let turned = null;
function zoomSoon(next, event) {
  if (!turned) {
    requestAnimationFrame(() => {
      const { next: asked, around } = turned;
      turned = null;
      zoomTo(asked, around);
    });
  }
  turned = { next: within(next, whole(), closest()), around: turned?.around ?? timeAt(event) };
}
/* A pinch comes as a wheel in Chrome and as a gesture in the app. */
let pinched = 0;
tracks.addEventListener("gesturestart", (event) => {
  event.preventDefault();
  pinched = perSecond;
});
tracks.addEventListener("gesturechange", (event) => {
  event.preventDefault();
  if (desk.film && !isPoster()) zoomSoon(pinched * event.scale, event);
});
new ResizeObserver(() => requestAnimationFrame(() => document.body.dataset.mode === "edit" && !desk.lifting && drawTracks())).observe(tracks);

let asked = false;
const soon = () => {
  if (asked) return;
  asked = true;
  requestAnimationFrame(() => {
    asked = false;
    if (desk.lifting) return;
    drawTracks();
    drawDockTop();
  });
};
onChange((what) => {
  if (what === "time") return drawNow();
  if (what !== "playing") return soon();
  look();
  if (desk.playing) follow();
  drawDockTop();
});
