---
name: narro
description: Make short videos and posters with the person on one film of layers, give them music, a voice and captions, revise them from notes on exact frames, and study or compare videos frame by frame. Use when the user asks for a video, reel, short, clip, animation, motion graphic, poster, cover or background music, wants a video analysed, compared or turned into a template, mentions narro, or has sent notes on a video.
---

# narro

Short videos and posters, made by a person and an agent on one film of layers. A video is `film.json` (layers with keyframes) and, beside it, `music.json`. The person edits the same files in the editor, so either of you can do any part. `narro VERB --help` lists every option.

`narro skill` prints this first part, `narro skill TOPIC` one topic of the list at its end, `narro skill all` everything. Read a topic before you do its kind of work.

Joining a film that is there already: `narro notes NAME --context` gives it in one answer, the scenes, what is shown when, the data behind it, the versions, what was asked before and the open comments. `narro find WORDS` finds a number, a name, a script or a data file over all films. `narro list` names every video.

## The loop

1. `narro taste` prints what the person likes and avoids. Read it before making anything.
2. `narro new NAME --title "Title"` prints the path of a starter `film.json`. Add `--shape`, `--fps 60`, `--poster`, `--template NAME` or `--folder FOLDER`. In a folder with a style it starts in that style and prints it: follow it. A title chosen in the app may already have a film: `narro list`.
3. Write `film.json`. Put pictures, clips, sounds and fonts in `media/` beside it; `narro media use NAME FILE` copies one from the library there and prints its `src`. A picture you drew, or anything made from data, goes in with `narro add`: see `narro skill data`. The layers and their fields are in `narro skill film`.
4. `narro check NAME` names the layer and field of any mistake, and prints the scenes, the layers and the length of a beat.
5. `narro look NAME --at 0,1.2,3` draws those moments without a render. Open the picture. The next look replaces it, unless `--out FILE` names another. Look at the first frame, the middle of every movement and every scene. For a poster, page 1 is `0.5` and page 2 is `1.5`.
6. Tell the person it is ready. `narro open NAME` shows it on their screen; run it only when they asked to see it.
7. Run `narro wait NAME` in the background. It ends when they send notes, send a brief from the New form, or approve a version.
8. `narro notes NAME`, then open each note's pictures: the frame with their drawing, and the part they point at. A note may have no words, only marks: the picture shows what is meant. A note names its moment, its layer if one was chosen, its place in the frame's own pixels, and any files they attached. Each note comes as soon as it is written. A note on a layer brings what that layer was made from: read that script and its data before you answer.
9. Make the change, check, look, then `narro reply NAME NOTE "what changed" --fixed`. Leave out `--fixed` to answer or ask. A note on a rendered version needs a newer render before it can be fixed; a note on the film in the editor does not. Go back to 7.
10. `narro ask NAME "question" --at 3.2` pins a question to a moment.

`narro render NAME --summary "what changed"` makes the next version, for the person to review or export. Do not render just to look. Only the frames that changed are drawn, and it says which scenes they are in; `--whole` draws them all again. `narro export NAME --cover 1.5` takes the newest version, so render first if the film changed; it writes the MP4 and a cover picture and says what RedNote, Instagram and X make of it. For a poster, export writes a PNG of each page and one PDF; there is nothing to render.

## Working on one film together

- Read `film.json` again right before each write. The person may have changed it since.
- Make small edits to the layers you mean to change. Do not write the whole file again from memory.
- Never undo or overwrite what the person changed. If your idea clashes with theirs, ask.
- Keep every layer's `id`. Notes, undo and the person's open selection go by it.
- A saved change shows in the open editor at once, and the person can undo it. A file with a mistake is not shown, so run `narro check` after each write.
- Layers marked `"locked": true` are the person's to change.
- Approval and "Done" belong to the person.

## Name a place, trace a number

A video is its NAME, version 3 of it `NAME@3`, a layer its `id`, a moment its seconds, a page of a poster its number. What the person copies for you reads `narro NAME@3 at 12.30 s (Scene)` or `narro NAME page 2`: see it with `narro look NAME --version 3 --at 12.3`, without `--version` for the film in the editor.

`narro trace NAME LAYER` says what script and data a layer was made from, the line that makes it again, and what has changed since; `narro find 0.674` where a number is shown, in every film. Give the script and the data with `narro add` when you put a picture in. Never guess a source: leave it untraced and say so (`narro skill data`).

