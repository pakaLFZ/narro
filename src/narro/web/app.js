/* The page around the picture: the top row, the scenes, the notes, the list of videos, and the review of rendered versions. */
import { $, WINDOWS, api, clock, el, icon, iconButton, id, keep, openMenu, openSheet, post, read, row, shutSheet, toast, within, word } from "./ui.js";
import { adopt, change, desk, enterFilm, isPoster, onChange, pending, pick, redo, short, tell, undo } from "./film.js";
import { addScreen, boxesNow, addText, addFiles, copy, cutScene, drag, drawTools, duplicate, fit, hush, jump, mark, markHere, nudge, nudgeTime, pause, paste, play, removePicked, sceneCuts, seek, split, stageFor, takeOut, toggleGuides, toggleSnap, trimTo, type, addKeys, emptyStage, forgetPeaks } from "./edit.js";
import { drawTracks, drawDockTop, dropKeyChoice, focusOn, fitAll, keyedOr, removeKey, rename, sortable, zoomBy } from "./tracks.js";
import { forgetSheets, renewStills, sheetOf } from "./rail.js";
import { beside, closeBeside, drawHeads, follow, hear, showBeside } from "./beside.js";
import * as comments from "./comment.js";
import { loadMedia, mediaPage } from "./media.js";
import { drawDesign, drawMusic, drawStrip, nameForm, newVideo, radio, showExport } from "./design.js";

const SPEEDS = [0.25, 0.5, 1, 1.5, 2];
const RETRY_MS = 2000;
const LATE_MS = 20000;
const PATIENCE_MS = 5000;
const AWAY = "narro does not answer. Trying again…";
const REOPEN_MS = 60000;
const STRIP_PICTURES = 24;
const video = $("video");

let slug = null;
let server = null;
let state = null;
let current = null;
let selected = null;
let looping = false;
let silent = false;
let listening = false;
let rendering = null;
/* What is being typed in the panel: an answer to the open comment, and a new one on the whole video. */
const answer = { text: "", files: [] };
const fresh = { text: "", files: [] };
let range = null;
let wanted = null;
let live = null;
let mode = "review";
let tab = "design";
let videos = [];
let exporting = false;

/* Actions are kept in the browser and shown at once; they travel to the server in order, behind the screen. */
const outboxKey = () => `narro.outbox.${slug}`;
let sending = false;

