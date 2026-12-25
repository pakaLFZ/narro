/* The page around the picture: the top row, the scenes, the notes, the list of videos, and the review of rendered versions. */
import { $, api, clock, el, icon, iconButton, id, keep, openMenu, openSheet, post, read, shutSheet, toast, within, word } from "./ui.js";
import { adopt, change, desk, enterFilm, isPoster, onChange, pending, pick, redo, short, undo } from "./film.js";
import { addHtml, addScreen, addText, addFiles, copy, drag, drawTools, duplicate, fit, hush, nudge, pause, paste, play, removePicked, seek, split, stageFor, toggleGuides, toggleSnap, trimTo, type, addKeys } from "./edit.js";
import { drawTracks, drawDockTop, dropKeyChoice, keyedOr, removeKey, rename, sortable } from "./tracks.js";
import { drawDesign, drawMusic, drawStrip, nameForm, newVideo, radio, showExport } from "./design.js";

const COLORS = {
  "#ff5a7a": "Pink",
  "#f5d90a": "Yellow",
  "#4ba3ff": "Blue",
};
const TOOLS = {
  pen: "Draw",
  box: "Box",
  arrow: "Arrow",
};
const SPEEDS = [0.25, 0.5, 1, 1.5, 2];
const RETRY_MS = 2000;
const STRIP_PICTURES = 24;
const video = $("video");
const ink = $("ink");

let slug = null;
let server = null;
let state = null;
let current = null;
let selected = null;
let draft = emptyDraft();
let tool = null;
let color = Object.keys(COLORS)[0];
let looping = false;
let listening = false;
let rendering = null;
let replyText = "";
let wanted = null;
let live = null;
let mode = "review";
let tab = "design";
let videos = [];
let exporting = false;

function emptyDraft() {
  return { frame: null, end: null, whole: false, text: "", drawing: [], v: null };
}

/* Actions are kept in the browser and shown at once; they travel to the server in order, behind the screen. */
const outboxKey = () => `narro.outbox.${slug}`;
let sending = false;

function applyTo(view, op) {
  const note = view.notes.find((each) => each.id === op.note);
  if (op.kind === "note" && !view.notes.some((each) => each.id === op.id)) {
    view.notes.push({ id: op.id, by: "person", v: op.v, frame: op.frame, end: op.end, text: op.text, drawing: op.drawing, layer: op.layer, status: "open", fixed_in: null, replies: [], sent: false });
  } else if (op.kind === "reply" && note && !note.replies.some((each) => each.id === op.id)) {
    note.replies.push({ id: op.id, by: "person", text: op.text });
    note.status = "open";
    note.sent = false;
  } else if (op.kind === "status" && note) {
    if (op.status === "open" && note.status !== "open") note.sent = false;
    note.status = op.status;
  } else if (op.kind === "delete") {
    view.notes = view.notes.filter((each) => each.id !== op.note);
  } else if (op.kind === "approve") {
    view.approved = op.v;
  } else if (op.kind === "send") {
    for (const each of view.notes) each.sent = true;
  }
}

function overlay() {
  state = structuredClone(server);
  for (const op of read(outboxKey(), [])) applyTo(state, op);
}

function act(op) {
  keep(outboxKey(), [...read(outboxKey(), []), op]);
  overlay();
  draw();
  flush();
}

async function flush() {
  if (sending) return;
  sending = true;
  const from = slug;
  const key = outboxKey();
  try {
    while (from === slug && read(key, []).length) {
      const op = read(key, [])[0];
      const answer = await fetch(api(`api/v/${from}/op`), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(op) });
      if (!answer.ok && answer.status !== 400) throw new Error(`status ${answer.status}`);
      if (answer.status === 400) toast((await answer.json()).error);
      if (from === slug) applyTo(server, op);
      keep(key, read(key, []).slice(1));
    }
  } catch {
    setTimeout(flush, RETRY_MS);
  } finally {
    sending = false;
  }
  if (from === slug && !read(key, []).length) load();
  else if (from !== slug) flush();
}

let loads = 0;
async function load() {
  const asked = slug;
  const turn = ++loads;
  try {
    const answer = await fetch(api(`api/v/${asked}`));
    if (!answer.ok) return toast("This video is not in the studio.");
    const fresh = await answer.json();
    if (asked !== slug || turn !== loads) return;
    const newestBefore = server?.versions.at(-1)?.v;
    server = fresh;
    overlay();
    adopt(fresh);
    if (newestBefore === undefined) setMode(fresh.film ? "edit" : "review", false);
    const newest = state.versions.at(-1);
    if (newest && (!current || (newest.v !== newestBefore && current.v === newestBefore && !busy() && mode === "review"))) showVersion(newest.v);
    else if (newest && newestBefore && newest.v !== newestBefore && !exporting) toast(`Version ${newest.v} is ready.`, { label: "Watch", pick: () => { setMode("review"); showVersion(newest.v); draw(); } });
    draw();
  } catch {
    /* the event stream reconnects and loads again */
  }
}

/* Version 0 is the film as it is being worked on, so a note can be about it before any render. */
const versionOf = (number) => (number === 0 && desk.film ? { v: 0, fps: desk.film.fps, frames: Math.round(desk.film.duration * desk.film.fps), summary: "" } : state.versions.find((each) => each.v === number) ?? state.versions.at(-1) ?? { v: number, fps: 30, frames: 1 });
const editing = () => mode === "edit" && Boolean(desk.film);
const busy = () => Boolean(draft.text.trim() || draft.drawing.length || replyText.trim());

/* Frames. A seek lands in the middle of a frame, so the frame shown is the frame named. */
const frameNow = () => (current ? Math.min(current.frames - 1, Math.floor((wanted ?? video.currentTime) * current.fps + 1e-3)) : 0);

function seekFrame(frame) {
  if (!current) return;
  const target = Math.max(0, Math.min(current.frames - 1, frame));
  const time = (target + 0.5) / current.fps;
  if (video.readyState === 0) wanted = time;
  else video.currentTime = time;
}

function step(frames) {
  video.pause();
  seekFrame(frameNow() + frames);
}

function showVersion(number, frame = null) {
  const version = state.versions.find((each) => each.v === number);
  if (!version) return;
  if (current?.v === number) {
    if (frame !== null) seekFrame(frame);
    return;
  }
  const seconds = frame !== null ? (frame + 0.5) / version.fps : wanted ?? video.currentTime;
  const playing = !video.paused && frame === null;
  holdPicture();
  current = version;
  wanted = Math.min(seconds, version.duration - 0.5 / version.fps);
  document.documentElement.style.setProperty("--ratio", version.width / version.height);
  const media = `media/${slug}/${number}`;
  video.src = api(`${media}/video.mp4`);
  drawPictures();
  video.playbackRate = video.defaultPlaybackRate;
  if (playing) video.play().catch(() => {});
}

/* The old version's picture stays up until the new one has its frame. */
function holdPicture() {
  const hold = $("hold");
  if (!current || video.readyState < 2) return;
  Object.assign(hold, { width: video.videoWidth, height: video.videoHeight });
  hold.getContext("2d").drawImage(video, 0, 0);
  hold.hidden = false;
}

/* As many pictures as fit unsquashed, each the nearest of the strip's to its place. */
function drawPictures() {
  if (!current) return $("strip-pictures").replaceChildren();
  const height = $("strip-pictures").clientHeight;
  const width = (height * current.width) / current.height;
  const count = Math.max(1, Math.min(STRIP_PICTURES, Math.ceil($("strip-pictures").clientWidth / width)));
  const picture = `url("${api(`media/${slug}/${current.v}/strip.jpg`)}")`;
  $("strip-pictures").replaceChildren(...Array.from({ length: count }, (_, index) => {
    const nearest = Math.min(STRIP_PICTURES - 1, Math.floor(((index + 0.5) / count) * STRIP_PICTURES));
    return el("i", { style: `background-image:${picture.replaceAll('"', "'")};background-size:${width * STRIP_PICTURES}px ${height}px;background-position-x:${-nearest * width}px;max-width:${width}px` });
  }));
}

