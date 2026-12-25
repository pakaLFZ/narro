const ICONS = {
  play: '<path d="M6 4.5v15a1 1 0 0 0 1.5.86l12.5-7.5a1 1 0 0 0 0-1.72L7.5 3.64A1 1 0 0 0 6 4.5z"/>',
  pause: '<rect x="14" y="3" width="5" height="18" rx="1"/><rect x="5" y="3" width="5" height="18" rx="1"/>',
  back: '<path d="M18 5 8 12l10 7z"/><path d="M5 5v14"/>',
  next: '<path d="m6 5 10 7-10 7z"/><path d="M19 5v14"/>',
  pen: '<path d="M13 21h8"/><path d="M17 3a2.8 2.8 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/>',
  box: '<rect width="18" height="18" x="3" y="3" rx="2"/>',
  arrow: '<path d="M13 5h6v6"/><path d="M19 5 5 19"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M6.3 17.7l-1.4 1.4M19.1 4.9l-1.4 1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  sound: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="M16 9a5 5 0 0 1 0 6"/><path d="M19.4 18.4a9 9 0 0 0 0-12.8"/>',
  mute: '<path d="M11 5 6 9H3v6h3l5 4z"/><path d="m16 9 5 6M21 9l-5 6"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  loop: '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>',
  swap: '<path d="M8 3 4 7l4 4"/><path d="M4 7h16"/><path d="m16 21 4-4-4-4"/><path d="M20 17H4"/>',
};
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
const $ = (id) => document.getElementById(id);
const video = $("video");
const ink = $("ink");
const base = new URL(document.baseURI);
const api = (path) => new URL(path, base).href;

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

function emptyDraft() {
  return { frame: null, end: null, whole: false, text: "", drawing: [], v: null };
}

function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function keep(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* a private window keeps nothing */
  }
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

function icon(name, size = 16) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [key, value] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(key, value);
  svg.innerHTML = ICONS[name];
  return svg;
}

const iconButton = (name, label, onclick, extra = {}) => el("button", { type: "button", class: "icon", "aria-label": label, "data-tip": label, onclick, ...extra }, icon(name));
const word = (label, onclick, extra = {}) => el("button", { type: "button", class: `word ${extra.kind ?? ""}`, onclick, disabled: extra.disabled, "aria-haspopup": extra.menu ? "menu" : undefined }, extra.icon ? icon(extra.icon, 14) : null, el("span", {}, label), extra.menu ? icon("down", 14) : null);
const id = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");

let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}

/* Actions are kept in the browser and shown at once; they travel to the server in order, behind the screen. */
const outboxKey = () => `rushes.outbox.${slug}`;
let sending = false;

function applyTo(view, op) {
  const note = view.notes.find((each) => each.id === op.note);
  if (op.kind === "note" && !view.notes.some((each) => each.id === op.id)) {
    view.notes.push({ id: op.id, by: "person", v: op.v, frame: op.frame, end: op.end, text: op.text, drawing: op.drawing, status: "open", fixed_in: null, replies: [], sent: false });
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
    const newest = state.versions.at(-1);
    if (newest && (!current || (newest.v !== newestBefore && current.v === newestBefore && !busy()))) showVersion(newest.v);
    else if (newest && newestBefore && newest.v !== newestBefore) toast(`Version ${newest.v} is ready.`);
    draw();
  } catch {
    /* the event stream reconnects and loads again */
  }
}

const busy = () => Boolean(draft.text.trim() || draft.drawing.length || replyText.trim());

/* Frames. A seek lands in the middle of a frame, so the frame shown is the frame named. */
const frameNow = () => (current ? Math.min(current.frames - 1, Math.floor((wanted ?? video.currentTime) * current.fps + 1e-3)) : 0);
const clock = (frame, fps) => {
  const seconds = frame / fps;
  return `${Math.floor(seconds / 60)}:${(seconds % 60).toFixed(2).padStart(5, "0")}`;
};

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
  video.pause();
  if (draft.whole || draft.frame !== null) return;
  draft.frame = frameNow();
  draft.v = current.v;
  drawComposer();
  drawTime();
}