## Limits

- A person decides whether the music is good. The voice is a computer's.
- narro generates no footage or pictures. It arranges what it is given and what it can draw.
- The free areas come from published guides for Instagram. RedNote publishes no official figures that were found.

## Topics

| `narro skill ...` | Holds |
|---|---|
| `media` | the library of files that outlive one video |
| `data` | what a picture is made from: `narro add`, `trace`, `find`, and what an export carries |
| `film` | `film.json`: shapes, every layer type and its fields, keyframes, clips, an example with every layer |
| `demos` | recording a web page or an app, pointer, clicks and zooms |
| `music` | music, effects, beats, voice |
| `shorts` | what makes a good short: hook, sizes, cuts, length |
| `study` | measure, review and compare videos, make a template from one |
| `bank` | what worked in others' demos |
| `style` | the look of a folder |
| `taste` | what the person likes and avoids, and when to add to it |

## media: The media library

Files that outlive one video, or are for the person to use, go in the studio's one library, never in Downloads or on the Desktop. The person sees them under Media.

| To | Run |
|---|---|
| Hand something over: finished films, covers, the words of a post | `narro media add FILE... --folder cavitas/launch` |
| Look for something before making or fetching it again | `narro media list WORDS --all`: the library, the exports, and what every video is made of |
| Take a file into a video | `narro media use NAME FILE` |
| Get the path of a file | `narro media path FILE` |

What `narro export` writes is listed there already.

## data: What a picture is made from

A film holds the script and the data behind its pictures, so whoever opens it later can say where a number comes from and draw it again. Record it when you put the file in, not afterwards:

```bash
narro add NAME fig/chart.png --script chart.py --data energies.csv --command "python chart.py energies.csv fig/chart.png" --title "Binding energy by site"
```

It copies the picture, the script and the data into the film and prints the `src`. Run it again after a redraw: the picture of the same script is replaced under its name.

| To | Run |
|---|---|
| Take a picture that comes from another program | `narro add NAME FILE --app folio --item talk/s004/fig:a`; for canvae, `--item board/page/card`. Add its `--script` and `--data` if you have them. The trace file folio writes beside a figure is read by itself |
| Take something from the web | `narro add NAME FILE --address URL`; for the film's music, `narro music NAME --file TRACK --address URL` |
| Say what an html layer, or a line of words with numbers in it, comes from | `narro add NAME --layer ID --data energies.csv --script rows.py` |
| See what a layer was made from, the line that makes it again, and what has changed since | `narro trace NAME LAYER`, or `narro trace NAME` for all; `NAME@3` for version 3; `--json` |
| Find where something is shown | `narro find 0.674`, `narro find B2 C2H6 --in NAME`, `narro find energies.csv --json`: the film, the layer, its seconds, and the row of the table |

- Give every file that a number in the picture comes from. Up to 5 MB it is copied into the film. A larger one stays where it is and is known by name and sha256: reduce it to the small table the picture shows, draw from that, and give both.
- `narro demo`, `narro record`, `narro clip` and `narro voice` keep their own record. `narro clip` takes `--script` and `--data` for whatever drew its pictures.
- `narro check` ends with a note on pictures nothing is known of, and on data that has changed since. A note is not a mistake. When the data changed, draw the picture again and tell the person which numbers moved.
- An exported MP4 carries the names and sha256 of what its pictures were made from, no contents, commands, titles or paths: `narro trace FILE.mp4` reads them. `narro export NAME --plain` leaves them out, for a film whose file names nobody should see.
- Never guess a source. If you do not know what made a picture, leave it untraced and say so.
- The record holds file names only, no path of this computer. The script and the data are copied as they are and go where the film's folder goes, so keep passwords, keys and private paths out of them; `narro add` says when one names the home folder.
- `narro find` reads text files. A number in an `.npz` or `.xlsx` is not found: give the table as CSV.

## film: film.json

Times are seconds. Sizes and places are pixels of the frame. `x` and `y` are the middle of a layer, not its corner. The first layer in the list is on top.

