/* The side panel: what the chosen layer is and how it moves, the music, and the forms. */
import { $, api, el, icon, iconButton, openMenu, post, toast, within, word } from "./ui.js";
import { change, desk, gesture, isPoster, layerOf, onChange, pick, pickedLayers, setMusic, short, toFrame, upload, valued } from "./film.js";
import { addKeys, addVoice, boxOf, duplicate, heard, removePicked, seek, stage, type } from "./edit.js";
import { layerHead } from "./tracks.js";

const EASE_WORDS = { linear: "Even", in: "Speeds up", out: "Slows down", inout: "Smooth", back: "Overshoots", bounce: "Bounces", elastic: "Springs", hold: "Holds, then jumps" };
const IN_WORDS = { fade: "Fade", rise: "Rise", drop: "Drop", left: "From the left", right: "From the right", pop: "Pop", zoom: "Zoom", blur: "Blur", wipe: "Wipe", words: "Word by word", type: "Typed" };
const LOOP_WORDS = { float: "Float", pulse: "Pulse", wiggle: "Wiggle", spin: "Spin", drift: "Slow zoom" };
const VOICES = { af_heart: "Heart, American", am_michael: "Michael, American", bf_emma: "Emma, British", bm_george: "George, British", zf_xiaobei: "Xiaobei, Chinese", zm_yunxi: "Yunxi, Chinese" };
const FONT_WORDS = ["", "PingFang SC", "Songti SC", "Kaiti SC", "Georgia", "Helvetica Neue", "Avenir Next", "Futura", "Didot", "Menlo", "Marker Felt"];
const SWATCHES = ["#111111", "#ffffff", "#ff2442", "#ff7a00", "#ffd60a", "#34c759", "#0a84ff", "#7d5cff"];

/* A section folds away under its title, and stays as it was left. */
const folded = new Set();
const heading = (label, ...tools) => el("div", { class: "section-head" }, el("button", { type: "button", class: "fold", "aria-expanded": !folded.has(label), onclick: (event) => {
  if (folded.has(label)) folded.delete(label);
  else folded.add(label);
  fold(event.currentTarget.closest(".tab"));
} }, icon("down", 13), el("span", {}, label)), el("span", { class: "space" }), ...tools);
const naming = (label, ...tools) => el("div", { class: "section-head named" }, el("span", {}, label), el("span", { class: "space" }), ...tools);
function fold(panel) {
  let away = false;
  for (const node of panel.children) {
    const button = node.classList.contains("section-head") && node.querySelector(".fold");
    if (button) {
      away = folded.has(button.textContent);
      button.setAttribute("aria-expanded", !away);
    } else {
      node.classList.toggle("folded", away);
    }
  }
}
const setting = (layer, set) => ({ do: "layer", id: layer.id, set });
const round = (value, digits) => Number(value.toFixed(digits));

/* A number to type, or to drag by its name. `edits` turns a value into the edits that set it. */
function number(label, value, { low, high, step = 1, digits = 0, unit = "" }, edits, key = null) {
  const shown = () => `${round(value, digits)}${unit}`;
  const field = el("input", { value: shown(), inputmode: "decimal", "aria-label": label, onfocus: () => field.select(), onchange: () => {
    const next = parseFloat(field.value);
    if (Number.isFinite(next)) change(edits(within(next, low, high)));
    else field.value = shown();
  }, onkeydown: (event) => {
    if (event.key === "Enter") field.blur();
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      value = within(parseFloat(field.value) + step * (event.shiftKey ? 10 : 1) * (event.key === "ArrowUp" ? 1 : -1), low, high);
      field.value = shown();
      change(edits(short(value)));
    }
  } });
  const name = el("span", { class: "scrub", onpointerdown: (event) => {
    if (event.button) return;
    event.preventDefault();
    const from = event.clientX;
    const work = gesture();
    const start = value;
    const move = (next) => {
      value = within(short(start + (next.clientX - from) * step * (next.shiftKey ? 5 : 1) * 0.5), low, high);
      field.value = shown();
      work.set(edits(value));
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", () => {
      removeEventListener("pointermove", move);
      work.done();
    }, { once: true });
  } }, label);
  return el("label", { class: "cell" }, name, field, key);
}

