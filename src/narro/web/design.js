/* The panel and the row of options: what the chosen layer is and how it moves, the music, and the forms. The controls are folio's. */
import { $, WINDOWS, api, el, fill, icon, iconButton, keeper, openMenu, openSheet, post, read, keep, shutSheet, toast, within, word } from "./ui.js";
import { change, desk, gesture, isPoster, onChange, pick, pickedLayers, setMusic, short, toFrame, upload, valued } from "./film.js";
import { addKeys, addVoice, asScreen, boxOf, captionVoice, dragWithCursor, duplicate, paced, removePicked, runs, screenHeight, seek, stage, zoomsFor } from "./edit.js";
import { layerHead } from "./tracks.js";
import { FINDER, chooseMedia, openInFinder } from "./media.js";

const EASE_WORDS = { linear: "Even", in: "Speeds up", out: "Slows down", inout: "Smooth", back: "Overshoots", bounce: "Bounces", elastic: "Springs", hold: "Holds, then jumps" };
const IN_WORDS = { fade: "Fade", rise: "Rise", drop: "Drop", left: "From the left", right: "From the right", pop: "Pop", zoom: "Zoom", blur: "Blur", wipe: "Wipe", words: "Word by word", type: "Typed" };
const LOOP_WORDS = { float: "Float", pulse: "Pulse", wiggle: "Wiggle", spin: "Spin", drift: "Slow zoom" };
let voices = { connected: false, mine: [], eleven: [], local: [{ id: "af_heart", name: "Heart, American" }] };
const FONTS = WINDOWS
  ? ["", "Microsoft YaHei", "SimSun", "KaiTi", "Georgia", "Arial", "Segoe UI", "Century Gothic", "Constantia", "Consolas", "Segoe Print"]
  : ["", "PingFang SC", "Songti SC", "Kaiti SC", "Georgia", "Helvetica Neue", "Avenir Next", "Futura", "Didot", "Menlo", "Marker Felt"];
const WEIGHTS = { 300: "Light", 400: "Regular", 500: "Medium", 600: "Semibold", 700: "Bold", 800: "Heavy", 900: "Black" };
const FRAMES = { none: "No frame", window: "Window", browser: "Browser", phone: "Phone" };
const POINTERS = { arrow: "Arrow", hand: "Hand", dot: "Dot", none: "No pointer" };
const SWATCHES = ["#111111", "#ffffff", "#ff2442", "#ff7a00", "#ffd60a", "#34c759", "#0a84ff", "#7d5cff", "#8e8e93", "#f4f1ea"];

const setting = (layer, set) => ({ do: "layer", id: layer.id, set });
const round = (value, digits) => Number(value.toFixed(digits));

const kept = { design: keeper(), strip: keeper(), music: keeper() };
const folded = () => read("narro.folds", []);
/* What the panel shows of a layer, made again only when these values change. */
const part = (layer, name, shows, make) => kept.design.keep(name, [folded(), shows], make, layer);

/* A part of the panel under its name, which folds it and is remembered. */
function section(label, tools, ...content) {
  const shut = folded().includes(label);
  return el("div", { class: `section ${shut ? "shut" : ""}` }, el("div", { class: "section-head" }, el("button", { type: "button", class: "fold", "aria-expanded": !shut, onclick: (event) => {
    const now = event.currentTarget.closest(".section").classList.toggle("shut");
    event.currentTarget.setAttribute("aria-expanded", !now);
    const folds = folded().filter((each) => each !== label);
    keep("narro.folds", now ? [...folds, label] : folds);
  } }, icon("down", 14), el("span", {}, label)), el("span", { class: "space" }), ...tools), ...content.filter(Boolean));
}
const naming = (label, ...tools) => el("div", { class: "section-head named" }, el("span", {}, label), el("span", { class: "space" }), ...tools);
const line = (label, ...controls) => el("div", { class: "line" }, el("span", {}, label), el("div", {}, ...controls));
const small = (name, label, onclick) => iconButton(name, label, onclick, { class: "icon small" });

/* A number to type, or to drag by its name. `edits` turns a value into the edits that set it. */
function numberField(label, value, { low, high, step = 1, digits = 0 }, edits) {
  const field = el("input", { class: "num-field", value: round(value, digits), inputmode: "decimal", "aria-label": label, onfocus: () => field.select(), onchange: () => {
    const next = parseFloat(field.value);
    if (Number.isFinite(next)) change(edits(within(next, low, high)));
    else field.value = round(value, digits);
  }, onkeydown: (event) => {
    if (event.key === "Enter") field.blur();
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    event.preventDefault();
    value = within(parseFloat(field.value) + step * (event.shiftKey ? 10 : 1) * (event.key === "ArrowUp" ? 1 : -1), low, high);
    field.value = round(value, digits);
    change(edits(short(value)));
  } });
  const name = el("span", { class: "scrub", onpointerdown: (event) => {
    if (event.button) return;
    event.preventDefault();
    const from = event.clientX;
    const start = value;
    const work = gesture();
    const move = (next) => {
      value = within(short(start + (next.clientX - from) * step * (next.shiftKey ? 5 : 1) * 0.5), low, high);
      field.value = round(value, digits);
      work.set(edits(value));
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", () => {
      removeEventListener("pointermove", move);
      work.done();
    }, { once: true });
  } }, label);
  return { name, field };
}
function numberLine(label, value, rule, edits, key) {
  const { name, field } = numberField(label, value, rule, edits);
  return el("div", { class: "line" }, name, el("div", {}, field, key ?? null));
}
function numberWord(label, value, rule, edits) {
  const { name, field } = numberField(label, value, rule, edits);
  return el("div", { class: "labelled" }, name, field);
}

