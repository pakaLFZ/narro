/* The studio's one library: what is kept for every video, what the videos gave, and what they are made of. Shown at home, and as a card to choose from while a film is edited. */
import { $, WINDOWS, api, el, icon, iconButton, openMenu, openSheet, post, shutSheet, toast, word } from "./ui.js";
import { nameForm, radio } from "./design.js";

const PLACES = { library: "Library", finished: "Finished", video: "In videos" };
const KINDS = { image: { label: "Pictures", icon: "image" }, video: { label: "Videos", icon: "film" }, audio: { label: "Sounds", icon: "wave" }, font: { label: "Fonts", icon: "text" }, document: { label: "Texts", icon: "poster" } };
const TEXTS = /\.(md|txt|srt|vtt|csv)$/i;
const UNITS = ["B", "KB", "MB", "GB"];
let files = [];
let folders = [];
let query = "";
let place = "library";
let kind = null;
const showers = new Set();

export async function loadMedia() {
  const found = await fetch(api("api/media")).then((answer) => (answer.ok ? answer.json() : null)).catch(() => null);
  if (found) ({ files, folders } = found);
  for (const show of showers) show();
}
const address = (name, id, mark) => api(`${name}/${id.split("/").map(encodeURIComponent).join("/")}?t=${mark}`);
const sizeOf = (bytes) => {
  let unit = 0;
  for (; bytes >= 1000 && unit < UNITS.length - 1; unit += 1) bytes /= 1000;
  return `${bytes.toFixed(unit > 2 ? 1 : 0)} ${UNITS[unit]}`;
};
const parentOf = (folder) => folder.split("/").slice(0, -1).join("/");
const lastOf = (folder) => folder.split("/").at(-1);
const within = (inside, folder) => !folder || inside === folder || inside.startsWith(`${folder}/`);

async function tidy(body) {
  const made = await post("api/media", body);
  await loadMedia();
  return made;
}
const orSay = (doing) => doing.catch((reason) => toast(reason.message));
/* A file by its id, or a folder of the library by its name. */
export const FINDER = WINDOWS ? "Explorer" : "Finder";
export const openInFinder = (what) => orSay(post("api/media", { do: "show", ...what }));

/* The library's folders, and a new one, for a file to go to. */
function chooseFolder(anchor, now, choose) {
  const go = (folder) => {
    shutSheet();
    orSay(choose(folder));
  };
  openSheet(anchor, [
    el("div", { class: "radios", role: "group", "aria-label": "Folder" }, radio("", now, "Library", "", go), ...folders.map((name) => radio(name, now, name.split("/").join(" › "), "", go))),
    word("New folder", () => {
      shutSheet();
      nameForm(anchor, "Name", "Launch", "", "Create", choose);
    }, { icon: "folder-plus", kind: "quiet" }),
  ], "card-menu move");
}
const keepIt = (anchor, file) => chooseFolder(anchor, null, async (folder) => {
  const made = await tidy({ do: "keep", id: file.id, folder });
  toast(`Kept in ${made.folder ? made.folder.split("/").join(" › ") : "the library"}.`);
});

function actsOf(file, anchor) {
  const mine = file.place === "library";
  return [
    { label: `Open in ${FINDER}`, pick: () => openInFinder({ id: file.id }) },
    ...(mine ? [
      { label: "Rename", pick: () => nameForm(anchor, "Name", "Name", file.name.replace(/\.[^.]+$/, ""), "Rename", (to) => tidy({ do: "rename", id: file.id, to })) },
      { label: "Move to a folder", pick: () => chooseFolder(anchor, file.folder, (folder) => tidy({ do: "move", id: file.id, folder })) },
      { label: "Move to the bin", pick: () => orSay(tidy({ do: "drop", id: file.id })) },
    ] : [{ label: "Keep in the library", pick: () => keepIt(anchor, file) }]),
  ];
}