function chooser(label, value, options, set) {
  return el("button", { type: "button", class: "cell pick", "aria-haspopup": "menu", "aria-label": label, onclick: (event) => openMenu(event.currentTarget, Object.entries(options).map(([name, words]) => ({ label: words, on: name === (value ?? ""), pick: () => set(name) }))) }, el("span", {}, label), el("b", {}, options[value ?? ""] ?? value), icon("down", 12));
}

function toggles(label, value, options, set) {
  return el("div", { class: "cell seg", role: "group", "aria-label": label }, ...Object.entries(options).map(([name, words]) => el("button", { type: "button", "aria-pressed": name === String(value), onclick: () => set(name) }, words)));
}

function colour(label, value, edits, none = false) {
  let work = null;
  const field = el("input", { type: "color", value: (value ?? "#000000").slice(0, 7), "aria-label": label, oninput: () => {
    work ??= gesture();
    work.set(edits(field.value));
    well.style.setProperty("--colour", field.value);
  }, onchange: () => {
    work?.done();
    work = null;
  } });
  const well = el("span", { class: `well ${value ? "" : "none"}`, style: `--colour:${value ?? "transparent"}` }, field);
  return el("div", { class: "cell colour" }, el("span", {}, label), ...SWATCHES.slice(0, 5).map((swatch) => el("button", { type: "button", class: "swatch", style: `--colour:${swatch}`, "aria-label": `${label} ${swatch}`, "aria-pressed": swatch === value, onclick: () => change(edits(swatch)) })), none && value ? iconButton("x", `No ${label.toLowerCase()}`, () => change(edits(null))) : null, well);
}

function area(label, value, set, props = {}) {
  const field = el("textarea", { class: "field", "aria-label": label, rows: 2, spellcheck: "false", ...props, onchange: () => set(field.value) });
  field.value = value;
  return field;
}

/* ---- the chosen layer */
function keyButton(layer, name) {
  if (isPoster()) return null;
  const t = desk.now - layer.start;
  const keys = layer.keys?.[name];
  const here = keys?.some((key) => Math.abs(key.t - t) <= 0.5 / desk.film.fps);
  return el("button", { type: "button", class: `keyed ${here ? "here" : keys ? "some" : ""}`, "aria-label": here ? "Remove this keyframe" : "Keyframe here", onclick: (event) => {
    event.preventDefault();
    if (!here) return addKeys(layer, [name]);
    const left = keys.filter((key) => Math.abs(key.t - t) > 0.5 / desk.film.fps);
    change([setting(layer, left.length ? { [`keys.${name}`]: left } : { [`keys.${name}`]: null, [name]: keys[0].v })]);
  } }, icon("key", 11));
}

function motionCells(layer) {
  const at = (name) => stage?.valueOf(layer, name, desk.now - layer.start) ?? 0;
  const set = (name, times = 1) => (value) => [setting(layer, valued(stage, layer, name, value / times))];
  return el("div", { class: "cells" },
    number("X", at("x"), { low: -10000, high: 10000 }, set("x"), keyButton(layer, "x")),
    number("Y", at("y"), { low: -10000, high: 10000 }, set("y"), keyButton(layer, "y")),
    number("Scale", at("scale") * 100, { low: 0, high: 5000, unit: "%" }, set("scale", 100), keyButton(layer, "scale")),
    number("Turn", at("rotation"), { low: -36000, high: 36000, unit: "°" }, set("rotation"), keyButton(layer, "rotation")),
    number("Opacity", at("opacity") * 100, { low: 0, high: 100, unit: "%" }, set("opacity", 100), keyButton(layer, "opacity")),
    number("Blur", at("blur"), { low: 0, high: 200 }, set("blur"), keyButton(layer, "blur")));
}

