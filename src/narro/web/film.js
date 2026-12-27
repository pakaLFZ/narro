/* The film being worked on, shared with the agent: changes show at once, travel to film.json in order, and can be undone, the agent's too. */
import { api, post, toast } from "./ui.js";

const RETRY_MS = 1500;
const WHOLE = ["shape", "duration", "background", "fps", "scenes", "layers"];

export const desk = {
  slug: null,
  film: null,
  music: null,
  score: null,
  sound: null,
  wrong: null,
  style: null,
  revision: null,
  choices: null,
  picked: [],
  now: 0,
  playing: false,
  waiting: false,
  looping: false,
  stretch: null,
  notes: [],
  recording: false,
  snapping: true,
  typing: false,
  lifting: false,
};

const listeners = [];
export const onChange = (listener) => listeners.push(listener);
/* A part of the page that cannot draw a change does not keep it from the others. */
export const tell = (what) => {
  for (const listener of listeners) {
    try {
      listener(what);
    } catch (reason) {
      reportError(reason);
    }
  }
};

export const layerOf = (id) => desk.film?.layers.find((layer) => layer.id === id) ?? null;
export const pickedLayers = () => desk.picked.map(layerOf).filter(Boolean);
export const isPoster = () => desk.film?.kind === "poster";
export const frameOf = (seconds) => Math.round(seconds * desk.film.fps);
export const toFrame = (seconds) => frameOf(seconds) / desk.film.fps;
export const short = (value) => Math.round(value * 1000) / 1000;

export function pick(ids) {
  desk.picked = ids;
  tell("picked");
}

export function freeId(stem, issued = []) {
  const taken = new Set([...desk.film.layers.map((layer) => layer.id), ...issued]);
  let id = stem;
  for (let count = 2; taken.has(id); count += 1) id = `${stem}-${count}`;
  return id;
}

const getAt = (target, path) => path.split(".").reduce((at, name) => at?.[name], target);
function putAt(target, path, value) {
  const names = path.split(".");
  const last = names.pop();
  for (const name of names) target = target[name] ??= {};
  if (value === null) delete target[last];
  else target[last] = structuredClone(value);
}

/* Applies edits to the film here and answers with the edits that take them back. */
function apply(edits) {
  const back = [];
  const { film } = desk;
  for (const edit of edits) {
    const index = film.layers.findIndex((layer) => layer.id === (edit.id ?? edit.layer?.id));
    if (edit.do === "film" || (edit.do === "layer" && index >= 0)) {
      const target = edit.do === "film" ? film : film.layers[index];
      const old = {};
      for (const [path, value] of Object.entries(edit.set)) {
        old[path] = structuredClone(getAt(target, path) ?? null);
        putAt(target, path, value);
      }
      back.unshift({ ...edit, set: old });
    } else if (edit.do === "add" && index < 0) {
      film.layers.splice(edit.at ?? 0, 0, structuredClone(edit.layer));
      back.unshift({ do: "remove", id: edit.layer.id });
    } else if (edit.do === "remove" && index >= 0) {
      back.unshift({ do: "add", at: index, layer: film.layers.splice(index, 1)[0] });
    } else if (edit.do === "move" && index >= 0) {
      film.layers.splice(edit.at, 0, film.layers.splice(index, 1)[0]);
      back.unshift({ do: "move", id: edit.id, at: index });
    }
  }
  return back;
}

const done = [];
const undone = [];
export const canUndo = () => done.length > 0;
export const canRedo = () => undone.length > 0;

function keepStep(step) {
  done.push(step);
  if (done.length > 300) done.shift();
  undone.length = 0;
}

/* Edits are one step to undo, with the score and the places of comments they bring along. Those that finish the step before, `onto`, are undone with it. */
export function change(edits, { score, places, onto } = {}) {
  if (!edits.length) return;
  const step = { go: edits, back: apply(edits), music: score && { go: score, back: desk.music }, places };
  if (onto && onto === done.at(-1)) {
    onto.go = [...onto.go, ...step.go];
    onto.back = [...step.back, ...onto.back];
    onto.music = step.music ?? onto.music;
    onto.places = places ?? onto.places;
  } else keepStep(step);
  sendStep(edits, score, places);
  return done.at(-1);
}
function sendStep(edits, score, places) {
  send(edits);
  if (score) setMusic(score, true);
  if (places) tell({ places: places.go });
  tell("film");
}

