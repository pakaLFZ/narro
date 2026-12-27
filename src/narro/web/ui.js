/* Small pieces every part of the page is made of. */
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
  select: '<path d="M4 4l6.5 16 2.3-7.2L20 10.5z"/>',
  text: '<path d="M4 7V5h16v2"/><path d="M12 5v14"/><path d="M9 19h6"/>',
  circle: '<circle cx="12" cy="12" r="9"/>',
  image: '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
  film: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18M17 3v18M3 8h4M3 12h18M3 16h4M17 8h4M17 16h4"/>',
  wave: '<path d="M2 12h2M6 8v8M10 4v16M14 8v8M18 6v12M22 12h0"/>',
  music: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  captions: '<rect width="18" height="14" x="3" y="5" rx="2"/><path d="M7 15h4M15 15h2M7 11h2M13 11h4"/>',
  code: '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v1a7 7 0 0 0 14 0v-1M12 18v4"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  closed: '<path d="M10.7 5.1A10.7 10.7 0 0 1 12 5c6.500 0 10 7 10 7a17.600 17.600 0 0 1-2.200 3.200M6.600 6.600A17.400 17.400 0 0 0 2 12s3.500 7 10 7a10 10 0 0 0 5.400-1.600M2 2l20 20"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  unlock: '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.900-1"/>',
  key: '<path d="M12 3l9 9-9 9-9-9z"/>',
  split: '<path d="M12 3v18"/><path d="M8 8H4v8h4M16 8h4v8h-4"/>',
  copy: '<rect width="13" height="13" x="8" y="8" rx="2"/><path d="M4 16V5a1 1 0 0 1 1-1h11"/>',
  trash: '<path d="M3 6h18M19 6v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>',
  redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.500a5.500 5.500 0 0 0 0 11H13"/>',
  left: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/>',
  right: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M15 3v18"/>',
  beside: '<rect width="18" height="14" x="3" y="5" rx="2"/><path d="M12 5v14"/>',
  bottom: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 15h18"/>',
  media: '<path d="M18 22H4a2 2 0 0 1-2-2V6"/><rect width="16" height="16" x="6" y="2" rx="2"/><circle cx="12" cy="8" r="2"/><path d="m22 13-1.300-1.300a2.400 2.400 0 0 0-3.400 0L11 18"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  minus: '<path d="M5 12h14"/>',
  more: '<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>',
  download: '<path d="M12 15V3M7 10l5 5 5-5M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
  frame: '<path d="M3 8V5a2 2 0 0 1 2-2h3M16 3h3a2 2 0 0 1 2 2v3M21 16v3a2 2 0 0 1-2 2h-3M8 21H5a2 2 0 0 1-2-2v-3"/>',
  record: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3" fill="currentColor"/>',
  poster: '<rect width="14" height="18" x="5" y="3" rx="2"/><path d="M9 8h6M9 12h3"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.900a2 2 0 0 1-1.700-.900L9.600 3.900A2 2 0 0 0 7.900 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',
  "folder-plus": '<path d="M12 10v6M9 13h6"/><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.900a2 2 0 0 1-1.700-.900L9.600 3.900A2 2 0 0 0 7.900 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2z"/>',
  "folder-input": '<path d="M2 9V5a2 2 0 0 1 2-2h3.900a2 2 0 0 1 1.700.900l.800 1.200a2 2 0 0 0 1.700.900H20a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-1"/><path d="M2 13h10M9 16l3-3-3-3"/>',
  up: '<path d="m5 12 7-7 7 7M12 19V5"/>',
  forward: '<path d="m9 18 6-6-6-6"/>',
  pointer: '<path d="M12.586 12.586 19 19"/><path d="M3.688 3.037a.497.497 0 0 0-.651.651l6.500 15.999a.501.501 0 0 0 .947-.062l1.569-6.083a2 2 0 0 1 1.448-1.479l6.124-1.579a.5.5 0 0 0 .063-.947z"/>',
  region: '<path d="M12.034 12.681a.498.498 0 0 1 .647-.647l9 3.500a.5.5 0 0 1-.033.943l-3.444 1.068a1 1 0 0 0-.660.660l-1.067 3.443a.5.5 0 0 1-.943.033z"/><path d="M21 11V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h6"/>',
  eraser: '<path d="M21 21H8a2 2 0 0 1-1.420-.587l-3.994-3.999a2 2 0 0 1 0-2.828l10-10a2 2 0 0 1 2.829 0l5.999 6a2 2 0 0 1 0 2.828L12.834 21"/><path d="m5.082 11.090 8.828 8.828"/>',
  bell: '<path d="M10.268 21a2 2 0 0 0 3.464 0"/><path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .740-1.673C19.410 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326"/>',
  fit: '<path d="M16 12h6M8 12H2M12 2v2M12 8v2M12 14v2M12 20v2"/><path d="m19 15 3-3-3-3M5 9l-3 3 3 3"/>',
  "go-back": '<path d="m12 19-7-7 7-7M19 12H5"/>',
  "go-on": '<path d="M5 12h14M12 5l7 7-7 7"/>',
  shapes: '<path d="M8.300 10a.7.7 0 0 1-.626-1.079L11.400 3a.7.7 0 0 1 1.198-.043L16.300 8.900a.7.7 0 0 1-.572 1.100z"/><rect x="3" y="14" width="7" height="7" rx="1"/><circle cx="17.500" cy="17.500" r="3.500"/>',
  sort: '<path d="m3 16 4 4 4-4M7 20V4M21 8l-4-4-4 4M17 4v16"/>',
  cursor: '<path d="M4.040 4.690a.5.5 0 0 1 .650-.650l16 6.500a.5.5 0 0 1-.063.947l-6.124 1.580a2 2 0 0 0-1.438 1.435l-1.579 6.126a.5.5 0 0 1-.947.063z"/>',
  screen: '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="M2 9h20M6 6.500h.010M9 6.500h.010"/>',
  zoom: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.300-4.300M11 8v6M8 11h6"/>',
  expand: '<path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/>',
  home: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .7-1.500l7-6a2 2 0 0 1 2.600 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  ruler: '<path d="M13 7 8.700 2.700a2.400 2.400 0 0 0-3.400 0L2.700 5.300a2.400 2.400 0 0 0 0 3.400L7 13"/><path d="m8 6 2-2M18 16l2-2"/><path d="m17 11 4.300 4.300c.940.940.940 2.460 0 3.400l-2.600 2.600c-.940.940-2.460.940-3.400 0L11 17"/><path d="M21.200 6.800a1 1 0 0 0-4-4L3.800 16.200a2 2 0 0 0-.500.800L2 21.400a.5.5 0 0 0 .600.600l4.400-1.300a2 2 0 0 0 .800-.500z"/>',
  message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M13 8H7M17 12H7"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.500 5.100 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.500-6.900A2 2 0 0 0 16.800 4H7.200a2 2 0 0 0-1.700 1.100z"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.300-4.300"/>',
  monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8M12 17v4"/>',
  clip: '<path d="m21.400 11.100-9.200 9.200a6 6 0 0 1-8.500-8.500l8.600-8.600a4 4 0 0 1 5.700 5.700l-8.600 8.600a2 2 0 0 1-2.800-2.800l8.500-8.500"/>',
  baseline: '<path d="M4 20h16"/><path d="m6 16 6-12 6 12"/><path d="M8 12h8"/>',
  bucket: '<path d="m19 11-8-8-8.600 8.600a2 2 0 0 0 0 2.800l5.200 5.200c.8.8 2 .8 2.800 0z"/><path d="m5 2 5 5M2 13h15"/><path d="M22 20a2 2 0 1 1-4 0c0-1.600 1.700-2.400 2-4 .300 1.600 2 2.400 2 4z"/>',
  "align-left": '<path d="M21 5H3M15 12H3M17 19H3"/>',
  "align-center": '<path d="M21 5H3M17 12H7M19 19H5"/>',
  "align-right": '<path d="M21 5H3M21 12H9M21 19H7"/>',
  highlight: '<path d="m9 11-6 6v3h9l3-3"/><path d="m22 12-4.600 4.600a2 2 0 0 1-2.800 0l-5.200-5.200a2 2 0 0 1 0-2.800L14 4"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  chat: '<path d="M21 15a2 2 0 0 1-2 2H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  magnet: '<path d="M6 3v8a6 6 0 0 0 12 0V3h-4v8a2 2 0 0 1-4 0V3zM6 7h4M14 7h4"/>',
};