function compare() {
  const index = state.versions.findIndex((each) => each.v === current.v);
  const other = current.v === state.versions.at(-1).v ? state.versions[index - 1] : state.versions.at(-1);
  if (!other) return;
  showVersion(other.v);
  draw();
}

function togglePlay() {
  if (video.paused) video.play().catch(() => {});
  else video.pause();
}

/* The note being written belongs to the frame on screen when it was begun. */
function begin() {
  if (draft.whole || draft.frame !== null) return;
  if (editing()) {
    pause();
    Object.assign(draft, { frame: Math.round(desk.now * desk.film.fps), v: 0, layer: desk.picked[0] ?? null });
    return drawComposer();
  }
  video.pause();
  draft.frame = frameNow();
  draft.v = current.v;
  drawComposer();
  drawTime();
}

function markRange(edge) {
  if (editing()) {
    const now = Math.round(desk.now * desk.film.fps);
    draft.end = now > draft.frame ? now : null;
    return drawComposer();
  }
  const frame = frameNow();
  if (edge === "start" || draft.frame === null || draft.whole) {
    const end = edge === "start" && draft.v === current.v && draft.end > frame ? draft.end : null;
    Object.assign(draft, { whole: false, frame, end, v: current.v });
  } else {
    draft.end = frame > draft.frame ? frame : null;
  }
  drawComposer();
  drawTime();
}

function saveNote() {
  const text = draft.text.trim();
  if (!text) return $("write").focus();
  const op = { kind: "note", id: id(), v: draft.v ?? (editing() ? 0 : current.v), layer: draft.layer ?? null, frame: draft.whole ? null : draft.frame, end: draft.end, text, drawing: draft.whole ? [] : draft.drawing };
  draft = emptyDraft();
  tool = null;
  selected = op.id;
  act(op);
  $("notes").querySelector(".on")?.scrollIntoView({ block: "nearest" });
}

function clearDraft() {
  draft = { ...emptyDraft(), text: draft.text };
  tool = null;
  draw();
}

function open(note) {
  selected = note.id;
  if (note.v === 0 && note.frame !== null && desk.film) {
    setMode("edit");
    seek(note.frame / desk.film.fps);
    if (note.layer) pick([note.layer]);
  } else if (note.frame !== null && note.v) {
    setMode("review");
    video.pause();
    showVersion(note.v, note.frame);
  }
  draw();
  $("notes").querySelector(".on")?.scrollIntoView({ block: "nearest" });
}

/* Drawing on the frame */
function paint() {
  const width = Math.round(ink.clientWidth * devicePixelRatio);
  const height = Math.round(ink.clientHeight * devicePixelRatio);
  if (ink.width !== width || ink.height !== height) Object.assign(ink, { width, height });
  const pen = ink.getContext("2d");
  pen.clearRect(0, 0, width, height);
  if (!current) return;
  let shapes = [];
  const frame = frameNow();
  if (draft.drawing.length) {
    if (draft.v === current.v && frame >= draft.frame && frame <= (draft.end ?? draft.frame)) shapes = draft.drawing;
  } else {
    const note = state?.notes.find((each) => each.id === selected);
    if (note && note.v === current.v && note.frame !== null && frame >= note.frame && frame <= (note.end ?? note.frame)) shapes = note.drawing;
  }
  pen.lineWidth = Math.max(3 * devicePixelRatio, width / 320);
  pen.lineCap = pen.lineJoin = "round";
  for (const shape of shapes) {
    const points = shape.points.map(([x, y]) => [x * width, y * height]);
    const [ax, ay] = points[0];
    const [bx, by] = points.at(-1);
    pen.strokeStyle = pen.fillStyle = shape.color;
    pen.beginPath();
    if (shape.type === "box") {
      pen.strokeRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
    } else if (shape.type === "arrow") {
      const angle = Math.atan2(by - ay, bx - ax);
      const head = pen.lineWidth * 5;
      pen.moveTo(ax, ay);
      pen.lineTo(bx, by);
      pen.stroke();
      pen.beginPath();
      pen.moveTo(bx, by);
      pen.lineTo(bx - head * Math.cos(angle - 0.5), by - head * Math.sin(angle - 0.5));
      pen.lineTo(bx - head * Math.cos(angle + 0.5), by - head * Math.sin(angle + 0.5));
      pen.fill();
    } else {
      pen.moveTo(ax, ay);
      for (const [x, y] of points.slice(1)) pen.lineTo(x, y);
      pen.stroke();
    }
  }
}

let stroke = null;
const place = (event) => {
  const box = ink.getBoundingClientRect();
  return [within((event.clientX - box.left) / box.width, 0, 1), within((event.clientY - box.top) / box.height, 0, 1)];
};
ink.addEventListener("pointerdown", (event) => {
  if (!tool || !current || event.button) return;
  event.preventDefault();
  if (draft.whole || (draft.frame !== null && !draft.drawing.length)) Object.assign(draft, { whole: false, frame: null, end: null });
  begin();
  if (draft.v !== current.v || frameNow() < draft.frame || frameNow() > (draft.end ?? draft.frame)) showVersion(draft.v, draft.frame);
  ink.setPointerCapture(event.pointerId);
  stroke = { type: tool, color, points: [place(event), place(event)] };
  draft.drawing.push(stroke);
  paint();
});
ink.addEventListener("pointermove", (event) => {
  if (!stroke) return;
  if (stroke.type !== "pen") stroke.points[1] = place(event);
  else if (stroke.points.length < 4000) stroke.points.push(place(event));
  paint();
});
const endStroke = () => {
  if (!stroke) return;
  const [first] = stroke.points;
  if (!stroke.points.some(([x, y]) => Math.hypot(x - first[0], y - first[1]) > 0.004)) draft.drawing.pop();
  stroke = null;
  drawTransport();
  paint();
  $("write")?.focus({ preventScroll: true });
};
ink.addEventListener("pointerup", endStroke);
ink.addEventListener("pointercancel", endStroke);
ink.addEventListener("click", () => !tool && current && togglePlay());

function choose(name) {
  tool = tool === name ? null : name;
  if (tool) video.pause();
  drawTransport();
}

/* The screen */
const stored = (name, fallback) => read(`narro.${name}`, fallback);
/* Under 900 px, as in folio, the panel lies over the picture and starts shut; each size of window remembers its own panes. */
const narrow = matchMedia("(width < 900px)");
const paneKey = (name) => (narrow.matches ? `${name}-narrow` : name);
const paneOpen = (name) => stored(paneKey(name), !(narrow.matches && name === "panel"));
function setPane(name, open) {
  keep(`narro.${paneKey(name)}`, open);
  placePanes();
}
function placePanes() {
  for (const name of ["rail", "panel"]) document.body.classList.toggle(`no-${name}`, !paneOpen(name));
  drawTop();
  fit();
}
narrow.addEventListener("change", placePanes);

/* A pane's inner edge is its grip; double-click puts the width back. */
const WIDTHS = { rail: { low: 140, high: 400, first: 196 }, panel: { low: 280, high: 560, first: 328 } };
function setWidth(side, width) {
  const { low, high } = WIDTHS[side];
  const next = Math.round(within(width, low, Math.min(high, innerWidth * 0.4)));
  keep(`narro.${side}-w`, next);
  document.documentElement.style.setProperty(`--${side}-w`, `${next}px`);
}
for (const grip of document.querySelectorAll(".resizer")) {
  const { side } = grip.dataset;
  setWidth(side, stored(`${side}-w`, WIDTHS[side].first));
  grip.addEventListener("dblclick", () => setWidth(side, WIDTHS[side].first));
  grip.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    const from = stored(`${side}-w`, WIDTHS[side].first);
    document.body.classList.add("resizing");
    drag(event, { move: (dx) => setWidth(side, from + (side === "rail" ? dx : -dx)), end: () => document.body.classList.remove("resizing"), still: () => document.body.classList.remove("resizing") });
  });
}