function pictureOf(file) {
  const plain = () => el("span", { class: "glyph" }, icon(KINDS[file.kind].icon, 24));
  if (file.kind !== "image" && file.kind !== "video") return plain();
  const picture = el("img", { src: address("small", file.id, file.mark), alt: "", loading: "lazy", draggable: "false", onerror: () => picture.replaceWith(plain()) });
  return picture;
}
function tile(file, pick, acts) {
  const about = [file.video ?? (query.trim() && file.folder ? file.folder.split("/").join(" › ") : ""), sizeOf(file.bytes)].filter(Boolean).join(", ");
  const node = el("div", { class: "tile" },
    el("button", { type: "button", class: "open", "aria-label": file.name, onclick: () => pick(file) }, el("span", { class: "shot" }, pictureOf(file), file.kind === "video" ? el("i", {}, icon("play", 12)) : null), el("span", { class: "called" }, file.name), el("small", {}, about)),
    acts ? iconButton("more", `Options for ${file.name}`, (event) => openMenu(event.currentTarget, actsOf(file, event.currentTarget)), { class: "icon small", "data-tip": undefined }) : null);
  return node;
}
function folderTile(name, go, acts) {
  const count = files.filter((file) => file.place === "library" && within(file.folder, name)).length;
  return el("div", { class: "tile" },
    el("button", { type: "button", class: "open", "aria-label": `Open folder ${lastOf(name)}`, onclick: () => go(name) }, el("span", { class: "shot folder" }, icon("folder", 40)), el("span", { class: "called" }, lastOf(name)), el("small", {}, `${count} ${count === 1 ? "file" : "files"}`)),
    acts ? iconButton("more", `Options for ${lastOf(name)}`, (event) => {
      const button = event.currentTarget;
      openMenu(button, [
        { label: `Open in ${FINDER}`, pick: () => openInFinder({ folder: name }) },
        { label: "Rename", pick: () => nameForm(button, "Name", "Launch", lastOf(name), "Rename", (to) => tidy({ do: "rename folder", name, to })) },
        { label: "Move to the bin", about: "With what it holds", pick: () => orSay(tidy({ do: "drop folder", name })) },
      ]);
    }, { class: "icon small", "data-tip": undefined }) : null);
}

/* The files asked for, as tiles. Looking for words looks through every folder. */
function tiles({ folder, go, pick, kinds, acts }) {
  const asked = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const fits = (words) => asked.every((each) => words.toLowerCase().includes(each));
  const shown = files.filter((file) => file.place === place && (!kind || file.kind === kind) && (!kinds || kinds.includes(file.kind)) && fits(`${file.name} ${file.folder} ${file.video ?? ""}`) && (place !== "library" || (asked.length ? within(file.folder, folder) : file.folder === folder)));
  const inside = place === "library" && !kind ? folders.filter((name) => (asked.length ? within(name, folder) && name !== folder && fits(name) : parentOf(name) === folder)) : [];
  if (!shown.length && !inside.length) return el("div", { class: "none" }, asked.length ? `Nothing matches ${query.trim()}.` : place === "library" ? "Nothing here yet. Drop files here, or press Add files." : place === "finished" ? "What you export from a video or a poster is listed here." : "No video holds a file yet.");
  return el("div", { class: "tiles" }, ...inside.map((name) => folderTile(name, go, acts)), ...shown.map((file) => tile(file, pick, acts)));
}
function finder(draw, kinds) {
  const field = el("input", { class: "field", type: "search", value: query, placeholder: "Search the media", "aria-label": "Search the media", oninput: () => { query = field.value; draw(); } });
  const some = Object.entries(KINDS).filter(([name]) => !kinds || kinds.includes(name));
  return el("div", { class: "finder" }, el("label", {}, icon("search", 14), field),
    word(kind && some.some(([name]) => name === kind) ? KINDS[kind].label : "Every kind", (event) => openMenu(event.currentTarget, [[null, { label: "Every kind" }], ...some].map(([name, each]) => ({ label: each.label, on: name === kind, pick: () => { kind = name; draw(true); } }))), { menu: true }));
}
const placesRow = (draw) => el("div", { class: "choices", role: "group", "aria-label": "Where" }, ...Object.entries(PLACES).map(([name, label]) => el("button", { type: "button", "aria-pressed": name === place, onclick: () => { place = name; draw(true); } }, label)));

/* The way down to a folder of the library, each step a button. */
function trail(folder, go) {
  const steps = folder ? folder.split("/") : [];
  return steps.flatMap((name, index) => [icon("forward", 14), el("button", { type: "button", class: index === steps.length - 1 ? "now" : "", onclick: () => go(steps.slice(0, index + 1).join("/")) }, name)]);
}

export async function addToLibrary(chosen, folder) {
  let added = 0;
  for (const file of chosen) {
    toast(`Adding ${file.name}…`);
    try {
      const answer = await fetch(api(`api/media/add?name=${encodeURIComponent(file.name)}&folder=${encodeURIComponent(folder)}`), { method: "POST", body: file });
      const said = await answer.json();
      if (!answer.ok) throw new Error(said.error);
      added += 1;
    } catch (reason) {
      toast(reason.message);
    }
  }
  if (added === chosen.length) toast(added === 1 ? `Added ${chosen[0].name}.` : `Added ${added} files.`);
  place = "library";
  loadMedia();
}