function picker(label, value, options, set) {
  return el("button", { type: "button", class: "picker", "aria-haspopup": "menu", "aria-expanded": false, "aria-label": `${label}: ${options[value ?? ""] ?? value}`, onclick: (event) => openMenu(event.currentTarget, Object.entries(options).map(([name, words]) => ({ label: words, on: name === String(value ?? ""), pick: () => set(name) })), true) }, el("span", {}, options[value ?? ""] ?? value), icon("down", 14));
}
function choices(label, value, options, set) {
  return el("div", { class: "choices", role: "group", "aria-label": label }, ...Object.entries(options).map(([name, shown]) => el("button", { type: "button", class: shown.icon ? "glyph" : "", "aria-label": shown.icon ? shown.label : undefined, "aria-pressed": name === String(value), onclick: () => set(name) }, shown.icon ? icon(shown.icon, 16) : shown)));
}

/* Colours: the chosen one on the row, the rest on a card under it. */
function colourCard(anchor, label, value, edits, none) {
  let work = null;
  const custom = el("input", { type: "color", value: (value ?? "#000000").slice(0, 7), "aria-label": `${label}: any colour`, oninput: () => {
    work ??= gesture();
    work.set(edits(custom.value));
  }, onchange: () => {
    work?.done();
    work = null;
    shutSheet();
  } });
  const choose = (next) => () => {
    shutSheet();
    change(edits(next));
  };
  const own = Object.entries(desk.style?.colors ?? {});
  const others = SWATCHES.filter((swatch) => !own.some(([, colour]) => colour.toLowerCase() === swatch));
  const offered = [...own, ...others.map((swatch) => [swatch, swatch])];
  openSheet(anchor, [el("div", { class: "colours", role: "group", "aria-label": label },
    none ? el("button", { type: "button", "aria-pressed": !value, onclick: choose(null) }, "None") : null,
    ...offered.map(([name, colour]) => el("button", { type: "button", "data-color": "", style: `--colour:${colour}`, "aria-label": `${label} ${name}`, "aria-pressed": colour === value, onclick: choose(colour) })),
    el("span", { "aria-pressed": Boolean(value && !offered.some(([, colour]) => colour === value)) }, "Custom", custom))], "card-menu");
}
const tint = (label, glyph, value, edits, none = false) => el("button", { type: "button", class: "tint", "aria-label": label, "aria-haspopup": "dialog", "aria-expanded": false, onclick: (event) => colourCard(event.currentTarget, label, value, edits, none) }, icon(glyph, 16), el("i", { style: `--colour:${value ?? "transparent"}` }));
const colourButton = (label, value, edits, none = false) => el("button", { type: "button", class: "shown", "aria-label": label, "aria-haspopup": "dialog", "aria-expanded": false, onclick: (event) => colourCard(event.currentTarget, label, value, edits, none) }, value ? el("i", { style: `--colour:${value}` }) : "None");
const colourWord = (label, value, edits, none) => el("div", { class: "labelled" }, el("span", {}, label), colourButton(label, value, edits, none));

function area(label, value, set, props = {}) {
  const field = el("textarea", { class: "field", "aria-label": label, rows: 1, spellcheck: "false", ...props, onchange: () => set(field.value) });
  field.value = value;
  return field;
}