| Shape | Frame | Free of the apps' buttons: x, y | For |
|---|---|---|---|
| `vertical` | 1080x1920 | 120 to 888, 288 to 1248 | RedNote, Instagram, X |
| `portrait` | 1080x1440 | 84 to 996, 96 to 1260 | RedNote, X |
| `feed` | 1080x1350 | 72 to 1008, 72 to 1278 | feed pictures |
| `square` | 1080x1080 | 72 to 1008, 72 to 984 | X |
| `wide` | 1920x1080 | 120 to 1800, 72 to 972 | X |
| `link` | 1280x640 | 64 to 1216, 56 to 552 | posters only: the picture of a link on X, a website or GitHub; X lays the page's title over the bottom left |
| `a4`, `a3` | 1240x1754, 1754x2480 | margins of 88, 118 | posters only |

| Film field | What it takes |
|---|---|
| `kind` | `video` or `poster`. Keep it as the first field |
| `shape`, `background` | a shape above; a colour `#rrggbb` or `#rrggbbaa` (every colour is written so) |
| `duration`, `fps` | 0.5 to 600; 24, 25, 30, 50 or 60 |
| `scenes` | `[{"name": "Hook", "start": 0}]`; each lasts to the next. The music follows them |
| `layers` | at most 300 |

Every layer has `id` (lower-case letters, digits, hyphens), `type`, `start` and `end`, and may have `name`, `hidden`, `locked`. Every layer except audio also takes the fields in the second table.

| Type | Its own fields | `style` |
|---|---|---|
| `text` | `text` | `size` `weight` `color` `align` (left, center, right) `width` `line` `spacing` (em) `fill` `padding` `radius` `stroke` `stroke_width` `shadow` `shadow_strength` `font` |
| `captions` | `lines`: `[{"start", "end", "text"}]`, timed from the layer's start | as text, and `highlight`, the colour of the word being spoken |
| `shape` | | `form` (rect, ellipse) `width` `height` `fill` `radius` `stroke` `stroke_width` `shadow` `shadow_strength` |
| `image` | `src` | `width` `height` `fit` (cover, contain) `radius` `shadow` `shadow_strength` |
| `video` | `src` `from` (seconds into the file) `volume` (0 unless given) `fade` `speed` (0.5 to 8, 1 unless given) | as image |
| `audio` | `src` `from` `volume` (1 unless given) `fade` `speed` `voice` | none |
| `html` | `html` `css` `motion` | `width` `height` |
| `screen` | `src` (a picture or a recording) `ratio` (its width over its height) `address` `path` `clicks` `zooms`, and `from` `volume` `fade` `speed` as video | `width` `height` `frame` (none, window, browser, phone) `fill` `radius` `shadow` `shadow_strength` `pointer` (arrow, hand, dot, none) `pointer_size` (1) `pointer_color` `click_color` |
| `cursor` | `clicks`: `[{"t", "until"}]`, timed from the layer's start | `pointer` `size` `color` `click_color` |

| Movement | How it is written |
|---|---|
| Place | `x` `y` `scale` (1) `rotation` (degrees) `opacity` (0 to 1) `blur` (pixels) |
| Keyframes | `"keys": {"x": [{"t": 0, "v": 100, "ease": "out"}, {"t": 1, "v": 500}]}` for any of those six. `t` counts from the layer's start. The ease shapes the way to the next key. A property with keys ignores its plain value |
| Eases | `inout` (the default) `linear` `in` `out` `back` `bounce` `elastic` `hold` (stays, then jumps) |
| `in`, `out` | `{"kind": "rise", "seconds": 0.5, "amount": 1}`: `fade` `rise` `drop` `left` `right` `pop` `zoom` `blur` `wipe`, and for text layers `words` `type` |
| `loop` | the same form: `float` `pulse` `wiggle` `spin` (seconds a turn) `drift` (a slow zoom over the whole layer). Give `seconds`: the default 0.5 is fast |