function applyTo(view, op) {
  const note = view.notes.find((each) => each.id === op.note);
  if (op.kind === "note" && !view.notes.some((each) => each.id === op.id)) {
    view.notes.push({ id: op.id, by: "person", v: op.v, frame: op.frame, end: op.end, text: op.text, drawing: op.drawing, layer: op.layer, region: op.region, point: op.point, files: op.pictures, status: "open", fixed_in: null, replies: [], sent: false });
  } else if (op.kind === "reply" && note && !note.replies.some((each) => each.id === op.id)) {
    note.replies.push({ id: op.id, by: "person", text: op.text, files: op.pictures });
    note.status = "open";
    note.sent = false;
  } else if (op.kind === "status" && note) {
    if (op.status === "open" && note.status !== "open") note.sent = false;
    note.status = op.status;
  } else if (op.kind === "place") {
    for (const { note: id, frame, end } of op.places) {
      const placed = view.notes.find((each) => each.id === id);
      if (placed) Object.assign(placed, { frame, end });
    }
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

/* What the server holds is asked for until it comes, and the page says so when it does not. */
let loads = 0;
let asking;
let trouble = null;
async function load() {
  const asked = slug;
  const turn = ++loads;
  const said = trouble;
  clearTimeout(asking);
  let fresh;
  try {
    const answer = await fetch(api(`api/v/${asked}`), { signal: AbortSignal.timeout(LATE_MS) });
    fresh = await answer.json();
    if (!answer.ok) trouble = fresh.error;
  } catch {
    if (asked === slug && turn === loads) trouble = AWAY;
  }
  if (asked !== slug || turn !== loads) return;
  if (!fresh || fresh.error) {
    asking = setTimeout(load, RETRY_MS);
    if (state && trouble !== said) toast(trouble);
    return drawOpening();
  }
  trouble = null;
  try {
    show(fresh);
  } catch (reason) {
    reportError(reason);
    openAgain();
  }
}
function show(fresh) {
  const first = !server;
  const newestBefore = server?.versions.at(-1)?.v;
  server = fresh;
  overlay();
  adopt(fresh);
  const newest = state.versions.at(-1);
  if (first) setMode(fresh.film ? "edit" : "review", false);
  else if (!newest && desk.film && mode === "review") setMode("edit", false);
  if (newest && (!current || (newest.v !== newestBefore && current.v === newestBefore && !busy() && mode === "review"))) showVersion(newest.v);
  else if (newest && newestBefore && newest.v !== newestBefore && !exporting) toast(`Version ${newest.v} is ready.`, { label: "Watch", pick: () => { setMode("review"); showVersion(newest.v); draw(); } });
  draw();
}
/* Until there is something to show, the page says what it waits for, and shows nothing of the video before. */
function drawOpening() {
  document.body.classList.toggle("opening", Boolean(slug) && !current && !desk.film);
  $("opening").textContent = trouble ?? desk.wrong ?? (state ? "Nothing has been made here yet." : "Opening…");
}
/* A video that came and could not be shown is tried once more on a new page. */
function openAgain() {
  const before = Number(sessionStorage.getItem("narro.again"));
  if (current || desk.film || pending() || Date.now() - before < REOPEN_MS) return;
  sessionStorage.setItem("narro.again", Date.now());
  location.reload();
}
addEventListener("error", (event) => event.error && toast("A part of this page broke.", { label: "Open it again", pick: () => location.reload() }));

/* Version 0 is the film as it is being worked on, so a note can be about it before any render. */
const versionOf = (number) => (number === 0 && desk.film ? { v: 0, fps: desk.film.fps, frames: Math.round(desk.film.duration * desk.film.fps), summary: "" } : state.versions.find((each) => each.v === number) ?? state.versions.at(-1) ?? { v: number, fps: 30, frames: 1 });
const editing = () => mode === "edit" && Boolean(desk.film);
const busy = () => comments.writing() || Boolean(answer.text.trim() || answer.files.length || fresh.text.trim());

/* Frames. A seek lands in the middle of a frame, so the frame shown is the frame named. */
let scrub = null;
const frameNow = () => (current ? scrub ?? Math.min(current.frames - 1, Math.floor((wanted ?? video.currentTime) * current.fps + 1e-3)) : 0);

function seekFrame(frame) {
  rewind = 0;
  placeFrame(frame);
}
function placeFrame(frame) {
  if (!current) return;
  scrub = null;
  const target = Math.max(0, Math.min(current.frames - 1, frame));
  const time = (target + 0.5) / current.fps;
  if (video.readyState === 0) wanted = time;
  else video.currentTime = time;
}

/* J, K and L: back, stop and forward, twice as fast with each press. No browser plays a clip backwards, so J seeks, one seek at a time. */
const FASTEST = 8;
let rewind = 0;
let turned = null;
function shuttle(way) {
  if (way < 0) {
    const going = rewind > 0;
    const frame = frameNow();
    video.pause();
    rewind = going ? Math.min(FASTEST, rewind * 2) : 1;
    turned = { at: performance.now(), frame };
    drawTransport();
    if (!going) requestAnimationFrame(goBack);
    return;
  }
  rewind = 0;
  if (way === 0) {
    video.pause();
    return drawTransport();
  }
  video.playbackRate = video.paused ? video.defaultPlaybackRate : Math.min(FASTEST, video.playbackRate * 2);
  video.play().catch(() => {});
}
function goBack() {
  if (!rewind) return drawTransport();
  const frame = Math.max(0, turned.frame - Math.floor(((performance.now() - turned.at) / 1000) * rewind * current.fps));
  if (!video.seeking && frame !== frameNow()) placeFrame(frame);
  drawTime();
  if (frame === 0 && frameNow() === 0) rewind = 0;
  requestAnimationFrame(goBack);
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
  rewind = 0;
  const seconds = frame !== null ? (frame + 0.5) / version.fps : wanted ?? video.currentTime;
  const playing = !video.paused && frame === null;
  if (beside?.v === number) showBeside(slug, current);
  holdPicture();
  current = version;
  wanted = Math.min(seconds, version.duration - 0.5 / version.fps);
  document.documentElement.style.setProperty("--ratio", version.width / version.height);
  // While the film is edited nobody sees the version, so only its beginning is read, enough to show it at once.
  video.preload = mode === "review" ? "auto" : "metadata";
  video.src = api(`media/${slug}/${number}/video.mp4`);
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

/* Two versions at once: the one under review keeps the comments and the timeline, the other follows it. Choosing the one that the other side shows changes them over. */
function setBeside(version) {
  if (version) showBeside(slug, version);
  else closeBeside();
  drawBeside();
}
function sideBySide() {
  if (beside) return setBeside(null);
  const index = state.versions.findIndex((each) => each.v === current.v);
  setBeside(state.versions[index - 1] ?? state.versions[index + 1]);
}
function drawBeside() {
  hear(silent);
  follow();
  drawHeads(state?.versions ?? [], current, silent, (side, version) => {
    if (side === null) return setBeside(null);
    if (side === 1 && version.v !== current.v) return setBeside(version);
    if (version && version.v !== current.v) showVersion(version.v);
    else if (side === 1) showVersion(beside.v);
    draw();
  });
  drawTransport();
}

function togglePlay() {
  if (rewind) return shuttle(0);
  if (video.paused) video.play().catch(() => {});
  else video.pause();
}

/* I and O mark a stretch of a rendered version, which the next comment is about and the loop stays in. */
function markRange(edge) {
  const frame = frameNow();
  if (edge === "start" || !range || range.v !== current.v) range = { v: current.v, frame, end: null };
  else range.end = frame > range.frame ? frame : null;
  drawTime();
}

/* A comment goes at once, as in folio: kept here first, then sent to Claude. */
function sendNote(op) {
  if (range && op.v === range.v && range.end && op.frame !== null) Object.assign(op, { frame: range.frame, end: range.end });
  range = null;
  act(op);
  act({ kind: "send" });
  toast(listening ? "Sent. Claude is reading it." : "Kept. Claude is not listening now, so ask in the chat to read it.");
}
const momentNow = () => (mode === "review" ? { v: current?.v ?? null, frame: frameNow(), end: null } : { v: 0, frame: Math.min(Math.round(desk.now * (desk.film?.fps ?? 30)), Math.max(0, Math.round((desk.film?.duration ?? 1) * (desk.film?.fps ?? 30)) - 1)), end: null });
function frameBox() {
  const holder = $(mode === "review" ? "screen" : "board").getBoundingClientRect();
  const facts = mode === "review" ? current : desk.film;
  return { left: holder.left, top: holder.top, width: holder.width, height: holder.height, w: facts?.width ?? 0, h: facts?.height ?? 0 };
}
function openNow() {
  const note = state?.notes.find((each) => each.id === selected);
  const now = momentNow();
  return note && note.v === now.v && note.frame !== null && now.frame >= note.frame && now.frame <= (note.end ?? note.frame) ? note : null;
}

function open(note) {
  if (selected === note.id) {
    selected = null;
    return draw();
  }
  selected = note.id;
  Object.assign(answer, { text: "", files: [] });
  sawReplies(note);
  if (note.v === 0 && note.frame !== null && desk.film) {
    setMode("edit");
    seek(note.frame / desk.film.fps);
  } else if (note.frame !== null && note.v) {
    setMode("review");
    video.pause();
    showVersion(note.v, note.frame);
  }
  draw();
  $("notes").querySelector(".on")?.scrollIntoView({ block: "nearest" });
}

$("screen").addEventListener("click", () => comments.tool === "cursor" && current && !document.body.classList.contains("cinema") && togglePlay());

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
  markPanes();
  drawTop();
  fit();
}
function markPanes() {
  for (const name of ["rail", "panel", "dock"]) document.body.classList.toggle(`no-${name}`, !paneOpen(name));
}
narrow.addEventListener("change", placePanes);

/* A pane's inner edge is its grip; double-click puts the size back. The least and greatest heights are in the style sheet too, so a small window does not forget the height chosen in a large one. */
const wideTo = (most) => () => Math.min(most, innerWidth * 0.4);
const SIZES = {
  rail: { pane: "rail", kept: "rail-w", low: 140, high: wideTo(400) },
  panel: { pane: "talk", kept: "panel-w", low: 280, high: wideTo(560) },
  dock: { pane: "dock", kept: "dock-h", low: 148, high: () => innerHeight - 248 },
  review: { pane: "review-dock", kept: "review-h", low: 130, high: () => Math.min(260, innerHeight - 248) },
};
function setSize(side, size) {
  const { kept, low, high } = SIZES[side];
  const next = size === null ? null : Math.round(within(size, low, high()));
  keep(`narro.${kept}`, next);
  document.documentElement.style.setProperty(`--${kept}`, next === null ? "" : `${next}px`);
}
for (const grip of document.querySelectorAll(".resizer")) {
  const { side } = grip.dataset;
  const { pane, kept } = SIZES[side];
  const tall = kept.endsWith("-h");
  const size = stored(kept, null);
  if (tall && size) document.documentElement.style.setProperty(`--${kept}`, `${size}px`);
  else setSize(side, size);
  grip.addEventListener("dblclick", () => setSize(side, null));
  grip.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    const from = tall ? $(pane).offsetHeight : $(pane).offsetWidth;
    const held = tall ? "resizing-tall" : "resizing";
    const free = () => document.body.classList.remove(held);
    document.body.classList.add(held);
    drag(event, { move: (dx, dy) => setSize(side, from + (tall ? -dy : side === "rail" ? dx : -dx)), end: free, still: free });
  });
}