/* ---- the second row: how the chosen layer looks */
function looks(layer) {
  const { style = {} } = layer;
  const put = (name) => (value) => [setting(layer, { [`style.${name}`]: value })];
  const size = { low: 1, high: 10000 };
  const darkness = (usual) => numberWord("Darkness", (style.shadow_strength ?? usual) * 100, { low: 0, high: 100 }, (value) => put("shadow_strength")(value / 100));
  if (layer.type === "text" || layer.type === "captions") {
    const big = style.size ?? 96;
    const fonts = Object.fromEntries([...FONTS, ...(style.font && !FONTS.includes(style.font) ? [style.font] : [])].map((name) => [name, name.replace("media/", "") || "Inter"]));
    const parts = [
      picker("Font", style.font ?? "", fonts, (name) => change([setting(layer, { "style.font": name || null })])),
      picker("Weight", String(style.weight ?? 700), WEIGHTS, (weight) => change([setting(layer, { "style.weight": Number(weight) })])),
      numberField("Size", big, { low: 4, high: 2000 }, put("size")).field,
      tint("Text colour", "baseline", style.color ?? "#111111", put("color")),
      layer.type === "captions" ? tint("Spoken word", "highlight", style.highlight ?? "#ffd60a", put("highlight")) : null,
      choices("Alignment", style.align ?? "center", { left: { icon: "align-left", label: "Align left" }, center: { icon: "align-center", label: "Align centre" }, right: { icon: "align-right", label: "Align right" } }, (align) => change([setting(layer, { "style.align": align })])),
      tint("Fill", "bucket", style.fill, (value) => [setting(layer, { "style.fill": value, ...(value && !style.padding ? { "style.padding": Math.round(big * 0.3), "style.radius": Math.round(big * 0.2) } : {}) })], true),
      tint("Border", "box", style.stroke, (value) => [setting(layer, { "style.stroke": value, ...(value && !style.stroke_width ? { "style.stroke_width": Math.round(big * 0.12) } : {}) })], true),
      numberWord("Lines", style.line ?? 1.12, { low: 0.5, high: 4, step: 0.02, digits: 2 }, put("line")),
      numberWord("Letters", (style.spacing ?? -0.02) * 100, { low: -50, high: 200, step: 0.5, digits: 1 }, (value) => put("spacing")(value / 100)),
    ];
    if (style.stroke) parts.push(numberWord("Width", style.stroke_width ?? 0, { low: 0, high: 200 }, put("stroke_width")));
    if (style.fill) parts.push(numberWord("Padding", style.padding ?? 0, { low: 0, high: 1000 }, put("padding")), numberWord("Corners", style.radius ?? 0, { low: 0, high: 5000 }, put("radius")));
    parts.push(numberWord("Shadow", style.shadow ?? 0, { low: 0, high: 200 }, put("shadow")), style.shadow ? darkness(0.45) : null);
    return parts;
  }
  const corners = numberWord("Corners", style.radius ?? (layer.type === "screen" ? 24 : 0), { low: 0, high: 5000 }, put("radius"));
  const shadow = numberWord("Shadow", style.shadow ?? (layer.type === "screen" ? 60 : 0), { low: 0, high: 200 }, put("shadow"));
  const dark = style.shadow ?? (layer.type === "screen" ? 60 : 0) ? darkness(0.35) : null;
  if (layer.type === "shape") {
    return [
      choices("Form", style.form ?? "rect", { rect: { icon: "box", label: "Rectangle" }, ellipse: { icon: "circle", label: "Ellipse" } }, (form) => change([setting(layer, { "style.form": form })])),
      colourWord("Fill", style.fill ?? "#111111", put("fill")),
      colourWord("Stroke", style.stroke, (value) => [setting(layer, { "style.stroke": value, ...(value && !style.stroke_width ? { "style.stroke_width": 8 } : {}) })], true),
      style.stroke ? numberWord("Width", style.stroke_width ?? 0, { low: 0, high: 500 }, put("stroke_width")) : null,
      corners, shadow, dark,
    ];
  }
  if (layer.type === "screen") {
    return [
      picker("Frame", style.frame ?? "window", FRAMES, (frame) => change([setting(layer, { "style.frame": frame, "style.height": screenHeight(frame, style.width ?? 900, layer.ratio), "style.radius": Math.round((style.width ?? 900) * (frame === "phone" ? 0.12 : 0.018)) })])),
      colourWord("Frame", style.fill ?? "#f3f3f2", put("fill")),
      corners, shadow, dark,
      picker("Pointer", style.pointer ?? "arrow", POINTERS, (pointer) => change([setting(layer, { "style.pointer": pointer })])),
      numberWord("Size", (style.pointer_size ?? 1) * 100, { low: 20, high: 800 }, (value) => put("pointer_size")(value / 100)),
      colourWord("Pointer", style.pointer_color ?? "#111111", put("pointer_color")),
      colourWord("Click", style.click_color ?? "#0a84ff", put("click_color")),
    ];
  }
  if (layer.type === "cursor") {
    return [
      picker("Pointer", style.pointer ?? "arrow", POINTERS, (pointer) => change([setting(layer, { "style.pointer": pointer })])),
      numberWord("Size", style.size ?? 110, { low: 4, high: 2000 }, put("size")),
      colourWord("Pointer", style.color ?? "#111111", put("color")),
      colourWord("Click", style.click_color ?? "#0a84ff", put("click_color")),
    ];
  }
  if (layer.type === "html") return [numberWord("Width", style.width ?? 800, size, put("width")), numberWord("Height", style.height ?? 800, size, put("height"))];
  return [
    choices("Fit", style.fit ?? "cover", { cover: "Fill", contain: "Whole" }, (fit) => change([setting(layer, { "style.fit": fit })])),
    corners, shadow, dark,
    word("In a window", () => asScreen(layer), { kind: "quiet" }),
    word("Fill the frame", () => change([setting(layer, { x: desk.film.width / 2, y: desk.film.height / 2, "style.width": desk.film.width, "style.height": desk.film.height })]), { kind: "quiet" }),
  ];
}
export function drawStrip() {
  const [one, other] = pickedLayers();
  const shown = document.body.dataset.mode === "edit" && one && !other && one.type !== "audio";
  $("strip").hidden = !shown;
  document.body.classList.toggle("strip", Boolean(shown));
  if (!shown) return;
  const { type, style, ratio } = one;
  kept.strip.draw(() => fill($("strip"), kept.strip.keep("looks", [type, style, ratio], () => {
    const close = small("x", "Close the options", () => pick([]));
    close.classList.add("close");
    return [...looks(one).filter(Boolean), close];
  }, one)));
}

/* ---- the panel: where it is and how it moves */
function keyButton(layer, name) {
  if (isPoster()) return null;
  const t = desk.now - layer.start;
  const keys = layer.keys?.[name];
  const near = (key) => Math.abs(key.t - t) <= 0.5 / desk.film.fps;
  const here = keys?.some(near);
  return el("button", { type: "button", class: `keyed ${here ? "here" : keys ? "some" : ""}`, "aria-label": `${here ? "Remove the" : "Add a"} keyframe of ${name}`, onclick: () => {
    if (!here) return addKeys(layer, [name]);
    const left = keys.filter((key) => !near(key));
    change([setting(layer, left.length ? { [`keys.${name}`]: left } : { [`keys.${name}`]: null, [name]: keys[0].v })]);
  } }, icon("key", 11));
}

