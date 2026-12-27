# The narro manual

## Make a video by hand

The app opens on the list of your videos and posters. Press New, give it a title, choose a shape or one of your templates, and press Create. In a folder with a style, a new one starts with the style's backdrop, logo and type.

| Where | What is there |
|---|---|
| The list | open, rename, duplicate, keep as a template, or move to the bin (each row's ... button) |
| Top row, left | back, forward, the list, show the scenes, Edit or Review, copy the video and moment for a chat with Claude |
| Top row, middle | select (V); comment on a region (R), draw with the pen (P), rectangle (B) or arrow (A), erase (E); undo and redo; add a box, circle, picture, video, sound, captions, HTML, cursor or screen recording; text (T); the room the apps leave free; snap |
| Top row, right | the rendered versions, to watch one; render a version, export, Ask Claude, light or dark, show the timeline (H), show the panel |
| Second row | how the chosen layer looks: font, size, colours, alignment, corners, shadow and its darkness; the x closes it |
| Left panel | the scenes of a video or pages of a poster: click to go there, drag to reorder, right-click to rename, duplicate or delete |
| The frame | drag to move, a corner to size, the round handle to turn, double-click text to type; drop files on it |
| Timeline | a row for each layer: drag it to move, its edges to trim, its name to reorder; right-click it for more, such as its speed; diamonds are keyframes; scenes are above and music is below; drag a scene's right edge to make it shorter or longer, and what follows moves along; comments have a row of their own under the scenes, each at its moment, and a click opens one. Drag the panel's top edge to make it taller |
| Buttons over the timeline | play, loop; the time, which a click opens to type `1:05.2`, frame `300f` or `+10` frames; split, keyframe, record motion; zoom out, a slider, zoom in, zoom to what is chosen, the whole film |
| Right panel, Design | the place, keyframes and movement of the chosen layer; with nothing chosen, the video's shape, length and backdrop |
| Right panel, Music | six styles, another take, your own track, sound effects, and a voice that speaks what you type |
| Right panel, Claude | notes to the agent, its answers, and your taste |

To work on one part, mark it with I and O (or hold Shift and drag on the ruler) and press L: play stays inside it. Shift Delete takes the marked part, or the chosen layers' time, out of every row and closes the gap; right-click the ruler to put time in. Lock a row to keep it as it is.

To animate by hand, press the record button, move the playhead, then move the layer: each move becomes a keyframe. Things snap to the middle, to edges, to the free area, to cuts and to beats; hold Cmd to stop that.

`narro comments NAME` writes the comments on the newest version as a table for a spreadsheet and as markers for DaVinci Resolve and Premiere Pro.

## Keys

| Key | In the editor |
|---|---|
| Space | play or pause |
| `,` `.` | one frame back or on; in a poster, one page |
| Arrows | move the chosen layer by 1, with Shift by 10; with nothing chosen, step a frame, with Shift a second |
| F | play full screen; Esc comes back |
| Home, End | first and last frame |
| T, Enter | new text; type in the chosen text |
| S, K | split at the playhead; keyframe here |
| `[` `]` | trim the chosen layers' start or end to the playhead |
| `;` `'` | the cut before, the next cut; also Up and Down with nothing chosen |
| Alt and Left, Right | move the chosen layers' time by a frame, with Shift by 10 |
| I, O | mark where a part begins and ends; Esc unmarks it |
| L | play again at the end, or stay in the marked part |
| N | snapping on or off |
| Delete, Esc | remove the chosen keyframe or layers; choose nothing |
| W, Q | end the scene at the playhead, or start it there; what follows moves along |
| Shift Delete | take the marked part, or the chosen layers' time, out of every row |
| H | hide or show the timeline; play and the time stay |
| Z, Shift Z | zoom to the chosen layer, the marked part or the scene; the whole film, and back |
| Cmd Z, Shift Cmd Z | undo, redo |
| Cmd C, X, V, D, A | copy, cut, paste, duplicate, choose all |
| Cmd + and Cmd -, Cmd or Ctrl and scroll, or pinch | zoom the timeline |

When you review a rendered version: Space, the arrows (a frame, with Shift a second), I and O to mark a range, C to see the version before, S for two versions side by side, J, K and L to go back, stop and go forward (faster with each press), Shift L to loop the range, Down and Up for the next comment and the one before, M for sound, H to hide the timeline.

## Work with Claude

Tell your agent: use narro, run `narro skill` first. The guide comes with the command, so there is no skill to install; as a file it is `skills/narro/SKILL.md` (`ln -s "$PWD/skills/narro" ~/.claude/skills/narro`). Then ask for a video in plain words, or write a brief in the New form.

1. Choose Region (R), point at the picture and type, or drag a box, or draw first. Enter sends it, and Space in the empty input puts the tool down. Claude gets your words with the place, the layer and the moment. This works on the film you are making and on a rendered version.
2. "Claude is here" shows when it is listening; if it is not, ask it in the chat to read your comments.
3. Its changes appear in the editor, and Undo takes them back. It marks a note fixed; only you mark it done, and only you approve a version.

Your taste is a list of what you like and what to avoid. Claude reads it before making anything and adds only what you said. You can add to it or strike things out.

A folder can have a style, so that everything made in it looks alike: colours, faces, sizes for each shape, margins, a logo and a few rules. Ask Claude to make one from a video you like the look of. Then New in that folder starts in it, the style's colours come first in the colour card, and `narro check` says what is not in it. `narro style list`, `show`, `save` and `drop` do the same by hand.

Claude can also measure a video you like, compare two videos, and turn a structure into a template: `narro study`, `narro compare`, `narro template`.

## Where a number comes from

A film holds the script and the data behind its pictures, so you can ask "where is this number from?" about anything on the screen. A comment on a chart brings them along to Claude. In a terminal:

```bash
narro add NAME chart.png --script chart.py --data energies.csv --command "python chart.py energies.csv chart.png"
narro trace NAME chart
narro find 0.674
narro notes NAME --context
```

The first puts a chart in with what made it, the second says what made it and what has changed since, the third finds a number over all your films with the layer and the seconds it is shown, and the last tells an agent everything about a film it has not seen. Scripts and data of up to 5 MB are copied into the film's folder, under `script/made-from`, and go where it goes. Larger data stays where it is; its path is noted on this computer only. An exported MP4 carries only the names and checksums of what its pictures were made from, which `narro trace FILE.mp4` reads back; `narro export NAME --plain` leaves them out.

## Learn from other demos

```bash
narro bank find terminal zoom --views 100k
narro bank patterns --field science
narro bank show "AlphaFold 3"
```

The bank keeps links to demo posts, how often they were seen on each day they were read, and notes on how their videos are made. It does not keep the videos.

## Your own voice

1. Clone your voice at [elevenlabs.io](https://elevenlabs.io), or connect first and clone from a recording in narro.
2. Make an API key there with a credit limit. It needs Text to Speech and reading Voices; to clone from narro, also writing Voices.
3. In the editor, open Music, Voice, press Connect ElevenLabs and paste the key. It goes into this Mac's keychain.

Your voices then come first in the list. The words you have spoken by them are sent to ElevenLabs and count against your plan; the other voices never leave this Mac. After a line is spoken, "Add captions" writes the words on the picture in time with it.

## The media library

Media, beside Videos on the first page, holds the files of all videos in one place, so nothing has to go through Downloads.

| Where | What is there |
|---|---|
| Library | what you keep, in folders of your own: drop files on it or press Add files. Pictures, videos, sounds, fonts, and texts such as the words of a post, which can be read and copied there |
| Finished | every export of every video and poster |
| In videos | the files each video is made of |

Click a file to see it large, or press its ... button to open it in the Finder, rename or move it, or keep a copy of a video's file in the library. While editing, "From the media library" is under the add button and in Music. A video takes its own copy, so changing the library breaks nothing. The library is the plain folder `media` in the studio: "Open in Finder" opens the folder you are in, any folder from its ... button, and the file of a layer from the panel or a right-click in the timeline.

## Demos of an app

New offers four demo templates. In any film:

| To get | Do this |
|---|---|
| A recording of an app or the whole screen | press the window button in the top row, choose what to record, do it once, press Stop. The first time, macOS asks to allow "narro recorder" |
| A demo from a screenshot | drop the picture in, choose "In a window" in the second row, then drag the blue point to where the pointer should be at each moment |
| Clicks and zooms | add them at the playhead in the Design panel; "From the clicks" makes the zooms for you |
| A cursor that drags a layer | record the layer's motion, then "Add the cursor" under Motion |
| A demo of a web page, or of a folder with an exported one, without touching anything | ask Claude: it plays the steps in a hidden browser. When it does them over, your layer keeps its place, look and trims |
| A clip from pictures drawn one by one | `narro clip NAME FOLDER --fps 60 --name walk` |

## Posters

Choose Poster in the New form: any video shape, a link card (the picture a website or GitHub shows when its link is posted), or A4 or A3. A poster has the same layers, holding still, on up to 30 pages. Export writes a PNG of each page at twice its size and one PDF whose text stays text.

## Music

The music is computed on your machine from a score that follows your scenes, so it has no samples and no licence to buy. Nobody has judged how it sounds, so listen before you post. "Your own track" takes any sound file, and its rights are yours to check. The mix is brought to -14 LUFS. The music dips under a voice.

## Export

Export renders the video if it changed, writes an MP4 and a cover picture, and says whether RedNote, Instagram and X will take it as it is. On an M1 with 16 GB, a 10 second vertical video renders in 6 seconds.

## On Windows

narro for Windows does all of the above but one thing: it does not record the screen yet. Record with the Snipping Tool and add the video to the film. Shortcuts with Cmd are with Ctrl. The videos are in `Videos\narro`, the ElevenLabs key in the Credential Manager of Windows, and the `narro` command for your agent is put in place when the app opens, as `narro.cmd` in `%LOCALAPPDATA%\Microsoft\WindowsApps`; a `narro` of your own is left alone. There is nothing to install: the app is one exe, which unpacks what it runs on into `%LOCALAPPDATA%\narro\runtime` when it is first opened. It is not signed, so Windows may ask whether to run it. The first time a video is drawn, narro asks before it gets Chrome Headless Shell from Google, about 100 MB; after that everything but the ElevenLabs voices works without the internet.

To remove narro completely, delete the exe, `narro` and `narro.cmd` in `%LOCALAPPDATA%\Microsoft\WindowsApps`, and the folders `%LOCALAPPDATA%\narro`, `%APPDATA%\io.github.pakalfz.narro`, `%LOCALAPPDATA%\io.github.pakalfz.narro` and, if no other program uses HyperFrames, `%USERPROFILE%\.cache\hyperframes`. Your videos in `Videos\narro` stay until you delete them too.