- `src` is `media/` and a file name of letters, digits, `.`, `_` and `-`. No web addresses.
- Pictures you drew one by one become a clip with `narro clip NAME FOLDER --fps 60 --name walk`. It joins the PNG or JPEG files of a folder in the order of the last number in their names, drops any transparency, writes `media/walk.mp4` in place of one already there, and prints the path. All the pictures must have one size, even both ways.
- When the pictures show something moving from one state to another, give its speed to the movement, not to the number of pictures: `--along way.txt --seconds 5.5`, a file with one number for each picture that says how far the movement is there. The number then grows by the same step in every frame, with a soft start and stop (`--soft 0.4`). A frame shows the nearest picture there is, so a step is off by at most the widest gap between two pictures: draw at least three times as many pictures as frames, close together in that number. Best of all, space them evenly in that number, with a whole number of pictures for each frame. The command says when the steps are uneven, and which `--seconds` or how many pictures make them one.
- Several movements in one clip: name several folders, with `--rest 0.9` (the first picture stands), `--hold 1.2` (the last one stands) and `--fade 0.4`. `--crop 1080x1080+60+0` keeps a part and `--turn left` turns it a quarter.
- To make a scene longer or shorter, run `narro scene NAME "Scene" --length 7.6`; do not move the later layers by hand. The time goes in or out at the scene's end. Layers, keyframes, scenes and the hits of the music after it move along, and the command lists what it stretched, cut in two or removed.
- `font` is an installed font's name or a file such as `media/title.woff2`. The default is Inter, with the system's Chinese fonts behind it.
- `"voice": true` marks speech: it is brought to an even loudness and the music dips under it.
- Caption words light up in turn, each for as long as its share of letters. Match the lines to the speech; short lines stay close to it.
- An html layer's `css` reaches only that layer. `motion` is the body of a function that gets `root` and `gsap` and returns a function of the seconds since the layer began, or a paused gsap timeline. A frame must depend only on its time: no `Date`, `setTimeout`, `requestAnimationFrame` or `Math.random`.
- In a poster every second is a page: a layer on page 1 has `start` 0 and `end` 1. At most 30 pages. It takes text, shapes, images and html, and no keys, `in`, `out` or `loop`.

This film uses every layer type:

```json
{
 "kind": "video", "shape": "vertical", "duration": 8, "fps": 30, "background": "#111111",
 "scenes": [{"name": "Hook", "start": 0}, {"name": "Walk", "start": 2.5}, {"name": "Close", "start": 6}],
 "layers": [
  {"id": "captions", "type": "captions", "start": 0, "end": 6, "x": 504, "y": 1150,
   "lines": [{"start": 0.2, "end": 1.7, "text": "Dusk lasts twenty minutes"}, {"start": 2.7, "end": 4.6, "text": "so leave before it starts"}],
   "style": {"size": 64, "weight": 800, "width": 768, "color": "#ffffff", "highlight": "#ffd60a", "stroke": "#000000", "stroke_width": 10}},
  {"id": "hook", "type": "text", "start": 0, "end": 2.5, "x": 504, "y": 620, "text": "Walk at dusk",
   "style": {"size": 150, "weight": 800, "width": 768, "align": "left", "line": 1, "color": "#ffffff"},
   "keys": {"scale": [{"t": 0, "v": 1.08, "ease": "out"}, {"t": 0.5, "v": 1}]},
   "out": {"kind": "rise", "seconds": 0.25}},
  {"id": "dot", "type": "shape", "start": 2.5, "end": 6, "y": 420,
   "style": {"form": "ellipse", "width": 90, "height": 90, "fill": "#ffd60a"},
   "keys": {"x": [{"t": 0, "v": 170}, {"t": 2, "v": 838, "ease": "hold"}, {"t": 3, "v": 504}]},
   "in": {"kind": "pop", "seconds": 0.4}, "loop": {"kind": "pulse", "seconds": 1.5}},
  {"id": "bar", "type": "html", "start": 6, "end": 8, "x": 504, "y": 900, "style": {"width": 768, "height": 240},
   "html": "<div class=\"bar\"></div>", "css": ".bar { height: 40px; background: #ffd60a; transform-origin: 0 50%; }",
   "motion": "const bar = root.querySelector('.bar'); return (t) => { bar.style.transform = `scaleX(${Math.min(1, t / 0.8)})`; };"},
  {"id": "close", "type": "text", "start": 6, "end": 8, "x": 504, "y": 700, "text": "Go tonight",
   "style": {"size": 130, "weight": 800, "width": 768, "align": "left", "color": "#ffffff"}, "in": {"kind": "words", "seconds": 0.5}},
  {"id": "walk", "type": "video", "src": "media/walk.mp4", "start": 2.5, "end": 6, "from": 1, "volume": 0,
   "x": 540, "y": 960, "style": {"width": 1080, "height": 1920}},
  {"id": "dusk", "type": "image", "src": "media/dusk.jpg", "start": 0, "end": 2.5, "x": 540, "y": 960,
   "style": {"width": 1080, "height": 1920}, "loop": {"kind": "drift", "seconds": 3}},
  {"id": "line-1", "type": "audio", "src": "media/line-1.wav", "start": 0.2, "end": 1.7, "voice": true}
 ]
}
```