const unkeyed = () => (isPoster() ? null : el("i", { class: "unkeyed" }));
function places(layer) {
  const at = (name) => stage?.valueOf(layer, name, desk.now - layer.start) ?? 0;
  const set = (name, times = 1) => (value) => [setting(layer, valued(stage, layer, name, value / times))];
  const one = (label, name, rule, times = 1) => {
    const value = at(name) * times;
    const keys = layer.keys?.[name];
    return part(layer, name, [value, keys, keys && desk.now], () => numberLine(label, value, rule, set(name, times), keyButton(layer, name)));
  };
  const far = { low: -10000, high: 10000 };
  const { style = {} } = layer;
  const sized = layer.type === "screen" || layer.type === "shape" || layer.type === "image" || layer.type === "video";
  const { width, height } = style;
  return [part(layer, "aligns", desk.film.shape, () => alignTools(layer)), one("X", "x", far), one("Y", "y", far),
    layer.type === "cursor" ? null : part(layer, "width", [layer.type, width], () => numberLine("Width", width ?? (layer.type === "shape" ? 400 : 840), { low: 1, high: 10000 }, (value) => [setting(layer, { "style.width": value })], unkeyed())),
    sized ? part(layer, "height", height, () => numberLine("Height", height ?? 400, { low: 1, high: 10000 }, (value) => [setting(layer, { "style.height": value })], unkeyed())) : null,
    one("Scale, %", "scale", { low: 0, high: 5000 }, 100), one("Turn, °", "rotation", { low: -36000, high: 36000 }), one("Opacity, %", "opacity", { low: 0, high: 100 }, 100), one("Blur", "blur", { low: 0, high: 200 }), part(layer, "ease", [layer.keys, layer.keys && desk.now], () => easeAt(layer))].filter(Boolean);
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
    const button = iconButton("minus", label, put(axis, place));
    button.firstChild.innerHTML = path;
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
  const near = (key) => Math.abs(key.t - t) <= 0.5 / desk.film.fps;
  const names = Object.keys(layer.keys).filter((name) => layer.keys[name].some(near));
  if (!names.length) return null;
  const now = layer.keys[names[0]].find(near).ease ?? "inout";
  return line("From this keyframe", picker("From this keyframe", now, EASE_WORDS, (ease) => {
    const set = {};
    for (const name of names) set[`keys.${name}`] = layer.keys[name].map((key) => (near(key) ? { ...key, ease } : key));
    change([setting(layer, set)]);
  }));
}

