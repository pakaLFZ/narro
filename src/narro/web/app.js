/* The page around the picture: videos on the left, notes and settings on the right, and the review of rendered versions. */
import { $, api, clock, el, icon, iconButton, id, keep, openMenu, post, read, toast, within, word } from "./ui.js";
import { adopt, desk, enterFilm, isPoster, onChange, pending, pick, redo, undo } from "./film.js";
import { addText, addFiles, copy, drag, drawTools, duplicate, fit, nudge, pause, paste, play, removePicked, seek, split, stageFor, trimTo, type, addKeys } from "./edit.js";
import { drawTracks, drawDockTop, dropKeyChoice, keyedOr, removeKey, rename } from "./tracks.js";
import { drawDesign, drawMusic, newVideo, showExport } from "./design.js";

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
let replying = null;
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
  drawStrip();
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
function drawStrip() {
  if (!current) return $("strip").replaceChildren();
  const height = $("strip").clientHeight;
  const width = (height * current.width) / current.height;
  const count = Math.max(1, Math.min(STRIP_PICTURES, Math.ceil($("strip").clientWidth / width)));
  const picture = `url("${api(`media/${slug}/${current.v}/strip.jpg`)}")`;
  $("strip").replaceChildren(...Array.from({ length: count }, (_, index) => {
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
function setPane(name, open) {
  keep(`narro.${name}`, open);
  document.body.classList.toggle(`no-${name}`, !open);
  drawTop();
  fit();
}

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
  drawRail();
}

/* A film's own picture, drawn small by the same code as the frame, so it is never out of date. */
const pictures = new Map();
function pictureOf(each) {
  const shown = each.slug === slug && desk.film ? desk.film : each.film;
  const shape = shown ? shown.width / shown.height : each.v ? each.width / each.height : 0.5625;
  if (!shown) return el("span", { class: "thumb", style: each.v ? `--shape:${shape};background-image:url('${api(`media/${each.slug}/${each.v}/strip.jpg`)}')` : `--shape:${shape}` });
  const kept = pictures.get(each.slug) ?? { node: el("span", { class: "thumb" }, el("span", { class: "small" })), drawn: window.Stage.create() };
  pictures.set(each.slug, kept);
  const mark = JSON.stringify(shown);
  if (kept.mark !== mark) {
    kept.mark = mark;
    const film = structuredClone(shown);
    film.layers = film.layers.filter((layer) => layer.type !== "audio");
    for (const layer of film.layers) {
      delete layer.motion;
      if (layer.src) layer.src = api(`stage/${each.slug}/${layer.src}`);
    }
    kept.node.style.setProperty("--shape", shape);
    kept.node.style.setProperty("--full", `${film.width}px`);
    kept.drawn.mount(kept.node.firstChild, film);
    kept.drawn.paint(film.kind === "poster" ? 0.5 : Math.min(1.2, film.duration / 2));
    kept.drawn.follow(false);
  }
  return kept.node;
}
new ResizeObserver(() => {
  for (const { node } of pictures.values()) node.style.setProperty("--wide", node.clientWidth);
}).observe($("rail"));

function drawRail() {
  const rows = videos.map((each) => {
    const picture = pictureOf(each);
    const long = each.film ? (each.kind === "poster" ? (each.film.duration > 1 ? `${each.film.duration} pages` : "Poster") : clock(Math.round(each.film.duration * each.film.fps), each.film.fps).slice(0, -3)) : each.v ? clock(Math.round(each.duration * 30), 30).slice(0, -3) : "";
    return el("div", { class: `video ${each.slug === slug ? "on" : ""}` },
      el("button", { type: "button", class: "enter", "aria-label": each.title, "aria-current": each.slug === slug ? "page" : undefined, onclick: () => each.slug !== slug && go(each.slug) }, el("span", { class: "sheet-of" }, picture, long ? el("span", { class: "long" }, long) : null), el("span", { class: "name" }, each.title)),
      iconButton("more", `Options for ${each.title}`, (event) => openMenu(event.currentTarget, [
        { label: "Rename", icon: "pen", pick: () => rename(each.title, (title) => work(each.slug, "rename", { title })) },
        { label: "Duplicate", icon: "copy", pick: () => work(each.slug, "duplicate", {}) },
        { label: "Move to the bin", icon: "trash", pick: () => work(each.slug, "discard", {}) },
      ]), { "data-tip": undefined }));
  });
  $("videos").replaceChildren(...rows);
  for (const { node } of pictures.values()) node.style.setProperty("--wide", node.clientWidth);
}

async function work(target, verb, body) {
  try {
    const made = await post(`api/v/${target}/${verb}`, body);
    if (verb === "duplicate") go(made.slug);
    if (verb === "discard") {
      toast("Moved to the studio's bin.");
      if (target === slug) go("");
    }
    if (verb === "rename" && target === slug) load();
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
    drawStrip();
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
  edit: { label: "Edit", icon: "pen", about: "Change the film, by hand or with Claude" },
  review: { label: "Review", icon: "eye", about: "Watch a rendered version and leave notes on it" },
};
const TABS = {
  design: { label: "Design", icon: "layers" },
  music: { label: "Music", icon: "music" },
  notes: { label: "Claude", icon: "chat" },
};
function drawPanelHead(shown = mode === "edit" ? tab : "notes") {
  const waiting = state?.notes.filter((note) => note.status === "fixed" || (note.by === "agent" && note.status === "open")).length ?? 0;
  const both = Boolean(desk.film && state?.versions.length);
  const now = MODES[mode];
  $("panel-head").replaceChildren(el("button", { type: "button", class: "mode", "aria-haspopup": "menu", "aria-label": `Mode: ${now.label}`, disabled: !both, onclick: (event) => openMenu(event.currentTarget, Object.entries(MODES).map(([name, each]) => ({ ...each, on: name === mode, pick: () => setMode(name) }))) }, icon(now.icon), el("span", {}, now.label), both ? icon("down", 14) : null), el("span", { class: `presence ${listening ? "on" : ""}` }, listening ? "Claude is here" : ""));
  const names = mode !== "edit" ? [] : isPoster() ? ["design", "notes"] : ["design", "music", "notes"];
  $("tabs").hidden = !names.length;
  $("tabs").replaceChildren(...names.map((name) => el("button", { type: "button", "aria-label": TABS[name].label, "aria-pressed": name === shown, onclick: () => setTab(name) }, icon(TABS[name].icon), name === shown ? el("span", {}, TABS[name].label) : null, name === "notes" && waiting ? el("i", { class: "num" }, String(waiting)) : null)));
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
    showExport(made);
  } catch (reason) {
    toast(reason.message);
  }
}

function drawTop() {
  const dark = document.documentElement.dataset.theme === "dark";
  const versions = state?.versions ?? [];
  const approved = current && state.approved === current.v;
  const rail = stored("rail", true);
  const panel = stored("panel", true);
  const review = mode === "review";
  $("left-tools").className = `corner ${rail ? "" : "matte"}`;
  $("right-tools").className = `corner ${panel ? "" : "matte"}`;
  $("left-tools").replaceChildren(
    iconButton("left", rail ? "Hide the list" : "Show the list", () => setPane("rail", !rail), { "aria-expanded": rail }),
    iconButton("plus", "New", () => desk.choices && newVideo(go)));
  if (review) {
    $("tools").replaceChildren(current ? el("div", { class: "pill matte" },
      word(`Version ${current.v}`, (event) => openMenu(event.currentTarget, versions.toReversed().map((each) => ({ label: `Version ${each.v}: ${each.summary}`, on: each.v === current.v, pick: () => { showVersion(each.v); draw(); } }))), { menu: true }),
      el("i", { class: "divider" }),
      word(approved ? "Approved" : "Approve", () => act({ kind: "approve", v: approved ? null : current.v }), { icon: approved ? "check" : undefined })) : "", el("div", { id: "progress" }));
  } else if ($("tools").dataset.kind !== `${desk.film?.kind}`) {
    drawTools(askClaude);
  }
  $("tools").dataset.kind = review ? "review" : `${desk.film?.kind}`;
  $("progress")?.replaceChildren(rendering !== null ? el("span", { class: "chip matte rendering", style: `--done:${rendering}%` }, `Rendering ${rendering}%`) : "");
  $("right-tools").replaceChildren(
    desk.film && !isPoster() ? iconButton("film", "Render a version", startRender, { disabled: !stale() || rendering !== null }) : "",
    iconButton("download", "Export", exportNow, { disabled: rendering !== null || !(desk.film || current) }),
    iconButton(dark ? "sun" : "moon", dark ? "Light theme" : "Dark theme", () => {
      if (dark) delete document.documentElement.dataset.theme;
      else document.documentElement.dataset.theme = "dark";
      try { localStorage.setItem("narro.theme", dark ? "light" : "dark"); } catch { /* not kept */ }
      drawTop();
      drawTracks();
    }),
    el("i", { class: "divider" }),
    iconButton("right", panel ? "Hide the panel" : "Show the panel", () => setPane("panel", !panel), { "aria-expanded": panel }));
}

function drawTransport() {
  const off = { disabled: !current };
  $("transport").replaceChildren(
    iconButton("back", "Back one frame (←)", () => step(-1), off),
    iconButton(video.paused ? "play" : "pause", video.paused ? "Play (Space)" : "Pause (Space)", togglePlay, off),
    iconButton("next", "Forward one frame (→)", () => step(1), off),
    iconButton("loop", "Loop the note's range (L)", () => { looping = !looping; drawTransport(); }, { "aria-pressed": looping, ...off }),
    word(`${video.playbackRate}×`, (event) => openMenu(event.currentTarget, SPEEDS.map((speed) => ({ label: `${speed}×`, on: speed === video.playbackRate, pick: () => { video.defaultPlaybackRate = video.playbackRate = speed; drawTransport(); } }))), { kind: "quiet", disabled: !current }),
    iconButton(video.muted ? "mute" : "sound", video.muted ? "Sound on (M)" : "Sound off (M)", () => { video.muted = !video.muted; drawTransport(); }, off),
    state?.versions.length > 1 ? iconButton("swap", current.v === state.versions.at(-1).v ? "See the version before (C)" : "See the newest version (C)", compare) : "",
    el("div", { class: "time", id: "time" }),
    el("div", { class: "space" }),
    draft.drawing.length ? iconButton("undo", "Undo the last stroke", () => { draft.drawing.pop(); drawTransport(); paint(); }) : "",
    ...(tool ? Object.entries(COLORS).map(([value, name]) => el("button", { type: "button", class: "dot", style: `--pen:${value}`, "aria-label": name, "aria-pressed": value === color, onclick: () => { color = value; drawTransport(); } }, el("i"))) : []),
    ...Object.entries(TOOLS).map(([name, label]) => iconButton(name, label, () => choose(name), { "aria-pressed": tool === name, ...off })),
  );
  ink.classList.toggle("drawing", Boolean(tool));
  drawTime();
}

function drawTime() {
  if (!current || mode !== "review") return;
  const frame = frameNow();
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
  if (on && replying !== note.id) {
    if (note.status === "fixed" && note.frame !== null && note.v) {
      acts.push(word(before ? "See the fix" : "See before", stop(() => {
        const target = before ? state.versions.find((each) => each.v === note.fixed_in) : version;
        showVersion(target.v, Math.round((note.frame / version.fps) * target.fps));
        draw();
      })));
    }
    if (note.status !== "done") acts.push(word("Done", stop(() => act({ kind: "status", note: note.id, status: "done" }))));
    else acts.push(word("Reopen", stop(() => act({ kind: "status", note: note.id, status: "open" }))));
    acts.push(word("Reply", stop(() => { replying = note.id; replyText = ""; drawNotes(); $("reply").focus(); })));
    if (note.by === "person" && !note.replies.length) acts.push(word("Delete", stop(() => act({ kind: "delete", note: note.id })), { kind: "quiet" }));
  }
  return el("article", { class: `card ${note.status} ${on ? "on" : ""}`, tabindex: 0, onclick: () => !getSelection().toString() && open(note), onkeydown: (event) => event.key === "Enter" && event.target === event.currentTarget && open(note) },
    el("div", { class: "line" }, el("span", {}, note.by === "agent" ? "Claude" : "You"), el("time", {}, where), el("span", { class: "space" }), el("span", {}, status)),
    el("div", { class: "say" }, note.text),
    ...note.replies.map((reply) => el("div", { class: "reply" }, el("div", { class: "line" }, reply.by === "agent" ? "Claude" : "You"), el("div", { class: "say" }, reply.text))),
    replying === note.id ? replyBox(note) : null,
    acts.length ? el("div", { class: "acts" }, ...acts) : null,
  );
}

function replyBox(note) {
  const save = () => {
    const text = replyText.trim();
    if (!text) return;
    replying = null;
    replyText = "";
    act({ kind: "reply", id: id(), note: note.id, text });
  };
  const area = el("textarea", { id: "reply", placeholder: "Reply", "aria-label": "Reply", oninput: (event) => (replyText = event.target.value), onkeydown: (event) => {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) save();
    if (event.key === "Escape") { replying = null; replyText = ""; drawNotes(); }
  } });
  area.value = replyText;
  return el("div", { class: "reply", onclick: (event) => event.stopPropagation() }, area, el("div", { class: "row" }, el("div", { class: "space" }), word("Cancel", () => { replying = null; replyText = ""; drawNotes(); }, { kind: "quiet" }), word("Reply", save)));
}

function drawNotes() {
  const list = $("notes");
  const top = list.scrollTop;
  const typing = document.activeElement?.id === "reply" ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
  const rank = { open: 0, fixed: 0, done: 1 };
  const time = (note) => (note.frame === null ? -1 : note.frame / versionOf(note.v).fps);
  const notes = [...(state?.notes ?? [])].sort((a, b) => rank[a.status] - rank[b.status] || time(a) - time(b));
  list.replaceChildren(
    editing() ? (notes.length ? "" : el("div", { class: "empty" }, "Ask Claude for anything here: a note keeps the moment and the layer you are on.")) : current ? el("div", { class: "version" }, el("b", {}, `Version ${current.v}. `), current.summary) : el("div", { class: "empty" }, state ? "Not rendered yet." : "Press New to start a video or a poster."),
    ...notes.map(card),
  );
  list.scrollTop = top;
  if (typing) {
    $("reply")?.focus();
    $("reply")?.setSelectionRange(...typing);
  }
}

function drawComposer() {
  const holder = $("composer");
  if (!current && !editing()) return holder.replaceChildren();
  let area = $("write");
  if (!area) {
    area = el("textarea", { id: "write", placeholder: "What should change?", "aria-label": "What should change?", onfocus: begin, oninput: (event) => { draft.text = event.target.value; }, onkeydown: (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) saveNote();
      if (event.key === "Escape") area.blur();
    } });
    holder.replaceChildren(el("div", { class: "box" }, area, el("div", { class: "row", id: "where" })), el("div", { id: "sender" }));
  }
  if (area.value !== draft.text) area.value = draft.text;
  const { fps } = versionOf(draft.v ?? (editing() ? 0 : current.v));
  const pinned = draft.frame !== null && !draft.whole;
  const where = draft.whole ? "Whole video" : pinned ? clock(draft.frame, fps) + (draft.end ? ` – ${clock(draft.end, fps)}` : "") : null;
  $("where").replaceChildren(
    where ? el("span", { class: "chip" }, isPoster() && !draft.whole ? `Page ${Math.floor(desk.now) + 1}` : where) : "",
    draft.layer ? el("span", { class: "chip" }, draft.layer) : "",
    pinned ? iconButton("x", "Unpin from this moment", clearDraft) : "",
    pinned ? word("Until here", () => markRange("end"), { kind: "quiet" }) : draft.whole ? "" : word("Whole video", () => { draft.whole = true; drawComposer(); area.focus(); }, { kind: "quiet" }),
    draft.whole ? iconButton("x", "Pin to a moment instead", clearDraft) : "",
    el("div", { class: "space" }),
    word("Add note", saveNote),
  );
  const unsent = state.notes.some((note) => !note.sent);
  $("sender").replaceChildren(unsent ? word("Send to Claude", () => {
    act({ kind: "send" });
    toast(listening ? "Sent. Claude is reading your notes." : "Saved. Claude is not listening now, so ask in the chat to read them.");
  }, { kind: "solid send" }) : "");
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
  drawPanelHead();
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
new ResizeObserver(drawStrip).observe($("strip"));

addEventListener("keydown", (event) => {
  document.documentElement.dataset.input = "keyboard";
  if (event.key === "Escape") {
    $("menu").hidden = true;
    if (tool) choose(tool);
  }
  if ($("dialog").open || event.target.closest?.("textarea, input")) return;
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
  };
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    if (event.type === "presence") {
      listening = event.listening;
      drawPanelHead($("design").hidden ? ($("music").hidden ? "notes" : "music") : "design");
    }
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
  server = state = current = selected = replying = rendering = wanted = null;
  draft = emptyDraft();
  tool = null;
  replyText = "";
  pause();
  enterFilm(slug);
  if (!slug) {
    await loadVideos();
    const [first] = videos;
    if (first) {
      history.replaceState(null, "", api(`v/${first.slug}`));
      return enter();
    }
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
for (const name of ["rail", "panel"]) document.body.classList.toggle(`no-${name}`, !stored(name, true));
if (window.__TAURI_INTERNALS__) document.documentElement.dataset.app = "mac";
document.body.dataset.guides = "off";
document.body.dataset.mode = mode;
desk.choices = await fetch(api("api/choices")).then((answer) => answer.json());
listen();
enter();