export const $ = (id) => document.getElementById(id);
export const WINDOWS = navigator.userAgent.includes("Windows");
/* Whether the top row lacks room for all its buttons; in the app the window's own buttons, or the traffic lights, take some of it. */
export const tight = matchMedia(`(width < ${window.__TAURI_INTERNALS__ ? (WINDOWS ? 1060 : 990) : 920}px)`);
/* What a tight row still has no room for folds into "...", from the right; the first five tools and Copy stay. */
const FOLDS = ["undo", "eraser", "arrow"];
export const foldedTools = () => [...$("tools").querySelectorAll("[data-tool-button][hidden]")];
export function fitRow() {
  const [left, tools, right] = ["left-tools", "tools", "right-tools"].map($);
  if (!tools.firstElementChild || !right.firstElementChild) return;
  for (const node of foldedTools()) node.hidden = false;
  if (!tight.matches) return;
  const edge = (group, side, end) => group[end].getBoundingClientRect()[side];
  const touches = () => edge(left, "right", "lastElementChild") > edge(tools, "left", "firstElementChild") - 4 || edge(tools, "right", "lastElementChild") > edge(right, "left", "firstElementChild") - 4 || edge(right, "right", "lastElementChild") > innerWidth - (parseFloat(getComputedStyle(right).paddingRight) || 0) - 4;
  for (const name of FOLDS) {
    if (!touches()) return;
    const node = tools.querySelector(`[data-tool-button="${name}"]`);
    if (node) node.hidden = true;
  }
}
const base = new URL(document.baseURI);
export const api = (path) => new URL(path, base).href;
export const within = (value, low, high) => Math.min(high, Math.max(low, value));

