/* A second version beside the one under review, at the same moment. Its clip is made when it is asked for and let go of when it is closed, so at most two are open. */
import { $, api, el, iconButton, openMenu, word } from "./ui.js";

const JUMP_SECONDS = 0.25;
const NUDGE_SECONDS = 0.02;
const NUDGE = 0.05;
const main = $("video");
const heads = [el("div", { class: "side-head" }), el("div", { class: "side-head" })];
const holder = el("div", { id: "beside" });
let clip = null;
let heard = 0;
export let beside = null;

export function showBeside(slug, version) {
  const hearing = heard;
  closeBeside();
  heard = hearing;
  beside = version;
  clip = el("video", { playsinline: true, preload: "auto", src: api(`media/${slug}/${version.v}/video.mp4`), "aria-label": `Version ${version.v}` });
  clip.muted = true;
  for (const name of ["loadedmetadata", "seeked"]) clip.addEventListener(name, follow);
  holder.style.setProperty("--ratio", version.width / version.height);
  holder.replaceChildren(clip);
  $("stage").append(...heads, holder);
  $("stage").classList.add("two");
}

export function closeBeside() {
  if (!clip) return;
  clip.pause();
  clip.removeAttribute("src");
  clip.load();
  clip = beside = null;
  heard = 0;
  for (const node of [...heads, holder]) node.remove();
  $("stage").classList.remove("two");
}

/* The second clip goes where the first one is. While both play, a small lag is made up by speed, so neither stutters. */
export function follow() {
  if (!clip?.readyState || !main.readyState) return;
  const last = clip.duration - 0.5 / beside.fps;
  const lag = Math.min(main.currentTime, last) - clip.currentTime;
  const near = main.paused ? 0.25 / beside.fps : JUMP_SECONDS;
  if (Math.abs(lag) > near && !clip.seeking) clip.currentTime += lag;
  const over = main.currentTime >= last;
  if (main.paused || over) {
    if (!clip.paused) clip.pause();
    return;
  }
  const rate = main.playbackRate * (1 + (Math.abs(lag) > NUDGE_SECONDS ? Math.sign(lag) * NUDGE : 0));
  if (clip.playbackRate !== rate) clip.playbackRate = rate;
  if (clip.paused) clip.play().catch(() => {});
}

/* One of the two is heard, unless the sound is off. */
export function hear(silent) {
  const second = clip && heard === 1;
  main.muted = silent || Boolean(second);
  if (clip) clip.muted = silent || !second;
}

export function drawHeads(versions, current, silent, choose) {
  if (!beside) return;
  for (const [side, shown] of [current, beside].entries()) {
    const rows = versions.toReversed().map((each) => ({ label: `Version ${each.v}`, about: each.summary, on: each.v === shown.v, pick: () => choose(side, each) }));
    heads[side].replaceChildren(
      word(`Version ${shown.v}`, (event) => openMenu(event.currentTarget, rows), { menu: true }),
      iconButton(heard === side ? "sound" : "mute", `Hear version ${shown.v}`, () => { heard = side; choose(); }, { "aria-pressed": heard === side, disabled: silent }),
      side ? iconButton("x", "Close the second version (Esc)", () => choose(null)) : "");
  }
}