async function loadVideos() {
  videos = await fetch(api("api/videos")).then((answer) => answer.json()).catch(() => videos);
  if (!slug) drawHome();
}

/* ---- the rail: a numbered sheet for each scene of a video, or page of a poster, drawn small by the same code as the frame */
const RAIL_TALL = 150;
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
  const wide = Math.round(Math.min($("rail").offsetWidth - 46, RAIL_TALL * Math.max(1, shape), RAIL_TALL * shape));
  const film = mode === "review" ? null : desk.film;
  const cards = scenes.map((scene, index) => {
    const moment = isPoster() ? index + 0.5 : Math.min(scene.start + 1.2, scene.start + (scene.until - scene.start) * 0.6);
    const picture = film ? sheetOf(slug, film, moment, index, wide) : null;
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
  if (now?.getAttribute("aria-current") !== "page") {
    for (const card of $("sheets").children) card.toggleAttribute("aria-current", false);
    now?.setAttribute("aria-current", "page");
  }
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
      ...sceneCuts(index),
      { label: "Rename", divide: true, pick: () => rename(scene.name, (name) => change([{ do: "film", set: { scenes: desk.film.scenes.map((each) => (each.start === scene.start ? { ...each, name } : each)) } }])) },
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
const SORTS = { edited: "Last edited", opened: "Last opened", created: "Date created", name: "Name" };
const kept = stored("order", null);
let sort = SORTS[kept?.by] ? kept : { by: "edited", reverse: false };
function setSort(next) {
  sort = next;
  keep("narro.order", next);
  drawHome();
}
const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });
const stamp = (each) => ({ edited: each.changed, opened: read("narro.opened", {})[each.slug], created: each.created })[sort.by] ?? "";
/* Folders and videos rank alike: by name, or by date with what has none at the end; a folder is as new as the newest in it. */
function ranked(items, nameOf, stampOf) {
  if (sort.by === "name") return items.toSorted((a, b) => collator.compare(nameOf(a), nameOf(b)) * (sort.reverse ? -1 : 1));
  const byDate = (a, b) => (!a || !b ? (a ? -1 : b ? 1 : 0) : sort.reverse ? a.localeCompare(b) : b.localeCompare(a));
  return items.toSorted((a, b) => byDate(stampOf(a), stampOf(b)) || collator.compare(nameOf(a), nameOf(b)));
}
function sortMenu(anchor) {
  const orders = sort.by === "name" ? ["A to Z", "Z to A"] : ["Newest first", "Oldest first"];
  openMenu(anchor, [
    ...Object.entries(SORTS).map(([by, label]) => ({ label, on: by === sort.by, pick: () => by !== sort.by && setSort({ by, reverse: false }) })),
    ...orders.map((label, index) => ({ label, on: sort.reverse === Boolean(index), divide: !index, pick: () => setSort({ ...sort, reverse: Boolean(index) }) })),
  ]);
}
const folderNow = () => new URLSearchParams(location.search).get("folder");
function goFolder(name) {
  query = "";
  onward(name ? `?folder=${encodeURIComponent(name)}` : "");
  drawTop();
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

const atMedia = () => new URLSearchParams(location.search).has("media");
function goMedia(folder = "") {
  onward(`?media=${encodeURIComponent(folder)}`);
  drawTop();
  drawHome();
  loadMedia();
}
/* Home has two pages: the videos, and the media of all of them. */
const homeRow = (media, buttons) => [
  el("nav", { class: "choices", "aria-label": "Pages" }, ...[[false, "Videos", () => goFolder(null)], [true, "Media", () => goMedia()]].map(([which, label, open]) => el("button", { type: "button", "aria-current": which === media ? "page" : undefined, "aria-pressed": which === media, onclick: open }, label))),
  el("span", {}, ...buttons, themeButton()),
];

let mediaShown = null;
function drawHome() {
  if (atMedia()) {
    const folder = new URLSearchParams(location.search).get("media");
    // Drawn once for each folder: the list of videos coming in anew leaves it, its search and its scroll alone.
    if (mediaShown?.folder !== folder || !mediaShown.page.isConnected || mediaShown.theme !== theme()) {
      mediaShown = { folder, theme: theme(), page: mediaPage(folder, goMedia, (buttons) => homeRow(true, buttons)) };
      $("home").replaceChildren(mediaShown.page);
    }
    return;
  }
  const folder = folderNow();
  const field = el("input", { class: "field", type: "search", value: query, placeholder: "Search by title", "aria-label": "Search videos", oninput: () => { query = field.value; rows(); } });
  const list = el("div", { class: "list" });
  const rows = () => {
    const asked = query.trim().toLowerCase();
    const shown = videos.filter((each) => each.title.toLowerCase().includes(asked) && (folder ? each.folder === folder : asked || !each.folder));
    const names = folder ? [] : ranked(library.folders.filter((name) => name.toLowerCase().includes(asked)), (name) => name, (name) => videos.filter((each) => each.folder === name).map(stamp).reduce((newest, each) => (each > newest ? each : newest), ""));
    const none = asked ? `Nothing matches ${query.trim()}.` : folder ? "This folder is empty." : "No videos yet. New makes one.";
    list.replaceChildren(el("div", { class: "heads" }, el("span", {}, "Name"), el("span"), el("span", {}, "Date modified"), el("span", {}, "Length")), ...names.map(folderRow), ...ranked(shown, (each) => each.title, stamp).map(videoRow), names.length || shown.length ? "" : el("div", { class: "none" }, none));
  };
  const sorts = iconButton("sort", `Sort: ${SORTS[sort.by]}`, (event) => sortMenu(event.currentTarget), { "data-tip": "Sort" });
  rows();
  const typed = document.activeElement?.closest?.("#home") && document.activeElement.type === "search";
  $("home").replaceChildren(el("div", { class: "home" },
    el("header", {}, ...homeRow(false, [
      word("New", (event) => desk.choices && newVideo(event.currentTarget, library, folder, go), { kind: "outline", icon: "plus" }),
      word("New folder", (event) => nameForm(event.currentTarget, "Name", "Research", "", "Create", (name) => askLibrary({ do: "add folder", name })), { kind: "outline", icon: "folder-plus" }),
    ])),
    el("nav", { class: "where", "aria-label": "Location" }, iconButton("up", "Up", () => goFolder(null), { class: "icon small", disabled: !folder, "data-tip": undefined }), el("button", { type: "button", class: folder ? "" : "now", onclick: () => goFolder(null) }, "All videos"), folder ? icon("forward", 14) : "", folder ? el("span", { class: "now" }, folder) : ""),
    el("div", { class: "finder" }, el("label", {}, icon("search", 14), field), sorts), list));
  if (typed) field.focus();
}

/* What Claude keeps about the person's taste, theirs to read, add to and strike out. */
let library = { templates: [], taste: [], folders: [], styled: [] };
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
    rewind = 0;
    video.pause();
    closeBeside();
    stageFor(slug);
    drawTracks();
    drawDockTop();
    requestAnimationFrame(fit);
  } else {
    pause();
    video.preload = "auto";
    drawPictures();
  }
  comments.over($(mode === "edit" ? "board" : "screen"));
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
    const again = exporting ? exportNow : startRender;
    exporting = false;
    tellWhy(reason, again);
  }
}
/* What draws the videos comes from Google once, when the person says so, and then what they asked for goes on. */
function tellWhy(reason, again) {
  if (reason.needs !== "browser") return toast(reason.message);
  toast("To draw videos, narro needs Chrome Headless Shell from Google once, about 100 MB.", { label: "Get it", pick: () => getBrowser(again) });
}
async function getBrowser(again) {
  toast("Getting it. narro goes on by itself once it is here.");
  try {
    await post("api/browser", {});
  } catch (reason) {
    return toast(reason.message, { label: "Try again", pick: () => getBrowser(again) });
  }
  again();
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
    tellWhy(reason, exportNow);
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

/* ---- back and forward, as folio's row begins. Each page knows its place in the history, so a button with nowhere to go rests. */
const wayAt = () => history.state?.at ?? 0;
const wayEnd = () => Math.max(wayAt(), Number(sessionStorage.getItem("narro.way") ?? 0));
function onward(path) {
  const at = wayAt() + 1;
  history.pushState({ at }, "", api(path));
  sessionStorage.setItem("narro.way", at);
}
const wayButtons = () => [iconButton("go-back", "Back", () => history.back(), { disabled: wayAt() === 0 }), iconButton("go-on", "Forward", () => history.forward(), { disabled: wayAt() >= wayEnd() })];

/* The words an agent needs to find this place: the video, the moment and the scene. The button is lit for a moment. */
const COPIED_MS = 900;
let copiedUntil = 0;
async function copyPlace() {
  const found = scenesNow();
  const moment = railMoment();
  const index = found.scenes.findLastIndex((scene) => scene.start <= moment + 0.01);
  const text = isPoster() ? `narro ${slug} page ${index + 1}` : `narro ${slug}${mode === "review" ? `@${current.v}` : ""} at ${moment.toFixed(2)} s (${found.scenes[index]?.name ?? ""})`;
  await navigator.clipboard.writeText(text).catch(() => {});
  copiedUntil = Date.now() + COPIED_MS;
  $("copy")?.toggleAttribute("data-copied", true);
  setTimeout(() => $("copy")?.toggleAttribute("data-copied", Date.now() < copiedUntil - 20), COPIED_MS);
  toast(`Copied ${text}`);
}

/* The line that tells an agent where the narro command is. A Mac has it in the app's own menu. */
async function copyAgentLine() {
  try {
    await navigator.clipboard.writeText(await shell.invoke("agent_line"));
    toast("Copied. Paste it to your agent.");
  } catch (reason) {
    toast(reason.message ?? reason);
  }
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
  const rows = [{ label: "All videos", pick: () => go("") }];
  if (row.folds > 1) {
    if (wayAt() > 0) rows.push({ label: "Back", pick: () => history.back() });
    if (wayAt() < wayEnd()) rows.push({ label: "Forward", pick: () => history.forward() });
    if (!isPoster()) rows.push({ label: paneOpen("dock") ? "Hide the timeline" : "Show the timeline", pick: () => setPane("dock", !paneOpen("dock")) });
  }
  if (row.folds > 2) rows.push({ label: paneOpen("rail") ? "Hide the scenes" : "Show the scenes", pick: () => setPane("rail", !paneOpen("rail")) });
  if (rendering === null) rows.push({ label: "Export", pick: exportNow });
  rows.push({ label: waiting() ? `Comments, ${waiting()} answered` : "Comments", pick: askClaude });
  rows.push({ label: `Theme: ${THEMES[theme()].label}`, pick: () => setTheme({ light: "dark", dark: "system", system: "light" }[theme()]) });
  if (isPoster()) rows.push({ label: "Show full screen", pick: () => cinema() });
  if (desk.film && !isPoster() && stale() && rendering === null) rows.push({ label: "Render a version", pick: startRender });
  if (mode === "edit") rows.push({ label: "Redo", pick: redo }, { label: "Room the apps leave free", on: document.body.dataset.guides === "on", pick: toggleGuides }, { label: "Snap", on: desk.snapping, pick: toggleSnap });
  return rows;
}

/* The rendered versions, to watch one: from the film being edited as well as from another version. */
const versionButton = (label) => word(label, (event) => openMenu(event.currentTarget, state.versions.toReversed().map((each) => ({ label: `Version ${each.v}`, about: each.summary, on: mode === "review" && each.v === current.v, pick: () => {
  setMode("review", false);
  showVersion(each.v);
  draw();
} }))), { menu: true });

const MOST_FOLDS = 3;
const LEAST_GAP = 4;
/* No group of the row lies under the next, and the last one ends before the window's own buttons. */
function rowFits() {
  let end = 0;
  for (const name of ["left-tools", "tools", "right-tools"]) {
    const shown = [...$(name).children].filter((child) => child.getClientRects().length);
    if (!shown.length) continue;
    if (end && shown[0].getBoundingClientRect().left < end + LEAST_GAP) return false;
    end = shown.at(-1).getBoundingClientRect().right;
  }
  return end <= innerWidth - ($("window-buttons").getClientRects().length ? $("window-buttons").offsetWidth : 0);
}
function drawTop() {
  if (inCinema()) return layTop();
  row.folds = 0;
  layTop();
  while (row.folds < MOST_FOLDS && !rowFits()) {
    row.folds += 1;
    layTop();
  }
}
addEventListener("resize", drawTop);

function layTop() {
  drawOpening();
  document.body.classList.toggle("at-home", !slug);
  $("home").hidden = Boolean(slug);
  if (!slug) {
    $("left-tools").replaceChildren(...wayButtons());
    for (const name of ["tools", "right-tools"]) $(name).replaceChildren();
    if (comments.tool !== "cursor") comments.setTool("cursor");
    $("strip").hidden = true;
    document.body.classList.remove("strip");
    comments.drawInk();
    return;
  }
  const versions = state?.versions ?? [];
  const approved = current && state.approved === current.v;
  const rail = paneOpen("rail");
  const panel = paneOpen("panel");
  const dock = paneOpen("dock");
  const review = mode === "review";
  const both = desk.film && versions.length;
  const approve = () => act({ kind: "approve", v: approved ? null : current.v });
  const scenes = iconButton("left", rail ? "Hide the scenes" : "Show the scenes", () => setPane("rail", !rail), { "aria-expanded": rail, "data-pane": "" });
  $("left-tools").replaceChildren(...(row.folds > 1 ? [] : wayButtons()),
    row.folds ? "" : iconButton("home", "All videos", () => go("")),
    row.folds > 2 ? "" : scenes,
    iconButton(MODES[mode].icon, `Mode: ${MODES[mode].label}`, (event) => openMenu(event.currentTarget, Object.entries(MODES).map(([name, each]) => ({ label: each.label, about: each.about, on: name === mode, pick: () => setMode(name) }))), { disabled: !both }),
    iconButton("copy", "Copy video and moment", copyPlace, { id: "copy", "data-copied": Date.now() < copiedUntil }));
  if (review) {
    const hair = () => el("i", { class: "hair" });
    comments.drawInk();
    const [select, ...marks] = comments.toolButtons(["cursor", "region", "pen", "box", "arrow"]);
    const [eraser] = comments.toolButtons(["eraser"]);
    $("tools").replaceChildren(...(current ? [select, hair(), ...marks, hair(),
      iconButton("undo", "Undo the last mark", comments.undoMark, { disabled: !comments.draft?.marks.length && !comments.draft?.region, "data-tool-button": "" }), eraser, hair(),
      versionButton(row.folds ? `v${current.v}` : `Version ${current.v}`),
      row.folds ? iconButton("check", approved ? "Approved" : "Approve", approve, { "aria-pressed": approved }) : word(approved ? "Approved" : "Approve", approve, { icon: approved ? "check" : undefined }),
    ] : []));
  } else {
    drawTools();
  }
  $("right-tools").replaceChildren(
    rendering !== null ? el("span", { class: "chip rendering", style: `--done:${rendering}%` }, row.folds > 2 ? `${rendering}%` : `Rendering ${rendering}%`) : "",
    recording ? el("button", { type: "button", class: "chip live", onclick: stopRecording }, recording.stopping ? "Finishing…" : `${row.folds > 2 ? "Stop" : "Stop recording"} ${clock(Math.floor((Date.now() - recording.since) / 1000), 1).slice(0, -3)}`) : "",
    !review && versions.length && !row.folds ? versionButton(`v${versions.at(-1).v}`) : "",
    desk.film && !isPoster() && !row.folds ? iconButton("film", "Render a version", startRender, { disabled: !stale() || rendering !== null }) : "",
    isPoster() && !row.folds ? iconButton("expand", "Show full screen (F)", () => cinema()) : "",
    ...(row.folds ? [iconButton("more", "More", (event) => openMenu(event.currentTarget, folded()), { id: "export", class: `icon ${waiting() ? "dot" : ""}` })] : [
      iconButton("download", "Export", exportNow, { disabled: rendering !== null || !(desk.film || current), id: "export" }),
      iconButton("inbox", "Comments", askClaude, { class: `icon ${waiting() ? "dot" : ""}` }),
      themeButton(),
    ]),
    isPoster() || row.folds > 1 ? "" : iconButton("bottom", dock ? "Hide the timeline (H)" : "Show the timeline (H)", () => setPane("dock", !dock), { "aria-expanded": dock, "data-pane": "" }),
    iconButton("right", panel ? "Hide the panel" : "Show the panel", () => setPane("panel", !panel), { "aria-expanded": panel, "data-pane": "" }));
}

function toggleSound() {
  silent = !silent;
  drawBeside();
}
function drawTransport() {
  const off = { disabled: !current };
  const still = video.paused && !rewind;
  $("transport").replaceChildren(
    iconButton("back", "Back one frame (←)", () => step(-1), off),
    iconButton(still ? "play" : "pause", still ? "Play (Space)" : "Pause (Space)", togglePlay, off),
    iconButton("next", "Forward one frame (→)", () => step(1), off),
    iconButton("expand", "Play full screen (F)", () => cinema(), off),
    iconButton("loop", "Loop the note's range (Shift L)", () => { looping = !looping; drawTransport(); }, { "aria-pressed": looping, ...off }),
    word(rewind ? `−${rewind}×` : `${video.playbackRate}×`, (event) => openMenu(event.currentTarget, SPEEDS.map((speed) => ({ label: `${speed}×`, on: speed === video.playbackRate, pick: () => { video.defaultPlaybackRate = video.playbackRate = speed; drawTransport(); } }))), { kind: "quiet", disabled: !current }),
    iconButton(silent ? "mute" : "sound", silent ? "Sound on (M)" : "Sound off (M)", toggleSound, off),
    state?.versions.length > 1 ? iconButton("beside", beside ? "One version (S)" : "Two versions side by side (S)", sideBySide, { "aria-pressed": Boolean(beside) }) : "",
    state?.versions.length > 1 ? iconButton("swap", current.v === state.versions.at(-1).v ? "See the version before (C)" : "See the newest version (C)", compare) : "",
    el("div", { class: "time", id: "time" }),
    el("div", { class: "space" }),
  );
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
  const ranged = Boolean(range?.end) && range.v === current.v;
  $("range").hidden = !ranged;
  if (ranged) {
    $("range").style.left = `${(range.frame / current.frames) * 100}%`;
    $("range").style.width = `${((range.end - range.frame) / current.frames) * 100}%`;
  }
  const seconds = frame / current.fps;
  current.scenes.forEach((scene, index) => $("scenes").children[index]?.classList.toggle("now", seconds >= scene.start && seconds < scene.start + scene.duration));
  comments.draw();
}

const marked = () => state.notes.filter((note) => note.frame !== null && (note.v === current.v || (note.v && note.status !== "done")));
const secondOf = (note) => note.frame / versionOf(note.v).fps;
/* The next comment along the filmstrip, or the one before, from the open one or else from the playhead. */
function toComment(way) {
  const notes = marked().sort((a, b) => secondOf(a) - secondOf(b));
  const at = notes.findIndex((note) => note.id === selected);
  const now = frameNow() / current.fps;
  const further = way > 0 ? notes.find((note) => secondOf(note) > now) : notes.findLast((note) => secondOf(note) < now);
  const note = at < 0 ? further : notes[at + way];
  if (note) open(note);
}

function drawTimeline() {
  if (!current) return;
  $("scenes").replaceChildren(...current.scenes.map((scene) => el("div", { class: "scene", style: `left:${(scene.start / current.duration) * 100}%;width:${(scene.duration / current.duration) * 100}%` }, scene.name)));
  $("marks").replaceChildren(...marked().map((note) => {
    const from = versionOf(note.v);
    const left = Math.min(1, note.frame / from.fps / current.duration);
    const width = note.end ? Math.min(1 - left, (note.end - note.frame) / from.fps / current.duration) : 0;
    return el("button", { type: "button", class: `mark ${note.status} ${note.id === selected ? "on" : ""}`, style: `left:${left * 100}%;width:calc(${width * 100}% + 24px)`, "aria-label": `Note: ${note.text || "marked, without words"}`, onpointerdown: (event) => event.stopPropagation(), onclick: () => open(note) });
  }));
}

/* A reply Claude wrote since the card was last open rings a bell on it. */
const seenKey = () => `narro.seen.${slug}`;
const fromAgent = (note) => note.replies.filter((reply) => reply.by === "agent").length + (note.by === "agent" ? 1 : 0);
function sawReplies(note) {
  keep(seenKey(), { ...read(seenKey(), {}), [note.id]: fromAgent(note) });
}
const unread = (note) => note.id !== selected && note.status !== "done" && fromAgent(note) > (read(seenKey(), {})[note.id] ?? 0);

function card(note) {
  const version = versionOf(note.v);
  const where = note.frame === null ? "Whole video" : isPoster() && !note.v ? `Page ${Math.floor(note.frame / version.fps) + 1}` : clock(note.frame, version.fps) + (note.end ? ` – ${clock(note.end, version.fps)}` : "");
  const status = note.status === "fixed" ? (note.fixed_in && note.v ? `Fixed in version ${note.fixed_in}` : "Fixed") : note.status === "done" ? "Done" : "";
  const stop = (action) => (event) => { event.stopPropagation(); action(); };
  const on = note.id === selected;
  const before = current?.v === note.v;
  const acts = [];
  if (on && note.status === "fixed" && note.frame !== null && note.v) {
    acts.push(word(before ? "See the fix" : "See before", stop(() => {
      const target = before ? state.versions.find((each) => each.v === note.fixed_in) : version;
      showVersion(target.v, Math.round((note.frame / version.fps) * target.fps));
      draw();
    })));
  }
  if (on && note.status === "done") acts.push(word("Reopen", stop(() => act({ kind: "status", note: note.id, status: "open" }))));
  if (on && note.by === "person" && !note.replies.length) acts.push(word("Delete", stop(() => act({ kind: "delete", note: note.id })), { kind: "quiet" }));
  const bubble = (by, text, files) => [by === "agent" ? el("span", { class: "who" }, "Claude") : null, text ? el("div", { class: `say ${by === "agent" ? "theirs" : "mine"}` }, text) : null, files?.length ? el("div", { class: by === "agent" ? "theirs-files" : "mine-files" }, comments.pictures(files)) : null];
  return el("article", { class: `card ${note.status} ${on ? "on" : ""}`, tabindex: 0, onclick: (event) => !getSelection().toString() && !event.target.closest(".input-bar, .files") && open(note), onkeydown: (event) => event.key === "Enter" && event.target === event.currentTarget && open(note) },
    unread(note) ? el("span", { class: "corner bell", "aria-label": "New reply" }, icon("bell", 14)) : null,
    note.status === "done" ? null : iconButton("check", "Resolve", stop(() => { if (on) selected = null; act({ kind: "status", note: note.id, status: "done" }); }), { class: "icon corner resolve", "data-tip": undefined }),
    el("div", { class: "about" }, el("span", {}, where), note.layer ? el("span", {}, note.layer) : null, el("span", { class: "space" }), el("span", {}, status)),
    ...bubble(note.by, note.text, note.files),
    note.text || note.files?.length ? null : el("div", { class: "say mine", role: "img", "aria-label": "Marked, without words" }, icon(note.drawing[0]?.type ?? "region", 14)),
    ...note.replies.flatMap((reply) => bubble(reply.by, reply.text, reply.files)),
    acts.length ? el("div", { class: "acts" }, ...acts) : null,
    on && note.status !== "done" ? comments.inputBar(answer, { name: "reply", label: "Reply", placeholder: "Message Claude", verb: "Send", done: () => sendReply(note) }) : null);
}
function sendReply(note) {
  const text = answer.text.trim();
  if (!text && !answer.files.length) return;
  const files = [...answer.files];
  Object.assign(answer, { text: "", files: [] });
  act({ kind: "reply", id: id(), note: note.id, text, files: files.map((file) => file.file), pictures: files });
  act({ kind: "send" });
}

function drawNotes() {
  const list = $("notes");
  const top = list.scrollTop;
  const typing = document.activeElement?.id === "reply" ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  const rank = { open: 0, fixed: 0, done: 1 };
  const time = (note) => (note.frame === null ? -1 : note.frame / versionOf(note.v).fps);
  const notes = [...(state?.notes ?? [])].sort((a, b) => rank[a.status] - rank[b.status] || time(a) - time(b));
  list.replaceChildren(
    editing() || !current ? "" : el("div", { class: "version" }, el("b", {}, `Version ${current.v}. `), current.summary),
    notes.length ? "" : el("div", { class: "empty" }, "Choose Region (R), point at the picture and type. Claude gets the place, the moment and your words."),
    ...notes.map(card),
    shell && WINDOWS ? word("Copy a line for your agent", copyAgentLine, { kind: "quiet", icon: "copy" }) : "");
  list.scrollTop = top;
  if (typing) {
    $("reply")?.focus();
    $("reply")?.setSelectionRange(...typing);
  }
}

/* A new comment on the whole video; while one is open, its own bar is the only one. */
function drawComposer() {
  const holder = $("composer");
  const shown = (current || editing()) && !state?.notes.some((note) => note.id === selected);
  if (!shown) return holder.replaceChildren();
  if (holder.firstChild) return;
  holder.replaceChildren(comments.inputBar(fresh, { name: "write", label: "New comment on the whole video", placeholder: "New comment on the whole video", verb: "Send", done: () => {
    const text = fresh.text.trim();
    if (!text && !fresh.files.length) return;
    const files = [...fresh.files];
    Object.assign(fresh, { text: "", files: [] });
    holder.replaceChildren();
    sendNote({ kind: "note", id: id(), v: editing() ? 0 : current.v, frame: null, end: null, text, region: null, point: null, layer: null, drawing: [], place: "", files: files.map((file) => file.file), pictures: files });
  } }));
}

function draw() {
  desk.notes = state?.notes.filter((note) => note.v === 0 && note.frame !== null) ?? [];
  tell("notes");
  drawTop();
  drawBeside();
  drawTimeline();
  drawNotes();
  drawComposer();
  drawTime();
  document.title = state?.title ?? "narro";
  drawRail();
  drawPanelHead($("design").hidden ? ($("music").hidden ? "notes" : "music") : "design");
}

/* Scrubbing: the playhead stays under the pointer, and the picture follows one seek at a time, always to the newest place asked for. */
function frameAt(event) {
  const box = $("timeline").getBoundingClientRect();
  return Math.round(within((event.clientX - box.left) / box.width, 0, 1) * (current.frames - 1));
}
function scrubTo(event) {
  const frame = frameAt(event);
  if (video.seeking) scrub = frame;
  else seekFrame(frame);
  drawTime();
}
$("timeline").addEventListener("pointerdown", (event) => {
  if (!current || event.button) return;
  $("peek").hidden = true;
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

/* The picture under the pointer, the nearest of the strip's, while nothing is pressed; the playhead stays where it is. */
const PEEK_TALL = 90;
$("timeline").addEventListener("pointermove", (event) => {
  const peek = $("peek");
  peek.hidden = !current || event.buttons !== 0 || event.pointerType === "touch";
  if (peek.hidden) return;
  const frame = frameAt(event);
  const width = Math.round((PEEK_TALL * current.width) / current.height);
  const nearest = Math.min(STRIP_PICTURES - 1, Math.floor((frame / current.frames) * STRIP_PICTURES));
  const [picture, time] = peek.children;
  Object.assign(picture.style, { width: `${width}px`, backgroundImage: `url("${api(`media/${slug}/${current.v}/strip.jpg`)}")`, backgroundSize: `${width * STRIP_PICTURES}px 100%`, backgroundPositionX: `${-nearest * width}px` });
  time.textContent = clock(frame, current.fps);
  const box = $("timeline").getBoundingClientRect();
  peek.style.left = `${within(event.clientX - box.left - peek.offsetWidth / 2, 0, box.width - peek.offsetWidth)}px`;
});
$("timeline").addEventListener("pointerleave", () => { $("peek").hidden = true; });

video.addEventListener("loadedmetadata", () => {
  if (wanted !== null) video.currentTime = wanted;
  wanted = null;
});
video.addEventListener("seeked", () => {
  $("hold").hidden = true;
  if (scrub !== null) seekFrame(scrub);
  follow();
  drawTime();
});
video.addEventListener("error", () => {
  if (!video.src) return;
  const { src } = video;
  const at = wanted ?? video.currentTime;
  toast("The video did not load. Trying again…");
  setTimeout(() => {
    if (video.src !== src || !video.error) return;
    wanted = at;
    video.load();
  }, RETRY_MS);
});
video.addEventListener("play", () => { drawTransport(); tick(); });
video.addEventListener("pause", () => {
  if (beside && !video.ended) placeFrame(frameNow());
  video.playbackRate = video.defaultPlaybackRate;
  drawTransport();
});
video.addEventListener("ratechange", drawTransport);
video.addEventListener("ended", () => looping && video.play());
function tick() {
  if (video.paused) return;
  follow();
  const note = state.notes.find((each) => each.id === selected && each.v === current.v && each.end);
  const stretch = range?.end && range.v === current.v ? range : note;
  if (looping && stretch && (frameNow() >= stretch.end || frameNow() < stretch.frame)) seekFrame(stretch.frame);
  drawTime();
  requestAnimationFrame(tick);
}
new ResizeObserver(() => requestAnimationFrame(comments.draw)).observe($("screen"));
new ResizeObserver(() => requestAnimationFrame(comments.draw)).observe($("board"));
new ResizeObserver(() => requestAnimationFrame(drawPictures)).observe($("strip-pictures"));

addEventListener("keydown", (event) => {
  document.documentElement.dataset.input = "keyboard";
  if (event.key === "Escape" && inCinema()) return cinema(false);
  /* An Esc the page used is kept from the window, which would leave full screen for it. */
  if (event.key === "Escape" && ($("dialog").open || !$("menu").hidden || event.target.closest?.("textarea, input") || (slug && comments.busyTool()))) event.preventDefault();
  if (event.key === "Escape" && !$("menu").hidden) return shutSheet();
  if (event.key === "Escape" && $("dialog").open) return $("dialog").close();
  if (event.key === "Escape" && slug && comments.toolKey(event)) return;
  if ($("dialog").open || event.target.closest?.("textarea, input")) return;
  if (event.key.toLowerCase() === "f" && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault();
    return cinema();
  }
  if (slug && comments.toolKey(event)) return event.preventDefault();
  if (slug && !isPoster() && event.key.toLowerCase() === "h" && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault();
    return setPane("dock", !paneOpen("dock"));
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
    ArrowUp: () => toComment(-1),
    ArrowDown: () => toComment(1),
    j: () => shuttle(-1),
    k: () => shuttle(0),
    l: () => {
      if (!event.shiftKey) return shuttle(1);
      looping = !looping;
      drawTransport();
    },
    m: toggleSound,
    s: state.versions.length > 1 && sideBySide,
    Escape: beside && (() => setBeside(null)),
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
  const move = (steps) => (event.altKey && !isPoster() ? nudgeTime(steps) : nudge(steps, 0));
  const remove = () => {
    if (event.shiftKey && !isPoster()) takeOut();
    else removeKey() || removePicked();
  };
  const keys = command ? {
    z: () => (event.shiftKey ? redo() : undo()),
    d: duplicate,
    c: copy,
    x: () => { copy(); removePicked(); },
    "=": () => zoomBy(1.5),
    "+": () => zoomBy(1.5),
    "-": () => zoomBy(1 / 1.5),
    a: () => pick(desk.film.layers.filter((each) => !each.locked && !each.hidden && (!isPoster() || each.start === Math.floor(desk.now))).map((each) => each.id)),
  } : {
    " ": play,
    ArrowLeft: () => (one ? move(-push) : step(event.shiftKey ? -second : -1)),
    ArrowRight: () => (one ? move(push) : step(event.shiftKey ? second : 1)),
    ArrowUp: () => (one ? nudge(0, -push) : jump(-1)),
    ArrowDown: () => (one ? nudge(0, push) : jump(1)),
    ";": () => jump(-1),
    "'": () => jump(1),
    ",": () => step(-1),
    ".": () => step(1),
    Home: () => seek(0),
    End: () => seek(desk.film.duration),
    Backspace: remove,
    Delete: remove,
    Escape: (one || desk.stretch) && (() => {
      if (!one) return mark(null);
      dropKeyChoice();
      pick([]);
    }),
    Enter: () => layer?.type === "text" && type(one),
    t: addText,
    s: () => !isPoster() && split(),
    k: () => layer && layer.type !== "audio" && !isPoster() && addKeys(layer, keyedOr(layer)),
    l: () => { desk.looping = !desk.looping; drawDockTop(); },
    i: () => !isPoster() && markHere("start"),
    o: () => !isPoster() && markHere("end"),
    n: toggleSnap,
    z: () => !isPoster() && (event.shiftKey ? fitAll() : focusOn()),
    q: () => !isPoster() && cutScene("start"),
    w: () => !isPoster() && cutScene("end"),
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

/* A clip was replaced or added: the frame goes over to it once it stands still, and its small pictures and sound are read again. */
function clipsChanged() {
  $("film").contentWindow?.lookAgain?.();
  renewStills();
  forgetPeaks();
  drawRail();
  if (!pending()) load();
}

let missing = null;
function listen() {
  live = new EventSource(api("events"));
  live.onopen = () => {
    clearTimeout(missing);
    missing = null;
    if ($("toast").textContent === AWAY) $("toast").hidden = true;
    if (slug) flush();
    loadVideos();
    loadLibrary();
  };
  live.onerror = () => {
    if (live.readyState === EventSource.CLOSED) setTimeout(listen, RETRY_MS);
    missing ??= setTimeout(() => toast(AWAY), PATIENCE_MS);
  };
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    if (event.type === "presence") {
      listening = event.listening;
      drawPanelHead($("design").hidden ? ($("music").hidden ? "notes" : "music") : "design");
    }
    if (event.type === "library") loadLibrary();
    if (event.type === "media" && !slug && atMedia()) loadMedia();
    if (event.type === "videos" || event.type === "changed") loadVideos();
    if (event.slug !== slug) return;
    if (event.type === "film" && !pending()) load();
    if (event.type === "clips") clipsChanged();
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
  onward(next ? `v/${next}` : "");
  enter();
}

async function enter() {
  const now = location.pathname.match(/\/v\/([a-z0-9-]+)$/)?.[1];
  if (now) keep("narro.opened", { ...read("narro.opened", {}), [now]: new Date().toISOString() });
  slug = location.pathname.match(/\/v\/([a-z0-9-]+)$/)?.[1] ?? null;
  rewind = 0;
  video.pause();
  closeBeside();
  video.removeAttribute("src");
  video.load();
  clearTimeout(asking);
  $("hold").hidden = true;
  server = state = current = selected = rendering = wanted = trouble = null;
  range = null;
  for (const each of [answer, fresh]) Object.assign(each, { text: "", files: [] });
  pause();
  hush();
  enterFilm(slug);
  forgetSheets();
  if (!slug) {
    emptyStage();
    document.title = "narro";
    drawTop();
    drawHome();
    if (atMedia()) loadMedia();
    return loadVideos();
  }
  draw();
  if (slug) {
    await load();
    flush();
  }
}
addEventListener("popstate", enter);
/* Files may have been put in the library's folder with the Finder meanwhile. */
addEventListener("focus", () => !slug && atMedia() && loadMedia());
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
    if (tab === "music" && desk.picked.length) setTab("design");
  }
});
onChange((what) => {
  if (what !== "time") return;
  markScene();
  comments.draw();
});
onChange((what) => what === "cinema" && cinema());
onChange((what) => what?.places && act({ kind: "place", places: what.places }));
onChange((what) => {
  if (!what?.note) return;
  if ($("notes").hidden) selected = null;
  setTab("notes");
  open(what.note);
});
onChange((what) => what?.record && (recording ? stopRecording() : chooseRecording(what.record)));
new ResizeObserver(() => requestAnimationFrame(drawRail)).observe($("rail"));
markPanes();
if (shell) document.documentElement.dataset.app = WINDOWS ? "windows" : "mac";
if (shell && WINDOWS) {
  $("window-buttons").hidden = false;
  for (const button of $("window-buttons").children) button.addEventListener("click", () => shell.invoke(`plugin:window|${button.dataset.does}`, { label: "main" }));
  const drawMaximised = () => shell.invoke("plugin:window|is_maximized", { label: "main" }).then((maximised) => {
    document.documentElement.toggleAttribute("data-maximised", maximised);
    $("window-buttons").children[1].setAttribute("aria-label", maximised ? "Restore" : "Maximise");
  });
  addEventListener("resize", drawMaximised);
  drawMaximised();
}
/* In full screen the traffic lights are away, so the row begins at the edge. */
const placeLights = () => shell && shell.invoke("plugin:window|is_fullscreen", { label: "main" }).then((full) => {
  if (document.documentElement.hasAttribute("data-full") === Boolean(full)) return;
  document.documentElement.toggleAttribute("data-full", full);
  drawTop();
}).catch(() => {});
/* The window still says it is full screen while it shrinks, and sends no resize once it is not. */
let settling = [];
addEventListener("resize", () => {
  settling.forEach(clearTimeout);
  settling = [0, 300, 900, 2000].map((wait) => setTimeout(placeLights, wait));
});
addEventListener("focus", placeLights);
placeLights();
comments.setup({
  slug: () => slug,
  frame: frameBox,
  moment: momentNow,
  boxes: () => (mode === "review" ? [] : boxesNow()),
  open: openNow,
  stop: () => (mode === "review" ? video.pause() : pause()),
  send: sendNote,
  drawn: drawTop,
});
document.documentElement.dataset.theme = theme() === "dark" || (theme() === "system" && darkNow.matches) ? "dark" : "light";
document.body.dataset.guides = "off";
document.body.dataset.mode = mode;
while (!desk.choices) {
  desk.choices = await fetch(api("api/choices")).then((answer) => answer.json()).catch(() => null);
  if (desk.choices) break;
  document.body.classList.add("opening");
  $("opening").textContent = AWAY;
  await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
}
listen();
enter();