A video may instead be a page of its own, `script/index.html` in HyperFrames' form. It is rendered and reviewed the same way but cannot be edited by hand, so write one only when asked.

## demos: Demos of an app or a page

A demo is a `screen` layer: a picture or a recording without a pointer, in a window, with narro's own pointer, click rings and zooms drawn on it. The person can change every one of them in the editor. Start from a template: `demo-vertical`, `demo-wide`, `demo-phone`, or `cursor-builds`, where a cursor drags pieces into place.

| What you have | What to do |
|---|---|
| A web page, local or public | Write the steps and run `narro demo NAME steps.json --into screen --captions`. It plays them in a hidden browser, records it, fills the template's `screen` layer, and moves what comes after |
| A running app whose page is Chromium, such as VS Code | Start it with `--remote-debugging-port=PORT --disable-renderer-backgrounding --disable-backgrounding-occluded-windows`, write the steps without `"open"`, and run `narro record NAME steps.json --page PORT --slow 6`. It films the app slowed down and gives a clip at true speed with a new picture in every frame, and the pointer's path |
| Another Mac app or the desktop | Ask the person to press Record in the editor's top row and do it once. You cannot do this part |
| Only screenshots | Put them in `media/`, one `screen` layer each, and write `path`, `clicks` and `zooms` yourself |

Steps are a list of objects, each with one action: `{"open": "http://localhost:3000"}` `{"click": "text=New"}` `{"type": "Hello", "into": "#name"}` `{"press": "Enter"}` `{"drag": ".card", "to": "#done"}` `{"hover": ...}` `{"scroll": 400}` `{"wait": 1}`. Any of them may have `"say"` (its caption), `"hold"` (seconds to rest after) and `"zoom"` (false, or a number). Never put a password or real personal data in a demo.

- `"open"` takes a web address, an `.html` file, or a folder with an `index.html`. A folder is served on 127.0.0.1 while it is recorded, for a page that needs http. A path is taken from the steps file's own folder.
- A target is a label, a placeholder, visible text or a selector, and has to name one thing. What is off the page, has no size or lets the pointer through is left out, and so is what is covered when something else fits. A refusal gives each one's size and its left and top on the page.
- To do a demo over, change the steps file and run the same command. The new recording takes the place of the one that file made before: the layer keeps its place, style, start, trims and whatever else was set on it, and the old recording is removed if no layer uses it. The pointer's path, the clicks and the zooms are made anew. Keep the steps file where it is: narro knows it by its path. `--into LAYER` fills another.
- The page runs four times slower than the video while it is recorded, so a 10 second demo takes about a minute.
- `narro record` slows only what runs in the app's pages. Work outside them, such as a kernel, a server or a terminal's program, keeps its own speed and looks `--slow` times too fast. Film that part as a take of its own with `--slow 1`; the app stays as it was between takes. When the app draws too slowly for the speed asked, frames repeat, and the command names the `--slow` to use instead.
- A drag may have `"seconds"`, for a long turn of a 3D view.

- `path` is `[[t, x, y], ...]`, `x` and `y` from 0 to 1 over the picture, `t` in seconds from the recording's beginning (not the layer's). A fourth value of 1 makes the pointer glide there as a hand does: `[[0, 0.5, 0.9], [1, 0.9, 0.06, 1]]` is enough for one move. End a glide about 0.3 s before its click.
- `clicks` are `[{"t": 1.2, "until": 1.3, "x": 0.9, "y": 0.06}]`. Held longer than 0.25 s it is a drag: the ring stays while the path moves on.
- `zooms` are `[{"start": 0.4, "end": 2.7, "x": 0.85, "y": 0.16, "scale": 1.9}]`, never two at once. When one ends where the next starts, the view pans. Begin 0.8 s before the click, stay under 2.2, and go back to the whole picture before the end.
- `height` must fit the picture: take it from `narro demo`, or width / ratio plus the frame (a bar of 4% of the width for window and browser, an edge of 3.5% for phone).
- To let a cursor drag any layer, give the layer keys on `x` and `y`, and a `cursor` layer the same keys, plus a click held from the first to the last.
- One demo shows one job in three to five steps, 8 to 20 seconds, with a hook before it and one line on where to get it after.

