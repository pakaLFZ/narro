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

  function create() {
  let root = null;
  let film = null;
  let nodes = new Map();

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
      textShadow: style.shadow ? `0 ${style.shadow / 4}px ${style.shadow}px rgb(0 0 0 / 0.45)` : "",
    });
  }

  function useFont(font) {
    if (!font?.startsWith("media/")) return;
    const name = font.replace(/\W/g, "-");
    if ([...document.fonts].some((face) => face.family.replaceAll('"', "") === name)) return;
    const face = new FontFace(name, `url("${font}")`);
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
    const lift = style.shadow ? `0 ${style.shadow / 3}px ${style.shadow}px rgb(0 0 0 / 0.35)` : "";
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
        if (layer.type === "video") Object.assign(media, { muted: true, playsInline: true, preload: "auto" });
        media.src = layer.src;
      }
      Object.assign(media.style, { display: "block", width: "100%", height: "100%", objectFit: style.fit ?? "cover" });
      kept.media = media;
      kept.written = Boolean(written);
      node.append(media);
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

  const lookOf = (layer) => JSON.stringify([layer.type, layer.style, layer.text, layer.src, layer.html, layer.css, layer.motion, layer.in?.kind, layer.out?.kind]);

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
      if (old && old !== kept) old.node.remove();
      Object.assign(kept, { look, layer });
      before.delete(layer.id);
      nodes.set(layer.id, kept);
    }
    for (const gone of before.values()) gone.node.remove();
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
    for (const kept of nodes.values()) {
      const { layer, node } = kept;
      const t = moment - layer.start;
      const shown = !layer.hidden && moment >= layer.start - 1e-6 && moment < layer.end - 1e-6;
      node.style.visibility = shown ? "visible" : "hidden";
      if (kept.media && !kept.written && layer.type === "video") kept.time = shown ? t + (layer.from ?? 0) : null;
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
      if (typeof kept.motion === "function") kept.motion(t);
      else kept.motion?.time?.(t);
    }
  }

  /* In the editor the browser plays the film's video layers; the render has the engine place them. */
  function follow(playing) {
    for (const kept of nodes.values()) {
      if (!kept.media || kept.written || kept.layer.type !== "video") continue;
      const { media, time } = kept;
      if (time === null || time === undefined) {
        media.pause();
        continue;
      }
      if (Math.abs(media.currentTime - time) > (playing ? 0.25 : 0.01)) media.currentTime = time;
      if (playing && media.paused) media.play().catch(() => {});
      if (!playing && !media.paused) media.pause();
    }
  }

  /* A text layer's own node, whole and still, to be typed in; the next mount builds it again. */
  function open(id) {
    const kept = nodes.get(id);
    Object.assign(kept, { look: "", pieces: [] });
    kept.node.textContent = kept.layer.text;
    return kept.node;
  }

  const sizeOf = (id) => {
    const node = nodes.get(id)?.node;
    return node ? { width: node.offsetWidth, height: node.offsetHeight } : null;
  };
  return { mount, paint, follow, open, valueOf, stateOf, sizeOf, node: (id) => nodes.get(id)?.node ?? null };
  }

  window.Stage = { ...create(), create };
})();
