---
name: rushes
description: Make a video by writing it as a script and revise it from the person's notes on exact frames. Use when the user asks for a video, clip, animation or motion graphic, mentions rushes, or has sent notes on a video.
---

1. `rushes new <name> --title "..."` prints the script's path. Edit that `index.html`.
2. `rushes render <name> --summary "..."` makes the next version. The summary is what the person reads first: say what changed.
3. `rushes look <name> --at 1,2.5,4` and open the picture. Check every scene, including the middle of each movement, before showing the video.
4. `rushes open <name>` shows it to the person, only when they asked to see it; otherwise give them that command.
5. Run `rushes wait <name>` in the background. It ends when they press Send.
6. `rushes notes <name>`, then open each note's picture: it is the frame they saw with their drawing.
7. Change the script, render, look, then `rushes reply <name> <note> "what changed" --fixed` for each note. Without `--fixed` it is an answer or a question. Go back to 5.

## Script rules

- Root: `data-composition-id`, `data-start="0"`, `data-duration`, `data-width`, `data-height`. Put the timeline in `window.__timelines["<composition id>"]`, created with `paused: true`.
- Each scene: `class="clip scene" data-scene="Name" data-start data-duration data-track-index`.
- Only seekable motion. No `Date.now()`, `setTimeout`, `requestAnimationFrame` or unseeded `Math.random()`.
- Fonts, pictures and data go in the script folder, with no network addresses.
- Use `fromTo` for anything moved more than once.
- Sound is an `<audio data-start data-duration data-track-index data-volume src>` element.
- Use the person's own data and structures as they are; never redraw a scientific result by eye.