export async function post(path, body) {
  const answer = await fetch(api(path), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const said = await answer.json().catch(() => ({ error: `The server answered ${answer.status}.` }));
  if (!answer.ok) throw new Error(said.error);
  return said;
}

export function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

export function keep(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* a private window keeps nothing */
  }
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || (value === false && !name.startsWith("aria-"))) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node.setAttribute(name, value === true && !name.startsWith("aria-") ? "" : value);
  }
  node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/* Puts these into the node and leaves alone what is there already, so it keeps its place, its focus and its scroll. */
export function fill(node, children) {
  const wanted = new Set(children);
  for (const old of [...node.childNodes]) if (!wanted.has(old)) old.remove();
  children.forEach((child, index) => {
    if (node.childNodes[index] !== child) node.insertBefore(child, node.childNodes[index] ?? null);
  });
}

/* Keeps what was made under a name until what it shows, or the object it was made for, is another. A drawing lets go of all it did not ask for. */
export function keeper() {
  let last = new Map();
  let now = new Map();
  return { keep(name, shows, make, owner = null) {
    const shown = JSON.stringify(shows);
    let one = last.get(name);
    if (one?.shown !== shown || one.owner !== owner) one = { shown, owner, made: make() };
    now.set(name, one);
    return one.made;
  }, draw(paint) {
    now = new Map();
    paint();
    last = now;
  }, forget: () => (last = new Map()) };
}

export function icon(name, size = 16) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [key, value] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 1.7, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(key, value);
  svg.innerHTML = ICONS[name];
  return svg;
}

export const iconButton = (name, label, onclick, extra = {}) => el("button", { type: "button", class: "icon", "aria-label": label, "data-tip": label, onclick, ...extra }, icon(name));
export const word = (label, onclick, extra = {}) => el("button", { type: "button", class: `word ${extra.kind ?? ""}`, onclick, disabled: extra.disabled, "aria-haspopup": extra.menu ? "menu" : undefined }, extra.icon ? icon(extra.icon, 14) : null, el("span", {}, label), extra.menu ? icon("down", 14) : null);
export const id = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");

let toastTimer;
/* A line at the foot of the page; `then` gives it a button. */
export function toast(text, then) {
  $("toast").replaceChildren(el("span", {}, text), then ? word(then.label, () => { $("toast").hidden = true; then.pick(); }, { kind: "solid" }) : "");
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), then ? 9000 : 5000);
}

/* A menu, or any small card, under the button that opened it, or where the pointer is. */
export function openSheet(anchor, nodes, kind = "", pointer = null) {
  const menu = $("menu");
  menu.className = kind;
  menu.replaceChildren(...nodes);
  menu.hidden = false;
  anchor.setAttribute("aria-expanded", "true");
  menu.anchor = anchor;
  const box = pointer ? new DOMRect(pointer.clientX, pointer.clientY) : anchor.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(box.left, innerWidth - menu.offsetWidth - 8))}px`;
  const below = box.bottom + 6;
  menu.style.top = `${below + menu.offsetHeight > innerHeight - 8 ? Math.max(8, box.top - 6 - menu.offsetHeight) : below}px`;
}
export function shutSheet() {
  const menu = $("menu");
  if (menu.hidden) return;
  menu.hidden = true;
  if (menu.anchor && !menu.anchor.hasAttribute("data-pane")) menu.anchor.setAttribute("aria-expanded", "false");
}
/* Rows of a menu. With `ticks`, the chosen one is ticked on the left, as in a picker; otherwise on the right. */
export function openMenu(anchor, rows, ticks = false, pointer = null) {
  openSheet(anchor, rows.flatMap((row) => [row.divide ? el("i", { class: "divide" }) : null, el("button", { type: "button", role: "menuitem", class: "item", onclick: () => { shutSheet(); row.pick(); } }, ticks ? el("i", { class: "tick" }, row.on ? icon("check", 14) : null) : null, el("span", {}, row.label, row.about ? el("small", {}, row.about) : null), !ticks && row.on ? icon("check", 16) : null)]).filter(Boolean), "", pointer);
  $("menu").querySelector("button")?.focus();
}
addEventListener("pointerdown", (event) => {
  document.documentElement.dataset.input = "pointer";
  if (!$("menu").contains(event.target)) shutSheet();
}, true);

export const clock = (frame, fps) => {
  const seconds = frame / fps;
  return `${Math.floor(seconds / 60)}:${(seconds % 60).toFixed(2).padStart(5, "0")}`;
};