## music: Music, effects and voice

`narro music NAME --style calm` writes `music.json`. The styles are `bright` `calm` `lofi` `drive` `bold` `playful`. `--take 2` gives another tune, `--level -4` a softer one, `--off` none, and `--file track.mp3 --from 12` the person's own track.

- A `music.json` with a style alone, `{"style": "calm", "seed": 1, "level": 0}`, is composed again whenever the scenes change. It picks a tempo that brings beats near the cuts, and gives each scene a section. `bpm`, `key` and `hits` may be added to it.
- `--write` writes every section out, to compose by hand. From then on it no longer follows the scenes.
- `narro voice NAME "words" --at 0.2 --voice VOICE --captions` speaks a line and adds it as a voice layer, with captions timed to it. `narro voices` lists the voices: the person's own from ElevenLabs first, if they connected it, then those on this machine (`af_heart`; `zf_xiaobei` speaks Chinese).
- Use the person's own cloned voice when they asked for it in this video or their taste says so, and only for words they gave or have seen: it is them speaking. Each line costs their ElevenLabs credits, so settle the words first. Never ask for their key or type it; they connect it in the editor.

```json
{
 "style": "lofi", "seed": 2, "bpm": 90, "key": "Bb", "level": 0, "end": "ring",
 "sections": [
  {"name": "Hook", "beats": 4, "chords": ["Cm9"], "play": ["drums", "bass", "chords"], "energy": 0.7},
  {"name": "Walk", "beats": 8, "chords": ["F7", "Bbmaj9"], "play": ["drums", "bass", "chords", "arp"], "energy": 0.9,
   "lead": "D5 1, F5 0.5, - 0.5, G5 2, F5 4"}
 ],
 "hits": [{"at": 2.667, "sound": "whoosh", "level": -3}]
}
```

- `beats` are whole numbers. Together they should come to `duration x bpm / 60`.
- One chord lasts a bar of 4 beats, and the list repeats. A root alone is major; else add `m` `7` `maj7` `m7` `m9` `maj9` `add9` `sus2` `sus4` `5` or `dim`.
- `play` is any of `drums` `bass` `chords` `arp` `lead`. `energy` is 0 to 1.
- `lead` is a melody of `note beats`, with `-` for a rest. Without it, a section that plays `lead` gets a made tune.
- `end` is `ring` (the last chord rings out) or `loop` (the end runs into the start).
- `hits` are effects at a second of the film: `whoosh` `pop` `click` `riser` `impact`. A whoosh and a riser start early so that they land on their moment.
- `narro beats NAME` lists the beats of the film's own music, a real performance included, with `*` at the strong ones, and says how far each scene, and each layer that begins inside one, is from the nearest strong beat. Look at it before settling the length of scenes. `--snap` shows how each scene's start would go to its nearest strong beat, by at most `--most 0.6` seconds, and `--snap --write` does it: what is in a scene keeps its place from the scene's start, and a clip that has no pictures for a longer scene is named, not stretched.
- Your own file: `{"file": "music/track.mp3", "start": 12, "level": 0, "hits": []}`.

The mix is brought to -14 LUFS. You cannot hear it, and nobody has listened to the generated music to judge it. Say so, ask the person to listen, and use their own track when they have one.

## shorts: What makes a good short

The person's taste comes before these.

- Hook: the first frame already shows readable words or the most striking picture. No logo, no fade from black.
- Free area: words and faces stay inside the shape's free area. Backgrounds fill the frame.
- One idea a scene. If a scene needs two sentences, it is two scenes.
- Cuts on beats: put scene starts and big movements on multiples of 60 / bpm, which `narro check` prints.
- Size, on a frame 1080 wide: 110 to 160 for a hook, 60 or more for other words, nothing under 40.
- Time: every line stays up long enough to read it twice.
- Contrast: words over a picture get a `stroke`, a `fill` or a dark shape between.
- Movement has a reason. One entrance style for one kind of thing, 0.3 to 0.6 s.
- Captions whenever there is a voice.
- Ending: finish on the point or on what to do next, hold it for a second or more, then stop.
- Length: as short as the idea allows. Instagram does not recommend Reels over 3 minutes to new viewers.
- Truth: use the person's own data and pictures as they are. Never redraw a scientific result by eye.

## study: Studying and comparing videos

VIDEO is a file, a video's name (its newest rendered version), or `name@3` for version 3. A film that was never rendered cannot be studied: use `narro look`.

