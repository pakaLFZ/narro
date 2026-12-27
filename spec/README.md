# Spec

What the user asked for, in their words, and how each is met.

Asked for by the user, 2026-12-26: "make a module on fornax that allows u to make videos, with a player (remote) for me to view and give advice. use paperbank's theme for the video reviewer, take reference of standard video editor but focus on u and me communication ... focus on ai video making via script". The next three sections are from that demand. The demands after them came later the same day.

## Script

- A video is `script/film.json`: layers with keyframes, drawn by `web/stage.js` in the editor and in the render alike, so a frame depends only on the film and the time.
- [HyperFrames](https://hyperframes.heygen.com) turns the film into frames. A video may also be a page of its own, `script/index.html` in HyperFrames' form; it is reviewed the same way but not edited by hand.
- A scene has a name and a start. Its name is shown in the timeline and beside every note.
- Everything the script uses lies in its folder. A render copies what it needs into the version, so each version keeps the script that made it.
- A version is never changed. A failed render leaves none.

## Notes

- A note belongs to a frame, a range of frames, or the whole video, of one version or of the film in the editor before any render. It keeps the layer that was chosen. Its drawing is kept as fractions of the picture.
- open → fixed (the agent, naming the version) → done (the person only). A reply by the person opens it again. The agent cannot fix a note in the version it was written on; a note on the film in the editor needs no render.
- The agent can pin a question to a moment.
- A comment reaches the agent as soon as it is written. `narro wait` blocks on the server's event stream and does not poll. The page says whether an agent is listening.

## The skill inside the command

"ideally all app have skills built inside them so that no skills file is enough" (2026-12-28).

- `narro skill` prints the start of the guide for an agent, at most 8 KB, with its list of topics; `narro skill TOPIC` prints one, `narro skill all` everything. It needs no config, no network and no skill file.
- `narro --help`, and `narro` alone, say `Agents: run "narro skill" first` on the second line. A refusal ends with the topic that explains it, and `narro wait` names the guide once notes have come, on stderr.
- One text: `skills/narro/SKILL.md`, for people who install a skill, and its copy `src/narro/skill.md`, which travels with the package. A heading `## <topic>: <title>` begins a topic. `tests/test_skill.py` holds both to it.

## Reviewer

- For rendered versions: play, step by frame, speed, loop, filmstrip, scenes, note marks, version switch at the same moment.
- Every action is kept in the browser and shown at once, then sent in order. Ids are made in the browser, so an action sent twice counts once.
- A seek lands in the middle of a frame, so the browser and ffmpeg show the same one.
- The server listens on 127.0.0.1 only, and every address holds a secret kept in the studio (mode 600), because other users share the machine.
- The interface is achromatic, as in paperbank. Colour is kept for the pen, the chosen keyframe and path, the snap lines, recording and warnings.
- The app's window is at least 900 px wide, as folio's panes need.

Checked by `tests/test_loop.py`: a drawn note reaches the agent with its exact frame, the fix comes back, and a wrong address is refused.

"each subsession can add features based on industry standard. ie, features for human reviewer, not just agents"

- **Two versions side by side** (S, or the button beside the sound). They play, step and scrub together, as in [Frame.io's comparison viewer](https://help.frame.io/en/articles/9952618-comparison-viewer) and [ReviewStudio](https://reviewstudio.com/?p=16821). One of the two is heard, as in [Wipster](https://www.streamingmedia.com/Producer/Articles/News/Featured-News/Wipster-Launches-New-Side-by-Side-Version-Comparison-132180.aspx). The left one is the version under review: it has the comments and the filmstrip. Each side has its own menu of versions, and C changes them over. The shorter one waits on its last frame. Esc closes the second, and its clip is let go of.
- **The picture under the pointer** along the filmstrip, with its time, as [Adobe Firefly's skimmer](https://helpx.adobe.com/sg/firefly/web/firefly-video-editor/work-with-timeline/enable-or-disable-skimmer-in-timeline.html) and [Mux's hover previews](https://www.mux.com/docs/guides/create-timeline-hover-previews) do. The playhead stays. It is the nearest of the 24 pictures the filmstrip is made of, so nothing more is loaded; the time is exact, the picture near.
- **J, K and L** go back, stop and go forward, as in [Frame.io](https://help.frame.io/en/articles/9105337-keyboard-shortcuts): each press doubles the speed, up to 8. Browsers do not play backwards, so J shows one frame after another without sound. The loop is Shift L here; in Edit it is still L.
- **Down and Up** go to the next comment and the one before. Frame.io's list has no key for it; in Edit the same two keys go to the next cut and the one before.
- Checked by `tests/test_reviewing.py` in Chrome and in WebKit.

## The Mac app

"then u build the app on mac as well, in the same style as folio (u need to update its git first as it has been updated a lot) use clapperboard as icon"

- `desktop/` is a [Tauri](https://v2.tauri.app) app. It runs the installed `narro` command, named by `command` in the config, for the editor's address, and shows that page in its own window. `desktop/build.sh --install` puts it in `/Applications`.
- The window shows only narro's own address; any other link opens in the browser. A second start brings the open window forward.
- The icon is a video camera drawn by hand as one unbroken line that never touches itself, on the white tile, in one family with paperbank's, canvae's and folio's ("use this icon", user, 2026-12-28; before that a clapperboard). It is `desktop/icon.svg`; at 16 and 24 px it is drawn larger with a slightly thinner line, so the gaps stay open.
- The style is folio's desktop app's; see Layout.
- Checked by: the editor's tests can run in the app's kind of browser engine with `NARRO_BROWSER=webkit`. The window itself has no automatic test.

## The data inside the film

"agents need to have full context of what I've been working on. Also, agents ... should be able to search the key data quickly and accurately. And then I should be able to tell the agent what I exactly want ... these three are the key components why I build the whole app ... one of the key design, that is all the data are stored inside the media, like in Folio and ... Canvia. And I think in Narrow we should have the same design as well. Which basically you can check. If it doesn't have it, add it." (user, 2026-12-28)

| What was asked | How it is met |
|---|---|
| The data are inside the film | each media file, and each layer that draws itself, has a record of what made it in `script/made-from/`, with the script and the small data themselves beside it |
| Full context | `narro notes NAME --context`: scenes, what is shown when, the data behind it, versions, what was asked before, open comments |
| Search, quickly and accurately | `narro find WORDS` over one film or all: the layer, its seconds, and the row of the table |
| Tell the agent exactly what is wanted | a comment on a layer brings its record: script, data, the line that makes it again, what has changed |

- The rules are folio's and canvae's: `source` is `{"script", "sha256", "inputs": [{"file", "sha256"}]}`, file names only ([canvae, clipboard](https://github.com/pakaLFZ/canvae/blob/master/docs/clipboard.md)); a file over 5 MB (5 x 1024 x 1024 bytes) is not taken in ([folio, secondary data](https://github.com/pakaLFZ/folio/blob/main/spec/slides/secondary-data.md)); an untraced picture is said to be untraced, as a note ([folio, provenance](https://github.com/pakaLFZ/folio/blob/main/spec/hooks/provenance.md)).
- The record also says how the file came: a script, the steps of a demo, a program and the item in it, an address, the person's own file, their recording, or a voice. It keeps the time, the file's own sha256, and the command. A file that only came from somewhere on the disk, and a clip joined from pictures whose script is not named, count as untraced.
- The copies lie as they lay beside the script, and the command is rewritten to name them, so it runs from there on another computer. While the original script is still on this computer, `narro trace` gives the line as it was run here.
- An exported MP4 says for each layer shown which script, data, program or address it is from, by name and sha256, as folio does in the PDFs it exports. No contents, commands, titles, spoken words or paths go in, because the film may be posted for anyone, and `--plain` leaves it all out. It is one `uuid` box after the last one, the kind that ISO 14496-12 keeps for a program's own use and tells readers to pass over, so the picture and the sound stay as they were to the byte. Apps that encode a video again lose it. A film with no record gets no box. A poster's PNG and PDF do not carry it yet.
- What has changed since: the file against its record, the copies against theirs, and the originals on this computer against what was taken in. An original of the same size and time is not read again, so a large one costs nothing.
- Where the originals lie, and the command as typed, are in `.library/origins.json` of the studio, which goes with no film. Keys and passwords in a command or an address are taken out of both.
- A copy in the library, a duplicate, a template and a rendered version take the record along. A comment keeps the record as it was when it was written, and `narro notes` says when the picture has been made anew since.
- A number is found as a number: 0.674 meets 0.6740 and -0.674, and a 0.67412 that rounds to it, which is said; not 10.674, and not the 6 in C2H6. With a sign, the sign counts.
- The film format is as it was. A film from before has no record and works as it did.
- Not there: a look inside `.npz`, `.xlsx` or other files that are not text; running the script for the agent; anything of this in the editor; the library's own files in `narro find`.
- Checked by `tests/test_trace.py`: adding, tracing, a changed table, a film moved to another place where the kept command draws the same picture byte for byte, an old film, search, the comment, and that no path, name or key of this computer is in a record.

## Shorts, sound and music

"design it for easy making for rednote, instagram or x videos, usually short one, better with audio and music support. see how agents can make music as well and make a music component"

| Part | How it is met |
|---|---|
| Shapes | vertical 9:16, portrait 3:4, feed 4:5, square and wide, each with the area the apps' buttons leave free, in `places.json` |
| A start | a 10 second film whose hook is on screen in the first frame, inside the free area |
| Export | an MP4, a cover picture, and for each app whether it fits |
| Music | `music.json` is a score: tempo, key, and a section for each scene with chords, layers, energy and melody. A style alone fits itself to the scenes. `synth.py` computes every instrument, so there are no samples and no licence |
| Your own track | any sound file takes the score's place |
| Voice | Kokoro speaks on this machine; the music dips under it |
| Loudness | -14 LUFS, 48 kHz AAC, with sample peaks held to -1.5 dB before encoding |

- Sizes and free areas: [Hopper](https://www.hopperhq.com/blog/instagram-reel-size/) gives 1080x1920 with 14% clear at the top and 35% at the bottom, and a wider strip at the lower right; [ContentStudio](https://contentstudio.io/blog/instagram-reel-size) gives smaller margins. narro's vertical area clears 15% and 35%. The lowest 96 px of it reach 38 px into Hopper's lower right strip.
- Length: Reels over 3 minutes are not recommended to new viewers ([Buffer](https://buffer.com/resources/instagram-reels-length)).
- X: a free account posts up to 2:20 and 512 MB from the app ([Mallary](https://www.mallary.ai/blog/how-long-can-a-video-be-on-twitter)). [OpenTweet](https://opentweet.io/answers/x-api-video-upload-limit) gives 20 minutes and 8 GB through X's API. narro checks the smaller limits.
- RedNote: no official specification was found. Its shapes, 9:16 and 3:4, are not from an official source.
- Loudness: [Artistrack](https://artistrack.com/best-audio-export-settings-for-instagram-reels-tiktok/) advises about -14 LUFS, 48 kHz and AAC. It is measured by [ITU-R BS.1770](https://www.itu.int/rec/R-REC-BS.1770).
- How agents make music: [midi-cli-rs](https://software-wrighter-lab.github.io/2026/02/20/midi-cli-rs-music-for-ai-agents) takes a mood, a length and a seed, as `narro music` does. [Libretto](https://huggingface.co/papers/2606.22708.md) has the agent write plain text and revise it from measurements. [apfelstrudel](https://github.com/rcarmo/apfelstrudel) lets an agent edit live-coded patterns. [Decomposer](https://www.alphaxiv.org/abs/2607.01849) turns finished music back into editable programs. narro follows them in keeping music as text that an agent can write, measure and change.
- [ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5) is an optional music model that runs on a Mac. A track made with it can be dropped in. It is not included, and no timing on an M1 was found.
- Not known: how the generated music sounds to a person. Nobody has listened to it to judge it.
- Checked by `tests/test_edit.py`, which picks a style, adds an effect and exports a video with sound, and by measuring: all six styles come out at -14.0 LUFS over 30 s in ffmpeg's own meter. Two mixes with a voice, music and an effect came out at -14.8 and -15.0, because the peaks are held down after the loudness is set.

### The music's own beats

"better if u know the pace of the music so that the video match the pace of the music"

- `narro beats` finds the beats of the film's track where they are, as a performance breathes: the onsets are linked by [Ellis's dynamic programming](https://www.ee.columbia.edu/~dpwe/pubs/Ellis07-beattrack.pdf), and the period they are held to follows a [tempogram](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S2_TempogramAutocorrelation.html). Music that narro composed has its beats from its score.
- A strong beat begins a group of two, three or four: it is louder than what came just before, in the bass too, and more new notes sound from it on. The count may slip where the player lingers.
- "see if narro have short cut for u to preserve most of the scafolding while allow you to make subtile changes like pace": `narro beats --snap` moves every scene's start to the strong beat nearest to where it was, never by more than `--most`, so moves do not add up. It is a dry run until `--write`. It differs from `narro scene` where a clip runs across a scene's end: the clip plays on and is not cut, since a cut would leave a hole. A start that would take a layer away, or part a voice from its words, stays, and the reason is given.
- Checked by `tests/test_beats.py`: every beat and every strong one of twelve made tracks whose tempo wanders between 0.42 and 0.8 s a beat, and Beethoven's Pathetique, whose theme comes back at bar 9 on a strong beat. There one pulse of 64 was missed.

## Speed

"it needs to be efficient as well make it fast"

Measured on an M1 with 16 GB:

| What | Time |
|---|---|
| Render a 10 s film, 1080x1920 at 30 fps | 6.0 s |
| Render again when only the sound changed | 0.5 s |
| Render a 116 s film, 1920x1080 at 60 fps, while other work used the machine | 305 to 362 s |
| Render it again with one caption changed, 240 of its 6946 frames | 25 to 44 s |
| Live pictures of 6 moments, without a render | 2.6 s |
| A poster's PNG and PDF | 0.9 s |
| Compose and mix 30 s of music | 0.45 to 0.66 s, by style |

- A version's picture has a digest. When it matches an earlier version's, only the sound is made again.
- A picture is kept in cells, the frames from one keyframe to the next, half a second at most. A cell's digest covers what its frames show (the layers visible in it, timed from its own first frame), the content of their media and fonts, the film's shape, rate and background, the page that draws it, the engine, the browser, ffmpeg and the encoder's settings. A render copies the cells earlier versions have, draws the runs between them, and joins them without encoding anything again.
- A scene that moved by a whole number of frames keeps its cells. A clip at another speed is entered only where the engine takes the same frames of it, so its run may start earlier than the change.
- A film with an html layer or picture that may move by a clock of its own, or an html layer that may reach another, is drawn whole, and the command says why. A font that is only named, not kept in the film's media, is taken to be the same as before.
- The engine itself holds a film's picture under the most megabits a second. If the joined picture goes over at a join, the film is drawn whole.
- The editor draws the film in the browser, so a change needs no render to be seen. A mix is kept and made once.
- `tests/test_cells.py` compares a joined picture with a whole render, frame by frame. The times above were checked by hand; no test holds a time.

## Layers and keyframes

"it should be a modern agentic video maker thus it should have most features. including things like key frames, layers, element movements ,et"

- Seven kinds of layer: text, shape, image, video, audio, captions and HTML. The first is on top.
- Place, scale, turn, opacity and blur take keyframes, with eight eases. Eleven ways to come in and go out, and five movements that repeat.
- By hand: drag, size and turn on the frame, type on it, snap to edges, cuts and beats, record motion into keyframes, trim, split, reorder, lock and hide.
- An HTML layer draws what the others cannot, with motion that depends only on the time.
- What it does not have: footage or pictures made by a model, transitions as an object of their own, and motion tracking.
- Checked by `tests/test_edit.py`: moving, sizing, typing, recording, trimming, reordering, undo, a picture from the disk, and that a wrong film is refused by name.

## Making it together

"its like an agentic video maker, but as human I can still make the whole thing by myself, so its this collaborate idea"

- The person and the agent change the same `film.json` and `music.json`. The person's edits name a layer and a field, so they fit whatever the agent wrote meanwhile.
- The agent's change shows in the open editor at once, and the person can undo it like their own. A file saved with a mistake is not shown; the one before it stays, with the reason.
- A brief in the New form goes to the agent as a note, and the person can start on the same film.
- Only the person marks a note done or approves a version.
- Checked by `tests/test_edit.py`: a whole short made by hand from New to Export, with the agent changing the film in the middle.

## Posters

"also consider add a mode of poster making, this should be easy as we have canvae's code"

- canvae turned out to have no poster maker. Its card pictures and its icon style were the parts to learn from.
- A poster reuses narro's own layers, holding still. Each second is a page, up to 30. The video shapes, A4 and A3 are offered.
- Export writes each page as a PNG at twice its size, and one PDF whose text stays text.
- Checked by `tests/test_edit.py`: an A4 poster of two pages, the size of its PNG and the pages of its PDF.

## Layout

"again, top bar with the traffic light is the row for tools. I want compact layout like folio (including left and rigth panel), which u shall just copy"

"damn I asked you to copy folio for style u did not copy. when I say copy, I mean the exact style"

"not the web version, the mac app version folio"

The source is folio-desktop as of 2026-12-24: `doc/top-row-spec.md`, `inject/editor-row.js` (the row) and `inject/look.js` (panes, option row, menus), over folio's own controls (`packages/web/src/ui`). Those scripts run only in its Windows build; on this Mac the traffic lights take the place of the Windows buttons, at the place paperbank's app has them.

| Copied | Value |
|---|---|
| Top row | one 40 px bar; 32 px icon buttons with a 16 px line icon, no box until touched; tools centred, sliding left when short of room |
| Second row | 40 px, only while something is chosen: its options in one line, an x at the end; the panes start under it and the picture does not move |
| Panes | flush with the window, square, one hairline on the inner edge; 196 px and 328 px, dragged wider or narrower, a double click puts them back |
| Left pane | numbered sheets. folio shows slides; narro shows the scenes of a video or the pages of a poster |
| Right pane | tabs as plain words, 12 px section names that fold, rows with the name at the left and the control at the right |
| Menus and forms | a white sheet, one hairline, 10 px corners, one soft lift |
| Home | folio's list of decks, as the list of videos and posters, with its sort menu |

- The timeline has no counterpart in folio, and is drawn from the same colours, sizes and buttons; what it does is under Timeline.
- "the editor lags badly": a scene at the left is a still picture. A clip in it is one frame, made once by the server and kept in the video's `.cache` (the newest 200), so the scenes hold no video, decoder or connection. Only a scene whose look changed is drawn again, one after another, and it keeps its old picture until the new one is there. Checked by `tests/test_stills.py` in Chrome and in WebKit.
- Checked by `tests/test_look.py`: 18 controls, light and dark, against values read from folio running with its desktop scripts (`tests/folio_look.json`). The one value left out is the paper behind a thumbnail, which the picture covers.

## Timeline

"the track panel (button panel), need a collase or show up button (put it top right to the left of the right pael button), with a vertical scroll bar and it should be hieght adjustable as well. I should also being about to change t he zoom of the track so that I can foucs on part of it. u shall ask a subagent to trace other essential feature that this panel does not have and then we shall add"

- The button left of the right panel's, or H, hides the rows in Edit and the scenes, pictures and marks in Review. The line of buttons with play and the time stays at the foot, as [Descript](https://help.descript.com/hc/en-us/articles/36492789575565-The-new-timeline-experience) keeps its own, so playing never needs the rows back. Hidden or shown is remembered, for wide and for narrow windows apart, like the other panes.
- Its top edge is dragged, and a double click puts the height back. The least is 148 px; the greatest leaves 160 px for the picture. A small window holds it lower without forgetting the height chosen in a large one. The other panes' edges have no keys, so this one has none.
- The rows scroll between the ruler and scenes above and the music below, which stay in place. The scroll bar is always drawn, and the playhead is one line over all of it.
- Zoom keeps the moment under the pointer in its place, else the playhead, else the middle. The closest look is 1200 px a second, 40 px a frame at 30 frames. Fit is a state: the film stays fitted when the window or its length changes.
- A click on the time opens it for typing: `1:05.2` and `12.5` are times, `300f` is a frame, `+10` and `-10` are frames from here, as in Premiere and Resolve. Enter goes there; Escape, a click elsewhere or words that name no moment leave the playhead. It is drawn only while it is typed in.
- No light for a sound that is too loud, as [Final Cut Pro](https://support.apple.com/guide/final-cut-pro-ipad/devd9dd4f04c/ipados) has: the mix is brought to -14 LUFS and held under -1.5 dB (`sound.py`), so it could never come on. No guides app by app either: the room the apps leave free (288 px above, 672 below, 192 at the right) already holds the edges that guides give for [Shorts](https://www.socialync.io/tools/safe-zones/youtube-shorts) and [Reels](https://www.hopperhq.com/blog/instagram-reel-size/), and neither rednote nor X was found to publish its own.
- An edit draws only the rows and the fields of the panel whose values changed. Places in the rows are told in seconds times one length, so a zoom changes that length and makes no row again.
- While playing, the rows turn a page when the playhead reaches the edge. Someone who scrolled away is left there. A bar held at the edge of the rows scrolls them on.
- Taking time out goes through every row, and so do the scenes and the sound effects, as one step to undo. A locked row stays. A sound or a video that runs across is cut in two there; anything else gets shorter. A music style fits itself to the scenes again; a track of your own is not cut.
- "the cut feature does not work otherwise I would like to cut this agent scene to here": a scene is ended or begun at the playhead with W and Q, from its menu, the ruler's menu or its picture's, or by dragging its right edge, live. What follows moves along, by the rules of `narro scene`. Final Cut Pro calls this a [ripple edit](https://support.apple.com/guide/final-cut-pro/ver9847ec25/mac), one that leaves no gap, and it is its plain way to trim; [Premiere](https://community.adobe.com/questions-729/ripple-trim-to-previous-edit-to-playhead-no-longer-trims-1-frame-in-premiere-2022-1384075) has it on Q and W, [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-17.pdf) as Ripple Start and Ripple End to Playhead, and [Canva](https://www.canva.com/help/trim-videos/) on the edge of a scene. narro says what happens instead of the word "ripple".
- Delete, or Command X, on just what a split cut off closes the hole when that empties the end of the scene and nothing still sounds there; the half that stays gets back its way out. A trim or another Delete that empties a scene's end leaves the time alone and offers to close the gap. A split of everything offers to end the scene there.
- Comments on the film move with the time, as the effects do; one in the time taken out goes to the cut. Layers, scenes, effects and comments are one step to undo. `narro scene` and `narro beats --snap` do not move comments yet.
- `narro scene` does the same from the command line, at the end of a scene, by the same rules; what is seen until that end is seen until the new one. `tests/test_scene.py` compares it with the editor on one film.
- Speed is a field of the layer, 0.5 to 8, kept at the same pitch. The editor, the mix and the render play it alike.
- What made a film stick, and what it costs to play one, is under Playing without waiting.
- The picture comes back by itself: a clip that falls behind makes one jump at a time, so that it can land; a clip or the whole picture that did not load, as when the server started again, is asked for again. "this state is lag as fuck. when I use this app, I expect u to explore the full mac performance. right now i nthis satte the video is not palyable at all"
- Comments have a row under the scenes ("in terms of the track, consider add a track for delicated comments showing"), in place of the dots on the ruler; a film without comments has no such row. Each stands at its moment, or along its stretch, with its first words where there is room. One that would lie on another goes to a line below it. A filled dot is open, a ring is answered, a grey dot is done. A click goes to its moment and opens it at the right.
- Checked by `tests/test_edit.py` in Chrome and in WebKit, with real drags and wheels, at 1440 x 900 and 720 x 480, light and dark: the button and what stays, the height, the scroll bar and the playhead by pixel, zoom around the pointer, following, the marked stretch, time taken out and put in, comments, and a clip at twice its speed measured in the rendered file.

What people's editors have in this panel, from their own pages. Premiere's site refuses automated reading, so its cells rest on what a search of helpx.adobe.com quoted, as do Final Cut Pro's pages on removing and on soloing clips and Descript's on its Split button. Resolve's are from its manuals for versions 12.5 and 18.5.

| Feature | Which editors have it | narro before | Essential for a short video | Status |
|---|---|---|---|---|
| Hide and show the panel | [Descript](https://help.descript.com/hc/en-us/articles/37508206076429-Manage-the-editor-layout-with-the-View-menu), [Screen Studio](https://screen.studio/changelog) | no | yes, asked for | addressed |
| Height dragged at its edge | [Descript](https://help.descript.com/hc/en-us/articles/36492789575565-The-new-timeline-experience) | no | yes, asked for | addressed |
| Scroll bar for the rows | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/scroll-in-the-timeline-ver4ca732c0e/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf) | only while the pointer was over it | yes, asked for | addressed |
| Zoom by slider, keys, wheel and pinch | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/zoom-in-to-and-out-of-the-timeline-ver4e2edcc/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [Premiere](https://helpx.adobe.com/premiere/desktop/edit-projects/change-clip-sequence/navigate-sequences-in-the-timeline.html), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Descript](https://help.descript.com/hc/en-us/articles/360042639791-Keyboard-shortcuts), [Screen Studio](https://screen.studio/changelog) | two buttons, and Ctrl with the wheel | yes, asked for | addressed |
| Show the whole film, and back | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/zoom-in-to-and-out-of-the-timeline-ver4e2edcc/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Descript](https://help.descript.com/hc/en-us/articles/37508206076429-Manage-the-editor-layout-with-the-View-menu) | no | yes, asked for | addressed |
| Zoom to what is chosen, or to the scene | [Descript](https://help.descript.com/hc/en-us/articles/360042639791-Keyboard-shortcuts) | no | yes, asked for | addressed |
| Rows follow the playhead, and let go of someone who scrolls away | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/scroll-in-the-timeline-ver4ca732c0e/mac), [Descript](https://help.descript.com/hc/en-us/articles/37508206076429-Manage-the-editor-layout-with-the-View-menu), [Screen Studio](https://screen.studio/changelog) | turned a page, and pulled back whoever scrolled away | yes, asked for | addressed |
| Mark a stretch and play it again and again | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/play-media-ver90ba4ef0/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf) | in Review only | yes: a two-second entrance is tuned by watching it over and over | addressed |
| Take time out and close the gap | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/remove-clips-from-projects-verc5d34129/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-15.pdf), [Premiere](https://helpx.adobe.com/premiere/desktop/edit-projects/change-clip-sequence/remove-clips-from-a-sequence.html), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Screen Studio](https://screen.studio/changelog) | no: every later layer had to be moved by hand | yes: shortening is most of the work on a short | addressed |
| Put time in | [Descript](https://help.descript.com/hc/en-us/articles/10249344527501-Advanced-timeline-tools) | no | yes: a scene that needs a longer line pushes all that follows | addressed |
| Type a time or a frame to go there | [Premiere](https://helpx.adobe.com/en/premiere-pro/using/timecode.html), [Resolve](https://dvresolve.com/tutorial/how-to-input-timecode-to-move-the-playhead/) | no | yes: a comment or a check names a frame, and a hand on the ruler does not land on it | addressed |
| Go to the next cut or keyframe | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/keyboard-shortcuts-ver90ba5929/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [Descript](https://help.descript.com/hc/en-us/articles/360042639791-Keyboard-shortcuts) | no | yes: split, mark and trim all work at the playhead | addressed |
| The sound drawn inside its own row | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/adjust-timeline-clip-appearance-verb8e5d346/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [Screen Studio](https://screen.studio/changelog) | only the whole mix at the foot | yes: a voice is trimmed at its silences | addressed |
| Play a clip faster or slower | [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR18/DR18-RM18-MenuDescriptions.pdf), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Screen Studio](https://screen.studio/guide/speeding-up-the-video) | no | yes: waiting and typing in a recorded demo | addressed |
| A key for snapping, and a line where it lands | key: [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/snap-to-items-in-the-timeline-ver9f7888dc3/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [Premiere](https://helpx.adobe.com/premiere/desktop/get-started/keyboard-shortcuts/default-keyboard-shortcuts.html), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial); the line is narro's own, as on the picture | a button, and no sign of what it snapped to | yes | addressed |
| Move a layer's time by a frame | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/keyboard-shortcuts-ver90ba5929/mac), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial) | no | yes: landing on a beat | addressed |
| Markers and comments on the timeline | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/keyboard-shortcuts-ver90ba5929/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR18/DR18-RM18-MenuDescriptions.pdf), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Descript](https://help.descript.com/hc/en-us/articles/36492789575565-The-new-timeline-experience) | scenes are its markers; comments showed in Review only | yes: comments are how the person and the agent talk | addressed |
| A menu on a clip | [Screen Studio](https://screen.studio/guide/trimming) | on scenes only | yes: it shows what can be done without knowing the keys | addressed |
| Split, trim to the playhead, lock, hide or silence a row | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/keyboard-shortcuts-ver90ba5929/mac), [Premiere](https://helpx.adobe.com/premiere/desktop/edit-projects/change-clip-sequence/track-lock-to-prevent-changes.html), [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial), [Descript](https://help.descript.com/hc/en-us/articles/36587650567565-The-Split-button-how-to-split-scenes-and-layers-directly-in-the-timeline) | yes; a hidden sound is silent | yes | addressed |
| Pictures along a video's bar | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/adjust-timeline-clip-appearance-verb8e5d346/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf) | no | no: the scenes have pictures at the left, and dragging on the ruler shows any frame | unaddressed |
| Preview under the pointer without a press | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/skim-media-vere9ba3609/mac) | no | no: dragging on the ruler does it | unaddressed |
| J, K and L to play at several speeds | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/keyboard-shortcuts-ver90ba5929/mac), [Screen Studio](https://screen.studio/changelog) | no | no: it is for getting through long footage | unaddressed |
| Rows of another height | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/adjust-timeline-clip-appearance-verb8e5d346/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR12/DR12-RM-14.pdf), [Premiere](https://helpx.adobe.com/premiere/desktop/get-started/keyboard-shortcuts/default-keyboard-shortcuts.html), [Descript](https://help.descript.com/hc/en-us/articles/37508206076429-Manage-the-editor-layout-with-the-View-menu) | no | no: the panel itself is taller now | unaddressed |
| Hear one row alone | [Final Cut Pro](https://support.apple.com/guide/final-cut-pro/solo-or-disable-clips-ver4e2fbd2/mac), [Resolve](https://ltbits.github.io/davinci-resolve-manuals/DR18/DR18-RM18-MenuDescriptions.pdf) | no | no: a short has two or three sounds, and each can be hidden | unaddressed |

Left out as work for long films: linked picture and sound, sync locks, several cameras, nested timelines, roll and slide edits.

## Folders, and the size at the start

"like folio, add folder option for me to organize stuff. also, make the default size of the app smal land the default size use the minimum size when start"

- The list has folders as folio's has: New folder, a button on each row to move it, a folder opened in place with the way back above it. A folder is a name kept with each video, so moving one changes nothing else about it. Removing a folder puts what it held back in the list.
- The window opens at 720 x 480, its smallest size and folio's own. Under 900 px the right pane lies over the picture and starts shut, and the least used buttons go into a "..." menu.
- Checked by `tests/test_edit.py`, at that size.

## A style for a folder

Asked what narro lacks, the shared style was named first and the user picked it, 2026-12-27. They keep all media of cavitas in one folder and want Swiss Style every time, their choice "as always"; for the last poster the margins, sizes, colours and logo were rebuilt by hand from the last film.

- A folder can hold a style: a background, named colours, named text styles, a face for code, a logo, rules in words, and measures for each shape. It is `.library/styles/FOLDER/style.json` with the logo in `media/` beside it. `styles.check` refuses a mistake by the name of its field, as `film.check` does.
- The names are data, not code: only `title` and `say` must be there, as a new film starts with them. A text style names its colour, so changing the blue changes it everywhere. That follows the [Design Tokens format](https://www.designtokens.org/TR/drafts/format/), plain JSON of named values in which one value refers to another by name. The format itself is not used: it is a draft that asks not to be implemented yet, and it has no measures that depend on a frame's shape.
- A text style holds the face, weight, line height and letter spacing, as in [Figma's text styles](https://help.figma.com/hc/en-us/articles/360039957034-Create-and-apply-text-styles). Unlike Figma's, it also holds the colour and the alignment, because flush left and grey are part of what the user repeats, and its size lies with the measures of each shape.
- Colours, faces, logo and guidelines in one place that every new design starts from: [Canva's Brand Kit](https://www.canva.com/help/brand-kit/). Canva can hold a team to its kit. narro only tells what is not in the style, because a film may have a reason.
- A shape without measures takes those of the nearest shape by its proportions, times the square root of the two areas' ratio, and keeps clear of the room the apps take. A shape with its own measures is taken at its word at the top and sides.
- New in the folder starts with the logo, the title flush left under it and one line of text; the capitals begin half a logo below the logo. narro breaks the title into lines itself, from rough widths of letters, so that the line under it never overlaps it. A title too long for its size takes the next size of the style. A template that is chosen wins. The app and `narro new` go through one function, `library.begin`.
- In the editor the style's colours come first on the colour card, and a text that is added is the style's title. There is no form to change a style: Claude writes the file.
- Renaming a folder keeps its style. A style that is dropped, replaced, or whose folder is removed goes to the studio's `.trash`. Films made before are never changed by it.
- A mistake in a kept style stops New in that folder, with the reason, and never keeps a film from opening.
- Checked by `tests/test_style.py`: the nearest shape, the refusals, every shape with short, long, German and Chinese titles, renaming and removing, the commands, and New, Add text and the colours in Chrome and in WebKit.

## Demos: a cursor, clicks, zooms and recording

"it should also support \"like cursor drag\" effect and recording of apps and desktops, or somehow achieve the same effect, for demo videos made production. search how this can be made easy, and turn into our templates for future use"

| Part | How it is met |
|---|---|
| Recording an app or the desktop | a small recorder in the Mac app takes a window or a screen without its pointer, and logs where the pointer was and when it was pressed |
| The same effect without recording | `narro demo` plays a list of steps on a web page in a hidden browser; or a screenshot takes a pointer set by hand |
| The pointer | drawn by narro: it glides, shrinks when it presses, sends out a ring, and keeps the ring while it drags |
| Zoom to the action | from the clicks: presses close in time share one view, soon after one another it pans |
| Cursor drag on anything | a cursor layer that moves with any layer; "A cursor drags it" makes one from the layer's own motion |
| Templates | `demo-vertical`, `demo-wide`, `demo-phone` and `cursor-builds` come with narro |

- Keeping the pointer apart from the recording is how [Screenize](https://github.com/syi0808/screenize), [Reframed](https://github.com/jkuri/reframed) and [OpenScreen](https://github.com/siddharthvaddem/openscreen) get a smooth pointer and automatic zooms. Apple's ScreenCaptureKit records without the pointer by its [showsCursor](https://developer.apple.com/documentation/screencapturekit/scstreamconfiguration) setting.
- Scripted web demos: [playcast](https://github.com/kolodny/playcast), [tourcast](https://pypi.org/project/tourcast/), [pagecast](https://github.com/mcpware/pagecast) and [playwright-recast](https://thepatriczek.github.io/playwright-recast/docs/pipeline/cursor-overlay) play steps with a drawn cursor and zooms. narro differs in that the result stays layers the person can change.
- While it is recorded the page's clocks run four times slower: `performance.now`, `Date`, timers, CSS movements and the beats of `requestAnimationFrame`. Chrome slows the last two itself, by one rate set before the first page opens, so a beat's real moment is always four times its own. The video has 60 frames a second at the page's true speed.
- The mouse moves once for each frame of the video, just after the frame before, so a busy machine has three beats to spare. The pointer's path has each place at the first video frame that shows it.
- A target is what the pointer can reach. When several are left, the refusal says where each is.
- A demo's recording is named after the path of its steps file, so doing it over finds the layer it made and fills it. The person's place, style, start and trims stay; the old recording goes when no layer uses it.
- A folder that is opened is served on 127.0.0.1, on a free port, only while it is recorded.
- `narro clip` joins pictures drawn one by one. It and the demos write H.264, yuv420p, converted to bt709 and marked so.
- "animation's speed should be normalized by reaction coordinate rather than number of datapoints": `narro clip --along` takes one number for each picture and picks, for every frame, the picture whose number is nearest to one that grows by equal steps, as in [tracing a curve at fixed distances](https://pomax.github.io/bezierinfo/#tracing). The speed comes up and goes down softly at the ends. Pictures are never mixed to make one that was not drawn. Steps of 2 and 3 pictures in turn show, so the command says when they differ, and names the length or the number of pictures that makes them one. A crop is written as [ImageMagick](https://imagemagick.org/script/command-line-processing.php#geometry) writes a geometry.
- `narro record --page PORT` plays steps in an app that is running, by the [DevTools protocol](https://chromedevtools.github.io/devtools-protocol/tot/Page/#method-startScreencast) of its Chromium, and never moves the person's own pointer. Every page in it gets a clock that runs slower, as [timecut](https://github.com/tungs/timecut) takes a page's clocks over, and Chrome slows its CSS movements. Afterwards the clocks are right again. Only what is in the pages is slowed.
- Checked by `tests/test_demo.py`, `tests/test_cli.py`, `tests/test_clip.py`, which measures where a bar stands in every frame, and `tests/test_live.py`, which films a page that needs 26 ms for a picture, and one that needs 40.
- A hand's movement is drawn as a [minimum-jerk](https://www.jneurosci.org/content/5/7/1688) curve on a slight arc.

## The bank of other people's demos

"make a refereence bank, which, ideally u can watch the x videos to learn how the videos are made, what elements they have, and find tool demo x post that has high reads for us to learn. I want a searchable database for this on mac. no need for gui for now"

"u shall ask the subagent to track x posts now"

- `narro bank` is one SQLite file, `bank.sqlite`, in the studio. It keeps links, counts and notes, never the videos.
- A post is watched by an agent in a browser, signed out, and written down in our own words: the hook, each shot with its seconds, the cuts, the elements from a fixed list, the ending, and what is worth copying.
- `find` takes words, a field, elements and a least number of views. `patterns` counts what the watched videos have in common. `show` prints everything on one post.
- Counts are readings with a day, never overwritten, so growth can be seen. `due` lists the posts to read again; an agent opens them and keeps the numbers with `read`. Nothing reads X by itself.
- First filled on 2026-12-26 with 30 posts, all watched. Checked by `tests/test_bank.py`.

## Select and comment

"make sure it has the most up to date folio select and comment feature built in"

"no select and comment tool? no tool at all?"

"we need to have a cursor mode that is default mode. And we need to have a drag and select mode"

"there will be only one comment block no matter how many [squares] or line you have drawn, until that comment block has been written with comment and then [sent]"

"when the tool is triggered, I can type whenever I want ... I don't need to drag to even type. The position of the cursor should also be recorded"

"I also want the space button to be the escape thing as well. Like if the input bar is empty and I press space, that basically means exiting the thing"

The first tools, the second row, the input and the conversations are the same in canvae, folio and narro. Their look comes from `src/narro/web/shared.js` and `shared.css`, copies of adnotae-ui's files that are not edited here. The tools stand in the top row, in Edit and in Review alike; Review has no Text, as nothing is added to a finished version.

| Tool | Key | What it does |
|---|---|---|
| Select | V | choose, move and size layers; in Review, a click plays and pauses |
| Region | R | a drag takes a box, a click takes the layer under it, or the point on blank space |
| Pen, Box | P B | draw on the picture |
| Text | T | adds words to the film, as before |
| after the line: Arrow, add, Eraser | A, E | draw an arrow; add a shape, a picture and so on; touch a mark to remove it |

- The input stands 16 px right of the pointer and 14 px below it, on its other side at the edge of the free space. With Region it goes along through the drag and rests where the pointer lets go. With Pen, Box and Arrow it comes where the first mark ends and stays there for all marks of the comment; it moves only when a new one comes to lie under it. *(Superseded: it was out of sight during a drag, and stood at the side of the box or the marks.)*
- With one of these tools on and the pointer on the picture, a letter goes into the input and chooses no other tool. Taking the last letter away lets the input go on with the pointer. Space in the empty input puts the tool down and keeps nothing, as Esc does; never while an input method composes.
- Pen, Box and Arrow have a second row: colour, thickness, Send to agent, and a cross. It lies between the panels, as the options of a chosen layer now do, so nothing moves when it comes. A mark keeps its `color`, and its `width` in thousandths of the picture's longer side, on the page and on the still the agent gets. A mark without a width, from before, is drawn in the inverse of what lies under it, as it was; so are boxes and points.
- Enter sends at once. Once something is marked it may go without words; `narro notes` then says so. A press elsewhere sends what was written about a box, or drops an empty one, and leaves marks alone. Files are attached with the clip, by pasting or by dropping.
- Where the row lacks room, Home, the row's own actions, Redo, Guides and Snap go into "..."; then, one at a time and only as far as needed, Undo, Eraser and Arrow (`fitRow` in `ui.js`). The five tools and Copy never do. Checked from 720 px up, in a browser, with the Mac's traffic lights, and with the 138 px of the window's buttons on Windows.
- The conversations have no line round them, and Claude's name stands above what it says. Only the open comment and the one being written are drawn on the picture.
- Copy video and moment lights up blue for 0.9 s and is in the row at every width. *(Superseded: in a narrow window it was in "...".)*
- Every comment says where it is, in words: the box or point in the frame's own pixels, the part of the frame, the layers under it, and on blank space the nearest ones. `narro notes` prints that, the frame, the part pointed at as a picture, and the attached files.
- A closed comment with a new answer shows a bell. Resolve is at its corner.
- narro's own: a comment belongs to a moment as well as a place, where folio's belongs to a slide.
- Superseded: notes used to wait for a Send button and go together; now each goes when it is written, as in folio.
- Checked by `tests/test_tools.py`, `tests/test_edit.py` and `tests/test_loop.py`.

"the buttons should align left then in full screen. also I need back button"

- In full screen, where the traffic lights are away, the row begins at the edge. Back and Forward begin the row, as in folio.

"make it so that its a proper mac app that can be published"

- The published app holds Python, Node, ffmpeg and the engine, each signed, so a Mac with nothing on it can make a video. It sets itself up at each opening, as it may have been moved, and keeps what the person set in its config. A Mac that has a config made by hand goes on with that.
- Chrome Headless Shell is fetched from Google at the first opening, behind the editor. Until it is there, a render says so.
- A server that stops is started again within about ten seconds while the app is open. The published app's own server stops when the app quits.
- Left out: the computer voices, because phonemizer, which they are spoken with, is under the GPL and would run inside narro. ffmpeg is under the GPL too, but is a program of its own; its licence and the place of its source are in the app's `licences`.
- Sources: Apple on [notarizing](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) and the [hardened runtime](https://developer.apple.com/documentation/security/hardened-runtime); [python-build-standalone](https://github.com/astral-sh/python-build-standalone).

"damn why I cannot see the version button here"

- The versions are in the top row while the film is edited too, under the newest one's number. Choosing one goes to Review and shows it.

"the narro app is like frozen"

- Back and Forward always move the whole window. The page of the picture replaces the one before it and is never a place in the history; it used to be one, so that a Back put the picture's page back to an empty one, and from then on no film could be drawn.
- A film that is on its way, does not come or cannot be shown says so in the middle of the window, with nothing left there of the film before. It is asked for until it comes: after the server started again, and after a film with a mistake is mended. A part of the page that breaks does not keep the others from drawing, and is told.
- Checked by `tests/test_opening.py`, in Chrome and in WebKit.

## Full screen

"also, add an option for the currently being prepared video to be played in full screen"

- F, or the button beside play, shows the picture alone and plays it live with its sound, without a render. Space pauses, the arrows step, Esc comes back. It works for a film, a poster and a rendered version. The pointer hides when it rests.
- Checked by `tests/test_edit.py`.

"the line is either penenrating when its not supposed to, or being somehow covered"

- The playhead is one line over every row, the ruler and the music too, and never over the names at the left. Checked by `tests/test_edit.py`, pixel by pixel down the line.

## Your own voice

"also prepare something like eleven lab audio api so that I can use a clone of my voice"

- Under Music, Voice: Connect ElevenLabs takes the person's API key, checks it, and keeps it in the Mac's keychain. Their own voices then come first in the list, for them and for the agent. A clone can also be made there from a recording, after saying it is their own voice or that its speaker agreed.
- Only the words to speak go to ElevenLabs, and only when one of its voices is chosen; the panel says so. Kokoro's voices stay on the Mac.
- The voice comes back with the time of each letter ([with-timestamps](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps)), so captions match it. The model is [Eleven v4](https://elevenlabs.io/docs/overview/models), which their documentation gives for cloned voices; `elevenlabs_model` in the config names another. Also used: [List voices](https://elevenlabs.io/docs/api-reference/voices/search), [Create a clone](https://elevenlabs.io/docs/api-reference/voices/ivc/create), and [API keys](https://elevenlabs.io/docs/api-reference/authentication), which can be given a credit limit.
- Checked by `tests/test_voice.py` against a stand-in for their server. It has not been run with a real account.

## Studying videos, templates and taste

"it should also support video analysis for agents, so that agents can compare videos frame by frame and save templates, preferenes, and taste"

| Command | What it does |
|---|---|
| `narro study` | measures cuts, shots, pace, motion, colours, brightness, loudness, tempo and cuts on the beat, and writes contact sheets |
| `narro frames` | every frame between two moments, on one picture |
| `narro compare` | two videos side by side, and frame by frame when both have the same shape |
| `narro template` | keeps a film with its music and media as a start for others |
| `narro taste` | keeps what the person likes and avoids, with their own words |

- The measurements do not read text or judge style. The agent must open the contact sheets and look.
- Taste is one list. The person sees, adds to and strikes out the same entries in the editor. `narro new` prints it, so the agent meets it before it begins. The agent adds only what the person said or clearly chose.
- Cuts follow [PySceneDetect's adaptive detector](https://www.scenedetect.com/docs/head/api/detectors.html): a frame's change against the average change around it. Tempo follows [Ellis](https://www.ee.columbia.edu/~dpwe/talks/ellis-coversong-mirex06-poster.pdf); it can come out at half or double.
- Memory of the user's preferences: [UniVA](https://arxiv.org/pdf/2511.08521) names it as one of three levels of a video agent's memory.
- Templates and taste are checked by `tests/test_edit.py`. Study, frames and compare are checked by `tests/test_study.py`, on made clips with known cuts, tempo and changes. narro's soft scene changes are not hard cuts, so for its own videos study also lists the scenes as written.

## Comments taken elsewhere

"each subsession can add features based on industry standard. ie, features for human reviewer, not just agents"

`narro comments NAME` writes a version's comments, with their answers, beside its exports. The server does the same at `api/v/NAME/comments`; no button in the page asks for it yet.

| File | For | How to open it |
|---|---|---|
| `.csv` | a spreadsheet: number, status, timecodes, frames, scene, comment, answers, place | open it |
| `.edl` | DaVinci Resolve | right-click the timeline in the Media Pool, Timelines, Import, Timeline Markers from EDL |
| `.xml` | Premiere Pro | File, Import; it makes an empty sequence with the markers, to lay the exported video in |

- Frame.io offers the same three uses: [CSV, Premiere Pro and Resolve](https://help.frame.io/en/articles/9105309-comment-printing-and-comment-exporting), and gives the [steps in Resolve](https://help.frame.io/en/articles/4128691-import-comments-into-resolve-with-edl).
- The marker lines of the EDL are as [Blackmagic's support describes them](https://forum.blackmagicdesign.com/viewtopic.php?p=752663): `C` the colour, `M` the words, `D` the length in frames. Open comments are blue, fixed ones cyan, done ones green. Its times begin at 01:00:00:00, where a Resolve timeline begins; for one that begins elsewhere, set Timelines, Starting Timecode.
- The XML is Apple's [Final Cut Pro 7 interchange format](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html), whose sequences hold markers with a name, a comment, an in and an out.
- Text that a spreadsheet would run as a formula gets an apostrophe in front, as [OWASP advises](https://owasp.org/www-community/attacks/CSV_Injection).
- A comment on the whole video stands at the first frame and says so. A poster has no timeline and gets the table alone.
- Checked by `tests/test_comments.py`, and the XML once by hand against Apple's published DTDs. Not opened in Premiere Pro or DaVinci Resolve, which are not on this Mac.

## Light copies of clips

"each subsession can add features based on industry standard. ie, features for human reviewer, not just agents"

- The editor plays a light copy of each clip, at most 1280 pixels on its longer side with a key frame every 15 frames, made in the background and kept in the video's `.cache`. Until it is there, and in every render, the clip itself is used.
- Premiere Pro calls these [proxies](https://helpx.adobe.com/il_en/premiere-pro/kb/ingest-proxy-workflow-premiere-pro-cc-2015.html) which are edited with, and exchanged for the full resolution files when those are needed. For a choice between the two the server says which is played: `clips`, asked for beside the film's frame (`stage/NAME/MOMENT/clips`), gives `copy` or `original` for each clip under `playing`. At `stage/NAME/full/` the frame plays the clips themselves. The page has no button for it yet.

"here the video seems either in or loop or what as it flickers"

- A clip replaced under the same name is kept in `.cache` as it was, as a clone, which takes no room until the clip changes; a replaced version goes after an hour. A page's address holds the moment it was opened and always gives the clips of that moment. The open page hears of the new clip, plays the old one on, and goes over once it stands still; the picture before stays on top until the right one is drawn. The scenes at the left and the drawn sound follow.
- A clip shorter than its layer rests on its last picture. It used to begin again and be sent back to its end, many times a second.
- Checked by `tests/test_clips.py`.

## Playing without waiting

"when I open a video, I try to play it. It do not stuck, and that was the main problem. And see if you can improve the latency and stuff", "reduce the memory usage if possible and make sure that ... the speed and stuff, they are not impacted"

What made it stick, found by timing every call the page makes in the Mac's own WebKit, on copies of the three heaviest films:

| Cause | What it did | What is done now |
|---|---|---|
| Going over to a light copy, the page copied the clip's old picture with `drawImage` to lay it on top | WebKit stops the whole page for 1.0 s for each clip it has not drawn yet. A film whose clips an agent had just made froze 3 or 4 times, 5 s in all, just after play was pressed | A second player is made ready beneath the old one, and takes its place once it shows the same moment. No picture is copied |
| Each clip was told to play when its turn came | While there is sound WebKit asks the Mac's audio session for leave at each such call, also for a muted clip, and the page waits for the answer: 1 to 20 ms, and 4.0 s on a busy Mac | All clips are set going at speed 0 before the sound output opens. A clip's turn only gives it its speed |
| Mix and light copies were begun when the film was opened | Play waited for the sound, and the copies were made while the film played | Both are made once a film has been left alone for 3 s, before anyone opens it. For a film opened sooner, the sound comes first and other films wait |
| All clips were asked for at once, the first one seen sometimes last | WebKit opens [six connections](https://bugs.webkit.org/show_bug.cgi?id=32945) to one server, and all six were taken | The soonest needed clip is asked for first, at most 3 on their way, 4 not yet whole and 24 in all. One no longer needed is let go of as the [HTML standard](https://html.spec.whatwg.org/multipage/media.html#best-practices-for-authors-using-media-elements) advises, by taking its address away |
| The comments and the timeline asked for places after they had changed the page | [Two full layouts](https://web.dev/articles/avoid-large-complex-layouts-and-layout-thrashing) with every frame, 85% of the page's script time | While the film plays, places are remembered, and what has not changed is not drawn again |

Memory, only where it costs no speed:

- The server kept 600 to 690 MB after one mix. A mix is made in a process of its own.
- A layer that is not seen keeps its picture in the browser, some 50 MB for a large one on a Retina screen. The editor takes one that has left the screen out of the layout for a moment, which gives that back. The render does not.
- Leaving a film lets go of all its clips. The newest rendered version is read whole only once Review is opened.
- Light copies that the film no longer uses are kept up to 1 GB for each film. Beyond that the oldest go, once they are over an hour old.

Before and after in the Mac's own WebKit (a 13-inch M1 with 16 GB), each film played from beginning to end by the same script, at a load of 11 to 22 before and 6 to 8 after. The three films are 128 to 130 s long, at 60 frames a second, with 8, 6 and 17 clips, in that order:

| What | Before | After |
|---|---|---|
| Clips just made: the page stands still in the first 30 s of play | 0, 0 and 4.1 s | 0, 0 and 0 s |
| Clips just made: from opening to playing | 4.6, 3.5 and 3.6 s | 2.7, 2.2 and 2.3 s |
| Opening to the first picture | 843, 415 and 541 ms | 608, 227 and 331 ms |
| Pressing play to moving | 34, 456 and 153 ms | 48, 209 and 123 ms |
| A jump lands, median and worst | 28 and 42 ms | 30 and 36 ms |
| Going to another scene, median and worst | 13 and 35 ms | 13 and 31 ms |
| An edit is drawn, median | 32 ms | 33 ms |
| The page's processor time for the three films | 172 s | 88 s |
| The page's memory after each film | 857, 756 and 966 MB | 571, 526 and 538 MB |
| The server's memory after a mix | 510 to 690 MB | 36 MB |

- On a Mac kept very busy by other work (a load of 60 to 110) the old page stood still for up to 4.9 s and the picture for 5.7 s.

- What films look and sound like has not changed: the mixes of the three films are the same byte for byte. `stage.js` is part of a cell's digest, so the first render of a film after this update draws all of it once.
- Checked by `tests/test_playing.py` in Chrome and in WebKit: a film of nine new clips plays without standing still and takes no picture from a clip, the soonest needed clips are asked for first, nothing is laid out while playing, no clip is told to play once the film moves, and mix and copies are there before the film is opened. The one-second stop itself shows only in the Mac's own WebKit, not in the one tests run, so the test counts the calls that cause it.

## Shadows

"the app panel's shadow is too much, can u reduce shadow and the shadow width?"

- A layer's shadow has two settings: `shadow`, how far it spreads in pixels, and `shadow_strength`, how dark it is from 0 to 1 (0.35 unless given, 0.45 for text). In the second row they are Shadow and Darkness; Darkness is there once the layer has a shadow.
- Checked by `tests/test_edit.py`.