function alignTools(layer) {
  const { width, height, shape } = desk.film;
  const { safe } = desk.choices.shapes[shape];
  const put = (axis, place) => () => {
    const box = boxOf(layer);
    if (!box) return;
    const half = (axis === "x" ? box.width : box.height) / 2;
    const long = axis === "x" ? width : height;
    const [low, high] = axis === "x" ? [safe.left, long - safe.right] : [safe.top, long - safe.bottom];
    change([setting(layer, valued(stage, layer, axis, place === "start" ? low + half : place === "end" ? high - half : long / 2))]);
  };
  const side = (label, axis, place, path) => {
    const button = el("button", { type: "button", class: "icon", "aria-label": label, "data-tip": label, onclick: put(axis, place) });
    const drawn = icon("minus", 15);
    drawn.innerHTML = path;
    button.append(drawn);
    return button;
  };
  return el("div", { class: "aligns" },
    side("To the left", "x", "start", '<path d="M4 3v18M8 8h11M8 16h7"/>'),
    side("To the middle", "x", "middle", '<path d="M12 3v18M6 8h12M8 16h8"/>'),
    side("To the right", "x", "end", '<path d="M20 3v18M5 8h11M9 16h7"/>'),
    side("To the top", "y", "start", '<path d="M3 4h18M8 8v11M16 8v7"/>'),
    side("Halfway down", "y", "middle", '<path d="M3 12h18M8 6v12M16 8v8"/>'),
    side("To the bottom", "y", "end", '<path d="M3 20h18M8 5v11M16 9v7"/>'));
}

function easeAt(layer) {
  if (!layer.keys) return null;
  const t = desk.now - layer.start;
  const near = 0.5 / desk.film.fps;
  const names = Object.keys(layer.keys).filter((name) => layer.keys[name].some((key) => Math.abs(key.t - t) <= near));
  if (!names.length) return null;
  const now = layer.keys[names[0]].find((key) => Math.abs(key.t - t) <= near).ease ?? "inout";
  return chooser("From this keyframe", now, EASE_WORDS, (ease) => {
    const set = {};
    for (const name of names) set[`keys.${name}`] = layer.keys[name].map((key) => (Math.abs(key.t - t) <= near ? { ...key, ease } : key));
    change([setting(layer, set)]);
  });
}

function comings(layer) {
  const row = (side, label, words, seconds) => {
    const now = layer[side];
    const cells = [chooser(label, now?.kind ?? "", { "": "None", ...words }, (kind) => {
      change([setting(layer, { [side]: kind ? { ...(now ?? { seconds }), kind } : null })]);
      if (kind && side === "in") preview(layer.start, (now?.seconds ?? seconds) + 0.4);
      if (kind && side === "out") preview(layer.end - (now?.seconds ?? seconds) - 0.2, seconds + 0.2);
    })];
    if (now) cells.push(number("Seconds", now.seconds, { low: 0.02, high: 60, step: 0.05, digits: 2 }, (value) => [setting(layer, { [`${side}.seconds`]: value })]));
    return cells;
  };
  const words = layer.type === "text" ? IN_WORDS : Object.fromEntries(Object.entries(IN_WORDS).filter(([name]) => name !== "words" && name !== "type"));
  return el("div", { class: "cells" }, ...row("in", "Comes in", words, 0.5), ...row("out", "Goes out", words, 0.4), ...row("loop", "While here", LOOP_WORDS, 3));
}

/* A look at a movement just chosen, then back to where the playhead was. */
let previewing = 0;
function preview(start, seconds) {
  const turn = ++previewing;
  const back = desk.now;
  const begun = performance.now();
  const go = () => {
    if (turn !== previewing || desk.playing) return;
    const t = (performance.now() - begun) / 1000;
    if (t >= seconds) return seek(back);
    stage.paint(Math.max(0, start) + t);
    requestAnimationFrame(go);
  };
  go();
}