| Command | What it gives |
|---|---|
| `narro study VIDEO` | cuts, shots, pace, motion, colours, brightness, loudness, tempo, how many cuts fall on the beat, and the paths of its contact sheets: first, middle and last frame of each shot. The tempo may be half or double the real one |
| `narro frames VIDEO --from 2 --to 3` | every frame between two moments, on one picture; over 60 frames, 60 spread evenly |
| `narro review VIDEO` | what to look at before the person does, with its moment and a sheet of before, at and after: frames that repeat while something moves, one frame unlike its neighbours, changes at once where no scene begins (a click, or a fault), empty stretches; and each comment on an earlier version beside the same moment now. Run it on every version, and look at both sheets |
| `narro compare A B` | two videos side by side, and frame by frame when both have the same shape |

The numbers do not read words or judge style, and new words over the same backdrop do not count as a cut. Open the contact sheets and look at them: what the hook says, where words sit, how things come in, what repeats. Then say which findings were measured and which are what you saw.

To make a template from a reference:

1. `narro study` it, look at the sheets, and use `narro frames` on the movements that matter.
2. Write down its structure: scene lengths, where words sit, sizes, entrances, pace, tempo.
3. Build a new film with that structure from plain shapes, stand-in words and narro's own music. Do not take its footage, pictures, words, music, logo, characters or brand colours.
4. `narro compare` your render with it for pace and layout, not to match its pictures.
5. `narro template save NAME "Label" --says "what it is for"` prints the template's name. `narro new SLUG --title T --template THAT-NAME` starts from it, in its own shape. `narro template list` shows them all.

A template keeps the film, its music, its media and what they were made from, so take the person's private pictures and data out first.

## bank: The bank of demos

Before planning a demo, see what worked for others: `narro bank find terminal zoom --views 100k`, `narro bank patterns --field science`, `narro bank show TOOL`. A pattern is something many did, not proof that it brought the views. Take structure and pace from it, never pictures, words or music.

`narro bank add FILE` takes posts (`url`, `tool`, `handle`, `field`, `shows`, `style`, `posted`), readings (`url`, `read_at`, `views`, `likes`) and notes (`url`, `seconds`, `hook`, `shots`, `elements`, `ending`, `lessons`), as a JSON list or one object a line. `narro bank due` lists posts whose counts are old: open each one, then `narro bank read URL --views 2.3m`. Write only what you saw.

## style: The style of a folder

`narro style list` names the folders that have one. A folder's style is what everything in it has in common: background, colours, text styles, logo, measures and rules. Before making something for a folder with a style, read `narro style show FOLDER --shape link`. It prints the margins and sizes for that shape, worked out from the nearest one if the style has none for it. `narro new NAME --title T --folder FOLDER` starts with the logo, the title and one line in place.

`narro check NAME` ends with the text colours, faces and sizes that are not in the style. It does not look inside HTML layers. Bring them into the style, or leave them where the person asked for them.

To make or change one, write `style.json` with the logo beside it in `media/`, and run `narro style save FOLDER style.json`. Take the values from a film the person approved, and save only a style they asked for. `narro style show` prints the path of the one there is: copy its folder, change the copy, and save that.

| Field | What it takes |
|---|---|
| `background`, `colors` | a colour; `{"ink": "#0b0c0e", "blue": "#2346ad"}` |
| `texts` | `{"title": {"font", "weight", "line", "spacing", "color", "align"}, "say": ...}`; `title` and `say` must be there, others are yours to name. `color` is a name from `colors` |
| `code` | the face for code |
| `logo` | `media/logo.svg`, or a PNG, JPEG or WebP |
| `measures` | for each shape: `margin`, `logo` (its side), `sizes` (one for each text style), and if wanted `top` (the logo's top, else the margin) and `column` (how wide a title runs, else to the right margin) |
| `rules` | sentences for whoever makes the next one |

`narro style drop FOLDER` takes a style away. Films already made keep their look.

## taste: Taste

- `narro taste add "Titles are left-aligned and heavy" --said "their exact words" --from NAME`, with `--avoid` for something to stay away from. `narro taste drop ID` removes one.
- Add only what the person said or clearly chose, in their own words. A fix for one video is not a preference unless they say so. Never invent one.
- They see and change the same list in the editor. If a new wish goes against an old entry, ask which holds.