async function loadVideos() {
  videos = await fetch(api("api/videos")).then((answer) => answer.json()).catch(() => videos);
  if (!slug) drawHome();
}

/* ---- the rail: a numbered sheet for each scene of a video, or page of a poster, drawn small by the same code as the frame */
const drawnSheets = [];
const RAIL_TALL = 150;
function sheetOf(film, moment, index, wide) {
  const seen = film.layers.filter((layer) => layer.type !== "audio" && !layer.hidden && layer.start <= moment && layer.end > moment);
  const small = structuredClone({ ...film, layers: seen });
  for (const layer of small.layers) {
    delete layer.motion;
    if (layer.src) layer.src = api(`stage/${slug}/${layer.src}`);
    if (layer.style?.font?.startsWith("media/")) delete layer.style.font;
  }
  const kept = (drawnSheets[index] ??= { node: el("i", { class: "mini" }), drawn: window.Stage.create() });
  const mark = JSON.stringify([small, moment]);
  if (kept.mark !== mark) {
    kept.mark = mark;
    kept.drawn.mount(kept.node, small);
    kept.drawn.paint(moment);
    kept.drawn.follow(false);
  }
  kept.node.style.transform = `scale(${wide / film.width})`;
  return kept.node;
}

function scenesNow() {
  const facts = mode === "review" || !desk.film ? current : { ...desk.film, scenes: desk.film.scenes.length ? desk.film.scenes : [{ name: "Scene 1", start: 0 }] };
  if (!facts) return null;
  const scenes = facts.scenes.map((scene, index) => ({ ...scene, until: facts.scenes[index + 1]?.start ?? facts.duration }));
  return { facts, scenes };
}
const railMoment = () => (mode === "review" ? video.currentTime : desk.now);

function drawRail() {
  const found = scenesNow();
  if (!found || document.body.classList.contains("at-home")) return $("sheets").replaceChildren();
  if (desk.lifting) return;
  const { facts, scenes } = found;
  const shape = facts.width / facts.height;
  const wide = Math.round(Math.min($("rail").clientWidth - 40, RAIL_TALL * Math.max(1, shape), RAIL_TALL * shape));
  const film = mode === "review" ? null : desk.film;
  const cards = scenes.map((scene, index) => {
    const moment = isPoster() ? index + 0.5 : Math.min(scene.start + 1.2, scene.start + (scene.until - scene.start) * 0.6);
    const picture = film ? sheetOf(film, moment, index, wide) : null;
    const strip = film ? "" : `;background-image:url('${api(`media/${slug}/${current.v}/strip.jpg`)}');background-size:${wide * STRIP_PICTURES}px 100%;background-position-x:${(-Math.min(STRIP_PICTURES - 1, Math.floor((moment / facts.duration) * STRIP_PICTURES)) * wide)}px`;
    return el("button", { type: "button", class: "slide", "data-start": scene.start, "aria-label": scene.name, onpointerdown: (event) => {
      if (event.button || !film) return;
      event.preventDefault();
      const rows = [...$("sheets").querySelectorAll(".slide[data-start]")];
      sortable(event, rows[index], rows, rows[0].offsetHeight, (from, to) => (from === to ? drawRail() : reorder(from, to)), () => goTo(scene));
    }, onclick: (event) => (!film || !event.detail) && goTo(scene), oncontextmenu: (event) => {
      event.preventDefault();
      if (film) openMenu(event.currentTarget, sceneMenu(scene, index));
    } }, el("span", { class: "sheet", style: `--shape:${shape};--wide:${wide}px${strip}` }, picture, el("span", { class: "n" }, String(index + 1))));
  });
  const more = film && isPoster() ? el("button", { type: "button", class: "slide more-sheet", "aria-label": "Add a page", onclick: () => insertPage(facts.duration, []) }, icon("plus", 16)) : "";
  $("sheets").replaceChildren(...cards, more);
  markScene();
}
function goTo(scene) {
  if (mode === "review") {
    video.pause();
    return seekFrame(Math.round(scene.start * current.fps));
  }
  pause();
  if (isPoster()) pick([]);
  seek(scene.start);
  drawRail();
}
let sceneShown = null;
function markScene() {
  const moment = railMoment() + 0.01;
  let now = null;
  for (const card of $("sheets").querySelectorAll("[data-start]")) if (Number(card.dataset.start) <= moment) now = card;
  for (const card of $("sheets").children) card.toggleAttribute("aria-current", false);
  now?.setAttribute("aria-current", "page");
  if (now !== null && now?.dataset.start !== sceneShown) {
    sceneShown = now.dataset.start;
    now.scrollIntoView({ block: "nearest" });
  }
}

/* Scenes change places with everything that lives inside them; what runs across several stays where it is. */
function reorder(from, to) {
  const { scenes, duration } = desk.film;
  const parts = scenes.map((scene, index) => ({ scene, start: scene.start, until: scenes[index + 1]?.start ?? duration }));
  const next = [...parts];
  next.splice(to, 0, next.splice(from, 1)[0]);
  const edits = [];
  const marks = [];
  let at = parts[0].start;
  for (const part of next) {
    const shift = at - part.start;
    marks.push({ name: isPoster() ? `Page ${marks.length + 1}` : part.scene.name, start: short(at) });
    if (shift) for (const layer of desk.film.layers) if (layer.start >= part.start - 0.01 && layer.end <= part.until + 0.01) edits.push({ do: "layer", id: layer.id, set: { start: short(layer.start + shift), end: short(layer.end + shift) } });
    at += part.until - part.start;
  }
  change([...edits, { do: "film", set: { scenes: marks } }]);
  seek(marks[to].start);
  drawRail();
}
function sceneMenu(scene, index) {
  if (!isPoster()) {
    return [
      { label: "Rename", pick: () => rename(scene.name, (name) => change([{ do: "film", set: { scenes: desk.film.scenes.map((each) => (each.start === scene.start ? { ...each, name } : each)) } }])) },
      { label: "Remove the scene mark", pick: () => change([{ do: "film", set: { scenes: desk.film.scenes.filter((each) => each.start !== scene.start) } }]) },
    ];
  }
  const mine = desk.film.layers.filter((layer) => layer.start === index && layer.end === index + 1);
  const rows = [{ label: "Duplicate", pick: () => insertPage(index + 1, mine) }];
  if (desk.film.duration > 1) rows.push({ label: "Delete", pick: () => {
    change([...mine.map((layer) => ({ do: "remove", id: layer.id })), ...shifted(index + 1, -1), { do: "film", set: { duration: desk.film.duration - 1, scenes: [] } }]);
    seek(Math.min(index, desk.film.duration - 1));
  } });
  return rows;
}
/* What starts from this page on moves along; what runs across it grows or shrinks with the poster. */
function shifted(from, by) {
  const across = by > 0 ? from : from - 1;
  const edits = [];
  for (const layer of desk.film.layers) {
    if (layer.start >= from) edits.push({ do: "layer", id: layer.id, set: { start: layer.start + by, end: layer.end + by } });
    else if (layer.end > across && !(by < 0 && layer.start === across && layer.end === from)) edits.push({ do: "layer", id: layer.id, set: { end: layer.end + by } });
  }
  return edits;
}
function insertPage(page, layers) {
  if (desk.film.duration >= 30) return toast("A poster has at most 30 pages.");
  const edits = [...shifted(page, 1), { do: "film", set: { duration: desk.film.duration + 1, scenes: [] } }];
  const taken = new Set(desk.film.layers.map((layer) => layer.id));
  for (const layer of layers.toReversed()) {
    let name = layer.id;
    for (let number = 2; taken.has(name); number += 1) name = `${layer.id.replace(/-\d+$/, "")}-${number}`;
    taken.add(name);
    edits.push({ do: "add", at: 0, layer: { ...structuredClone(layer), id: name, start: page, end: page + 1 } });
  }
  change(edits);
  seek(page);
}