/* A drag: every set replaces the one before it, and only the last is kept and sent. Edits worked out from the film as it was are given as a function. */
let moving = null;
export function gesture() {
  let back = [];
  let edits = [];
  const mine = { set(next) {
    apply(back);
    edits = typeof next === "function" ? next() : next;
    back = apply(edits);
    tell("film");
  }, done({ score, places } = {}) {
    moving = null;
    if (!edits.length) return adoptLate();
    keepStep({ go: edits, back, music: score && { go: score, back: desk.music }, places });
    sendStep(edits, score, places);
    return done.at(-1);
  }, cancel() {
    moving = null;
    apply(back);
    adoptLate();
    tell("film");
  } };
  moving = mine;
  return mine;
}

function step(from, to, way) {
  if (moving) return;
  const each = from.pop();
  if (!each) return;
  to.push(each);
  const edits = each[way];
  if (each.music) setMusic(each.music[way], true);
  if (each.places) tell({ places: each.places[way] });
  if (!edits) return;
  apply(edits);
  send(edits);
  desk.picked = desk.picked.filter(layerOf);
  tell("film");
}
export const undo = () => step(done, undone, "back");
export const redo = () => step(undone, done, "go");

/* Each edit remembers its video, so opening another one does not drop those still waiting. `held` is a film.json with a mistake in it: edits wait until it is mended. */
let queue = [];
let sending = false;
let held = false;
let late = null;
const waiting = () => queue.some((each) => each.slug === desk.slug);
export const pending = () => !held && (waiting() || sending);

function send(edits) {
  queue.push({ slug: desk.slug, path: "film", body: { edits } });
  flush();
}

export function setMusic(score, quiet = false) {
  if (!quiet) keepStep({ music: { go: score, back: desk.music } });
  desk.music = score;
  queue.push({ slug: desk.slug, path: "music", body: { score } });
  flush();
  tell("music");
}

const stateOf = (slug) => fetch(api(`api/v/${slug}`)).then((answer) => (answer.ok ? answer.json() : null)).catch(() => null);

async function flush() {
  if (sending || held || !queue.length) return;
  sending = true;
  let state = null;
  while (queue.length && !held) {
    const { slug, path, body } = queue[0];
    // Edits made while the last ones travelled go together.
    let count = 1;
    while (path === "film" && queue[count]?.path === "film" && queue[count].slug === slug) count += 1;
    const sent = path === "film" ? { edits: queue.slice(0, count).flatMap((each) => each.body.edits) } : body;
    try {
      state = await post(`api/v/${slug}/${path}`, sent);
      formerly.add(state.revision);
      queue.splice(0, count);
    } catch (reason) {
      if (reason instanceof TypeError) {
        await new Promise((resolve) => setTimeout(resolve, RETRY_MS));
        continue;
      }
      toast(reason.message);
      const there = await stateOf(slug);
      if (there?.wrong && !there.film) {
        held = slug === desk.slug;
        if (held) break;
      }
      queue = queue.filter((each) => each.slug !== slug);
      if (slug === desk.slug) done.length = undone.length = 0;
      state = there;
    }
  }
  sending = false;
  if (state) adopt(state, true);
}

function adoptLate() {
  if (late && !pending()) adopt(late, late.mine);
}

/* A state read before an edit from here can arrive after that edit was answered. A film that was here before is therefore read again, and taken only if the server still holds it: the agent may have gone back to it. */
const formerly = new Set();
async function readAgain() {
  const { slug, revision } = desk;
  const state = await stateOf(slug);
  if (state && desk.revision === revision) adopt(state, false, true);
}