function comings(layer) {
  const rows = [];
  const add = (side, label, words, seconds) => {
    const now = layer[side];
    const field = now ? numberField("Seconds", now.seconds, { low: 0.02, high: 60, step: 0.05, digits: 2 }, (value) => [setting(layer, { [`${side}.seconds`]: value })]).field : null;
    rows.push(line(label, picker(label, now?.kind ?? "", { "": "None", ...words }, (kind) => {
      change([setting(layer, { [side]: kind ? { ...(now ?? { seconds }), kind } : null })]);
      if (kind && side === "in") preview(layer.start, (now?.seconds ?? seconds) + 0.4);
      if (kind && side === "out") preview(layer.end - (now?.seconds ?? seconds) - 0.2, seconds + 0.2);
    }), field));
  };
  const words = { ...IN_WORDS };
  if (layer.type !== "text") {
    delete words.words;
    delete words.type;
  }
  add("in", "Comes in", words, 0.5);
  add("out", "Goes out", words, 0.4);
  add("loop", "While here", LOOP_WORDS, 3);
  if (layer.type !== "cursor" && layer.type !== "screen") rows.push(line("A cursor drags it", word("Add the cursor", () => dragWithCursor(layer), { kind: "outline" })));
  return rows;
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

function sounds(layer) {
  const pace = paced(layer);
  const rows = [
    numberLine("Speed, ×", layer.speed ?? 1, { low: 0.5, high: 8, step: 0.05, digits: 2 }, (value) => [pace(value)]),
    numberLine("Volume, %", (layer.volume ?? 1) * 100, { low: 0, high: 400 }, (value) => [setting(layer, { volume: value / 100 })]),
    numberLine("Fade, s", layer.fade ?? 0, { low: 0, high: 60, step: 0.05, digits: 2 }, (value) => [setting(layer, { fade: value })]),
    numberLine("Starts at, s", layer.from ?? 0, { low: 0, high: 36000, step: 0.1, digits: 2 }, (value) => [setting(layer, { from: value })]),
  ];
  if (layer.type === "audio") rows.push(line("Music dips under it", choices("Music dips under it", layer.voice ? "yes" : "no", { yes: "Yes", no: "No" }, (kind) => change([setting(layer, { voice: kind === "yes" ? true : null })]))));
  return rows;
}

function captionLines(layer) {
  const write = (lines) => change([setting(layer, { lines })]);
  const rows = layer.lines.map((each, index) => {
    const put = (name) => (event) => {
      const value = name === "text" ? event.target.value : parseFloat(event.target.value);
      if (name === "text" || Number.isFinite(value)) write(layer.lines.map((old, place) => (place === index ? { ...old, [name]: value } : old)));
    };
    return el("div", { class: "caption" },
      el("input", { class: "num-field", value: each.start, "aria-label": "Start", onchange: put("start") }),
      el("input", { class: "num-field", value: each.end, "aria-label": "End", onchange: put("end") }),
      el("input", { class: "field", value: each.text, "aria-label": "Caption", onfocus: () => seek(layer.start + each.start + 0.05), onchange: put("text") }),
      small("x", "Remove the line", () => write(layer.lines.filter((_, place) => place !== index))));
  });
  return section("Lines", [small("plus", "Add a line", () => {
    const start = short(Math.max(0, toFrame(desk.now) - layer.start, layer.lines.at(-1)?.end ?? 0));
    write([...layer.lines, { start, end: short(start + 1.5), text: "…" }]);
  })], ...rows);
}

/* What happens on a screen, or with a cursor: presses, holds and zooms, at the playhead or by their numbers. */
function demoSections(layer) {
  const screen = layer.type === "screen";
  const from = screen ? layer.from ?? 0 : 0;
  const speed = layer.speed ?? 1;
  const now = short(Math.max(0, (toFrame(desk.now) - layer.start) * speed + from));
  const point = screen ? stage?.screenOf(layer, desk.now)?.point : null;
  const clicks = layer.clicks ?? [];
  const zooms = layer.zooms ?? [];
  const write = (name, list) => change([setting(layer, { [name]: list })]);
  const place = point ? { x: short(point[0]), y: short(point[1]) } : { x: 0.5, y: 0.5 };
  const cell = (label, value, set) => el("input", { class: "num-field", value: round(value, 2), "aria-label": label, inputmode: "decimal", onchange: (event) => Number.isFinite(parseFloat(event.target.value)) && set(parseFloat(event.target.value)) });
  const swap = (list, index, next) => list.map((each, at) => (at === index ? { ...each, ...next } : each));
  const parts = [];
  const last = clicks.findLast((click) => click.t < now);
  parts.push(section("Clicks", [small("plus", "Click at the playhead", () => write("clicks", [...clicks, { t: now, until: short(now + 0.1), ...(screen ? place : {}) }]))],
    clicks.length ? null : el("div", { class: "hint" }, screen ? "Move the playhead, drag the blue point on the picture to where the pointer should be, then add a click." : "Move the playhead to where it presses, then add a click."),
    ...clicks.map((click, index) => el("div", { class: "line" }, el("button", { type: "button", class: "at", onclick: () => seek(layer.start + (click.t - from) / speed) }, `${round(click.t, 2)} s`), el("div", {}, "held", cell("Held for", click.until - click.t, (value) => write("clicks", swap(clicks, index, { until: short(click.t + Math.max(0, value)) }))), small("x", "Remove the click", () => write("clicks", clicks.filter((_, at) => at !== index)))))),
    last ? el("div", { class: "row end" }, word("Hold it until the playhead", () => write("clicks", clicks.map((click) => (click === last ? { ...click, until: now } : click))), { kind: "quiet" })) : null));
  if (!screen) return parts;
  parts.push(section("Zooms", [clicks.length ? word("From the clicks", () => write("zooms", zoomsFor(clicks, from + (layer.end - layer.start) * speed)), { kind: "quiet" }) : null, small("plus", "Zoom at the playhead", () => {
    const next = zooms.find((zoom) => zoom.start > now);
    const kept = zooms.filter((zoom) => zoom.end <= now || zoom.start > now);
    write("zooms", [...kept, { start: now, end: short(Math.min(now + 2.5, next?.start ?? Infinity)), ...place, scale: 1.8 }]);
  })], ...zooms.map((zoom, index) => el("div", { class: "line" }, el("button", { type: "button", class: "at", onclick: () => seek(layer.start + (zoom.start - from) / speed) }, `${round(zoom.start, 2)} s`), el("div", {}, "to", cell("End", zoom.end, (value) => write("zooms", swap(zooms, index, { end: short(Math.max(zoom.start + 0.1, Math.min(value, zooms[index + 1]?.start ?? value))) }))), "×", cell("Times", zoom.scale, (value) => write("zooms", swap(zooms, index, { scale: within(value, 1, 8) }))), small("x", "Remove the zoom", () => write("zooms", zooms.filter((_, at) => at !== index))))))));
  const file = el("input", { type: "file", accept: "image/*,video/*", hidden: true, onchange: async () => {
    if (!file.files[0]) return;
    try {
      const made = await upload(file.files[0]);
      const ratio = short(made.width / made.height);
      change([setting(layer, { src: made.src, ratio, "style.height": screenHeight(layer.style?.frame ?? "window", layer.style?.width ?? 900, ratio) })]);
    } catch (reason) {
      toast(reason.message);
    }
  } });
  parts.push(section("Picture", [], line("Another picture or recording", word("Choose", () => file.click(), { kind: "outline" }), file), (layer.style?.frame ?? "window") === "browser" ? area("Address", layer.address ?? "", (value) => change([setting(layer, { address: value.trim() || null })]), { placeholder: "Address shown in the bar" }) : null));
  return parts;
}

function layerPanel(layer) {
  const { type, name, text, start, end, speed, from } = layer;
  const parts = [part(layer, "top", [type, name, text, layer.src], () => {
    const top = el("div", { class: "section" }, naming(name, layer.src ? small("folder", `Open in ${FINDER}`, () => openInFinder({ id: `${desk.slug}/script/${layer.src}` })) : "", small("copy", "Duplicate (⌘D)", duplicate), small("trash", "Delete (⌫)", removePicked)));
    if (type === "text") top.append(area("Text", text, (next) => change([setting(layer, { text: next })])));
    return top;
  })];
  if (type === "captions") parts.push(part(layer, "lines", layer.lines, () => captionLines(layer)));
  if (type === "screen" || type === "cursor") {
    const { x, y, scale, rotation, opacity, blur, keys, ...shown } = layer;
    parts.push(...part(layer, "demo", [shown, desk.now, Boolean(stage)], () => demoSections(layer)));
  }
  if (type !== "audio") {
    const place = part(layer, "place", null, () => section("Place", []));
    fill(place, [place.firstChild, ...places(layer)]);
    parts.push(place);
    if (!isPoster()) parts.push(part(layer, "motion", [type, layer.in, layer.out, layer.loop], () => section("Motion", [], ...comings(layer))));
  }
  if (runs(layer)) parts.push(part(layer, "sound", [type, start, end, speed, from, layer.volume, layer.fade, layer.voice], () => section("Speed and sound", [], ...sounds(layer))));
  if (type === "html") for (const [name, label] of [["html", "HTML"], ["css", "CSS"], ["motion", "Motion, with gsap and root"]]) parts.push(part(layer, label, layer[name], () => section(label, [], area(label, layer[name] ?? "", (value) => change([setting(layer, { [name]: value })]), { class: "field code", rows: 3 }))));
  return parts;
}

function filmPanel() {
  const { film, choices: offered } = desk;
  const shapes = {};
  for (const [name, shape] of Object.entries(offered.shapes)) if (shape.kinds.includes(film.kind)) shapes[name] = shape.label;
  const rows = [
    line("Shape", picker("Shape", film.shape, shapes, (shape) => change([{ do: "film", set: { shape } }, ...refit(film, offered.shapes[shape])]))),
    line("Backdrop", colourButton("Backdrop", film.background, (value) => [{ do: "film", set: { background: value } }])),
  ];
  if (!isPoster()) {
    rows.push(numberLine("Seconds", film.duration, { low: 0.5, high: 600, step: 0.5, digits: 2 }, (value) => [{ do: "film", set: { duration: value } }]));
    rows.push(line("Frames a second", picker("Frames a second", String(film.fps), { 24: "24", 25: "25", 30: "30", 50: "50", 60: "60" }, (fps) => change([{ do: "film", set: { fps: Number(fps) } }]))));
  }
  const parts = [section(isPoster() ? "Poster" : "Video", [], ...rows)];
  if (isPoster()) {
    const page = Math.floor(desk.now);
    const layers = film.layers.filter((layer) => layer.start <= page && layer.end > page);
    parts.push(section("Layers", [], el("div", { class: "layers" }, ...layers.map((layer) => el("div", { class: `track ${desk.picked.includes(layer.id) ? "on" : ""}`, "data-id": layer.id }, layerHead(layer, (id) => {
      const rows = [...$("design").querySelectorAll(".layers .track")];
      return { row: rows.find((row) => row.dataset.id === id), rows, ids: rows.map((row) => row.dataset.id) };
    }, 32))))));
  }
  if (desk.wrong) parts.unshift(el("div", { class: "wrong" }, desk.wrong));
  if (!film.layers.length) parts.push(el("div", { class: "empty" }, "Add text, a shape or a picture from the row above, or drop files on the frame."));
  return parts;
}

function filmKept() {
  const { film, wrong, now, picked } = desk;
  const { kind, shape, background, duration, fps, layers } = film;
  const listed = isPoster() ? [Math.floor(now), picked, layers] : !layers.length;
  return kept.design.keep("film", [folded(), kind, shape, background, duration, fps, wrong, listed], filmPanel, film);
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
  if (!desk.film || !desk.choices) {
    kept.design.forget();
    return panel.replaceChildren(el("div", { class: "empty" }, desk.wrong ?? ""));
  }
  const top = panel.scrollTop;
  const layers = pickedLayers();
  kept.design.draw(() => fill(panel, layers.length === 1 ? layerPanel(layers[0]) : layers.length ? [el("div", { class: "section" }, naming(`${layers.length} layers`, small("copy", "Duplicate (⌘D)", duplicate), small("trash", "Delete (⌫)", removePicked)), el("div", { class: "empty" }, "Drag them together on the frame or in the timeline."))] : filmKept()));
  panel.scrollTop = top;
}

/* ---- music */
let speaking = false;
let spoken = "";
export function drawMusic() {
  const panel = $("music");
  if (!desk.film || !desk.choices) return panel.replaceChildren();
  const top = panel.scrollTop;
  const { music, score } = desk;
  const shows = [folded(), music, score?.bpm, score?.key, voices, voiceNow()?.id, speaking, spoken];
  kept.music.draw(() => fill(panel, kept.music.keep("music", shows, musicPanel)));
  panel.scrollTop = top;
}
function musicPanel() {
  const { music, score } = desk;
  const hits = music?.hits ? { hits: music.hits } : {};
  const take = Number(music?.seed ?? 1);
  const styles = desk.choices.styles.map((style) => {
    const on = music?.style === style.name;
    return el("button", { type: "button", class: "option", "aria-pressed": on, onclick: () => setMusic({ style: style.name, seed: on ? take + 1 : 1, level: music?.level ?? 0, ...hits }) }, el("span", {}, style.label, el("small", {}, style.says)), on ? icon("check", 16) : null);
  });
  const file = el("input", { type: "file", accept: "audio/*", hidden: true, onchange: async () => {
    if (!file.files[0]) return;
    toast("Adding the track…");
    try {
      const made = await upload(file.files[0], "music");
      setMusic({ file: made.src, start: 0, level: 0, ...hits });
      $("toast").hidden = true;
    } catch (reason) {
      toast(reason.message);
    }
  } });
  const own = el("button", { type: "button", class: "option", "aria-pressed": Boolean(music?.file), onclick: () => file.click() }, el("span", {}, "Your own track", el("small", {}, music?.file ? music.file.replace("music/", "") : "Any sound file")), music?.file ? icon("check", 16) : null, file);
  const kept = el("button", { type: "button", class: "option", onclick: () => chooseMedia({ kinds: ["audio", "video"], pick: async (chosen) => {
    try {
      const made = await post(`api/v/${desk.slug}/use`, { id: chosen.id, for: "music" });
      setMusic({ file: made.src, start: 0, level: 0, ...hits });
    } catch (reason) {
      toast(reason.message);
    }
  } }) }, el("span", {}, "From the media library", el("small", {}, "A track kept there, or one of another video")));
  const parts = [section("Music", music ? [word("None", () => setMusic(null), { kind: "quiet" })] : [], ...styles, own, kept)];
  if (music) {
    const loud = el("input", { type: "range", min: -24, max: 6, step: 1, value: music.level ?? 0, "aria-label": "Level", onchange: () => setMusic({ ...music, level: Number(loud.value) }) });
    const rows = [line("Level", loud)];
    if (music.style) rows.unshift(line(score?.bpm ? `${round(score.bpm, 1)} bpm, ${score.key}, take ${take}` : "", word("Another take", () => setMusic({ style: music.style, seed: take + 1, level: music.level ?? 0, ...hits }), { kind: "outline" })));
    if (music.file) {
      const from = el("input", { class: "num-field", value: round(music.start ?? 0, 2), "aria-label": "Starts at", inputmode: "decimal", onchange: () => Number.isFinite(parseFloat(from.value)) && setMusic({ ...music, start: Math.max(0, parseFloat(from.value)) }) });
      rows.push(line("Starts at, s", from));
    }
    parts.push(section("Track", [], ...rows));
    parts.push(section("Sound effects", [], el("div", { class: "hits" }, ...desk.choices.hits.map((name) => word(name[0].toUpperCase() + name.slice(1), () => setMusic({ ...music, hits: [...(music.hits ?? []), { at: short(toFrame(desk.now)), sound: name }] }), { icon: "plus", kind: "quiet" })))));
  }
  parts.push(voiceSection());
  return parts;
}

/* ---- the voice: this machine's, or the person's own from ElevenLabs */
let voicesAsked = false;
async function loadVoices() {
  voicesAsked = true;
  voices = await fetch(api("api/voices")).then((answer) => answer.json()).catch(() => voices);
  if (voices.mine[0] && !read("narro.voice", null)) keep("narro.voice", voices.mine[0].id);
  drawMusic();
}
const everyVoice = () => [...voices.mine, ...voices.eleven, ...voices.local];
const voiceNow = () => everyVoice().find((voice) => voice.id === read("narro.voice", "af_heart")) ?? voices.mine[0] ?? voices.local[0] ?? voices.eleven[0];

function chooseVoice(anchor) {
  const now = voiceNow();
  const rows = (group, about) => group.map((voice) => ({ label: voice.name, about, on: voice.id === now.id, pick: () => { keep("narro.voice", voice.id); drawMusic(); } }));
  openMenu(anchor, [...rows(voices.mine, "Your own, by ElevenLabs"), ...rows(voices.local, `On this ${WINDOWS ? "PC" : "Mac"}`), ...rows(voices.eleven, "ElevenLabs")], true);
}

function voiceSection() {
  if (!voicesAsked) loadVoices();
  const words = area("What the voice says", spoken, (value) => (spoken = value), { placeholder: "What the voice says", rows: 2 });
  words.addEventListener("input", () => (spoken = words.value));
  const now = voiceNow();
  const say = async () => {
    if (!spoken.trim()) return words.focus();
    speaking = true;
    drawMusic();
    try {
      const text = spoken.trim();
      const made = await post(`api/v/${desk.slug}/voice`, { text, voice: now.id });
      spoken = "";
      const start = addVoice(made, text);
      toast("Spoken.", { label: "Add captions", pick: () => captionVoice(start, made) });
    } catch (reason) {
      toast(reason.message);
    }
    speaking = false;
    drawMusic();
  };
  const trouble = voices.trouble ? el("div", { class: "hint" }, voices.trouble) : null;
  const connection = voices.connected
    ? line("ElevenLabs", word("Clone a voice", (event) => cloneForm(event.currentTarget), { kind: "quiet" }), word("Disconnect", async () => { voices = await post("api/voices", { do: "disconnect" }); drawMusic(); }, { kind: "quiet" }))
    : line("Your own voice", word("Connect ElevenLabs", (event) => connectForm(event.currentTarget), { kind: "outline" }));
  if (!now) return section("Voice", [], trouble, connection);
  const away = now.id.startsWith("eleven:");
  return section("Voice", [], words,
    line("Voice", el("button", { type: "button", class: "picker", "aria-haspopup": "menu", "aria-expanded": false, "aria-label": `Voice: ${now.name}`, onclick: (event) => chooseVoice(event.currentTarget) }, el("span", {}, now.name), icon("down", 14))),
    away ? el("div", { class: "hint" }, "These words are sent to ElevenLabs, and count against your plan there.") : null,
    trouble,
    el("div", { class: "row end" }, word(speaking ? "Speaking…" : "Speak at the playhead", say, { kind: "outline", disabled: speaking })),
    connection);
}

function connectForm(anchor) {
  const dialog = $("dialog");
  const field = el("input", { class: "field", type: "password", autocomplete: "off", "aria-label": "ElevenLabs API key", required: true });
  const refused = el("div", { class: "refused", role: "alert", hidden: true });
  const done = async (event) => {
    event.preventDefault();
    try {
      voices = await post("api/voices", { do: "connect", key: field.value });
      dialog.close();
      keep("narro.voice", voices.mine[0]?.id ?? voiceNow()?.id);
      drawMusic();
    } catch (reason) {
      refused.hidden = false;
      refused.textContent = reason.message;
    }
    field.value = "";
  };
  dialog.replaceChildren(el("form", { onsubmit: done }, el("label", { class: "asked" }, "ElevenLabs API key", field), el("div", { class: "hint" }, "Make one at elevenlabs.io under API keys. It needs Text to Speech and reading Voices; to clone from here, also writing Voices. Give it a credit limit there. ", WINDOWS ? "It is kept in the Credential Manager of Windows." : "It is kept in this Mac's keychain."), refused, el("div", { class: "row end" }, word("Cancel", () => dialog.close()), el("button", { type: "submit", class: "word solid" }, "Connect"))));
  hang(dialog, anchor);
  field.focus();
}

function cloneForm(anchor) {
  const dialog = $("dialog");
  const name = el("input", { class: "field", placeholder: "My voice", "aria-label": "Name of the voice", maxlength: 80, required: true });
  const file = el("input", { type: "file", accept: "audio/*,video/*", "aria-label": "A recording of the voice", required: true });
  const allowed = el("input", { type: "checkbox", required: true });
  const refused = el("div", { class: "refused", role: "alert", hidden: true });
  const make = el("button", { type: "submit", class: "word solid" }, "Clone");
  const done = async (event) => {
    event.preventDefault();
    make.disabled = true;
    try {
      const answer = await fetch(api(`api/voices/clone?name=${encodeURIComponent(name.value)}&file=${encodeURIComponent(file.files[0].name)}&allowed=${allowed.checked ? "yes" : "no"}`), { method: "POST", body: file.files[0] });
      const made = await answer.json();
      if (!answer.ok) throw new Error(made.error);
      dialog.close();
      keep("narro.voice", made.id);
      await loadVoices();
      toast(made.verify ? "Made. ElevenLabs asks you to verify it on their site before use." : "Your voice is ready.");
    } catch (reason) {
      refused.hidden = false;
      refused.textContent = reason.message;
    }
    make.disabled = false;
  };
  dialog.replaceChildren(el("form", { onsubmit: done }, el("label", { class: "asked" }, "Name", name), el("label", { class: "asked" }, "One to two clear minutes of the voice, without music", file), el("label", { class: "agree" }, allowed, el("span", {}, "This is my own voice, or its speaker agreed")), el("div", { class: "hint" }, "The recording is sent to ElevenLabs, which makes the clone in your account."), refused, el("div", { class: "row end" }, word("Cancel", () => dialog.close()), make)));
  hang(dialog, anchor);
  name.focus();
}

/* ---- forms, as folio's New deck */
export const radio = (value, now, label, about, choose) => el("button", { type: "button", class: "radio", "aria-pressed": value === now, onclick: () => choose(value) }, el("i"), el("span", {}, label), about ? el("small", {}, about) : null);
export function newVideo(anchor, { templates, styled }, folder, go) {
  const dialog = $("dialog");
  let kind = "video";
  let shape = "vertical";
  let template = null;
  const name = el("input", { class: "field", placeholder: "Three things I learned", "aria-label": "Title", maxlength: 120, required: true });
  const brief = el("textarea", { class: "field", rows: 2, placeholder: "Leave empty to make it yourself", "aria-label": "Ask Claude to start it" });
  const kinds = el("div", { class: "choices", role: "group", "aria-label": "Kind" });
  const shapes = el("div", { class: "radios", role: "group", "aria-label": "Shape" });
  const look = styled?.includes(folder) ? el("div", { class: "hint" }) : null;
  const draw = () => {
    kinds.replaceChildren(...Object.entries({ video: "Video", poster: "Poster" }).map(([value, label]) => el("button", { type: "button", "aria-pressed": value === kind, onclick: () => { kind = value; template = null; if (!desk.choices.shapes[shape].kinds.includes(kind)) shape = "vertical"; draw(); } }, label)));
    const rows = [];
    for (const [value, each] of Object.entries(desk.choices.shapes)) {
      if (!each.kinds.includes(kind)) continue;
      const apps = Object.values(desk.choices.places).filter((place) => place.shapes.includes(value)).map((place) => place.label);
      rows.push(radio(value, template ? null : shape, each.label, kind === "video" ? apps.join(", ") : each.millimetres ? `${each.millimetres.join(" × ")} mm` : "", (next) => { shape = next; template = null; draw(); }));
    }
    for (const each of templates) if (each.film.kind === kind) rows.push(radio(each.name, template, each.label, "Template", (next) => { template = next; draw(); }));
    shapes.replaceChildren(...rows);
    if (look) look.textContent = template ? "A template keeps its own look." : `Starts in the style of ${folder}.`;
  };
  const make = async (event) => {
    event.preventDefault();
    try {
      const made = await post("api/videos", { title: name.value, kind, shape, template, folder, brief: brief.value });
      dialog.close();
      go(made.slug);
      if (brief.value.trim()) toast("Claude has your brief. You can start on it too.");
    } catch (reason) {
      toast(reason.message);
    }
  };
  draw();
  dialog.replaceChildren(el("form", { onsubmit: make }, el("label", { class: "asked" }, "Title", name), el("div", { class: "asked" }, "Kind", kinds), el("div", { class: "asked" }, "Start from", shapes, look), el("label", { class: "asked" }, "Ask Claude to start it", brief), el("div", { class: "row end" }, word("Cancel", () => dialog.close()), el("button", { type: "submit", class: "word solid" }, "Create"))));
  hang(dialog, anchor);
  name.focus();
}
/* One name to give, as folio's New folder. `make` answers with nothing, or throws what to say. */
export function nameForm(anchor, label, hint, value, verb, make) {
  const dialog = $("dialog");
  const field = el("input", { class: "field", value, placeholder: hint, "aria-label": label, maxlength: 60, required: true });
  const refused = el("div", { class: "refused", role: "alert", hidden: true });
  const done = async (event) => {
    event.preventDefault();
    try {
      await make(field.value.trim());
      dialog.close();
    } catch (reason) {
      refused.hidden = false;
      refused.textContent = reason.message;
    }
  };
  dialog.replaceChildren(el("form", { onsubmit: done }, el("label", { class: "asked" }, label, field), refused, el("div", { class: "row end" }, word("Cancel", () => dialog.close()), el("button", { type: "submit", class: "word solid" }, verb))));
  hang(dialog, anchor);
  field.select();
}
/* A form hangs under the button that opened it. */
function hang(dialog, anchor) {
  dialog.showModal();
  const box = anchor.getBoundingClientRect();
  Object.assign(dialog.style, { margin: 0, left: `${Math.max(8, Math.min(box.right - dialog.offsetWidth, innerWidth - dialog.offsetWidth - 8))}px`, top: `${Math.min(box.bottom + 6, Math.max(8, innerHeight - dialog.offsetHeight - 8))}px` });
}

export function showExport(made, anchor) {
  const dialog = $("dialog");
  dialog.replaceChildren(naming("Exported"), ...made.checks.map((check) => el("div", { class: "check" }, icon(check.fits ? "check" : "x", 14), el("b", {}, check.place), el("span", {}, check.says))), ...made.files.map((path) => el("div", { class: "path" }, path)), el("div", { class: "row end" }, word("Done", () => dialog.close(), { kind: "solid" })));
  hang(dialog, anchor);
}
$("dialog").addEventListener("pointerdown", (event) => {
  const box = $("dialog").getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) $("dialog").close();
});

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
    if (force || !typing($("strip"))) drawStrip();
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
  } else if (!["playing", "sound", "notes", "stretch"].includes(what)) {
    soon(false);
  }
});
/* A field that is left shows what the film holds, whatever was typed in it. */
for (const name of ["design", "music", "strip"]) {
  $(name).addEventListener("focusout", (event) => setTimeout(() => {
    if (typing($(name)) || $("menu").contains(document.activeElement)) return;
    if (event.target.matches("textarea, input")) kept[name].forget();
    soon(false);
  }));
}
