/* Draws a film at a moment. A frame depends only on the film and the time, so the editor and the render show the same one. */
(() => {
  const EASE = {
    linear: (p) => p,
    in: (p) => p * p * p,
    out: (p) => 1 - (1 - p) ** 3,
    inout: (p) => (p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2),
    back: (p) => 1 + 2.70158 * (p - 1) ** 3 + 1.70158 * (p - 1) ** 2,
    bounce: (p) => {
      if (p < 1 / 2.75) return 7.5625 * p * p;
      if (p < 2 / 2.75) return 7.5625 * (p -= 1.5 / 2.75) * p + 0.75;
      if (p < 2.5 / 2.75) return 7.5625 * (p -= 2.25 / 2.75) * p + 0.9375;
      return 7.5625 * (p -= 2.625 / 2.75) * p + 0.984375;
    },
    elastic: (p) => (p === 0 || p === 1 ? p : 2 ** (-10 * p) * Math.sin(((p * 10 - 0.75) * 2 * Math.PI) / 3) + 1),
    hold: () => 0,
  };
  const REST = { x: null, y: null, scale: 1, rotation: 0, opacity: 1, blur: 0 };
  const FONTS = '"Inter Variable", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif';
  const within = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));

  /* Each pointer is drawn from its tip at 0, 0, one unit tall. */
  const POINTERS = {
    arrow: (color) => `<svg viewBox="0 0 24 24" style="position:absolute;left:-0.21em;top:-0.125em;width:1em;height:1em;overflow:visible;filter:drop-shadow(0 0.04em 0.06em rgb(0 0 0 / 0.35))"><path d="M5 3v16.300l4.200-3.900 2.700 6.200 3-1.300-2.700-6.100 5.800-.3z" fill="${color}" stroke="#ffffff" stroke-width="1.500" stroke-linejoin="round"/></svg>`,
    hand: (color) => `<svg viewBox="0 0 24 24" style="position:absolute;left:-0.375em;top:-0.09em;width:1em;height:1em;overflow:visible;filter:drop-shadow(0 0.04em 0.06em rgb(0 0 0 / 0.35))"><path d="M7.300 13.200V3.700a1.700 1.700 0 0 1 3.400 0v6.100c.300-1.300 3-1.200 3.200.400.600-1 2.900-.7 3 .7.700-.8 2.600-.4 2.600 1.300v3.600c0 3.700-2.300 6.200-6 6.200-3.100 0-4.700-1.300-6.200-3.900l-2.700-4.600c-.8-1.500 1.300-2.700 2.400-1.300z" fill="${color}" stroke="#ffffff" stroke-width="1.300" stroke-linejoin="round"/></svg>`,
    dot: (color) => `<i style="position:absolute;left:-0.300em;top:-0.300em;width:0.600em;height:0.600em;border-radius:50%;background:${color};opacity:0.55"></i>`,
    none: () => "",
  };
  const PAN = 0.7;
  const MOST_AHEAD = 1;
  const READY_BEFORE = 1.5;
  const NEAR_END = 0.5;
  const HELD = 0.25;
  /* A browser opens few connections to one server, WebKit six, and a clip keeps one until it is wholly there. So the clips on their way are few, and leave room for the film's sound. */
  const MOST_COMING = 3;
  const MOST_UNFINISHED = 4;
  const MOST_LOADED = 24;
  const LOOK_EVERY = 200;
  const SOON = 5;
  const REST_AFTER = 1000;
  const REST_FOR = 100;
  const glide = (p) => p * p * p * (10 + p * (6 * p - 15));

  /* Where the pointer is, m seconds into the picture. A point marked as a glide is reached from the last one as a hand reaches it, on a slight arc. */
  function pointAt(path, m) {
    if (!path.length) return null;
    if (m <= path[0][0]) return [path[0][1], path[0][2]];
    let low = 0;
    let high = path.length - 1;
    if (m >= path[high][0]) return [path[high][1], path[high][2]];
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (path[middle][0] <= m) low = middle;
      else high = middle;
    }
    const [t, x, y] = path[low];
    const [until, nx, ny, glides] = path[high];
    const p = (m - t) / (until - t);
    if (!glides) return [x + (nx - x) * p, y + (ny - y) * p];
    const eased = glide(p);
    const bow = Math.sin(Math.PI * eased) * 0.08;
    return [x + (nx - x) * eased + (ny - y) * bow, y + (ny - y) * eased - (nx - x) * bow];
  }

  /* The part of the picture in view: its left, its top and its width, all from 0 to 1. */
  const viewOf = ({ x, y, scale }) => ({ left: within(x - 0.5 / scale, 0, 1 - 1 / scale), top: within(y - 0.5 / scale, 0, 1 - 1 / scale), wide: 1 / scale });
  const WHOLE = { left: 0, top: 0, wide: 1 };
  function viewAt(zooms, m) {
    let now = WHOLE;
    for (const [index, zoom] of zooms.entries()) {
      if (m < zoom.start) break;
      const joins = index > 0 && zoom.start - zooms[index - 1].end < 0.02;
      const from = joins ? viewOf(zooms[index - 1]) : WHOLE;
      const leaves = !(index + 1 < zooms.length && zooms[index + 1].start - zoom.end < 0.02);
      const pan = Math.min(PAN, (zoom.end - zoom.start) / (leaves ? 2 : 1));
      const to = viewOf(zoom);
      const mix = (a, b, p) => ({ left: a.left + (b.left - a.left) * p, top: a.top + (b.top - a.top) * p, wide: a.wide + (b.wide - a.wide) * p });
      if (m >= zoom.end) now = leaves ? WHOLE : to;
      else if (leaves && m > zoom.end - pan) now = mix(WHOLE, to, glide((zoom.end - m) / pan));
      else now = mix(from, to, glide(within((m - zoom.start) / pan)));
    }
    return now;
  }

  /* The pointer pressed, and the ring each press sends out. */
  function pressAt(clicks, m) {
    let press = 0;
    let ring = null;
    for (const click of clicks) {
      if (m < click.t - 0.08) break;
      const until = Math.max(click.until, click.t + 0.1);
      press = Math.max(press, within((m - click.t + 0.08) / 0.08) * within((until + 0.12 - m) / 0.12));
      if (m >= click.t && m < click.t + 0.55) ring = { click, p: (m - click.t) / 0.55, held: 0 };
      else if (until - click.t > HELD && m >= click.t && m < until + 0.2) ring = { click, p: 1, held: within((until + 0.2 - m) / 0.2) };
    }
    return { press, ring };
  }
  function drawPointer(kept, at, clicks, m, size) {
    const { pointer, ring } = kept;
    const now = pressAt(clicks, m);
    pointer.style.visibility = at ? "" : "hidden";
    ring.style.visibility = at && now.ring ? "" : "hidden";
    if (!at) return;
    Object.assign(pointer.style, { fontSize: `${size}px`, transform: `translate(${at[0]}px, ${at[1]}px) scale(${1 - now.press * 0.16})` });
    if (!now.ring) return;
    const { p, held, click } = now.ring;
    const spot = click.until - click.t > HELD ? at : click.at ?? at;
    const wide = held ? size * 0.8 : size * (0.3 + 1.1 * EASE.out(p));
    Object.assign(ring.style, { width: `${wide}px`, height: `${wide}px`, opacity: held ? held * 0.28 : (1 - p) * 0.5, transform: `translate(${spot[0] - wide / 2}px, ${spot[1] - wide / 2}px)` });
  }
  function pointerNodes(into, look, color, click) {
    const ring = document.createElement("div");
    ring.style.cssText = `position:absolute;left:0;top:0;border-radius:50%;background:${click}`;
    const pointer = document.createElement("div");
    pointer.style.cssText = "position:absolute;left:0;top:0;width:0;height:0;transform-origin:0 0";
    pointer.innerHTML = POINTERS[look](color);
    into.append(ring, pointer);
    return { ring, pointer };
  }
  /* The second of a layer's own file that shows t seconds into the layer. */
  const inFile = (layer, t) => t * (layer.speed ?? 1) + (layer.from ?? 0);
  const PLAYS = { muted: true, playsInline: true, preload: "auto" };
  const moves = (layer) => layer.type === "video" || (layer.type === "screen" && /\.(mp4|mov|m4v|webm)$/i.test(layer.src));

  function create() {
  let root = null;
  let now = 0;
  let playing = false;
  let film = null;
  let nodes = new Map();
  let feed = null;
  let looked = 0;

  /* A property's value, t seconds into the layer. The ease on a keyframe shapes the way from it to the next. */
  function valueOf(layer, name, t) {
    const keys = layer.keys?.[name];
    if (!keys?.length) return layer[name] ?? REST[name] ?? (name === "x" ? film.width / 2 : film.height / 2);
    if (t <= keys[0].t) return keys[0].v;
    for (let index = 1; index < keys.length; index += 1) {
      const from = keys[index - 1];
      const to = keys[index];
      if (t < to.t) return from.v + (to.v - from.v) * EASE[from.ease ?? "inout"]((t - from.t) / (to.t - from.t));
    }
    return keys.at(-1).v;
  }

  function wordsOf(text, letters) {
    if (letters) return Array.from(text);
    const parts = [];
    for (const part of new Intl.Segmenter(undefined, { granularity: "word" }).segment(text)) {
      if (parts.length && !part.isWordLike && !/\s/.test(part.segment)) parts[parts.length - 1] += part.segment;
      else parts.push(part.segment);
    }
    return parts;
  }

  /* Text in pieces that arrive one by one; the whole line is laid out from the start, so nothing shifts as they come. */
  function fillText(node, text, split) {
    node.replaceChildren();
    if (!split) {
      node.textContent = text;
      return [];
    }
    const pieces = [];
    for (const [index, line] of text.split("\n").entries()) {
      if (index) node.append(document.createElement("br"));
      for (const word of wordsOf(line, split === "type")) {
        if (/^\s+$/.test(word)) {
          node.append(word);
          continue;
        }
        const piece = document.createElement("span");
        piece.style.display = split === "type" ? "inline" : "inline-block";
        piece.textContent = word;
        node.append(piece);
        pieces.push(piece);
      }
    }
    return pieces;
  }

  function dressText(node, style) {
    Object.assign(node.style, {
      boxSizing: "border-box",
      width: `${style.width ?? 840}px`,
      fontFamily: style.font ? `"${style.font.startsWith("media/") ? style.font.replace(/\W/g, "-") : style.font}", ${FONTS}` : FONTS,
      fontSize: `${style.size ?? 96}px`,
      fontWeight: style.weight ?? 700,
      lineHeight: style.line ?? 1.12,
      letterSpacing: `${style.spacing ?? -0.02}em`,
      textAlign: style.align ?? "center",
      color: style.color ?? "#111111",
      whiteSpace: "pre-wrap",
      overflowWrap: "break-word",
      textWrap: "balance",
      padding: `${style.padding ?? 0}px`,
      background: style.fill ?? "none",
      borderRadius: `${style.radius ?? 0}px`,
      webkitTextStroke: style.stroke && style.stroke_width ? `${style.stroke_width}px ${style.stroke}` : "",
      paintOrder: "stroke fill",
      textShadow: style.shadow ? `0 ${style.shadow / 4}px ${style.shadow}px rgb(0 0 0 / ${style.shadow_strength ?? 0.45})` : "",
    });
  }

  function useFont(font) {
    if (!font?.startsWith("media/")) return;
    const name = font.replace(/\W/g, "-");
    if ([...document.fonts].some((face) => face.family.replaceAll('"', "") === name)) return;
    const face = new FontFace(name, `url("${font}")`, { weight: "100 900" });
    document.fonts.add(face);
    face.load().catch(() => {});
  }

  function build(layer) {
    const node = document.createElement("div");
    node.dataset.layer = layer.id;
    Object.assign(node.style, { position: "absolute", left: 0, top: 0, transformOrigin: "50% 50%" });
    const kept = { node, pieces: [], layer };
    const style = layer.style ?? {};
    const size = { width: `${style.width ?? 800}px`, height: `${style.height ?? 800}px` };
    const lift = style.shadow ? `0 ${style.shadow / 3}px ${style.shadow}px rgb(0 0 0 / ${style.shadow_strength ?? 0.35})` : "";
    if (layer.type === "text") {
      useFont(style.font);
      dressText(node, style);
      const split = [layer.in?.kind, layer.out?.kind].find((kind) => kind === "words" || kind === "type");
      kept.pieces = fillText(node, layer.text, split);
    } else if (layer.type === "captions") {
      useFont(style.font);
      dressText(node, style);
    } else if (layer.type === "shape") {
      Object.assign(node.style, { boxSizing: "border-box", width: `${style.width ?? 400}px`, height: `${style.height ?? 400}px`, background: style.fill ?? "#111111", borderRadius: style.form === "ellipse" ? "50%" : `${style.radius ?? 0}px`, border: style.stroke && style.stroke_width ? `${style.stroke_width}px solid ${style.stroke}` : "", boxShadow: lift });
    } else if (layer.type === "image" || layer.type === "video") {
      Object.assign(node.style, size, { borderRadius: `${style.radius ?? 0}px`, overflow: "hidden", boxShadow: lift });
      const written = document.getElementById(`media-${layer.id}`);
      const media = written ?? document.createElement(layer.type === "image" ? "img" : "video");
      if (!written) {
        if (layer.type === "video") Object.assign(media, PLAYS);
        if (!feed || layer.type === "image") media.src = layer.src;
      }
      Object.assign(media.style, { display: "block", width: "100%", height: "100%", objectFit: style.fit ?? "cover" });
      kept.media = media;
      kept.written = Boolean(written);
      node.append(media);
    } else if (layer.type === "screen") {
      buildScreen(kept, style, lift);
    } else if (layer.type === "cursor") {
      const wide = `${style.size ?? 110}px`;
      Object.assign(node.style, { width: wide, height: wide });
      const middle = document.createElement("div");
      middle.style.cssText = "position:absolute;left:50%;top:50%";
      node.append(middle);
      Object.assign(kept, pointerNodes(middle, style.pointer ?? "arrow", style.color ?? "#111111", style.click_color ?? "#0a84ff"));
    } else if (layer.type === "html") {
      Object.assign(node.style, size);
      const inside = document.createElement("div");
      inside.id = `html-${layer.id}`;
      inside.style.cssText = "position:absolute;inset:0";
      inside.innerHTML = `<style>@scope { ${layer.css ?? ""} }</style>${layer.html ?? ""}`;
      node.append(inside);
      kept.inside = inside;
    }
    return kept;
  }

  /* A picture of a screen in its window, with a view that zooms and a pointer that moves with it. */
  function buildScreen(kept, style, lift) {
    const { node, layer } = kept;
    const width = style.width ?? 900;
    const height = style.height ?? 600;
    const frame = style.frame ?? "window";
    const phone = frame === "phone";
    const edge = phone ? Math.round(width * 0.035) : 0;
    const bar = frame === "window" || frame === "browser" ? Math.round(Math.max(24, width * 0.04)) : 0;
    const radius = style.radius ?? 24;
    const shadow = style.shadow ?? 60;
    Object.assign(node.style, { width: `${width}px`, height: `${height}px`, borderRadius: `${radius}px`, overflow: "hidden", background: phone ? "#111111" : style.fill ?? "#f3f3f2", boxShadow: lift || `0 ${shadow / 3}px ${shadow}px rgb(0 0 0 / ${style.shadow_strength ?? 0.35})` });
    if (bar) {
      const top = document.createElement("div");
      top.style.cssText = `position:absolute;inset:0 0 auto;height:${bar}px;display:flex;align-items:center;gap:${bar * 0.2}px;padding:0 ${bar * 0.4}px`;
      for (const color of ["#ff5f57", "#febc2e", "#28c840"]) {
        const light = document.createElement("i");
        light.style.cssText = `width:${bar * 0.3}px;height:${bar * 0.3}px;border-radius:50%;background:${color}`;
        top.append(light);
      }
      if (frame === "browser") {
        const address = document.createElement("div");
        address.style.cssText = `flex:1;height:${bar * 0.62}px;margin:0 ${bar * 2.2}px 0 ${bar * 1.2}px;border-radius:${bar * 0.2}px;background:rgb(0 0 0 / 0.06);font:500 ${bar * 0.34}px/${bar * 0.62}px ${FONTS};text-align:center;color:rgb(0 0 0 / 0.6);overflow:hidden;white-space:nowrap;text-overflow:ellipsis`;
        address.textContent = layer.address ?? "";
        top.append(address);
      }
      node.append(top);
    }
    const view = document.createElement("div");
    view.style.cssText = `position:absolute;left:${edge}px;right:${edge}px;top:${bar + edge}px;bottom:${edge}px;overflow:hidden;border-radius:${phone ? radius - edge : 0}px`;
    const whole = document.createElement("div");
    const wide = width - edge * 2;
    const high = wide / (layer.ratio ?? 1.6);
    whole.style.cssText = `position:absolute;left:0;top:0;width:${wide}px;height:${high}px;transform-origin:0 0`;
    const written = document.getElementById(`media-${layer.id}`);
    const media = written ?? document.createElement(moves(layer) ? "video" : "img");
    if (!written) {
      if (moves(layer)) Object.assign(media, PLAYS);
      if (!feed || !moves(layer)) media.src = layer.src;
    }
    Object.assign(media.style, { display: "block", width: "100%", height: "100%", objectFit: "fill" });
    whole.append(media);
    view.append(whole);
    node.append(view);
    Object.assign(kept, { media, written: Boolean(written), whole, wide, high }, pointerNodes(whole, style.pointer ?? "arrow", style.pointer_color ?? "#111111", style.click_color ?? "#0a84ff"));
  }
  function paintScreen(kept, t) {
    const { layer, whole, wide, high } = kept;
    const m = inFile(layer, t);
    const view = viewAt(layer.zooms ?? [], m);
    whole.style.transform = `scale(${1 / view.wide}) translate(${-view.left * wide}px, ${-view.top * high}px)`;
    const point = pointAt(layer.path ?? [], m);
    const clicks = (layer.clicks ?? []).map((click) => (click.x === undefined ? click : { ...click, at: [click.x * wide, click.y * high] }));
    drawPointer(kept, point && [point[0] * wide, point[1] * high], clicks, m, wide * 0.036 * (layer.style?.pointer_size ?? 1));
  }

  /* An html layer's own motion: code that gets its root and gsap, and returns a paused timeline or a function of the time. */
  function setMotion(kept) {
    if (kept.layer.type !== "html" || !kept.layer.motion || kept.motion !== undefined) return;
    try {
      kept.motion = new Function("root", "gsap", kept.layer.motion)(kept.inside, window.gsap) ?? null;
    } catch (reason) {
      kept.motion = null;
      console.error(`layer "${kept.layer.id}": ${reason}`);
    }
  }

  const lookOf = (layer) => JSON.stringify([layer.type, layer.style, layer.text, layer.src, layer.html, layer.css, layer.motion, layer.ratio, layer.address, layer.in?.kind, layer.out?.kind]);

  function mount(target, next) {
    root = target;
    film = next;
    root.style.background = film.background;
    root.style.width = `${film.width}px`;
    root.style.height = `${film.height}px`;
    const before = nodes;
    nodes = new Map();
    for (const layer of film.layers) {
      if (layer.type === "audio") continue;
      const look = lookOf(layer);
      const old = before.get(layer.id);
      const kept = old?.look === look ? old : build(layer);
      if (old && old !== kept) drop(old);
      Object.assign(kept, { look, layer });
      if (kept !== old && kept.media && !kept.written && moves(layer)) attend(kept);
      before.delete(layer.id);
      nodes.set(layer.id, kept);
    }
    for (const gone of before.values()) drop(gone);
    // The first layer is on top, so it comes last in the page.
    [...nodes.values()].reverse().forEach((kept, index) => {
      if (root.children[index] !== kept.node) root.insertBefore(kept.node, root.children[index] ?? null);
      setMotion(kept);
    });
  }

  /* What an entrance or an exit does, p from 0 (away) to 1 (in place). */
  function arrive(state, kind, p, amount) {
    const eased = EASE.out(p);
    const far = (1 - eased) * film.height * 0.05 * amount;
    if (kind === "rise") state.y += far;
    if (kind === "drop") state.y -= far;
    if (kind === "left") state.x -= far * 2;
    if (kind === "right") state.x += far * 2;
    if (kind === "pop") state.scale *= Math.max(0, EASE.back(p));
    if (kind === "zoom") state.scale *= 1 + (1 - eased) * 0.35 * amount;
    if (kind === "blur") state.blur += (1 - eased) * 28 * amount;
    if (kind === "wipe") state.wipe = eased;
    if (kind === "pop") state.opacity *= within(p * 4);
    else if (!["wipe", "words", "type"].includes(kind)) state.opacity *= eased;
  }

  function showPieces(kept, kind, p, leaving) {
    const count = kept.pieces.length;
    kept.pieces.forEach((piece, index) => {
      Object.assign(piece.style, { visibility: "", opacity: "", transform: "" });
      if (kind === "type") {
        piece.style.visibility = p * count > index || p >= 1 ? "" : "hidden";
        return;
      }
      const spread = 0.6;
      const own = EASE.out(within((p - (index / Math.max(1, count)) * spread) / (1 - spread)));
      piece.style.opacity = own;
      piece.style.transform = own >= 1 ? "" : `translateY(${(1 - own) * (leaving ? -0.5 : 0.5)}em)`;
    });
  }

  function paintCaptions(kept, t) {
    const { layer, node } = kept;
    const line = layer.lines.findIndex((each) => t >= each.start && t < each.end);
    if (line < 0) {
      node.style.visibility = "hidden";
      return;
    }
    if (kept.line !== line || kept.text !== layer.lines[line].text) {
      kept.pieces = fillText(node, layer.lines[line].text, "words");
      kept.line = line;
      kept.text = layer.lines[line].text;
    }
    // Each word lights for a share of the line as long as the word is.
    const { start, end } = layer.lines[line];
    const total = kept.pieces.reduce((sum, piece) => sum + piece.textContent.length + 1, 0);
    let from = start;
    for (const piece of kept.pieces) {
      const until = from + ((end - start) * (piece.textContent.length + 1)) / total;
      piece.style.color = t >= from && t < until ? layer.style?.highlight ?? "#ffd60a" : "";
      from = until;
    }
  }

  function stateOf(layer, moment) {
    const t = moment - layer.start;
    const length = layer.end - layer.start;
    const state = { wipe: 1 };
    for (const name of Object.keys(REST)) state[name] = valueOf(layer, name, t);
    if (layer.loop) {
      const { kind, seconds, amount = 1 } = layer.loop;
      const turn = Math.sin((t / seconds) * 2 * Math.PI);
      if (kind === "float") state.y += turn * film.height * 0.008 * amount;
      if (kind === "pulse") state.scale *= 1 + turn * 0.04 * amount;
      if (kind === "wiggle") state.rotation += turn * 3 * amount;
      if (kind === "spin") state.rotation += (t / seconds) * 360;
      if (kind === "drift") state.scale *= 1 + (t / length) * 0.12 * amount;
    }
    if (layer.in) arrive(state, layer.in.kind, within(t / layer.in.seconds), layer.in.amount ?? 1);
    if (layer.out) arrive(state, layer.out.kind, within((length - t) / layer.out.seconds), layer.out.amount ?? 1);
    return state;
  }

  function paint(moment) {
    now = moment;
    for (const kept of nodes.values()) {
      const { layer, node } = kept;
      const t = moment - layer.start;
      const shown = !layer.hidden && moment >= layer.start - 1e-6 && moment < layer.end - 1e-6;
      node.style.visibility = shown ? "visible" : "hidden";
      if (kept.media && !kept.written && moves(layer)) kept.time = shown ? inFile(layer, t) : null;
      if (!shown) continue;
      const state = stateOf(layer, moment);
      node.style.transform = `translate(${state.x}px, ${state.y}px) translate(-50%, -50%) rotate(${state.rotation}deg) scale(${state.scale})`;
      node.style.opacity = state.opacity;
      node.style.filter = state.blur > 0.05 ? `blur(${state.blur}px)` : "";
      node.style.clipPath = state.wipe < 1 ? `inset(0 ${(1 - state.wipe) * 100}% 0 0)` : "";
      if (kept.pieces.length && layer.type === "text") {
        const leaving = layer.out && ["words", "type"].includes(layer.out.kind) && layer.end - moment < layer.out.seconds;
        if (leaving) showPieces(kept, layer.out.kind, within((layer.end - moment) / layer.out.seconds), true);
        else showPieces(kept, layer.in?.kind ?? layer.out.kind, ["words", "type"].includes(layer.in?.kind) ? within(t / layer.in.seconds) : 1, false);
      }
      if (layer.type === "captions") paintCaptions(kept, t);
      if (layer.type === "screen") paintScreen(kept, t);
      if (layer.type === "cursor") drawPointer(kept, [0, 0], layer.clicks ?? [], t, layer.style?.size ?? 110);
      if (typeof kept.motion === "function") kept.motion(t);
      else kept.motion?.time?.(t);
    }
  }

  /* In the editor the browser plays the film's video layers; the render has the engine place them.
     A clip makes one jump at a time, to the newest place asked for: a jump begun before the last one landed would throw that one's loading away, and a clip once late would never show again. While playing it lands ahead by as long as the last jump took. */
  /* The last place a clip is sent to: past the end of its file it rests on its last picture. */
  const lastOf = (media) => media.duration - (playing ? 0.05 : 0.005) || Infinity;
  /* A clip a little ahead of the film comes to its end before its layer does. It keeps its last picture: played again it would begin anew. */
  const over = ({ media, time }) => playing && media.ended && time > media.duration - NEAR_END;
  const isShown = ({ time }) => time !== null && time !== undefined;
  function place(kept) {
    const { media, time, layer } = kept;
    if (!isShown(kept) || media.readyState === 0 || media.seeking || over(kept)) return;
    if (kept.asked) {
      kept.took = Math.min(MOST_AHEAD, (performance.now() - kept.asked) / 1000);
      kept.asked = 0;
    }
    if (Math.abs(media.currentTime - Math.min(time, lastOf(media))) <= (playing ? 0.25 : 0.01)) return;
    kept.asked = performance.now();
    media.currentTime = Math.min(time + (playing ? (kept.took ?? 0) * (layer.speed ?? 1) : 0), lastOf(media));
  }
  /* A clip whose loading broke, as when the server started again, is loaded again, later each time. */
  function attend(kept) {
    const { media } = kept;
    const mine = () => kept.media === media;
    for (const name of ["loadedmetadata", "seeked"]) media.addEventListener(name, () => mine() && place(kept));
    media.addEventListener("loadeddata", () => (kept.broke = 0));
    media.addEventListener("canplaythrough", feedClips);
    media.addEventListener("error", () => {
      if (!media.hasAttribute("src")) return;
      kept.broke = (kept.broke ?? 0) + 1;
      setTimeout(() => mine() && media.isConnected && media.hasAttribute("src") && media.load(), 500 * 2 ** Math.min(6, kept.broke));
    });
  }

  /* A clip that is taken away or not needed gives its connection, its decoder and its memory back now, not when the browser next tidies up. */
  function letGo(media) {
    if (!media.hasAttribute("src")) return;
    media.pause();
    media.removeAttribute("src");
    media.load();
  }
  function drop(kept) {
    stopRenewal(kept);
    clearTimeout(kept.resting);
    if (kept.media && !kept.written && moves(kept.layer)) letGo(kept.media);
    kept.node.remove();
  }

  const clips = () => [...nodes.values()].filter(({ media, written, layer }) => media && !written && moves(layer));
  const isFed = ({ media }) => media.hasAttribute("src");
  /* How long until a clip is needed: what is seen now, then what comes, then what was. */
  function waitOf({ layer }) {
    if (layer.hidden) return Infinity;
    if (now >= layer.end) return film.duration + now - layer.end;
    return Math.max(0, layer.start - now);
  }
  const isWhole = ({ media }) => media.buffered.length > 0 && media.buffered.end(media.buffered.length - 1) > media.duration - 0.5;
  /* Gives the clips their files, the soonest needed first. `feed` turns a layer's source into the address its file has now. */
  function feedClips() {
    if (!feed) return;
    looked = performance.now();
    let coming = 0;
    let unfinished = 0;
    let loaded = 0;
    for (const kept of clips().sort((one, other) => waitOf(one) - waitOf(other))) {
      const { media, layer } = kept;
      const needed = waitOf(kept) === 0;
      const room = needed || (coming < MOST_COMING && unfinished < MOST_UNFINISHED && loaded < MOST_LOADED);
      if (!isFed(kept) && room) media.src = feed(layer.src);
      if (!isFed(kept)) continue;
      if (!needed && (unfinished >= MOST_UNFINISHED || loaded >= MOST_LOADED)) {
        letGo(media);
        continue;
      }
      // One that cannot be loaded is tried again by itself, and keeps no other waiting.
      if (media.error) continue;
      loaded += 1;
      if (!isWhole(kept)) unfinished += 1;
      if (media.readyState < 4) coming += 1;
    }
  }

  /* Another file has taken the place of the one a clip plays. The new one is made ready beneath the old, which stays seen until the same moment is drawn, and only while the film stands still; one that is not needed for a while is simply loaded anew. Answers whether all have gone over. A picture of the old one laid on top would do as well, but WebKit stops the whole page for a second to take one from a clip it has not drawn yet. */
  function renew(names) {
    let done = true;
    for (const kept of clips()) {
      if (!names.includes(kept.layer.src) || !isFed(kept)) continue;
      if (kept.renewal || (playing && waitOf(kept) < SOON)) {
        done = false;
        continue;
      }
      if (!isShown(kept) || kept.media.readyState === 0) {
        letGo(kept.media);
        continue;
      }
      const media = Object.assign(document.createElement("video"), PLAYS);
      media.style.cssText = `${kept.media.style.cssText};position:absolute;left:0;top:0;z-index:-1`;
      kept.renewal = media;
      const moment = () => Math.min(kept.media.currentTime, media.duration - 0.005);
      let tries = 0;
      const finish = () => {
        if (kept.renewal !== media) return;
        clearInterval(kept.nudging);
        kept.renewal = null;
        const old = kept.media;
        kept.media = media;
        kept.asked = 0;
        Object.assign(media.style, { position: "", left: "", top: "", zIndex: "" });
        attend(kept);
        letGo(old);
        old.remove();
        follow(playing);
      };
      media.addEventListener("loadedmetadata", () => (media.currentTime = moment()));
      media.addEventListener("error", () => kept.renewal === media && stopRenewal(kept));
      // WebKit may draw the first picture of a file just loaded, and stay on it, though it says it is at another moment. A jump by a hair makes it draw again.
      kept.nudging = setInterval(() => {
        tries += 1;
        if (tries > 10 && media.readyState >= 2) return finish();
        if (!media.seeking && media.readyState >= 2) media.currentTime = moment() + (tries % 2 ? 0.002 : 0);
      }, 300);
      const drawn = (_, { mediaTime }) => (Math.abs(mediaTime - moment()) < 0.1 ? finish() : media.requestVideoFrameCallback(drawn));
      media.requestVideoFrameCallback(drawn);
      media.src = feed(kept.layer.src);
      kept.media.after(media);
      done = false;
    }
    feedClips();
    return done;
  }
  function stopRenewal(kept) {
    const media = kept.renewal;
    if (!media) return;
    kept.renewal = null;
    clearInterval(kept.nudging);
    letGo(media);
    media.remove();
  }

  /* A layer that has been seen keeps its picture in the browser's memory, at twice the film's size on such a screen: some fifty megabytes for a large one. Taken out of the layout for a moment, it gives that back, and then stands ready again as if never seen. An html layer may measure itself, so it stays. */
  function rest(kept) {
    clearTimeout(kept.resting);
    const { node, layer } = kept;
    if (layer.type === "html") return;
    kept.resting = setTimeout(() => {
      node.style.display = "none";
      kept.resting = setTimeout(() => (node.style.display = ""), REST_FOR);
    }, REST_AFTER);
  }
  function awake(kept) {
    clearTimeout(kept.resting);
    kept.node.style.display = "";
  }

  function follow(plays) {
    const other = plays !== playing;
    playing = plays;
    for (const kept of nodes.values()) {
      const seen = kept.node.style.visibility !== "hidden";
      if (seen !== Boolean(kept.seen)) (seen ? awake : rest)(kept);
      kept.seen = seen;
    }
    const live = clips();
    if (other || !playing || performance.now() - looked > LOOK_EVERY) feedClips();
    for (const kept of live) {
      const { media, layer } = kept;
      const shown = isShown(kept);
      if (playing) stopRenewal(kept);
      // The next clip stands ready at its first picture before its turn comes.
      if (!shown && playing && now < layer.start && layer.start - now < READY_BEFORE && Math.abs(media.currentTime - inFile(layer, 0)) > 0.01 && !media.seeking && media.readyState) media.currentTime = inFile(layer, 0);
      if (shown) place(kept);
      const speed = shown || !playing ? layer.speed ?? 1 : 0;
      if (media.playbackRate !== speed) media.playbackRate = speed;
      if (shown && playing && media.paused && !over(kept)) media.play().catch(() => {});
      if (!playing && !media.paused) media.pause();
    }
  }
  /* Sets every clip going at no speed, before the film and its sound begin; its turn then only gives it its speed. WebKit asks the Mac's sound for leave each time a clip is told to play while there is sound, also a muted one, and stops the whole page until the answer comes: some milliseconds, or seconds on a busy Mac. */
  function ready() {
    for (const { media } of clips()) {
      if (!media.hasAttribute("src") || !media.paused || media.ended) continue;
      media.playbackRate = 0;
      media.play().catch(() => {});
    }
  }
  /* Everything drawn is taken away, and every clip let go of. */
  function clear() {
    for (const kept of nodes.values()) drop(kept);
    nodes = new Map();
  }

  /* Where a screen's picture and pointer are inside the layer now, for the editor to put its handles on. */
  function screenOf(layer, moment) {
    const kept = nodes.get(layer.id);
    if (kept) awake(kept);
    if (!kept?.whole) return null;
    const m = inFile(layer, moment - layer.start);
    const view = viewAt(layer.zooms ?? [], m);
    const style = layer.style ?? {};
    const top = (style.height ?? 600) - kept.whole.parentNode.offsetHeight - (style.frame === "phone" ? kept.whole.parentNode.offsetLeft : 0);
    return { m, view, wide: kept.wide, high: kept.high, left: kept.whole.parentNode.offsetLeft, top, point: pointAt(layer.path ?? [], m) };
  }

  /* A text layer's own node, whole and still, to be typed in; the next mount builds it again. */
  function open(id) {
    const kept = nodes.get(id);
    Object.assign(kept, { look: "", pieces: [] });
    kept.node.textContent = kept.layer.text;
    return kept.node;
  }

  const sizeOf = (id) => {
    const kept = nodes.get(id);
    if (!kept) return null;
    awake(kept);
    const { node } = kept;
    return { width: node.offsetWidth, height: node.offsetHeight };
  };
  return { mount, paint, follow, ready, clear, renew, feedBy: (address) => (feed = address), playing: () => clips().filter(isFed).map(({ media, layer }) => ({ src: layer.src, from: media.src })), open, screenOf, valueOf, stateOf, sizeOf, node: (id) => nodes.get(id)?.node ?? null };
  }

  window.Stage = { ...create(), create, moves, inFile };
})();