/* The library as a page of home. `head` is the row above it. */
export function mediaPage(folder, goFolder, buttons) {
  const holder = el("div");
  const page = el("div", { class: "home media" });
  const adds = el("input", { type: "file", multiple: true, hidden: true, onchange: () => { addToLibrary([...adds.files], folder); adds.value = ""; } });
  const go = (name) => {
    query = "";
    place = "library";
    goFolder(name);
  };
  const draw = (whole = false) => {
    if (whole) {
      page.replaceChildren(
        el("header", {}, ...buttons([word("Add files", () => adds.click(), { kind: "outline", icon: "plus" }), word("New folder", (event) => nameForm(event.currentTarget, "Name", "Launch", "", "Create", (name) => tidy({ do: "add folder", name: folder ? `${folder}/${name}` : name })), { kind: "outline", icon: "folder-plus" })])),
        el("nav", { class: "where", "aria-label": "Location" }, placesRow(draw), ...(place === "library" ? [...trail(folder, go), el("span", { class: "space" }), word(`Open in ${FINDER}`, () => openInFinder({ folder }), { icon: "folder" })] : [])),
        finder(draw), holder, adds);
    }
    holder.replaceChildren(tiles({ folder, go, pick: look, acts: true }));
  };
  page.addEventListener("dragover", (event) => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    page.classList.add("drop");
  });
  for (const name of ["dragleave", "drop"]) page.addEventListener(name, (event) => (name === "drop" || !page.contains(event.relatedTarget)) && page.classList.remove("drop"));
  page.addEventListener("drop", (event) => {
    event.preventDefault();
    if (event.dataTransfer.files.length) addToLibrary([...event.dataTransfer.files], folder);
  });
  showers.clear();
  showers.add(() => page.isConnected && draw());
  draw(true);
  return page;
}

function openWide(kind, ...nodes) {
  const dialog = $("dialog");
  dialog.className = kind;
  dialog.removeAttribute("style");
  dialog.replaceChildren(...nodes);
  dialog.addEventListener("close", () => {
    dialog.className = "";
    dialog.replaceChildren();
  }, { once: true });
  dialog.showModal();
  return dialog;
}
const head = (title, dialog) => el("div", { class: "section-head named" }, el("span", {}, title), el("span", { class: "space" }), iconButton("x", "Close", () => dialog.close(), { class: "icon small", "data-tip": undefined }));

/* One file, large: watched, heard or read, and what to do with it. */
function look(file) {
  const dialog = $("dialog");
  const src = address("kept", file.id, file.mark);
  const shown = {
    image: () => el("img", { src, alt: file.name }),
    video: () => el("video", { src, controls: true, playsinline: true }),
    audio: () => el("audio", { src, controls: true }),
  }[file.kind]?.() ?? el("div", { class: "glyph" }, icon(KINDS[file.kind].icon, 40));
  const row = el("div", { class: "row end" });
  const act = (label, pick) => word(label, (event) => pick(event.currentTarget), { kind: "outline" });
  if (file.kind === "document" && TEXTS.test(file.name)) {
    fetch(src).then((answer) => answer.text()).then((text) => {
      shown.replaceWith(el("pre", { tabindex: 0 }, text));
      row.prepend(act("Copy the text", () => navigator.clipboard.writeText(text).then(() => toast("Copied."), () => toast("The text was not copied."))));
    }).catch(() => {});
  }
  row.append(act(`Open in ${FINDER}`, () => openInFinder({ id: file.id })));
  if (file.place !== "library") row.append(act("Keep in the library", () => {
    dialog.close();
    const again = [...document.querySelectorAll("#home .tile .open")].find((each) => each.getAttribute("aria-label") === file.name) ?? $("home");
    keepIt(again, file);
  }));
  openWide("look", head(file.name, dialog), shown, el("div", { class: "hint" }, [file.video ?? (file.folder ? file.folder.split("/").join(" › ") : "Library"), sizeOf(file.bytes), new Date(file.changed).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })].join(", ")), row);
}

/* A file chosen from the library while a film is edited. */
export function chooseMedia({ kinds, pick }) {
  const holder = el("div", { class: "scroll" });
  const body = el("div", { class: "body" });
  let folder = "";
  query = "";
  kind = null;
  const go = (name) => {
    folder = name;
    draw(true);
  };
  const chosen = (file) => {
    dialog.close();
    pick(file);
  };
  const draw = (whole = false) => {
    if (whole) body.replaceChildren(el("nav", { class: "where", "aria-label": "Location" }, placesRow(draw), ...(place === "library" && folder ? [iconButton("up", "Up", () => go(parentOf(folder)), { class: "icon small", "data-tip": undefined }), ...trail(folder, go)] : [])), finder(draw, kinds), holder);
    holder.replaceChildren(tiles({ folder, go, pick: chosen, kinds, acts: false }));
  };
  const dialog = openWide("choose", head("Media library", $("dialog")), body);
  showers.clear();
  showers.add(() => body.isConnected && draw());
  draw(true);
  loadMedia();
}
