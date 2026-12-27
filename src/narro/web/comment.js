/* The select and comment tools canvae, folio and narro share, on narro's picture. With Region chosen the input stays beside the pointer, through a drag as well, and rests where the pointer lets go; a drag takes a box, a click takes the layer under it, or the point on blank space. Pen, Box and Arrow draw on the picture, in the colour and thickness of the second row, and one input stands beside all marks of a comment until it is sent. With such a tool on, letters are words for the comment, and Space in the empty input puts the tool down. Enter sends, with words or, once something is marked, without. A press elsewhere sends what was written about a box, or drops an empty one; marks stay. */
import { $, api, el, icon, iconButton, id, toast, within, word } from "./ui.js";

export const TOOLS = {
  cursor: { label: "Select (V)", icon: "pointer", key: "v" },
  region: { label: "Region: drag a box, or point and type, to comment (R)", icon: "region", key: "r" },
  pen: { label: "Pen (P)", icon: "pen", key: "p" },
  box: { label: "Box (B)", icon: "box", key: "b" },
  arrow: { label: "Arrow (A)", icon: "arrow", key: "a" },
  eraser: { label: "Eraser: touch a mark to remove it (E)", icon: "eraser", key: "e" },
};
const DRAWS = ["pen", "box", "arrow"];
/* The thickness is in thousandths of the picture's longer side, so a mark is as thick on the still an agent gets. */
const ink = { colour: "#cc7c5e", width: 4 };
const TINY = 4;
const REACH = 9;
const SVG = "http://www.w3.org/2000/svg";

/* What the page tells about the picture: `frame()` its box on the screen and its size, `moment()` the version and frame on it, `boxes()` the layers seen on it from the top, `open()` the open comment when it is of this moment, `slug()`, `stop()`, `send(note)`, `drawn()` when a tool or a draft changed. */
let host;
export let tool = "cursor";
export let draft = null;
let live = null;
const pointer = { x: -1, y: -1 };
const sketch = el("div", { class: "sketch", "data-tool": "cursor" });
const bar = el("section", { id: "comment-bar", role: "dialog", "aria-label": "New comment", hidden: true });
const kept = { text: "", files: [] };

export function setup(given) {
  host = given;
  document.body.append(bar);
  bar.append(inputBar(kept, { label: "What should change here?", placeholder: "Type a comment, or drag a box", verb: "Send", done: send, wrote, bare: ready, leave: putDown }));
  const options = $("ink");
  options.addEventListener("adnotae-option", ({ detail }) => {
    ink[detail.name] = detail.value;
    host.drawn();
  });
  options.addEventListener("adnotae-send-now", send);
  options.addEventListener("adnotae-finish", putDown);
}
/* The sketch lies over whichever picture is shown. */
export function over(holder) {
  if (sketch.parentNode !== holder) holder.append(sketch);
  discard();
  setTool("cursor");
}

export function setTool(next) {
  tool = next;
  sketch.dataset.tool = next;
  if (next !== "cursor") host.stop();
  draw();
  host.drawn();
}
export const toolButtons = (names) => names.map((name) => iconButton(TOOLS[name].icon, TOOLS[name].label, () => setTool(name), { "aria-pressed": tool === name, "data-tool-button": name }));
export const writing = () => Boolean(kept.text.trim() || kept.files.length || draft?.marks.length);
/* Something is marked, so the comment needs no words. */
const ready = () => Boolean(draft?.marks.length || (draft?.region && !draft.typed));
/* The second row while a tool draws. */
export function drawInk() {
  const shown = DRAWS.includes(tool) ? { label: "Drawing options", items: [{ kind: "colour", value: ink.colour }, { kind: "width", value: ink.width }], send: ready() } : null;
  $("ink").shown = shown;
}
function putDown() {
  discard();
  setTool("cursor");
}
export function undoMark() {
  if (!draft) return false;
  if (draft.marks.length) draft.marks.pop();
  else if (draft.region) draft.region = null;
  else return false;
  draw();
  host.drawn();
  return true;
}