const same = (one, other) => {
  if (one === other) return true;
  if (!one || !other || typeof one !== "object" || typeof other !== "object" || Array.isArray(one) !== Array.isArray(other)) return false;
  const names = Object.keys(one);
  return names.length === Object.keys(other).length && names.every((name) => same(one[name], other[name]));
};
/* A layer the server holds as it is here stays the object it was, so what is drawn for it stays too. */
function keepLayers(film) {
  if (!film || !desk.film) return;
  const here = new Map(desk.film.layers.map((layer) => [layer.id, layer]));
  film.layers = film.layers.map((layer) => (same(here.get(layer.id), layer) ? here.get(layer.id) : layer));
}

/* What the server holds becomes what is shown, unless something here is still on its way there. */
export function adopt(state, mine = false, sure = false) {
  if (state.slug !== desk.slug) return;
  if (held && state.film) {
    held = false;
    desk.film = state.film;
    for (const each of queue) if (each.slug === desk.slug && each.path === "film") apply(each.body.edits);
    Object.assign(desk, { wrong: null, revision: state.revision });
    tell("film");
    return flush();
  }
  if (waiting() || sending || moving || desk.typing) {
    late = { ...state, mine };
    return;
  }
  late = null;
  if (!mine && !sure && state.revision !== desk.revision && formerly.has(state.revision)) return readAgain();
  formerly.add(state.revision);
  const before = desk.film;
  if (before && !state.film && state.wrong) {
    desk.wrong = state.wrong;
    toast(`The film was just saved with a mistake, so this is the one before it. ${state.wrong}`);
    return tell("wrong");
  }
  const other = !mine && before && state.film && desk.revision && state.revision !== desk.revision;
  keepLayers(state.film);
  Object.assign(desk, { film: state.film, music: state.music, score: state.score, sound: state.sound, wrong: state.wrong, style: state.style, revision: state.revision });
  if (other) {
    const back = {};
    const go = {};
    for (const name of WHOLE) {
      back[name] = before[name];
      go[name] = state.film[name];
    }
    if (JSON.stringify(back) !== JSON.stringify(go)) {
      keepStep(structuredClone({ go: [{ do: "film", set: go }], back: [{ do: "film", set: back }] }));
      toast("Claude changed the film.", { label: "Undo", pick: undo });
    }
  }
  desk.picked = desk.picked.filter(layerOf);
  tell("film");
}
export const settle = adoptLate;

export function enterFilm(slug) {
  Object.assign(desk, { slug, film: null, music: null, score: null, sound: null, wrong: null, style: null, revision: null, picked: [], stretch: null, notes: [], now: 0, playing: false, waiting: false, typing: false });
  held = false;
  late = moving = null;
  formerly.clear();
  done.length = undone.length = 0;
}

/* The edit that gives a property a value now: a keyframe where it moves already or while recording, its plain value otherwise. */
export function valued(stage, layer, name, value) {
  const t = short(toFrame(desk.now) - layer.start);
  const keys = layer.keys?.[name];
  if (!keys?.length && !desk.recording) return { [name]: short(value) };
  const near = 0.5 / desk.film.fps;
  const next = (keys ?? []).filter((key) => Math.abs(key.t - t) > near);
  const old = (keys ?? []).find((key) => Math.abs(key.t - t) <= near);
  if (!keys?.length && t > near) next.push({ t: 0, v: short(stage.valueOf(layer, name, t)) });
  next.push({ ...(old ?? {}), t, v: short(value) });
  next.sort((a, b) => a.t - b.t);
  return { [`keys.${name}`]: next };
}

/* Beats of the score, in seconds, for things to land on. */
export function beats() {
  const { score, film } = desk;
  if (!score?.bpm) return [];
  const found = [];
  for (let at = 0; at <= film.duration + 1e-6; at += 60 / score.bpm) found.push(at);
  return found;
}

export async function upload(file, purpose = "media") {
  const answer = await fetch(api(`api/v/${desk.slug}/media?for=${purpose}&name=${encodeURIComponent(file.name || "picture.png")}`), { method: "POST", body: file });
  const said = await answer.json();
  if (!answer.ok) throw new Error(said.error);
  return said;
}