function looks(layer) {
  const { style = {} } = layer;
  const put = (name) => (value) => [setting(layer, { [`style.${name}`]: value })];
  if (layer.type === "text" || layer.type === "captions") {
    const parts = [
      el("div", { class: "cells" },
        chooser("Font", style.font ?? "", Object.fromEntries([...FONT_WORDS, ...(style.font && !FONT_WORDS.includes(style.font) ? [style.font] : [])].map((name) => [name, name.replace("media/", "") || "Inter"])), (name) => change([setting(layer, { "style.font": name || null })])),
        chooser("Weight", String(style.weight ?? 700), { 300: "Light", 400: "Regular", 500: "Medium", 600: "Semibold", 700: "Bold", 800: "Heavy", 900: "Black" }, (weight) => change([setting(layer, { "style.weight": Number(weight) })])),
        number("Size", style.size ?? 96, { low: 4, high: 2000 }, put("size")),
        number("Width", style.width ?? 840, { low: 1, high: 10000 }, put("width")),
        number("Lines", style.line ?? 1.12, { low: 0.5, high: 4, step: 0.02, digits: 2 }, put("line")),
        number("Letters", (style.spacing ?? -0.02) * 100, { low: -50, high: 200, step: 0.5, digits: 1 }, (value) => put("spacing")(value / 100))),
      toggles("Alignment", style.align ?? "center", { left: "Left", center: "Centre", right: "Right" }, (align) => change([setting(layer, { "style.align": align })])),
      colour("Colour", style.color ?? "#111111", put("color")),
    ];
    if (layer.type === "captions") parts.push(colour("Spoken", style.highlight ?? "#ffd60a", put("highlight")));
    parts.push(colour("Behind", style.fill, (value) => [setting(layer, { "style.fill": value, ...(value && !style.padding ? { "style.padding": Math.round((style.size ?? 96) * 0.3), "style.radius": Math.round((style.size ?? 96) * 0.2) } : {}) })], true));
    parts.push(colour("Outline", style.stroke, (value) => [setting(layer, { "style.stroke": value, ...(value && !style.stroke_width ? { "style.stroke_width": Math.round((style.size ?? 96) * 0.12) } : {}) })], true));
    const extra = [number("Shadow", style.shadow ?? 0, { low: 0, high: 200 }, put("shadow"))];
    if (style.stroke) extra.push(number("Outline", style.stroke_width ?? 0, { low: 0, high: 200 }, put("stroke_width")));
    if (style.fill) extra.push(number("Room", style.padding ?? 0, { low: 0, high: 1000 }, put("padding")), number("Corners", style.radius ?? 0, { low: 0, high: 5000 }, put("radius")));
    parts.push(el("div", { class: "cells" }, ...extra));
    return parts;
  }
  const sizes = [number("Width", style.width ?? 400, { low: 1, high: 10000 }, put("width")), number("Height", style.height ?? 400, { low: 1, high: 10000 }, put("height"))];
  if (layer.type === "html") return [el("div", { class: "cells" }, ...sizes)];
  const rest = [number("Corners", style.radius ?? 0, { low: 0, high: 5000 }, put("radius")), number("Shadow", style.shadow ?? 0, { low: 0, high: 200 }, put("shadow"))];
  if (layer.type === "shape") {
    if (style.stroke) rest.push(number("Outline", style.stroke_width ?? 0, { low: 0, high: 500 }, put("stroke_width")));
    return [
      toggles("Form", style.form ?? "rect", { rect: "Box", ellipse: "Ellipse" }, (form) => change([setting(layer, { "style.form": form })])),
      colour("Colour", style.fill ?? "#111111", put("fill")),
      colour("Outline", style.stroke, (value) => [setting(layer, { "style.stroke": value, ...(value && !style.stroke_width ? { "style.stroke_width": 8 } : {}) })], true),
      el("div", { class: "cells" }, ...sizes, ...rest),
    ];
  }
  return [toggles("Fit", style.fit ?? "cover", { cover: "Fill", contain: "Whole" }, (fit) => change([setting(layer, { "style.fit": fit })])), el("div", { class: "cells" }, ...sizes, ...rest),
    word("Fill the frame", () => change([setting(layer, { x: desk.film.width / 2, y: desk.film.height / 2, "style.width": desk.film.width, "style.height": desk.film.height })]))];
}