/* ---- a comment being written belongs to the moment it was begun on */
function start(spot) {
  if (draft) return;
  draft = { ...host.moment(), region: null, point: null, layer: null, marks: [], at: pointOf(pointer), ...spot };
  draw();
  host.drawn();
}
function discard() {
  draft = null;
  live = null;
  Object.assign(kept, { text: "", files: [] });
  bar.firstChild?.refresh();
  if (host) draw();
}
function send() {
  const text = kept.text.trim();
  if (!text && !kept.files.length && !ready()) return;
  if (!draft) start(spotAt());
  const { v, frame, end, region, point, layer, marks } = draft;
  host.send({ kind: "note", id: id(), v, frame, end, text, region, point, layer, drawing: marks, place: placeText(draft), files: kept.files.map((file) => file.file), pictures: [...kept.files] });
  discard();
  host.drawn();
}
/* The first letter begins a comment on what the pointer is at; taking the last one away lets the input go on with it. */
function wrote() {
  if (!draft) start({ ...spotAt(), typed: true });
  else if (draft.typed && !kept.text && !kept.files.length) {
    draft = null;
    draw();
    host.drawn();
  }
}
function leave() {
  if (kept.text.trim() || kept.files.length) send();
  else discard();
  host.drawn();
}

/* ---- pointing */
const size = () => host.frame();
function pointOf({ x, y }) {
  const box = size();
  return [(x - box.left) / box.width, (y - box.top) / box.height];
}
const inside = ([x, y]) => x >= 0 && y >= 0 && x <= 1 && y <= 1;
const holds = ([bx, by, bw, bh], [x, y]) => x >= bx && x <= bx + bw && y >= by && y <= by + bh;
/* A backdrop is not what someone points at: a layer that fills the frame is left out. */
const layerAt = (point) => host.boxes().find((each) => each.box[2] * each.box[3] < 0.9 && holds(each.box, point)) ?? null;
function spotAt() {
  const point = pointOf(pointer);
  if (!inside(point)) return {};
  const hit = layerAt(point);
  return { point, region: hit?.box ?? null, layer: hit?.id ?? null };
}
const span = ([ax, ay], [bx, by]) => [Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)];

sketch.addEventListener("pointerdown", (event) => {
  if (event.button || tool === "cursor" || (tool === "eraser" && !draft)) return;
  event.preventDefault();
  host.stop();
  const now = host.moment();
  if (draft && (draft.v !== now.v || draft.frame !== now.frame)) leave();
  live = { points: [pointOf({ x: event.clientX, y: event.clientY })], from: [event.clientX, event.clientY], far: 0 };
  const move = (next) => {
    const point = pointOf({ x: next.clientX, y: next.clientY });
    live.far = Math.max(live.far, Math.hypot(next.clientX - live.from[0], next.clientY - live.from[1]));
    if (tool === "pen" || tool === "eraser") live.points.push(point);
    else live.points[1] = point;
    draw();
  };
  const up = () => {
    removeEventListener("pointermove", move);
    removeEventListener("pointerup", up);
    finish(live);
  };
  addEventListener("pointermove", move);
  addEventListener("pointerup", up);
  draw();
});
const kind = (point) => point.map((value) => within(value, 0, 1));
function finish({ points, far }) {
  live = null;
  const [first] = points;
  const last = points.at(-1);
  if (tool === "eraser") {
    erase(points);
  } else if (tool === "region") {
    const tiny = far < TINY;
    const hit = tiny ? layerAt(first) : null;
    const box = tiny ? hit?.box ?? null : span(kind(first), kind(last));
    start({});
    Object.assign(draft, { typed: false, at: last, region: box, point: tiny ? first : null, layer: hit?.id ?? (box && !tiny ? layerAt([box[0] + box[2] / 2, box[1] + box[3] / 2])?.id : null) ?? null });
  } else if (far >= TINY || tool === "pen") {
    const fresh = !draft;
    start({});
    const marks = points.length > 1 ? points : [first, [first[0] + 0.002, first[1] + 0.002]];
    draft.marks.push({ type: tool, color: ink.colour, width: ink.width, points: marks.slice(0, 4000).map(kind) });
    draft.typed = false;
    if (fresh || covered(draft.marks.at(-1))) draft.at = last;
    draft.layer ??= layerAt([(first[0] + last[0]) / 2, (first[1] + last[1]) / 2])?.id ?? null;
  }
  draw();
  host.drawn();
  if (draft) field().focus({ preventScroll: true });
}
function erase(path) {
  if (!draft) return;
  const { width, height } = size();
  const px = ([x, y]) => [x * width, y * height];
  const near = ([x, y], [ax, ay], [bx, by]) => {
    const dx = bx - ax;
    const dy = by - ay;
    const t = dx || dy ? within(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1) : 0;
    return Math.hypot(x - ax - t * dx, y - ay - t * dy) <= REACH;
  };
  const trail = [];
  for (const [index, point] of path.entries()) {
    const [ax, ay] = px(path[Math.max(0, index - 1)]);
    const [bx, by] = px(point);
    const steps = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / (REACH / 2)));
    for (let step = 1; step <= steps; step += 1) trail.push([ax + ((bx - ax) * step) / steps, ay + ((by - ay) * step) / steps]);
  }
  const touched = (mark) => {
    const points = mark.points.map(px);
    if (mark.type === "box") {
      const [x, y, w, h] = span(points[0], points.at(-1));
      return trail.some((spot) => holds([x - REACH, y - REACH, w + REACH * 2, h + REACH * 2], spot));
    }
    return trail.some((spot) => points.slice(1).some((point, index) => near(spot, points[index], point)));
  };
  const hit = draft.marks.filter(touched);
  if (hit.length) {
    const gone = path.length === 1 ? hit.slice(-1) : hit;
    draft.marks = draft.marks.filter((mark) => !gone.includes(mark));
  } else if (draft.region && trail.some(([x, y]) => holds(draft.region, [x / width, y / height]))) {
    draft.region = null;
  }
  if (!draft.marks.length && !draft.region && !draft.point && !kept.text) discard();
}