function markRange(edge) {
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
  const op = { kind: "note", id: id(), v: draft.v ?? current.v, frame: draft.whole ? null : draft.frame, end: draft.end, text, drawing: draft.whole ? [] : draft.drawing };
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
  if (note.frame !== null) {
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
  const within = (value) => Math.min(1, Math.max(0, value));
  return [within((event.clientX - box.left) / box.width), within((event.clientY - box.top) / box.height)];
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
function openMenu(anchor, rows) {
  const menu = $("menu");
  menu.replaceChildren(...rows.map((row) => el("button", { type: "button", onclick: () => { menu.hidden = true; row.pick(); } }, el("span", {}, row.label), row.on ? icon("check", 14) : null)));
  menu.hidden = false;
  const box = anchor.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(box.left, innerWidth - menu.offsetWidth - 8))}px`;
  const below = box.bottom + 6;
  menu.style.top = `${below + menu.offsetHeight > innerHeight - 8 ? Math.max(8, box.top - 6 - menu.offsetHeight) : below}px`;
  menu.querySelector("button")?.focus();
}
addEventListener("pointerdown", (event) => {
  document.documentElement.dataset.input = "pointer";
  if (!$("menu").contains(event.target)) $("menu").hidden = true;
}, true);

async function videoMenu(event) {
  const anchor = event.currentTarget;
  try {
    const videos = await (await fetch(api("api/videos"))).json();
    openMenu(anchor, videos.map((each) => ({ label: each.title, on: each.slug === slug, pick: () => go(each.slug) })));
  } catch {
    toast("The list did not load. Try again.");
  }
}

function drawTop() {
  const dark = document.documentElement.dataset.theme === "dark";
  const versions = state?.versions ?? [];
  const approved = current && state.approved === current.v;
  $("top").replaceChildren(
    word(state?.title ?? "Videos", videoMenu, { menu: true }),
    current ? word(`Version ${current.v}`, (event) => openMenu(event.currentTarget, versions.toReversed().map((each) => ({ label: `Version ${each.v}: ${each.summary}`, on: each.v === current.v, pick: () => { showVersion(each.v); draw(); } }))), { menu: true, kind: "quiet" }) : "",
    el("div", { class: "space" }),
    rendering !== null ? el("span", { class: "word quiet" }, `Rendering, ${rendering}%`) : "",
    current ? word(approved ? "Approved" : "Approve", () => act({ kind: "approve", v: approved ? null : current.v }), { icon: approved ? "check" : undefined }) : "",
    iconButton(dark ? "sun" : "moon", dark ? "Light theme" : "Dark theme", () => {
      if (dark) delete document.documentElement.dataset.theme;
      else document.documentElement.dataset.theme = "dark";
      try { localStorage.setItem("rushes.theme", dark ? "light" : "dark"); } catch { /* not kept */ }
      drawTop();
    }),
  );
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
  if (!current) return;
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
  const marks = state.notes.filter((note) => note.frame !== null && (note.v === current.v || note.status !== "done"));
  $("marks").replaceChildren(...marks.map((note) => {
    const from = state.versions.find((version) => version.v === note.v);
    const left = Math.min(1, note.frame / from.fps / current.duration);
    const width = note.end ? Math.min(1 - left, (note.end - note.frame) / from.fps / current.duration) : 0;
    return el("button", { type: "button", class: `mark ${note.status} ${note.id === selected ? "on" : ""}`, style: `left:${left * 100}%;width:calc(${width * 100}% + 24px)`, "aria-label": `Note: ${note.text}`, onpointerdown: (event) => event.stopPropagation(), onclick: () => open(note) });
  }));
}

function card(note) {
  const version = state.versions.find((each) => each.v === note.v);
  const where = note.frame === null ? "Whole video" : clock(note.frame, version.fps) + (note.end ? ` – ${clock(note.end, version.fps)}` : "");
  const status = note.status === "fixed" ? `Fixed in version ${note.fixed_in}` : note.status === "done" ? "Done" : note.sent ? "" : "Not sent";
  const stop = (action) => (event) => { event.stopPropagation(); action(); };
  const on = note.id === selected;
  const before = current?.v === note.v;
  const acts = [];
  if (on && replying !== note.id) {
    if (note.status === "fixed" && note.frame !== null) {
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
  const time = (note) => (note.frame === null ? -1 : note.frame / state.versions.find((each) => each.v === note.v).fps);
  const notes = [...(state?.notes ?? [])].sort((a, b) => rank[a.status] - rank[b.status] || time(a) - time(b));
  list.replaceChildren(
    current ? el("div", { class: "version" }, el("b", {}, `Version ${current.v}. `), current.summary) : el("div", { class: "empty" }, state ? "Claude has not rendered this video yet." : "Choose a video."),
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
  if (!current) return holder.replaceChildren();
  let area = $("write");
  if (!area) {
    area = el("textarea", { id: "write", placeholder: "What should change?", "aria-label": "What should change?", onfocus: begin, oninput: (event) => { draft.text = event.target.value; }, onkeydown: (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) saveNote();
      if (event.key === "Escape") area.blur();
    } });
    holder.replaceChildren(el("div", { class: "box" }, area, el("div", { class: "row", id: "where" })), el("div", { id: "sender" }));
  }
  if (area.value !== draft.text) area.value = draft.text;
  const fps = state.versions.find((each) => each.v === draft.v)?.fps ?? current.fps;
  const pinned = draft.frame !== null && !draft.whole;
  const where = draft.whole ? "Whole video" : pinned ? clock(draft.frame, fps) + (draft.end ? ` – ${clock(draft.end, fps)}` : "") : null;
  $("where").replaceChildren(
    where ? el("span", { class: "chip" }, where) : "",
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
  document.title = state?.title ?? "rushes";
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
  if (event.target.closest?.("textarea") || event.metaKey || event.ctrlKey || event.altKey || !current) return;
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

function listen() {
  live = new EventSource(api("events"));
  live.onopen = () => {
    if (slug) flush();
  };
  live.onmessage = (message) => {
    const event = JSON.parse(message.data);
    if (event.type === "presence") listening = event.listening;
    if (event.slug !== slug) return;
    if (event.type === "changed" && !read(outboxKey(), []).length) load();
    if (event.type === "render") {
      rendering = event.percent;
      drawTop();
    }
  };
}

function go(next) {
  history.pushState(null, "", api(`v/${next}`));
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
  if (!slug) {
    const videos = await fetch(api("api/videos")).then((answer) => answer.json()).catch(() => []);
    const first = videos.find((each) => each.ready) ?? videos[0];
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
listen();
enter();