function soundCells(layer) {
  const cells = [
    number("Volume", (layer.volume ?? 1) * 100, { low: 0, high: 400, unit: "%" }, (value) => [setting(layer, { volume: value / 100 })]),
    number("Fade", layer.fade ?? 0, { low: 0, high: 60, step: 0.05, digits: 2 }, (value) => [setting(layer, { fade: value })]),
    number("Starts at", layer.from ?? 0, { low: 0, high: 36000, step: 0.1, digits: 2 }, (value) => [setting(layer, { from: value })]),
  ];
  const parts = [heading("Sound"), el("div", { class: "cells" }, ...cells)];
  if (layer.type === "audio") parts.push(toggles("Kind", layer.voice ? "voice" : "sound", { voice: "Voice, music dips under it", sound: "Sound" }, (kind) => change([setting(layer, { voice: kind === "voice" ? true : null })])));
  return parts;
}

function captionLines(layer) {
  const write = (lines) => change([setting(layer, { lines })]);
  const rows = layer.lines.map((line, index) => {
    const put = (name) => (event) => {
      const value = name === "text" ? event.target.value : parseFloat(event.target.value);
      if (name === "text" || Number.isFinite(value)) write(layer.lines.map((each, place) => (place === index ? { ...each, [name]: value } : each)));
    };
    return el("div", { class: "caption" },
      el("input", { class: "field time-in", value: line.start, "aria-label": "Start", onchange: put("start") }),
      el("input", { class: "field time-in", value: line.end, "aria-label": "End", onchange: put("end") }),
      el("input", { class: "field", value: line.text, "aria-label": "Caption", onfocus: () => seek(layer.start + line.start + 0.05), onchange: put("text") }),
      iconButton("x", "Remove the line", () => write(layer.lines.filter((_, place) => place !== index))));
  });
  return [heading("Lines", word("Add", () => {
    const start = short(Math.max(0, toFrame(desk.now) - layer.start, layer.lines.at(-1)?.end ?? 0));
    write([...layer.lines, { start, end: short(start + 1.5), text: "…" }]);
  })), ...rows];
}

function layerPanel(layer) {
  const parts = [naming(layer.name, iconButton("copy", "Duplicate (⌘D)", duplicate), iconButton("trash", "Delete (⌫)", removePicked))];
  if (layer.type === "text") parts.push(area("Text", layer.text, (text) => change([setting(layer, { text })])));
  if (layer.type === "captions") parts.push(...captionLines(layer));
  if (layer.type !== "audio") {
    parts.push(heading("Look"), ...looks(layer), heading("Place"), alignTools(layer), motionCells(layer));
    const ease = easeAt(layer);
    if (ease) parts.push(ease);
    if (!isPoster()) parts.push(heading("Motion"), comings(layer));
  }
  if (layer.type === "audio" || layer.type === "video") parts.push(...soundCells(layer));
  if (layer.type === "html") {
    parts.push(heading("Code"));
    for (const [name, label] of [["html", "HTML"], ["css", "CSS"], ["motion", "Motion, with gsap and root"]]) parts.push(el("div", { class: "label" }, label), area(label, layer[name] ?? "", (value) => change([setting(layer, { [name]: value })]), { class: "field code", rows: 4 }));
  }
  return parts;
}

