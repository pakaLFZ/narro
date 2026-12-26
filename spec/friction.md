# Awkward spots

"meanwhile trace which spot u find is like not easy to work with (for the app) so that u can improve the app"

What got in the way while a real video was made, and what became of it. Add a row when something bothers you; do not wait for a fix.

| Found while | Awkward spot | Status | What addresses it, or what it waits on |
|---|---|---|---|
| Recording a 3D page with `narro demo` | The page was drawn without the graphics card, at 9 frames a second | addressed | Chrome is started with Metal on a Mac |
| The same | Demos were 30 frames a second, and up to half the frames repeated | addressed | The page runs four times slower while it is recorded, and at its true speed in the video, at 60 frames a second |
| Using a brand's font from `media/` | A variable font showed at one weight only | addressed | The font is loaded with all its weights |
| Naming a canvas in a step | "canvas" was three things, one of them parked far off the page, and the message did not tell them apart | addressed | What is off the page, has no size or lets the pointer through is left out, and so is what is covered when something else fits; the message gives the size and place of each of the rest |
| Doing a demo over | Each try added another screen layer and left the old recording in `media/` | addressed | The same steps file fills the layer it made before, and the old recording goes when no layer uses it |
| Demonstrating an exported page | A folder that needs http had to be served by hand | addressed | `"open"` takes a folder with an `index.html` and serves it while it is recorded |
| Setting up the film | `narro new` has no way to choose 60 frames a second | addressed | `narro new --fps` |
| Looking at two halves of a film | `narro look` always writes the same picture, so the second replaces the first | addressed | `narro look --out FILE` |
| Aligning a column of texts | A text's place is its middle, so lines of different widths need sums to share a left edge, and a title that wraps moves up | unaddressed | It changes the film format and the editor. A layer would take `anchor`, one of nine places such as `top left`, with the middle when it is left out, so films made before stay as they are. `film.py` checks it. `stage.js` moves the layer by that corner in place of its middle, and keeps the middle as what it turns and grows about. In the editor, choosing by a click, the selection box, the corner handles, snapping and "Fill the frame" all take a place for a middle and would ask for the box's middle, and the Design panel gets a choice of anchor that moves the numbers and every `x` and `y` key so that nothing jumps. A cursor that drags a layer, and captions put under a screen, need the same. Checked by a wrapping title whose top left stays, and by dragging and sizing at each anchor |
| Filming a page frame by frame | Pictures drawn one by one had to be joined with ffmpeg by hand | addressed | `narro clip SLUG FOLDER --fps 60 --name NAME` |
| Testing the slowed page | Movements made by script were slowed twice and clicks were stamped late | addressed | Chrome's own beats are slowed by a known rate from the page's beginning, and are used as they are |
| The same | On a busy Mac a dragged card slipped up to 10 pixels from the pointer | addressed | The mouse moves once for each video frame, with three beats to spare, and the path holds what each frame shows |
| The same | When the Mac is very busy, such as two recordings at once, a few frames of a drag still repeat, and nothing says so | unaddressed | `narro demo` could count the frames it missed and say to run it again |
| Checking a clip's colours | Recordings were converted to bt709 but two of the four marks were missing from the file | addressed | The marks are set on the frames, not asked of the encoder |
| Doing a demo over while the editor is open | Undo there brings back a layer whose recording was removed | unaddressed | The old recording could go to the studio's bin, and undo fetch it from there |
| Doing a demo over | Clicks and zooms the person changed by hand are made anew | unaddressed | Keep a zoom the person changed, when the same step is still there; the film does not say which were changed |
| Getting a demo right | About 24 takes were needed for 6 shots. Each was recorded in full, 30 to 50 seconds, only to show that a step named the wrong thing or that something stood in front | unaddressed | `narro demo --try`: the steps played at full speed without recording, one picture of each step on a sheet, and every fault at once instead of the first |
| Starting a long render from a script | The engine stops when the command that started it ends, and says so only in its own log | unaddressed | `narro render` could start it in a group of its own and wait |
| Watching a million atoms ("currently the million atom view seems to be lagging") | No frame was missing: the picture asked for 153 megabits a second, players could not keep up, and the export still said it was ready | addressed | A render whose busiest second is over 50 megabits, what players decode at this size, is written again within that |
| Recording a real app | A window at full Retina size gives about 38 new frames a second when the app draws 3D | addressed | `narro record NAME steps.json --page PORT --slow 6`: the app's pages run slowed down while they are filmed, and every frame of the clip is new. Checked on a browser with a debugging port, not yet on VS Code itself |

## What the work costs

"u also monitor token efficiency so that u know where things is not moving smoothly and worth an improvement"

Measured from the session's own log for the first cavitas video, 95 turns: 142 thousand tokens written, 382 thousand read for the first time, and 37.6 million read again, because every turn reads the whole session. So what costs is the number of turns, not the length of an answer. In order of what they would save:

| Where the turns went | Turns or takes | What would save them |
|---|---|---|
| Takes repeated because a step or a view was wrong | about 18 of 24 takes | the rehearsal above |
| Pictures opened to check a shot | 35 | one sheet a take, made by the command itself |
| Finding out why frames repeated | 6 turns | `narro demo` says how many frames repeat while something moves |

## Scripts written by hand, and which should be tools

"also take a note of all the code u write and evaluate if there is opporunitiy for sharable tools to make things faster"

Counted for the cavitas video. "Rewritten" is how many times nearly the same script was written again.

| What the script does | Scripts | Rewritten | Should become | Where | Status |
|---|---|---|---|---|---|
| Draws an exported cavitas page one exact picture per frame, over a path of camera, step and settings | mdfilm, hopfilm, hopfilma to hopfilmd, peek, peek2, peek3, stills | 9 | `cavitas film PAGE PLAN.json`: a plan of passes, each with settings, an ease and seconds; it waits for each step, shares the work over several browsers and writes one clip | cavitas | unaddressed |
| Waits until the page really shows a step between two images | inside all of the above | 4 | One call, `window.cavitas.place(step)`, that resolves when the picture shows it. `setPhase` answering true was not enough: 37 of 990 pictures were wrong | cavitas | unaddressed |
| Finds frames that repeat, jump or do not fit between their neighbours | lag, badsteps, and three written in the shell | 5 | `narro check --clip FILE`: repeats, jumps and odd frames, and the same words at the end of `narro clip` and `narro demo` | narro | unaddressed |
| Joins crossings with rests, holds and fades | hopjoin, hopjoina, hopjoinb | 3 | `narro clip` with several folders, `--rest`, `--hold`, `--fade`, `--crop` and `--turn`, and `--along` for a steady speed of the movement | narro | addressed |
| Puts new takes in the film and moves every later scene along | film, film2 to film6 | 6 | `narro scene SLUG NAME --length S`: a scene grows or shrinks and what follows moves with it | narro | addressed |
| Makes one sheet of pictures from settings to compare | peek, probe to probe4, look1, ui to ui4 | 11 | `cavitas shot` with several settings on one sheet | cavitas | unaddressed |
| Filming a real app slowed down and played at true speed | vsslow, vsslowa, vscut, clock6 | 4 | `narro record SLUG STEPS --page PORT --slow 6`. One speed for each take: what runs outside the page is filmed apart with `--slow 1` | narro | addressed |
| Blurs a quick zoom | blur | 1 | Stays a script: used once | | addressed |

The first two are worth the most: the pictures of one hop were made four times today, and each time took a new script and two to nine minutes.