/* ---- home: folders, then videos and posters, as folio lists its decks */
let query = "";
let sort = stored("sort", "edited");
const folderNow = () => new URLSearchParams(location.search).get("folder");
function goFolder(name) {
  query = "";
  history.pushState(null, "", api(name ? `?folder=${encodeURIComponent(name)}` : ""));
  drawHome();
}
const changedAt = (when) => (when ? new Date(when).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" }) : "");
const askLibrary = async (body) => {
  await post("api/library", body);
  await Promise.all([loadLibrary(), loadVideos()]);
};

function folderRow(name) {
  const inside = videos.filter((each) => each.folder === name);
  const newest = inside.reduce((latest, each) => (each.changed > latest ? each.changed : latest), "");
  return el("div", { class: "deck", role: "link", tabindex: 0, "aria-label": `Open folder ${name}`, onclick: (event) => !event.target.closest(".icon") && goFolder(name), onkeydown: (event) => event.key === "Enter" && event.target === event.currentTarget && goFolder(name) },
    el("span", { class: "name folder" }, icon("folder", 16), el("span", {}, name)),
    el("span", { class: "acts" }, iconButton("more", `Options for ${name}`, (event) => {
      const button = event.currentTarget;
      openMenu(button, [
        { label: "Rename", pick: () => nameForm(button, "Name", "Research", name, "Rename", (to) => askLibrary({ do: "rename folder", name, to })) },
        { label: "Remove the folder", about: "What it holds goes back to the list", pick: () => askLibrary({ do: "drop folder", name }).catch((reason) => toast(reason.message)) },
      ]);
    }, { class: "icon small", "data-tip": undefined })),
    el("span", { class: "when" }, changedAt(newest)),
    el("span", { class: "long" }, `${inside.length} ${inside.length === 1 ? "video" : "videos"}`));
}

function moveCard(anchor, each) {
  const choose = (folder) => {
    shutSheet();
    work(each.slug, "move", { folder: folder || null });
  };
  openSheet(anchor, [el("div", { class: "radios", role: "group", "aria-label": `Move ${each.title}` }, radio("", each.folder ?? "", "No folder", "", choose), ...library.folders.map((name) => radio(name, each.folder ?? "", name, "", choose)))], "card-menu move");
}

function videoRow(each) {
  const poster = each.kind === "poster";
  const seconds = Math.round(each.film?.duration ?? each.duration);
  const pages = each.film?.duration ?? 1;
  const long = poster ? `${pages} ${pages > 1 ? "pages" : "page"}` : seconds ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` : "";
  return el("div", { class: "deck", role: "link", tabindex: 0, "aria-label": each.title, onclick: (event) => !event.target.closest(".icon") && go(each.slug), onkeydown: (event) => event.key === "Enter" && event.target === event.currentTarget && go(each.slug) },
    el("span", { class: "name" }, icon(poster ? "poster" : "film", 16), el("span", {}, each.title)),
    el("span", { class: "acts" },
      iconButton("more", `Options for ${each.title}`, (event) => {
        const button = event.currentTarget;
        openMenu(button, [
          { label: "Rename", pick: () => nameForm(button, "Name", "Title", each.title, "Rename", (title) => work(each.slug, "rename", { title })) },
          { label: "Duplicate", pick: () => work(each.slug, "duplicate", {}) },
          ...(each.film ? [{ label: "Keep as a template", pick: () => nameForm(button, "Name of the template", "Title", each.title, "Keep", (label) => work(each.slug, "template", { label })) }] : []),
          { label: "Move to the bin", pick: () => work(each.slug, "discard", {}) },
        ]);
      }, { class: "icon small", "data-tip": undefined }),
      iconButton("folder-input", `Move ${each.title} to a folder`, (event) => moveCard(event.currentTarget, each), { class: "icon small", "data-tip": "Move to folder" })),
    el("span", { class: "when" }, changedAt(each.changed)),
    el("span", { class: "long" }, long));
}

function drawHome() {
  const folder = folderNow();
  const field = el("input", { class: "field", type: "search", value: query, placeholder: "Search by title", "aria-label": "Search videos", oninput: () => { query = field.value; rows(); } });
  const list = el("div", { class: "list" });
  const rows = () => {
    const asked = query.trim().toLowerCase();
    const shown = videos.filter((each) => each.title.toLowerCase().includes(asked) && (folder ? each.folder === folder : asked || !each.folder));
    if (sort === "name") shown.sort((a, b) => a.title.localeCompare(b.title, undefined, { sensitivity: "base", numeric: true }));
    const names = folder ? [] : library.folders.filter((name) => name.toLowerCase().includes(asked));
    const none = asked ? `Nothing matches ${query.trim()}.` : folder ? "This folder is empty." : "No videos yet. New makes one.";
    list.replaceChildren(el("div", { class: "heads" }, el("span", {}, "Name"), el("span"), el("span", {}, "Date modified"), el("span", {}, "Length")), ...names.map(folderRow), ...shown.map(videoRow), names.length || shown.length ? "" : el("div", { class: "none" }, none));
  };
  const sorts = el("div", { class: "choices", role: "group", "aria-label": "Sort" }, ...Object.entries({ edited: "Edited", name: "Name" }).map(([value, label]) => el("button", { type: "button", "aria-pressed": value === sort, onclick: () => { sort = value; keep("narro.sort", value); drawHome(); } }, label)));
  rows();
  const typed = document.activeElement?.closest?.("#home") && document.activeElement.type === "search";
  $("home").replaceChildren(el("div", { class: "home" },
    el("header", {}, el("h1", {}, "narro"), el("span", {},
      word("New", (event) => desk.choices && newVideo(event.currentTarget, library.templates, folder, go), { kind: "outline", icon: "plus" }),
      word("New folder", (event) => nameForm(event.currentTarget, "Name", "Research", "", "Create", (name) => askLibrary({ do: "add folder", name })), { kind: "outline", icon: "folder-plus" }),
      themeButton())),
    el("nav", { class: "where", "aria-label": "Location" }, iconButton("up", "Up", () => goFolder(null), { class: "icon small", disabled: !folder, "data-tip": undefined }), el("button", { type: "button", class: folder ? "" : "now", onclick: () => goFolder(null) }, "All videos"), folder ? icon("forward", 14) : "", folder ? el("span", { class: "now" }, folder) : ""),
    el("div", { class: "finder" }, el("label", {}, icon("search", 14), field), sorts), list));
  if (typed) field.focus();
}

/* What Claude keeps about the person's taste, theirs to read, add to and strike out. */
let library = { templates: [], taste: [], folders: [] };
let avoiding = false;
async function loadLibrary() {
  library = await fetch(api("api/library")).then((answer) => answer.json()).catch(() => library);
  drawTaste();
  if (!slug) drawHome();
}
async function keepTaste(body) {
  try {
    await post("api/library", body);
  } catch (reason) {
    toast(reason.message);
  }
  loadLibrary();
}
function drawTaste() {
  const open = stored("taste", true);
  const typed = $("taste").querySelector("input")?.value ?? "";
  const field = el("input", { class: "field", value: typed, placeholder: avoiding ? "Never do this" : "What you like", "aria-label": "What Claude should remember", maxlength: 300 });
  const rows = library.taste.map((entry) => el("div", { class: "entry" }, icon(entry.avoid ? "x" : "check", 13), el("span", {}, entry.says, entry.said ? el("small", {}, `You said: ${entry.said}`) : null), iconButton("trash", "Forget this", () => keepTaste({ do: "drop", id: entry.id }), { "data-tip": undefined })));
  $("taste").replaceChildren(
    el("button", { type: "button", class: "fold", "aria-expanded": open, onclick: () => { keep("narro.taste", !open); drawTaste(); } }, icon("down", 13), el("span", {}, "Your taste"), library.taste.length ? el("i", { class: "num" }, String(library.taste.length)) : null),
    ...(open ? [...rows, el("form", { onsubmit: (event) => {
      event.preventDefault();
      if (!field.value.trim()) return;
      const says = field.value;
      field.value = "";
      keepTaste({ do: "add", says, avoid: avoiding });
    } }, iconButton(avoiding ? "x" : "check", avoiding ? "Something to avoid" : "Something you like", () => { avoiding = !avoiding; drawTaste(); }, { "data-tip": undefined }), field)] : []));
}

async function work(target, verb, body) {
  try {
    const made = await post(`api/v/${target}/${verb}`, body);
    if (verb === "duplicate") go(made.slug);
    if (verb === "template") toast("Kept. New offers it as a start.");
    if (verb === "discard") {
      toast("Moved to the studio's bin.");
      if (target === slug) go("");
    }
  } catch (reason) {
    toast(reason.message);
  }
  loadVideos();
}

function setMode(next, drawn = true) {
  if (next === "edit" && !desk.film) next = "review";
  if (next === "review" && desk.film && !state?.versions.length) next = "edit";
  mode = next;
  document.body.dataset.mode = mode;
  $("edit").hidden = mode !== "edit";
  $("watch").hidden = mode !== "review";
  if (mode === "edit") {
    video.pause();
    stageFor(slug);
    drawTracks();
    drawDockTop();
    requestAnimationFrame(fit);
  } else {
    pause();
    drawPictures();
  }
  setTab(mode === "edit" ? tab : "notes", false);
  if (drawn) draw();
}

function setTab(next, kept = true) {
  if (next === "music" && isPoster()) next = "design";
  if (kept) tab = next;
  $("design").hidden = next !== "design";
  $("music").hidden = next !== "music";
  $("notes").hidden = $("composer").hidden = next !== "notes";
  $("taste").hidden = next !== "notes" || mode !== "edit";
  drawStrip();
  drawPanelHead(next);
  if (next === "design") drawDesign();
  if (next === "music") drawMusic();
}
document.addEventListener("tab", (event) => {
  setPane("panel", true);
  setTab(event.detail);
});

function askClaude() {
  setPane("panel", true);
  setTab("notes");
  drawComposer();
  $("write").focus();
}

const MODES = {
  edit: { label: "Edit", icon: "ruler", about: "Change the film, by hand or with Claude" },
  review: { label: "Review", icon: "message", about: "Watch a rendered version and leave notes on it" },
};
const TABS = { design: "Design", music: "Music", notes: "Claude" };
const waiting = () => state?.notes.filter((note) => note.status === "fixed" || (note.by === "agent" && note.status === "open")).length ?? 0;
function drawPanelHead(shown = mode === "edit" ? tab : "notes") {
  const names = mode !== "edit" ? ["notes"] : isPoster() ? ["design", "notes"] : ["design", "music", "notes"];
  $("tabs").replaceChildren(...names.map((name) => el("button", { type: "button", "aria-pressed": name === shown, onclick: () => setTab(name) }, mode === "edit" ? TABS[name] : "Notes", name === "notes" && waiting() ? el("span", { class: "num" }, String(waiting())) : null)), el("span", { class: "presence" }, listening ? "Claude is here" : ""));
}

const stale = () => {
  const newest = state?.versions.at(-1);
  return Boolean(desk.film && !isPoster() && (!newest || newest.draft || newest.revision !== desk.revision));
};
async function startRender() {
  try {
    while (pending()) await new Promise((resolve) => setTimeout(resolve, 60));
    await post(`api/v/${slug}/render`, {});
    rendering = 0;
    drawTop();
  } catch (reason) {
    exporting = false;
    toast(reason.message);
  }
}
async function exportNow() {
  if (stale()) {
    exporting = true;
    return startRender();
  }
  exporting = false;
  try {
    while (pending()) await new Promise((resolve) => setTimeout(resolve, 60));
    toast("Exporting…");
    const made = await post(`api/v/${slug}/export`, { v: mode === "review" && current ? current.v : null });
    $("toast").hidden = true;
    showExport(made, $("export"));
  } catch (reason) {
    toast(reason.message);
  }
}

const THEMES = { light: { label: "Light", icon: "sun" }, dark: { label: "Dark", icon: "moon" }, system: { label: "System", icon: "monitor" } };
const darkNow = matchMedia("(prefers-color-scheme: dark)");
const theme = () => stored("look", "light");
function setTheme(next) {
  keep("narro.look", next);
  document.documentElement.dataset.theme = next === "dark" || (next === "system" && darkNow.matches) ? "dark" : "light";
  drawTop();
  if (!slug) drawHome();
  if (mode === "edit") drawTracks();
}
darkNow.addEventListener("change", () => setTheme(theme()));
const themeButton = () => iconButton(THEMES[theme()].icon, "Theme", (event) => openMenu(event.currentTarget, Object.entries(THEMES).map(([name, each]) => ({ label: each.label, on: name === theme(), pick: () => setTheme(name) }))));

/* The words an agent needs to find this place: the video, the moment and the scene. */
async function copyPlace() {
  const found = scenesNow();
  const moment = railMoment();
  const index = found.scenes.findLastIndex((scene) => scene.start <= moment + 0.01);
  const text = isPoster() ? `narro ${slug} page ${index + 1}` : `narro ${slug}${mode === "review" ? `@${current.v}` : ""} at ${moment.toFixed(2)} s (${found.scenes[index]?.name ?? ""})`;
  await navigator.clipboard.writeText(text).catch(() => {});
  toast(`Copied ${text}`);
}

/* ---- recording a window or the whole screen: the pointer is drawn afterwards, so it can glide and the view can follow it */
let recording = null;
let ticking;
async function chooseRecording(anchor) {
  let found;
  try {
    found = await fetch(api("api/record")).then((answer) => answer.json());
  } catch {
    return toast("The list of windows did not load. Try again.");
  }
  if (found.error) return toast(found.error);
  const row = (target, label, about) => ({ label, about, pick: () => startRecording(target) });
  openMenu(anchor, [
    ...found.windows.slice(0, 24).map((each) => row({ window: each.id }, each.title || each.app, each.title ? each.app : "")),
    ...found.displays.map((each, index) => row({ display: each.id }, found.displays.length > 1 ? `Screen ${index + 1}` : "The whole screen", `${each.width} × ${each.height}`)),
  ]);
}
async function startRecording(target) {
  try {
    await post(`api/v/${slug}/record`, { do: "start", target });
  } catch (reason) {
    return toast(reason.message);
  }
  recording = { slug, since: Date.now(), stopping: false };
  ticking = setInterval(drawTop, 1000);
  drawTop();
}
async function stopRecording() {
  if (!recording || recording.stopping) return;
  recording.stopping = true;
  drawTop();
  try {
    const made = await post(`api/v/${recording.slug}/record`, { do: "stop" });
    if (recording.slug === slug) addScreen(made, "Recording");
  } catch (reason) {
    toast(reason.message);
  }
  clearInterval(ticking);
  recording = null;
  drawTop();
}

/* ---- full screen: the picture alone, playing live with its sound. Space plays and pauses, the arrows step, Esc leaves. */
const shell = window.__TAURI_INTERNALS__;
const wholeScreen = (on) => (shell ? shell.invoke("plugin:window|set_fullscreen", { label: "main", value: on }) : on ? document.documentElement.requestFullscreen() : document.fullscreenElement && document.exitFullscreen());
const inCinema = () => document.body.classList.contains("cinema");
let resting;
function restPointer() {
  document.body.classList.remove("resting");
  clearTimeout(resting);
  resting = setTimeout(() => document.body.classList.add("resting"), 1500);
}
function cinema(on = !inCinema()) {
  if (on === inCinema() || !(editing() || (mode === "review" && current))) return;
  document.body.classList.toggle("cinema", on);
  if (on) {
    pick([]);
    restPointer();
  } else {
    clearTimeout(resting);
    document.body.classList.remove("resting");
  }
  Promise.resolve(wholeScreen(on)).catch(() => {});
  requestAnimationFrame(fit);
  if (mode === "review") {
    if (on) video.play().catch(() => {});
    else video.pause();
  } else if (on && !isPoster()) {
    if (!desk.playing) play();
  } else {
    pause();
  }
}
document.addEventListener("fullscreenchange", () => !document.fullscreenElement && cinema(false));
addEventListener("pointermove", () => inCinema() && restPointer());
for (const name of ["scene", "stage"]) $(name).addEventListener("click", (event) => {
  if (!inCinema()) return;
  event.stopPropagation();
  if (mode === "review") togglePlay();
  else if (isPoster()) seek(desk.now + 1);
  else play();
}, true);

/* What the row has no room for in a narrow window. */
function folded() {
  const rows = [{ label: "Copy video and moment", pick: copyPlace }];
  if (isPoster()) rows.push({ label: "Show full screen", pick: () => cinema() });
  if (desk.film && !isPoster() && stale() && rendering === null) rows.push({ label: "Render a version", pick: startRender });
  if (mode === "edit") rows.push({ label: "Add HTML", pick: addHtml }, { label: "Room the apps leave free", on: document.body.dataset.guides === "on", pick: toggleGuides }, { label: "Snap", on: desk.snapping, pick: toggleSnap });
  return rows;
}

function drawTop() {
  document.body.classList.toggle("at-home", !slug);
  $("home").hidden = Boolean(slug);
  if (!slug) {
    for (const name of ["left-tools", "tools", "right-tools"]) $(name).replaceChildren();
    $("strip").hidden = true;
    document.body.classList.remove("strip");
    return;
  }
  const versions = state?.versions ?? [];
  const approved = current && state.approved === current.v;
  const rail = paneOpen("rail");
  const panel = paneOpen("panel");
  const review = mode === "review";
  const both = desk.film && versions.length;
  $("left-tools").replaceChildren(
    iconButton("home", "All videos", () => go("")),
    iconButton("left", rail ? "Hide the scenes" : "Show the scenes", () => setPane("rail", !rail), { "aria-expanded": rail, "data-pane": "" }),
    iconButton(MODES[mode].icon, `Mode: ${MODES[mode].label}`, (event) => openMenu(event.currentTarget, Object.entries(MODES).map(([name, each]) => ({ label: each.label, about: each.about, on: name === mode, pick: () => setMode(name) }))), { disabled: !both }),
    narrow.matches ? "" : iconButton("copy", "Copy video and moment", copyPlace));
  if (review) {
    $("tools").replaceChildren(...(current ? [
      word(`Version ${current.v}`, (event) => openMenu(event.currentTarget, versions.toReversed().map((each) => ({ label: `Version ${each.v}`, about: each.summary, on: each.v === current.v, pick: () => { showVersion(each.v); draw(); } }))), { menu: true }),
      word(approved ? "Approved" : "Approve", () => act({ kind: "approve", v: approved ? null : current.v }), { icon: approved ? "check" : undefined }),
    ] : []));
  } else {
    drawTools();
  }
  $("right-tools").replaceChildren(
    rendering !== null ? el("span", { class: "chip rendering", style: `--done:${rendering}%` }, `Rendering ${rendering}%`) : "",
    recording ? el("button", { type: "button", class: "chip live", onclick: stopRecording }, recording.stopping ? "Finishing…" : `Stop recording ${clock(Math.floor((Date.now() - recording.since) / 1000), 1).slice(0, -3)}`) : "",
    desk.film && !isPoster() && !narrow.matches ? iconButton("film", "Render a version", startRender, { disabled: !stale() || rendering !== null }) : "",
    isPoster() && !narrow.matches ? iconButton("expand", "Show full screen (F)", () => cinema()) : "",
    iconButton("download", "Export", exportNow, { disabled: rendering !== null || !(desk.film || current), id: "export" }),
    iconButton("inbox", "Ask Claude", askClaude, { class: `icon ${waiting() ? "dot" : ""}` }),
    themeButton(),
    narrow.matches ? iconButton("more", "More", (event) => openMenu(event.currentTarget, folded()), { id: "more" }) : "",
    iconButton("right", panel ? "Hide the panel" : "Show the panel", () => setPane("panel", !panel), { "aria-expanded": panel, "data-pane": "" }));
}

function drawTransport() {
  const off = { disabled: !current };
  $("transport").replaceChildren(
    iconButton("back", "Back one frame (←)", () => step(-1), off),
    iconButton(video.paused ? "play" : "pause", video.paused ? "Play (Space)" : "Pause (Space)", togglePlay, off),
    iconButton("next", "Forward one frame (→)", () => step(1), off),
    iconButton("expand", "Play full screen (F)", () => cinema(), off),
    iconButton("loop", "Loop the note's range (L)", () => { looping = !looping; drawTransport(); }, { "aria-pressed": looping, ...off }),
    word(`${video.playbackRate}×`, (event) => openMenu(event.currentTarget, SPEEDS.map((speed) => ({ label: `${speed}×`, on: speed === video.playbackRate, pick: () => { video.defaultPlaybackRate = video.playbackRate = speed; drawTransport(); } }))), { kind: "quiet", disabled: !current }),
    iconButton(video.muted ? "mute" : "sound", video.muted ? "Sound on (M)" : "Sound off (M)", () => { video.muted = !video.muted; drawTransport(); }, off),
    state?.versions.length > 1 ? iconButton("swap", current.v === state.versions.at(-1).v ? "See the version before (C)" : "See the newest version (C)", compare) : "",
    el("div", { class: "time", id: "time" }),
    el("div", { class: "space" }),
    draft.drawing.length ? iconButton("undo", "Undo the last stroke", () => { draft.drawing.pop(); drawTransport(); paint(); }) : "",
    ...(tool ? Object.entries(COLORS).map(([value, name]) => el("button", { type: "button", class: "dot-colour", style: `--pen:${value}`, "aria-label": name, "aria-pressed": value === color, onclick: () => { color = value; drawTransport(); } }, el("i"))) : []),
    ...Object.entries(TOOLS).map(([name, label]) => iconButton(name, label, () => choose(name), { "aria-pressed": tool === name, ...off })),
  );
  ink.classList.toggle("drawing", Boolean(tool));
  drawTime();
}

function drawTime() {
  if (!current || mode !== "review") return;
  const frame = frameNow();
  markScene();
  $("time")?.replaceChildren(el("b", {}, clock(frame, current.fps)), ` / ${clock(current.frames, current.fps)}`);
  $("playhead").style.left = `${(frame / Math.max(1, current.frames - 1)) * 100}%`;
  const bar = $("timeline");
  bar.setAttribute("aria-valuemax", current.frames - 1);
  bar.setAttribute("aria-valuenow", frame);
  bar.setAttribute("aria-valuetext", clock(frame, current.fps));
  const ranged = draft.end !== null && draft.v === current.v;
  $("range").hidden = !ranged;
  if (ranged) {
    $("range").style.left = `${(draft.frame / current.frames) * 100}%`;
    $("range").style.width = `${((draft.end - draft.frame) / current.frames) * 100}%`;
  }
  const seconds = frame / current.fps;
  current.scenes.forEach((scene, index) => $("scenes").children[index]?.classList.toggle("now", seconds >= scene.start && seconds < scene.start + scene.duration));
  paint();
}

function drawTimeline() {
  if (!current) return;
  $("scenes").replaceChildren(...current.scenes.map((scene) => el("div", { class: "scene", style: `left:${(scene.start / current.duration) * 100}%;width:${(scene.duration / current.duration) * 100}%` }, scene.name)));
  const marks = state.notes.filter((note) => note.frame !== null && (note.v === current.v || (note.v && note.status !== "done")));
  $("marks").replaceChildren(...marks.map((note) => {
    const from = versionOf(note.v);
    const left = Math.min(1, note.frame / from.fps / current.duration);
    const width = note.end ? Math.min(1 - left, (note.end - note.frame) / from.fps / current.duration) : 0;
    return el("button", { type: "button", class: `mark ${note.status} ${note.id === selected ? "on" : ""}`, style: `left:${left * 100}%;width:calc(${width * 100}% + 24px)`, "aria-label": `Note: ${note.text}`, onpointerdown: (event) => event.stopPropagation(), onclick: () => open(note) });
  }));
}

function card(note) {
  const version = versionOf(note.v);
  const where = note.frame === null ? "Whole video" : clock(note.frame, version.fps) + (note.end ? ` – ${clock(note.end, version.fps)}` : "");
  const status = note.status === "fixed" ? (note.fixed_in && note.v ? `Fixed in version ${note.fixed_in}` : "Fixed") : note.status === "done" ? "Done" : note.sent ? "" : "Not sent";
  const stop = (action) => (event) => { event.stopPropagation(); action(); };
  const on = note.id === selected;
  const before = current?.v === note.v;
  const acts = [];
  if (on) {
    if (note.status === "fixed" && note.frame !== null && note.v) {
      acts.push(word(before ? "See the fix" : "See before", stop(() => {
        const target = before ? state.versions.find((each) => each.v === note.fixed_in) : version;
        showVersion(target.v, Math.round((note.frame / version.fps) * target.fps));
        draw();
      })));
    }
    if (note.status !== "done") acts.push(word("Done", stop(() => act({ kind: "status", note: note.id, status: "done" }))));
    else acts.push(word("Reopen", stop(() => act({ kind: "status", note: note.id, status: "open" }))));
    if (note.by === "person" && !note.replies.length) acts.push(word("Delete", stop(() => act({ kind: "delete", note: note.id })), { kind: "quiet" }));
  }
  const bubble = (by, text) => el("div", { class: `say ${by === "agent" ? "theirs" : "mine"}` }, text);
  return el("article", { class: `card ${note.status} ${on ? "on" : ""}`, tabindex: 0, onclick: () => !getSelection().toString() && open(note), onkeydown: (event) => event.key === "Enter" && event.target === event.currentTarget && open(note) },
    el("div", { class: "about" }, el("span", {}, where), note.layer ? el("span", {}, note.layer) : null, el("span", { class: "space" }), el("span", {}, status)),
    bubble(note.by, note.text),
    ...note.replies.map((reply) => bubble(reply.by, reply.text)),
    on ? replyBox(note) : null,
    acts.length ? el("div", { class: "acts" }, ...acts) : null);
}

/* One field with its verb inside it: Enter does it, Shift+Enter starts a line. */
function inputBar(field, verb, done) {
  field.addEventListener("keydown", (event) => {
    if (event.key === "Escape") field.blur();
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    done();
  });
  return el("div", { class: "input-bar" }, field, word(verb, done));
}

function replyBox(note) {
  const save = () => {
    const text = replyText.trim();
    if (!text) return;
    replyText = "";
    act({ kind: "reply", id: id(), note: note.id, text });
  };
  const field = el("textarea", { id: "reply", rows: 1, placeholder: "Message Claude", "aria-label": "Reply", oninput: (event) => (replyText = event.target.value) });
  field.value = replyText;
  return el("div", { onclick: (event) => event.stopPropagation() }, inputBar(field, "Reply", save));
}

function drawNotes() {
  const list = $("notes");
  const top = list.scrollTop;
  const typing = document.activeElement?.id === "reply" ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  const rank = { open: 0, fixed: 0, done: 1 };
  const time = (note) => (note.frame === null ? -1 : note.frame / versionOf(note.v).fps);
  const notes = [...(state?.notes ?? [])].sort((a, b) => rank[a.status] - rank[b.status] || time(a) - time(b));
  list.replaceChildren(
    editing() ? (notes.length ? "" : el("div", { class: "empty" }, "Ask for anything here. A note keeps the moment and the layer you are on.")) : current ? el("div", { class: "version" }, el("b", {}, `Version ${current.v}. `), current.summary) : el("div", { class: "empty" }, state ? "Not rendered yet." : ""),
    ...notes.map(card));
  list.scrollTop = top;
  if (typing) {
    $("reply")?.focus();
    $("reply")?.setSelectionRange(...typing);
  }
}

function drawComposer() {
  const holder = $("composer");
  if (!current && !editing()) return holder.replaceChildren();
  let field = $("write");
  if (!field) {
    field = el("textarea", { id: "write", rows: 1, placeholder: "What should change?", "aria-label": "What should change?", onfocus: begin, oninput: (event) => { draft.text = event.target.value; begin(); } });
    holder.replaceChildren(el("div", { id: "where" }), inputBar(field, "Add note", saveNote), el("div", { id: "sender" }));
  }
  if (field.value !== draft.text) field.value = draft.text;
  const { fps } = versionOf(draft.v ?? (editing() ? 0 : current.v));
  const pinned = draft.frame !== null && !draft.whole;
  const where = draft.whole ? "Whole video" : pinned ? clock(draft.frame, fps) + (draft.end ? ` – ${clock(draft.end, fps)}` : "") : null;
  $("where").hidden = !where;
  $("where").replaceChildren(...(where ? [
    el("span", { class: "chip" }, isPoster() && !draft.whole ? `Page ${Math.floor(desk.now) + 1}` : where),
    draft.layer ? el("span", { class: "chip" }, draft.layer) : "",
    pinned && !isPoster() ? word("Until here", () => markRange("end"), { kind: "quiet" }) : "",
    draft.whole ? "" : word("Whole video", () => { draft.whole = true; drawComposer(); field.focus(); }, { kind: "quiet" }),
    iconButton("x", draft.whole ? "Pin to a moment instead" : "Unpin from this moment", clearDraft, { "data-tip": undefined }),
  ] : []));
  const unsent = state.notes.some((note) => !note.sent);
  $("sender").replaceChildren(unsent ? word("Send to Claude", () => {
    act({ kind: "send" });
    toast(listening ? "Sent. Claude is reading your notes." : "Saved. Claude is not listening now, so ask in the chat to read them.");
  }, { kind: "solid" }) : "");
}

function draw() {
  drawTop();
  drawTransport();
  drawTimeline();
  drawNotes();
  drawComposer();
  drawTime();
  document.title = state?.title ?? "narro";
  drawRail();
  drawPanelHead($("design").hidden ? ($("music").hidden ? "notes" : "music") : "design");
}

/* Scrubbing: one seek at a time, always to the newest place asked for. */
let scrub = null;
function scrubTo(event) {
  const box = $("timeline").getBoundingClientRect();
  const frame = Math.round(Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * (current.frames - 1));
  if (video.seeking) scrub = frame;
  else seekFrame(frame);
}
$("timeline").addEventListener("pointerdown", (event) => {
  if (!current || event.button) return;
  $("timeline").setPointerCapture(event.pointerId);
  const wasPlaying = !video.paused;
  video.pause();
  scrubTo(event);
  const move = (next) => scrubTo(next);
  const end = () => {
    $("timeline").removeEventListener("pointermove", move);
    if (wasPlaying) video.play().catch(() => {});
  };
  $("timeline").addEventListener("pointermove", move);
  $("timeline").addEventListener("lostpointercapture", end, { once: true });
});

video.addEventListener("loadedmetadata", () => {
  if (wanted !== null) video.currentTime = wanted;
  wanted = null;
});
video.addEventListener("seeked", () => {
  $("hold").hidden = true;
  if (scrub !== null) {
    const frame = scrub;
    scrub = null;
    seekFrame(frame);
  }
  drawTime();
});
video.addEventListener("error", () => video.src && toast("The video did not load. Reload the page."));
video.addEventListener("play", () => { drawTransport(); tick(); });
video.addEventListener("pause", drawTransport);
video.addEventListener("ended", () => looping && video.play());
function tick() {
  if (video.paused) return;
  const note = state.notes.find((each) => each.id === selected && each.v === current.v && each.end);
  const range = draft.end && draft.v === current.v ? draft : note;
  if (looping && range && (frameNow() >= range.end || frameNow() < range.frame)) seekFrame(range.frame);
  drawTime();
  requestAnimationFrame(tick);
}
new ResizeObserver(paint).observe(ink);
new ResizeObserver(() => requestAnimationFrame(drawPictures)).observe($("strip-pictures"));

addEventListener("keydown", (event) => {
  document.documentElement.dataset.input = "keyboard";
  if (event.key === "Escape" && inCinema()) return cinema(false);
  if (event.key === "Escape") {
    $("menu").hidden = true;
    if (tool) choose(tool);
  }
  if ($("dialog").open || event.target.closest?.("textarea, input")) return;
  if (event.key.toLowerCase() === "f" && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault();
    return cinema();
  }
  if (editing()) return editKeys(event);
  if (event.metaKey || event.ctrlKey || event.altKey || !current) return;
  if (event.key === " " && event.target.closest?.("button")) return;
  const second = Math.round(current.fps);
  const keys = {
    " ": togglePlay,
    ArrowLeft: () => step(event.shiftKey ? -second : -1),
    ArrowRight: () => step(event.shiftKey ? second : 1),
    i: () => markRange("start"),
    o: () => markRange("end"),
    c: compare,
    l: () => { looping = !looping; drawTransport(); },
    m: () => { video.muted = !video.muted; drawTransport(); },
  };
  const key = keys[event.key.length === 1 ? event.key.toLowerCase() : event.key];
  if (!key) return;
  event.preventDefault();
  key();
});

function editKeys(event) {
  const pressed = event.key.length === 1 ? event.key.toLowerCase() : event.key;
  if (pressed === " " && event.target.closest?.("button")) event.target.blur();
  const [one] = desk.picked;
  const layer = desk.film.layers.find((each) => each.id === one);
  const second = desk.film.fps;
  const step = (frames) => {
    pause();
    seek(isPoster() ? desk.now + Math.sign(frames) : desk.now + frames / desk.film.fps);
  };
  const push = event.shiftKey ? 10 : 1;
  const command = event.metaKey || event.ctrlKey;
  const keys = command ? {
    z: () => (event.shiftKey ? redo() : undo()),
    d: duplicate,
    c: copy,
    x: () => { copy(); removePicked(); },
    a: () => pick(desk.film.layers.filter((each) => !each.locked && !each.hidden && (!isPoster() || each.start === Math.floor(desk.now))).map((each) => each.id)),
  } : {
    " ": play,
    ArrowLeft: () => (one ? nudge(-push, 0) : step(event.shiftKey ? -second : -1)),
    ArrowRight: () => (one ? nudge(push, 0) : step(event.shiftKey ? second : 1)),
    ArrowUp: () => one && nudge(0, -push),
    ArrowDown: () => one && nudge(0, push),
    ",": () => step(-1),
    ".": () => step(1),
    Home: () => seek(0),
    End: () => seek(desk.film.duration),
    Backspace: () => removeKey() || removePicked(),
    Delete: () => removeKey() || removePicked(),
    Escape: () => { dropKeyChoice(); pick([]); },
    Enter: () => layer?.type === "text" && type(one),
    t: addText,
    s: () => !isPoster() && split(),
    k: () => layer && layer.type !== "audio" && !isPoster() && addKeys(layer, keyedOr(layer)),
    l: () => { desk.looping = !desk.looping; drawDockTop(); },
    "[": () => !isPoster() && trimTo("start"),
    "]": () => !isPoster() && trimTo("end"),
  };
  if (!keys[pressed] || (command && pressed === "c" && getSelection().toString())) return;
  event.preventDefault();
  keys[pressed]();
}
addEventListener("paste", (event) => {
  if (!editing() || event.target.closest?.("textarea, input") || $("dialog").open) return;
  const files = [...event.clipboardData.files];
  if (files.length) addFiles(files);
  else paste();
});

function listen() {
  live = new EventSource(api("events"));
  live.onopen = () => {
    if (slug) flush();
    loadVideos();
    loadLibrary();
  };
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    if (event.type === "presence") {
      listening = event.listening;
      drawPanelHead($("design").hidden ? ($("music").hidden ? "notes" : "music") : "design");
    }
    if (event.type === "library") loadLibrary();
    if (event.type === "videos" || event.type === "changed") loadVideos();
    if (event.slug !== slug) return;
    if (event.type === "film" && !pending()) load();
    if (event.type === "render") {
      rendering = event.percent;
      drawTop();
    }
    if (event.type === "changed" && !read(outboxKey(), []).length) {
      load().then(() => {
        if (event.failure) {
          exporting = false;
          toast(event.failure);
        } else if (event.rendered && exporting) {
          exportNow();
        }
      });
    }
  };
}

function go(next) {
  history.pushState(null, "", api(next ? `v/${next}` : ""));
  enter();
}

async function enter() {
  slug = location.pathname.match(/\/v\/([a-z0-9-]+)$/)?.[1] ?? null;
  video.pause();
  video.removeAttribute("src");
  $("hold").hidden = true;
  server = state = current = selected = rendering = wanted = null;
  draft = emptyDraft();
  tool = null;
  replyText = "";
  pause();
  hush();
  enterFilm(slug);
  drawnSheets.length = 0;
  if (!slug) {
    document.title = "narro";
    drawTop();
    return loadVideos();
  }
  draw();
  if (slug) {
    await load();
    flush();
  }
}
addEventListener("popstate", enter);
let railTimer;
const railSoon = () => {
  clearTimeout(railTimer);
  railTimer = setTimeout(drawRail, 400);
};
onChange((what) => {
  if (what === "film" || what === "music") {
    drawTop();
    railSoon();
  }
  if (what === "picked" && editing()) {
    if (draft.v === 0 && !draft.text) draft.layer = desk.picked[0] ?? null;
    if (tab === "music" && desk.picked.length) setTab("design");
  }
});
onChange((what) => what === "time" && markScene());
onChange((what) => what === "cinema" && cinema());
onChange((what) => what?.record && (recording ? stopRecording() : chooseRecording(what.record)));
new ResizeObserver(() => requestAnimationFrame(drawRail)).observe($("rail"));
for (const name of ["rail", "panel"]) document.body.classList.toggle(`no-${name}`, !paneOpen(name));
if (window.__TAURI_INTERNALS__) document.documentElement.dataset.app = "mac";
document.documentElement.dataset.theme = theme() === "dark" || (theme() === "system" && darkNow.matches) ? "dark" : "light";
document.body.dataset.guides = "off";
document.body.dataset.mode = mode;
desk.choices = await fetch(api("api/choices")).then((answer) => answer.json());
listen();
enter();
