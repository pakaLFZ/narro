# Spec

Asked for by the user, 2026-12-26: "make a module on fornax that allows u to make videos, with a player (remote) for me to view and give advice. use paperbank's theme for the video reviewer, take reference of standard video editor but focus on u and me communication ... focus on ai video making via script".

## Script

- A video is `script/index.html` in [HyperFrames' form](https://hyperframes.heygen.com): elements with `data-start` and `data-duration`, animated on one paused GSAP timeline, so a frame depends only on its time.
- An element with `data-scene="Name"` is a scene. Its name is shown over the timeline and beside every note.
- Everything the script uses lies in its folder. A render copies the folder into the version, so each version keeps the script that made it.
- A version is never changed. A failed render leaves none.

## Notes

- A note belongs to a frame, a range of frames, or the whole video, of one version. Its drawing is kept as fractions of the picture.
- open → fixed (the agent, naming the version) → done (the person only). A reply by the person opens it again. The agent cannot fix a note in the version it was written on.
- The agent can pin a question to a moment.
- Notes reach the agent together, when the person presses Send. `rushes wait` blocks on the server's event stream and does not poll. The page says whether an agent is listening.

## Reviewer

- From a video editor: play, step by frame, speed, loop, filmstrip, scenes, note marks, version switch at the same moment. No editing: changes are asked for in notes.
- Every action is kept in the browser and shown at once, then sent in order. Ids are made in the browser, so an action sent twice counts once.
- A seek lands in the middle of a frame, so the browser and ffmpeg show the same one.
- The server listens on 127.0.0.1 only, and every address holds a secret kept in the studio (mode 600), because other users share the machine.
- Colours are achromatic, as in paperbank; the pen is the only colour.
- Below 900 px wide, the notes go under the video.

Checked by `pytest tests`: the whole loop in headless Chromium.