/* ---- drawing: the open comment and the one being written. A box or a point pointed at, and a mark from before marks had a thickness, are in the inverse of what lies under them */
function shape(name, props) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(props)) node.setAttribute(key, value);
  return node;
}
export function draw() {
  if (!host) return;
  const open = host.open();
  // With nothing to draw nothing is measured either: this runs with every frame the film plays.
  if (!open && !draft && !live) {
    if (sketch.firstChild) sketch.replaceChildren();
    return placeBar();
  }
  const { width, height } = size();
  if (!width) return;
  const layers = ["tints", "inks", "colours"].map((name) => shape("svg", { class: name, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" }));
  const [tints, inks, colours] = layers;
  const area = ([x, y, w, h]) => {
    const props = { x: x * width, y: y * height, width: w * width, height: h * height };
    tints.append(shape("rect", props));
    inks.append(shape("rect", { ...props, class: "area" }));
  };
  const mark = ({ type, points, color, width: thick }) => {
    const on = thick ? colours : inks;
    const wide = thick ? thickness(thick) : 2;
    const look = thick ? { style: `stroke:${color};stroke-width:${wide}` } : {};
    const wing = 6 + wide * 3;
    const spots = points.map(([x, y]) => [x * width, y * height]);
    const [ax, ay] = spots[0];
    const [bx, by] = spots.at(-1);
    if (type === "box") {
      const [x, y, w, h] = span([ax, ay], [bx, by]);
      on.append(shape("rect", { x, y, width: w, height: h, ...look }));
    } else if (type === "arrow") {
      const angle = Math.atan2(by - ay, bx - ax);
      const tip = (turn) => `${bx - wing * Math.cos(angle - turn)},${by - wing * Math.sin(angle - turn)}`;
      on.append(shape("line", { x1: ax, y1: ay, x2: bx, y2: by, ...look }), shape("polyline", { points: `${tip(0.45)} ${bx},${by} ${tip(-0.45)}`, ...look }));
    } else {
      on.append(shape("polyline", { points: spots.map((spot) => spot.join(",")).join(" "), ...look }));
    }
  };
  const whole = (note, marks) => {
    if (note.region) area(note.region);
    else if (note.point && !marks.length) inks.append(shape("circle", { class: "ring", cx: note.point[0] * width, cy: note.point[1] * height, r: 6 }), shape("circle", { class: "dot", cx: note.point[0] * width, cy: note.point[1] * height, r: 1.75 }));
    marks.forEach(mark);
  };
  if (open) whole(open, open.drawing);
  const now = host.moment();
  if (draft && draft.v === now.v && draft.frame === now.frame) whole(draft, draft.marks);
  if (live && live.points.length > 1) {
    if (tool === "region") area(span(kind(live.points[0]), kind(live.points.at(-1))));
    else if (tool !== "eraser") mark({ type: tool, color: ink.colour, width: ink.width, points: live.points });
  }
  sketch.replaceChildren(...layers);
  placeBar();
}

/* ---- the input: at the pointer while it waits, beside what was taken once a comment has begun */
const field = () => bar.querySelector("textarea");
const bounds = (marks) => {
  const xs = marks.flatMap((mark) => mark.points.map(([x]) => x));
  const ys = marks.flatMap((mark) => mark.points.map(([, y]) => y));
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
};
const thickness = (width) => (width / 1000) * Math.max(size().width, size().height);
/* Whether a mark lies under the input as it stands. */
function covered(mark) {
  if (bar.hidden) return true;
  const box = size();
  const [x, y, w, h] = bounds([mark]);
  const stands = bar.getBoundingClientRect();
  return box.left + x * box.width < stands.right && box.left + (x + w) * box.width > stands.left && box.top + y * box.height < stands.bottom && box.top + (y + h) * box.height > stands.top;
}
/* 16 px right of the pointer and 14 below, on its other side where the free part of the window ends. */
function besideCursor({ x, y }) {
  const { offsetWidth: w, offsetHeight: h } = bar;
  const panel = $("talk").getBoundingClientRect();
  const right = x + 16 + w <= (panel.width ? panel.left : innerWidth) - 8;
  const below = y + 14 + h <= innerHeight - 8;
  return [Math.max(8, right ? x + 16 : x - 16 - w), Math.max(8, below ? y + 14 : y - 14 - h)];
}
function placeBar() {
  const waiting = tool === "region" && (!draft || Boolean(live));
  if (bar.classList.contains("following") !== waiting) bar.classList.toggle("following", waiting);
  if (!waiting && !draft) {
    if (bar.hidden) return;
    if (bar.contains(document.activeElement)) document.activeElement.blur();
    bar.hidden = true;
    return;
  }
  const now = host.moment();
  const here = draft && draft.v === now.v && draft.frame === now.frame;
  const onPicture = live || document.elementFromPoint(pointer.x, pointer.y)?.closest("#scene, #stage, #comment-bar");
  const shown = waiting ? onPicture : here;
  const was = !bar.hidden;
  bar.hidden = !shown;
  if (!shown) return;
  bar.firstChild.refresh();
  field().placeholder = waiting ? "Type a comment, or drag a box" : "What should change here?";
  const box = size();
  const [left, top] = besideCursor(waiting ? pointer : { x: box.left + draft.at[0] * box.width, y: box.top + draft.at[1] * box.height });
  Object.assign(bar.style, { left: `${left}px`, top: `${top}px` });
  const elsewhere = document.activeElement?.matches?.("input, textarea") && !bar.contains(document.activeElement) && document.activeElement.value;
  if (!was && !elsewhere) field().focus({ preventScroll: true });
}
for (const name of ["pointermove", "pointerdown", "pointerup"]) addEventListener(name, (event) => {
  Object.assign(pointer, { x: event.clientX, y: event.clientY });
  if (host && tool === "region" && (!draft || live)) placeBar();
}, true);
/* The first letter with a tool that comments goes into the input, which it opens; Space puts the tool down. */
addEventListener("keydown", (event) => {
  if (!host || !["region", ...DRAWS].includes(tool) || event.metaKey || event.ctrlKey || event.altKey) return;
  if (document.activeElement?.matches?.("input, textarea, select") || $("dialog").open || !$("menu").hidden) return;
  const composes = event.isComposing || event.keyCode === 229;
  if (event.key === " " && !composes) {
    if (!kept.text && !kept.files.length) {
      event.preventDefault();
      event.stopImmediatePropagation();
      return putDown();
    }
  } else if (event.key.length !== 1 && !composes) return;
  if (!draft) {
    if (!inside(pointOf(pointer))) return;
    start({ ...spotAt(), typed: true });
  }
  event.stopImmediatePropagation();
  field().focus({ preventScroll: true });
}, true);
addEventListener("resize", () => host && placeBar());
addEventListener("pointerdown", (event) => {
  if (!draft || event.button || event.shiftKey || bar.contains(event.target) || event.target.closest?.("[data-tool-button], #menu, #ink")) return;
  if (draft.marks.length || (tool !== "cursor" && sketch.contains(event.target))) return;
  leave();
}, true);
export const busyTool = () => Boolean(draft) || tool !== "cursor";
/* Whether the key was for the tools. */
export function toolKey(event) {
  if (event.key === "Escape") {
    if (!busyTool()) return false;
    putDown();
    return true;
  }
  if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return false;
  const name = Object.keys(TOOLS).find((each) => TOOLS[each].key === event.key.toLowerCase());
  if (!name) return false;
  setTool(name);
  return true;
}

/* ---- where it is, in words an agent can act on (folio, packages/core/src/commentplace.ts) */
function placeText({ region, point, marks }) {
  const { w, h } = size();
  const at = region ?? (marks.length ? bounds(marks) : point ? [...point, 0, 0] : null);
  if (!at) return `the whole frame (${w} x ${h})`;
  const n = Math.round;
  const across = ([x, , bw]) => `x ${n(x * w)} to ${n((x + bw) * w)}`;
  const down = ([, y, , bh]) => `y ${n(y * h)} to ${n((y + bh) * h)}`;
  const third = (value, names) => names[within(Math.floor(value * 3), 0, 2)];
  const row = third(at[1] + at[3] / 2, ["upper", "middle", "lower"]);
  const column = third(at[0] + at[2] / 2, ["left", "centre", "right"]);
  const part = row === "middle" && column === "centre" ? "centre" : `${row} ${column}`;
  const parts = [`${at[2] || at[3] ? `box ${across(at)}, ${down(at)}` : `point x ${n(at[0] * w)}, y ${n(at[1] * h)}`} on a ${w} x ${h} frame, ${part}`];
  if (point && (at[2] || at[3])) parts.push(`pointed at x ${n(point[0] * w)}, y ${n(point[1] * h)}`);
  const boxes = host.boxes();
  if (!boxes.length) return parts.join("; ");
  const touches = ({ box }) => at[0] <= box[0] + box[2] && at[0] + at[2] >= box[0] && at[1] <= box[1] + box[3] && at[1] + at[3] >= box[1];
  const under = boxes.filter(touches);
  parts.push(under.length ? `over ${under.slice(0, 6).map((each) => `${each.id} (${across(each.box)}, ${down(each.box)})`).join(", ")}` : "on blank space");
  if (!under.length) {
    const near = boxes.map(({ id: name, box }) => {
      const side = Math.max(box[0] - at[0] - at[2], at[0] - box[0] - box[2]) * w;
      const above = Math.max(box[1] - at[1] - at[3], at[1] - box[1] - box[3]) * h;
      return above >= side ? { name, gap: above, where: box[1] > at[1] ? "below" : "above" } : { name, gap: side, where: box[0] > at[0] ? "right of" : "left of" };
    }).sort((a, b) => a.gap - b.gap).slice(0, 3);
    parts.push(`nearest: ${near.map((each) => `${each.name} ${n(each.gap)} px ${each.where} it`).join(", ")}`);
  }
  return parts.join("; ");
}

/* ---- the one input bar: a comment here, a new one in the panel, and a reply. `held` keeps its words and files while the page is drawn again. */
export function inputBar(held, { label, placeholder, verb, done, wrote, name, bare = () => false, leave: away }) {
  const chips = el("div", { class: "files", hidden: true });
  const text = el("textarea", { rows: 1, id: name, "aria-label": label, placeholder, oninput: () => {
    held.text = text.value;
    wrote?.();
    refresh();
  }, onpaste: (event) => {
    const files = [...event.clipboardData.files];
    if (!files.length) return;
    event.preventDefault();
    add(files);
  }, onkeydown: (event) => {
    if (event.key === "Escape" && !bar.contains(text)) text.blur();
    /* An input method picks a word with Space and Enter; 229 is its key where isComposing is not set yet. */
    if (event.isComposing || event.keyCode === 229) return;
    if (event.key === " " && away && !text.value && !held.files.length) {
      event.preventDefault();
      event.stopPropagation();
      return away();
    }
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    done();
  } });
  const picker = el("input", { type: "file", multiple: true, hidden: true, onchange: () => add([...picker.files]) });
  const go = word(verb, () => done());
  const add = async (files) => {
    wrote?.();
    for (const file of files) {
      try {
        const answer = await fetch(api(`api/v/${host.slug()}/attach?name=${encodeURIComponent(file.name || "picture.png")}`), { method: "POST", body: file });
        const made = await answer.json();
        if (!answer.ok) throw new Error(made.error);
        held.files.push(made);
      } catch (reason) {
        toast(reason.message);
      }
    }
    refresh();
  };
  const refresh = () => {
    if (text.value !== held.text) text.value = held.text;
    chips.hidden = !held.files.length;
    chips.replaceChildren(...held.files.map((file) => el("span", {}, file.image ? el("img", { src: fileAt(file), alt: "" }) : null, el("i", {}, file.name), iconButton("x", `Remove ${file.name}`, () => {
      held.files.splice(held.files.indexOf(file), 1);
      refresh();
    }, { "data-tip": undefined }))));
    go.disabled = !held.text.trim() && !held.files.length && !bare();
  };
  const node = el("div", { ondragover: (event) => event.preventDefault(), ondrop: (event) => {
    event.preventDefault();
    event.stopPropagation();
    add([...event.dataTransfer.files]);
  } }, chips, el("div", { class: "input-bar" }, iconButton("clip", "Attach files", () => picker.click(), { class: "icon small", "data-tip": undefined }), text, go, picker));
  node.refresh = refresh;
  refresh();
  return node;
}
export const fileAt = (file) => api(`attached/${host.slug()}/${file.file}`);
export const pictures = (files) => (files?.length ? el("div", { class: "pictures" }, ...files.map((file) => (file.image ? el("img", { src: fileAt(file), alt: file.name }) : el("span", {}, file.name)))) : null);
