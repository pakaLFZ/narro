/* The timeline: a row for each layer, its keyframes, the scenes above and the sound below. A poster has its pages here instead. */
import { $, clock, el, icon, iconButton, openMenu, toast, within } from "./ui.js";
import { beats, change, desk, frameOf, gesture, isPoster, layerOf, onChange, pick, pickedLayers, redo, setMusic, short, tell, toFrame, undo, canRedo, canUndo } from "./film.js";
import { addKeys, drag, heard, pause, play, retimed, seek, split } from "./edit.js";

const HEAD = 160;
const PULL = 7;
const TAIL = 40;
export const TYPE_ICONS = { text: "text", shape: "box", image: "image", video: "film", audio: "wave", captions: "captions", html: "code" };
const tracks = $("tracks");
let zoom = 1;
let perSecond = 100;
export let chosenKey = null;

const measure = () => {
  perSecond = Math.max(4, ((tracks.clientWidth - HEAD - TAIL) / (desk.film?.duration ?? 10)) * zoom);
};

export function setZoom(next, around = desk.now) {
  const before = around * perSecond - tracks.scrollLeft;
  zoom = within(next, 1, 60);
  measure();
  drawTracks();
  tracks.scrollLeft = around * perSecond - before;
}

export function drawDockTop() {
  if (!desk.film) return $("dock-top").replaceChildren();
  const history = [iconButton("undo", "Undo (⌘Z)", undo, { disabled: !canUndo() }), iconButton("redo", "Redo (⇧⌘Z)", redo, { disabled: !canRedo() })];
  if (isPoster()) {
    $("dock-top").replaceChildren(...history, iconButton("magnet", "Snap", toggleSnap, { "aria-pressed": desk.snapping }));
    return;
  }
  const [one] = pickedLayers();
  $("dock-top").replaceChildren(
    iconButton(desk.playing ? "pause" : "play", desk.playing ? "Pause (Space)" : "Play (Space)", play),
    iconButton("loop", "Play again at the end (L)", () => { desk.looping = !desk.looping; drawDockTop(); }, { "aria-pressed": desk.looping }),
    el("div", { class: "time", id: "now" }),
    el("div", { class: "space" }),
    ...history,
    el("i", { class: "divider" }),
    iconButton("split", "Split at the playhead (S)", split),
    iconButton("key", "Keyframe here (K)", () => one && one.type !== "audio" && addKeys(one, keyedOr(one)), { disabled: !one || one.type === "audio" }),
    iconButton("record", desk.recording ? "Stop recording motion" : "Record motion: what you move becomes keyframes", () => { desk.recording = !desk.recording; document.body.classList.toggle("recording", desk.recording); drawDockTop(); }, { "aria-pressed": desk.recording }),
    iconButton("magnet", "Snap", toggleSnap, { "aria-pressed": desk.snapping }),
    el("i", { class: "divider" }),
    iconButton("minus", "Zoom out", () => setZoom(zoom / 1.5), { disabled: zoom <= 1 }),
    iconButton("plus", "Zoom in", () => setZoom(zoom * 1.5)),
  );
  drawNow();
}
export const keyedOr = (layer) => (layer.keys && Object.keys(layer.keys).length ? Object.keys(layer.keys) : ["x", "y", "scale"]);
function toggleSnap() {
  desk.snapping = !desk.snapping;
  drawDockTop();
}

export function drawNow() {
  if (!desk.film || isPoster()) return;
  const { fps, duration } = desk.film;
  $("now")?.replaceChildren(el("b", {}, clock(Math.round(desk.now * fps), fps)), ` / ${clock(frameOf(duration), fps)}`);
  const head = $("head");
  if (!head) return;
  head.style.transform = `translateX(${desk.now * perSecond}px)`;
  if (desk.playing) {
    const x = desk.now * perSecond - tracks.scrollLeft;
    const room = tracks.clientWidth - HEAD;
    if (x > room - 24 || x < 0) tracks.scrollLeft = desk.now * perSecond - 24;
  }
}

const targetsWithout = (ids) => {
  const found = [0, desk.film.duration, desk.now, ...beats()];
  for (const scene of desk.film.scenes) found.push(scene.start);
  for (const layer of desk.film.layers) if (!ids.includes(layer.id)) found.push(layer.start, layer.end);
  return found;
};
function pulled(places, targets, event) {
  if (!desk.snapping || event.metaKey) return 0;
  let best = 0;
  let nearest = PULL / perSecond;
  for (const at of places) {
    for (const target of targets) {
      if (Math.abs(target - at) < nearest) {
        nearest = Math.abs(target - at);
        best = target - at;
      }
    }
  }
  return best;
}

