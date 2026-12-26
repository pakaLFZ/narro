/* The picture of each scene, drawn small by the same code as the frame. A clip is a still of the frame it shows, so nothing here plays, decodes or stays connected. */
import { api, el } from "./ui.js";

let sheets = [];
const waiting = new Set();
let drawing = false;
let since = "";

/* The stills are asked for anew at the next drawing, as when a clip has been replaced. */
export function renewStills() {
  since = `?${Date.now()}`;
}

export function forgetSheets() {
  sheets = [];
  waiting.clear();
}

function load(source) {
  const image = new Image();
  image.src = source;
  return image.decode().catch(() => {}).then(() => image);
}

/* One sheet after another, so that making stills never takes every connection from the picture. A sheet keeps its old look until its new stills are here. */
async function drawWaiting() {
  if (drawing) return;
  drawing = true;
  try {
    for (const sheet of waiting) {
      waiting.delete(sheet);
      const { slug, moment, since, ...film } = JSON.parse(sheet.look);
      const loading = [];
      for (const layer of film.layers) {
        delete layer.motion;
        if (layer.style?.font?.startsWith("media/")) delete layer.style.font;
        if (window.Stage.moves(layer)) {
          layer.src = api(`still/${slug}/${layer.src}/${window.Stage.inFile(layer, moment - layer.start).toFixed(3)}.jpg${since}`);
          if (layer.type === "video") layer.type = "image";
          loading.push(load(layer.src));
        } else if (layer.src) layer.src = api(`stage/${slug}/${layer.src}`);
      }
      sheet.stills = await Promise.all(loading);
      sheet.stage.mount(sheet.node, film);
      sheet.stage.paint(moment);
    }
  } finally {
    drawing = false;
  }
}

export function sheetOf(slug, film, moment, index, wide) {
  const { width, height, background } = film;
  const layers = film.layers.filter((layer) => layer.type !== "audio" && !layer.hidden && layer.start <= moment && layer.end > moment);
  const look = JSON.stringify({ slug, moment, since, width, height, background, layers });
  const sheet = (sheets[index] ??= { node: el("i", { class: "mini" }), stage: window.Stage.create() });
  if (sheet.look !== look) {
    sheet.look = look;
    waiting.add(sheet);
    drawWaiting();
  }
  sheet.node.style.transform = `scale(${wide / width})`;
  return sheet.node;
}