function filmPanel() {
  const { film, choices } = desk;
  const shapes = {};
  for (const [name, shape] of Object.entries(choices.shapes)) if (shape.kinds.includes(film.kind)) shapes[name] = shape.label;
  const parts = [heading(isPoster() ? "Poster" : "Video"),
    chooser("Shape", film.shape, shapes, (shape) => change([{ do: "film", set: { shape } }, ...refit(film, choices.shapes[shape])])),
    colour("Backdrop", film.background, (value) => [{ do: "film", set: { background: value } }])];
  if (!isPoster()) parts.push(el("div", { class: "cells" }, number("Seconds", film.duration, { low: 0.5, high: 600, step: 0.5, digits: 2 }, (value) => [{ do: "film", set: { duration: value } }]), chooser("Frames", String(film.fps), { 24: "24", 25: "25", 30: "30", 50: "50", 60: "60" }, (fps) => change([{ do: "film", set: { fps: Number(fps) } }]))));
  if (isPoster()) {
    const page = Math.floor(desk.now);
    const layers = film.layers.filter((layer) => layer.start <= page && layer.end > page);
    parts.push(heading("Layers"), el("div", { class: "layers" }, ...layers.map((layer) => el("div", { class: `track ${desk.picked.includes(layer.id) ? "on" : ""}`, "data-id": layer.id }, layerHead(layer, (id) => {
      const rows = [...$("design").querySelectorAll(".layers .track")];
      return { row: rows.find((row) => row.dataset.id === id), rows, ids: rows.map((row) => row.dataset.id) };
    }, 32)))));
  }
  if (desk.wrong) parts.push(el("div", { class: "wrong" }, desk.wrong));
  if (!film.layers.length) parts.push(el("div", { class: "empty" }, "Add text, a box or a picture from the bar under the frame, or drop files on it."));
  return parts;
}

/* Everything keeps its place in the middle when the frame takes another shape. */
function refit(film, shape) {
  const across = shape.width / film.width;
  const down = shape.height / film.height;
  const grow = Math.min(across, down);
  const edits = [];
  for (const layer of film.layers) {
    if (layer.type === "audio") continue;
    const set = {};
    const whole = layer.style?.width === film.width && layer.style?.height === film.height;
    for (const [name, factor] of [["x", across], ["y", down]]) {
      if (layer[name] !== undefined) set[name] = short(layer[name] * factor);
      if (layer.keys?.[name]) set[`keys.${name}`] = layer.keys[name].map((key) => ({ ...key, v: short(key.v * factor) }));
    }
    for (const name of ["size", "width", "height", "radius", "padding", "stroke_width", "shadow"]) if (layer.style?.[name] !== undefined) set[`style.${name}`] = short(layer.style[name] * grow);
    if (whole) Object.assign(set, { "style.width": shape.width, "style.height": shape.height });
    edits.push({ do: "layer", id: layer.id, set });
  }
  return edits;
}

export function drawDesign() {
  const panel = $("design");
  if (!desk.film || !desk.choices) return panel.replaceChildren(el("div", { class: "empty" }, desk.wrong ?? ""));
  const top = panel.scrollTop;
  const layers = pickedLayers();
  const parts = layers.length === 1 ? layerPanel(layers[0]) : layers.length ? [naming(`${layers.length} layers`, iconButton("copy", "Duplicate (⌘D)", duplicate), iconButton("trash", "Delete (⌫)", removePicked)), el("div", { class: "empty" }, "Drag them together on the frame or in the timeline.")] : filmPanel();
  panel.replaceChildren(...parts);
  fold(panel);
  panel.scrollTop = top;
}