/* The row follows the pointer and its neighbours slide out of the way; the order changes when it is let go. */
export function sortable(event, row, rows, height, drop) {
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
    tell("picked");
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
  const work = gesture();
  drag(event, { move(dx, _dy, next) {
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
        at = within(at, first.from !== undefined ? Math.max(0, first.start - first.from) : 0, first.end - shortest);
        work.set([{ do: "layer", id: first.id, set: retimed(first, at, first.end) }]);
      } else {
        work.set([{ do: "layer", id: first.id, set: { end: short(within(at, first.start + shortest, 600)) } }]);
      }
    }
  }, end: () => work.done(), still: () => { work.cancel(); if (!event.shiftKey) pick([layer.id]); } });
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
  drag(event, { move(dx, _dy, next) {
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

function layerRow(layer) {
  const left = layer.start * perSecond;
  const wide = Math.max(4, (layer.end - layer.start) * perSecond);
  const on = desk.picked.includes(layer.id);
  const bar = el("div", { class: `bar ${layer.type} ${on ? "on" : ""} ${layer.hidden ? "off" : ""} ${layer.locked ? "locked" : ""}`, style: `left:${left}px;width:${wide}px`, onpointerdown: (event) => dragBar(event, layer, event.target.dataset.edge ?? "move") },
    el("i", { class: "grip start", "data-edge": "start" }),
    el("span", {}, layer.type === "text" ? layer.text.split("\n")[0] : layer.name),
    layer.in ? el("i", { class: "ramp in", style: `width:${Math.min(wide / 2, layer.in.seconds * perSecond)}px` }) : null,
    layer.out ? el("i", { class: "ramp out", style: `width:${Math.min(wide / 2, layer.out.seconds * perSecond)}px` }) : null,
    ...timesOf(layer).map((t) => el("button", { type: "button", class: `diamond ${chosenKey?.id === layer.id && chosenKey.t === t ? "on" : ""}`, style: `left:${t * perSecond}px`, "aria-label": `Keyframe at ${(layer.start + t).toFixed(2)} seconds`, onpointerdown: (event) => dragKey(event, layer, t) })),
    el("i", { class: "grip end", "data-edge": "end" }));
  return el("div", { class: "track", "data-id": layer.id }, layerHead(layer, rowsOf, ROW), el("div", { class: "lane" }, bar));
}

function ruler() {
  const { duration } = desk.film;
  const step = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((each) => each * perSecond >= 56) ?? 300;
  const marks = [];
  for (let at = 0; at <= duration + 1e-6; at += step) marks.push(el("span", { class: "tick", style: `left:${at * perSecond}px` }, step < 1 ? `${at.toFixed(step === 0.25 ? 2 : 1)}` : `${Math.floor(at / 60)}:${String(Math.round(at % 60)).padStart(2, "0")}`));
  const end = el("i", { class: "finish", style: `left:${duration * perSecond}px`, role: "slider", "aria-label": "Length of the video", "aria-valuenow": duration, onpointerdown: (event) => {
    event.stopPropagation();
    const work = gesture();
    const targets = targetsWithout([]).filter((at) => at !== duration);
    drag(event, { move(dx, _dy, next) {
      let at = duration + dx / perSecond;
      at += pulled([at], targets, next);
      work.set([{ do: "film", set: { duration: short(within(toFrame(at), 0.5, 600)) } }]);
    }, end: () => work.done(), still: () => work.cancel() });
  } });
  return el("div", { class: "track ruler", onpointerdown: scrub }, el("div", { class: "head" }), el("div", { class: "lane" }, ...marks, end));
}

function scrub(event) {
  if (event.button) return;
  event.preventDefault();
  const lane = tracks.querySelector(".ruler .lane");
  const at = (next) => (next.clientX - lane.getBoundingClientRect().left) / perSecond;
  pause();
  seek(at(event));
  drag(event, { move: (_dx, _dy, next) => seek(at(next)) });
}

function scenesRow() {
  const { scenes, duration } = desk.film;
  const write = (next) => change([{ do: "film", set: { scenes: next } }]);
  const chips = scenes.map((scene, index) => {
    const until = scenes[index + 1]?.start ?? duration;
    return el("button", { type: "button", class: "chapter", style: `left:${scene.start * perSecond}px;width:${Math.max(8, (until - scene.start) * perSecond - 2)}px`, onpointerdown: (event) => {
      event.stopPropagation();
      if (event.button) return;
      const chip = event.currentTarget;
      const work = gesture();
      const targets = [0, desk.now, ...beats(), ...desk.film.layers.flatMap((layer) => [layer.start, layer.end])];
      drag(event, { move(dx, _dy, next) {
        let at = scene.start + dx / perSecond;
        at = within(toFrame(at + pulled([at], targets, next)), index ? scenes[index - 1].start + 0.1 : 0, until - 0.1);
        work.set([{ do: "film", set: { scenes: scenes.map((each) => (each === scene ? { ...each, start: short(at) } : { ...each })) } }]);
      }, end: () => work.done(), still() {
        work.cancel();
        openMenu(chip, [
          { label: "Go to its start", icon: "play", pick: () => seek(scene.start) },
          { label: "Rename", icon: "pen", pick: () => rename(scene.name, (name) => write(scenes.map((each) => (each.start === scene.start ? { ...each, name } : each)))) },
          { label: "Remove the scene mark", icon: "trash", pick: () => write(scenes.filter((each) => each.start !== scene.start)) },
        ]);
      } });
    } }, scene.name);
  });
  const head = el("div", { class: "head" }, icon("film", 14), el("span", { class: "name" }, "Scenes"), el("button", { type: "button", class: "flag set", "aria-label": "Mark a scene at the playhead", onclick: () => {
    const start = short(toFrame(desk.now));
    if (!scenes.some((each) => each.start === start)) write([...scenes, { name: `Scene ${scenes.length + 1}`, start }].sort((a, b) => a.start - b.start));
  } }, icon("plus", 13)));
  return el("div", { class: "track scenes" }, head, el("div", { class: "lane" }, ...chips));
}

/* A name typed in place of a browser prompt. */
export function rename(name, then) {
  const field = el("input", { class: "field", value: name, "aria-label": "Name", maxlength: 80 });
  const dialog = $("dialog");
  dialog.className = "glass small";
  dialog.replaceChildren(el("form", { method: "dialog", onsubmit: () => field.value.trim() && then(field.value.trim()) }, field, el("div", { class: "row end" }, el("button", { type: "submit", class: "word solid" }, "Rename"))));
  dialog.showModal();
  field.select();
}

function soundRow() {
  const { score, film } = desk;
  const wide = film.duration * perSecond;
  const wave = el("canvas", { class: "wave", style: `width:${wide}px` });
  const pieces = [];
  if (score?.sections) {
    let at = 0;
    for (const section of score.sections) {
      const long = (section.beats * 60) / score.bpm;
      if (at < film.duration) pieces.push(el("span", { class: "section", style: `left:${at * perSecond}px;width:${Math.min(long, film.duration - at) * perSecond}px` }, section.chords.join(" ")));
      at += long;
    }
  }
  const hits = (desk.music?.hits ?? []).map((hit, index) => el("button", { type: "button", class: "hit", style: `left:${hit.at * perSecond}px`, "aria-label": `${hit.sound} at ${hit.at.toFixed(2)} seconds`, onpointerdown: (event) => {
    event.stopPropagation();
    if (event.button) return;
    const mark = event.currentTarget;
    let at = hit.at;
    const targets = targetsWithout([]);
    drag(event, { move(dx, _dy, next) {
      at = hit.at + dx / perSecond;
      at = within(at + pulled([at], targets, next), 0, film.duration);
      mark.style.left = `${at * perSecond}px`;
    }, end: () => setMusic({ ...desk.music, hits: desk.music.hits.map((each, place) => (place === index ? { ...each, at: short(at) } : each)) }),
    still: () => openMenu(mark, [{ label: `Remove the ${hit.sound}`, icon: "trash", pick: () => setMusic({ ...desk.music, hits: desk.music.hits.filter((_, place) => place !== index) }) }]) });
  } }, hit.sound));
  const head = el("div", { class: "head", onclick: () => document.dispatchEvent(new CustomEvent("tab", { detail: "music" })) }, icon("music", 14), el("span", { class: "name" }, desk.music ? desk.choices.styles.find((style) => style.name === desk.music.style)?.label ?? "Own track" : "Add music"));
  queueMicrotask(() => drawWave(wave));
  return el("div", { class: "track sound" }, head, el("div", { class: "lane" }, wave, ...pieces, ...hits));
}
function drawWave(canvas) {
  const { peaks, buffer } = heard;
  const wide = Math.min(4000, Math.round(canvas.clientWidth * devicePixelRatio));
  const high = Math.round(canvas.clientHeight * devicePixelRatio);
  if (!peaks.length || !buffer || !wide) return;
  Object.assign(canvas, { width: wide, height: high });
  const pen = canvas.getContext("2d");
  pen.fillStyle = getComputedStyle(canvas).color;
  const step = Math.max(2, Math.round(2 * devicePixelRatio));
  for (let x = 0; x < wide; x += step) {
    const at = (x / wide) * desk.film.duration;
    const tall = Math.max(1, (peaks[Math.floor((at / buffer.duration) * peaks.length)] ?? 0) * high);
    pen.fillRect(x, (high - tall) / 2, step / 2, tall);
  }
}

/* ---- a poster's pages */
function pages() {
  const count = desk.film.duration;
  const now = Math.floor(desk.now);
  const names = desk.film.scenes;
  const shift = (from, by) => desk.film.layers.filter((layer) => layer.start >= from).map((layer) => ({ do: "layer", id: layer.id, set: { start: layer.start + by, end: layer.end + by } }));
  const onPage = (page) => desk.film.layers.filter((layer) => layer.start === page && layer.end === page + 1);
  const insert = (page, layers) => {
    if (count >= 30) return toast("A poster has at most 30 pages.");
    const edits = [...shift(page, 1), { do: "film", set: { duration: count + 1, scenes: [] } }];
    const taken = new Set(desk.film.layers.map((layer) => layer.id));
    for (const layer of layers.toReversed()) {
      let id = layer.id;
      for (let number = 2; taken.has(id); number += 1) id = `${layer.id.replace(/-\d+$/, "")}-${number}`;
      taken.add(id);
      edits.push({ do: "add", at: 0, layer: { ...structuredClone(layer), id, start: page, end: page + 1 } });
    }
    change(edits);
    seek(page);
  };
  const swap = (page, other) => {
    const edits = [];
    for (const [from, to] of [[page, other], [other, page]]) for (const layer of onPage(from)) edits.push({ do: "layer", id: layer.id, set: { start: to, end: to + 1 } });
    change(edits);
    seek(other);
  };
  const remove = (page) => {
    const edits = onPage(page).map((layer) => ({ do: "remove", id: layer.id }));
    change([...edits, ...shift(page + 1, -1), { do: "film", set: { duration: count - 1, scenes: [] } }]);
    seek(Math.min(page, count - 2));
  };
  const cards = names.map((scene, page) => el("button", { type: "button", class: `page ${page === now ? "on" : ""}`, onclick: (event) => {
    if (page !== now) {
      pick([]);
      return seek(page);
    }
    openMenu(event.currentTarget, [
      { label: "Duplicate", icon: "copy", pick: () => insert(page + 1, onPage(page)) },
      ...(page ? [{ label: "Move earlier", icon: "back", pick: () => swap(page, page - 1) }] : []),
      ...(page < count - 1 ? [{ label: "Move later", icon: "next", pick: () => swap(page, page + 1) }] : []),
      ...(count > 1 ? [{ label: "Delete", icon: "trash", pick: () => remove(page) }] : []),
    ]);
  } }, scene.name, page === now ? icon("more", 14) : null));
  return el("div", { class: "pages" }, ...cards, el("button", { type: "button", class: "page", onclick: () => insert(count, []) }, icon("plus", 14), "Page"));
}

export function drawTracks() {
  if (!desk.film) return tracks.replaceChildren();
  document.body.classList.toggle("poster", isPoster());
  if (isPoster()) return tracks.replaceChildren(pages());
  measure();
  const { scrollLeft, scrollTop } = tracks;
  const wide = desk.film.duration * perSecond;
  const lines = beats().length && perSecond * (60 / desk.score.bpm) > 9 ? `--beat:${(60 / desk.score.bpm) * perSecond}px;` : "--beat:100000px;";
  tracks.replaceChildren(el("div", { class: "inner", style: `width:${HEAD + Math.max(wide + TAIL, tracks.clientWidth - HEAD)}px;--wide:${wide}px;${lines}` },
    ruler(),
    scenesRow(),
    ...desk.film.layers.map(layerRow),
    soundRow(),
    el("div", { id: "head", "aria-hidden": "true" })));
  Object.assign(tracks, { scrollLeft, scrollTop });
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
  if (!event.ctrlKey || !desk.film || isPoster()) return;
  event.preventDefault();
  setZoom(zoom * Math.exp(-event.deltaY * 0.01), (event.clientX - tracks.getBoundingClientRect().left - HEAD + tracks.scrollLeft) / perSecond);
}, { passive: false });
new ResizeObserver(() => document.body.dataset.mode === "edit" && drawTracks()).observe(tracks);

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
  if (what === "time") isPoster() ? pagesNow() : drawNow();
  else if (what === "playing") drawDockTop();
  else soon();
});
let pageShown = null;
function pagesNow() {
  if (pageShown === Math.floor(desk.now)) return;
  pageShown = Math.floor(desk.now);
  soon();
}