/* ---- music */
let speaking = false;
let spoken = "";
let voiceName = "af_heart";
export function drawMusic() {
  const panel = $("music");
  if (!desk.film || !desk.choices) return panel.replaceChildren();
  const top = panel.scrollTop;
  const { music, score } = desk;
  const keepHits = music?.hits ? { hits: music.hits } : {};
  const take = Number(music?.seed ?? 1);
  const cards = desk.choices.styles.map((style) => el("button", { type: "button", class: "style", "aria-pressed": music?.style === style.name, onclick: () => setMusic({ style: style.name, seed: music?.style === style.name ? take + 1 : 1, level: music?.level ?? 0, ...keepHits }) }, el("b", {}, style.label), el("span", {}, style.says)));
  const parts = [heading("Music", music ? word("None", () => setMusic(null), { kind: "quiet" }) : ""), el("div", { class: "styles" }, ...cards)];
  if (music?.style) {
    parts.push(el("div", { class: "row" }, el("span", { class: "facts" }, score?.bpm ? `${round(score.bpm, 1)} bpm, ${score.key}, take ${take}` : ""), el("span", { class: "space" }), word("Another take", () => setMusic({ style: music.style, seed: take + 1, level: music.level ?? 0, ...keepHits }))));
  }
  const file = el("input", { type: "file", accept: "audio/*", hidden: true, onchange: async () => {
    if (!file.files[0]) return;
    toast("Adding the track…");
    try {
      const made = await upload(file.files[0], "music");
      setMusic({ file: made.src, start: 0, level: 0, ...keepHits });
      $("toast").hidden = true;
    } catch (reason) {
      toast(reason.message);
    }
  } });
  parts.push(el("div", { class: "row" }, music?.file ? el("span", { class: "facts" }, music.file.replace("music/", "")) : "", el("span", { class: "space" }), word(music?.file ? "Another track" : "Use your own track", () => file.click()), file));
  if (music) {
    const cells = [level("Level", music.level ?? 0, (value) => setMusic({ ...music, level: value }))];
    if (music.file) cells.push(plain("Starts at", music.start ?? 0, (value) => setMusic({ ...music, start: Math.max(0, value) })));
    parts.push(el("div", { class: "cells" }, ...cells));
    parts.push(heading("Sound effects"), el("div", { class: "hits" }, ...desk.choices.hits.map((name) => word(name[0].toUpperCase() + name.slice(1), () => setMusic({ ...music, hits: [...(music.hits ?? []), { at: short(toFrame(desk.now)), sound: name }] }), { icon: "plus" }))));
  }
  const words = area("What the voice says", spoken, (value) => (spoken = value), { placeholder: "What the voice says" });
  words.addEventListener("input", () => (spoken = words.value));
  parts.push(heading("Voice"), words, el("div", { class: "cells" }, chooser("Voice", voiceName, VOICES, (name) => { voiceName = name; drawMusic(); })), el("div", { class: "row" }, el("span", { class: "space" }), word(speaking ? "Speaking…" : "Speak at the playhead", async () => {
    if (!spoken.trim()) return words.focus();
    speaking = true;
    drawMusic();
    try {
      const text = spoken.trim();
      const made = await post(`api/v/${desk.slug}/voice`, { text, voice: voiceName });
      spoken = "";
      addVoice(made, text);
    } catch (reason) {
      toast(reason.message);
    }
    speaking = false;
    drawMusic();
  }, { icon: "mic", disabled: speaking })));
  panel.replaceChildren(...parts);
  fold(panel);
  panel.scrollTop = top;
}
function plain(label, value, set) {
  const field = el("input", { value: round(value, 2), "aria-label": label, inputmode: "decimal", onchange: () => Number.isFinite(parseFloat(field.value)) && set(parseFloat(field.value)) });
  return el("label", { class: "cell" }, el("span", {}, label), field);
}
function level(label, value, set) {
  const field = el("input", { type: "range", min: -24, max: 6, step: 1, value, "aria-label": label, onchange: () => set(Number(field.value)) });
  return el("label", { class: "cell wide" }, el("span", {}, label), field);
}

/* ---- forms */
export function newVideo(go) {
  const dialog = $("dialog");
  let kind = "video";
  let shape = "vertical";
  const name = el("input", { class: "field", placeholder: "Title", "aria-label": "Title", maxlength: 120, required: true });
  const brief = el("textarea", { class: "field", rows: 3, placeholder: "Tell Claude what to make, or leave this empty and make it yourself", "aria-label": "What Claude should make" });
  const kinds = el("div", { class: "cell seg", role: "group", "aria-label": "Kind" });
  const shapes = el("div", { class: "shapes", role: "group", "aria-label": "Shape" });
  const draw = () => {
    kinds.replaceChildren(...Object.entries({ video: "Video", poster: "Poster" }).map(([value, label]) => el("button", { type: "button", "aria-pressed": value === kind, onclick: () => { kind = value; if (!desk.choices.shapes[shape].kinds.includes(kind)) shape = "vertical"; draw(); } }, label)));
    shapes.replaceChildren(...Object.entries(desk.choices.shapes).filter(([, each]) => each.kinds.includes(kind)).map(([value, each]) => {
      const apps = Object.values(desk.choices.places).filter((place) => place.shapes.includes(value)).map((place) => place.label);
      const tall = Math.min(44, (44 * each.height) / each.width);
      return el("button", { type: "button", "aria-pressed": value === shape, onclick: () => { shape = value; draw(); } }, el("span", { class: "sheet" }, el("i", { style: `height:${tall}px;width:${(tall * each.width) / each.height}px` })), el("b", {}, each.label), el("span", {}, kind === "poster" && each.millimetres ? each.millimetres.join(" × ") + " mm" : apps.join(", ") || `${each.width} × ${each.height}`));
    }));
  };
  const make = async (event) => {
    event.preventDefault();
    try {
      const made = await post("api/videos", { title: name.value, kind, shape, brief: brief.value });
      dialog.close();
      go(made.slug);
      if (brief.value.trim()) toast("Claude has your brief. You can start on it too.");
    } catch (reason) {
      toast(reason.message);
    }
  };
  draw();
  dialog.className = "glass";
  dialog.replaceChildren(el("form", { onsubmit: make }, name, kinds, shapes, brief, el("div", { class: "row end" }, word("Cancel", () => dialog.close(), { kind: "quiet" }), el("button", { type: "submit", class: "word solid" }, "Start"))));
  dialog.showModal();
  name.focus();
}

export function showExport(made) {
  const dialog = $("dialog");
  const checks = made.checks.map((check) => el("div", { class: "check" }, icon(check.fits ? "check" : "x", 14), el("b", {}, check.place), el("span", {}, check.says)));
  dialog.className = "glass small";
  dialog.replaceChildren(naming("Exported"), ...checks, ...made.files.map((path) => el("div", { class: "path" }, path)), el("div", { class: "row end" }, word("Done", () => dialog.close(), { kind: "solid" })));
  dialog.showModal();
}

const typing = (panel) => panel.contains(document.activeElement) && document.activeElement.matches("textarea, input:not([type=range])");
let asked = false;
let force = false;
function soon(now) {
  force ||= now;
  if (asked) return;
  asked = true;
  requestAnimationFrame(() => {
    asked = false;
    if (desk.lifting) return;
    if (force || !typing($("design"))) drawDesign();
    if (force || !typing($("music"))) drawMusic();
    force = false;
  });
}
onChange((what) => {
  if (what === "time") {
    const [one] = pickedLayers();
    if (!desk.playing && ((one && one.type !== "audio") || isPoster())) soon(false);
  } else if (what === "picked") {
    soon(true);
  } else if (what !== "playing" && what !== "sound") {
    soon(false);
  }
});
for (const name of ["design", "music"]) $(name).addEventListener("focusout", () => setTimeout(() => !typing($(name)) && !$("menu").contains(document.activeElement) && soon(false)));
