# Awkward spots

"meanwhile trace which spot u find is like not easy to work with (for the app) so that u can improve the app"

What got in the way while a real video was made, and what became of it. Add a row when something bothers you; do not wait for a fix.

| Found while | Awkward spot | Status | What addresses it, or what it waits on |
|---|---|---|---|
| Recording a 3D page with `narro demo` | The page was drawn without the graphics card, at 9 frames a second | addressed | Chrome is started with Metal on a Mac |
| The same | Demos were 30 frames a second, and up to half the frames repeated | addressed | The page runs four times slower while it is recorded, and at its true speed in the video, at 60 frames a second |
| Using a brand's font from `media/` | A variable font showed at one weight only | addressed | The font is loaded with all its weights |
| Naming a canvas in a step | "canvas" was three things, one of them parked far off the page, and the message did not tell them apart | unaddressed | Leave out what is off the page or covered, and say where each of the rest is |
| Doing a demo over | Each try added another screen layer and left the old recording in `media/` | unaddressed | Filling the layer the same steps made before |
| Demonstrating an exported page | A folder that needs http had to be served by hand | unaddressed | `"open"` could take a folder |
| Setting up the film | `narro new` has no way to choose 60 frames a second | unaddressed | `--fps` |
| Looking at two halves of a film | `narro look` always writes the same picture, so the second replaces the first | unaddressed | `--out` |
| Aligning a column of texts | A text's place is its middle, so lines of different widths need sums to share a left edge, and a title that wraps moves up | unaddressed | A layer could say which corner its place is |
| Filming a page frame by frame | Pictures drawn one by one had to be joined with ffmpeg by hand | unaddressed | A command that takes a folder of pictures as a clip |
| Getting a demo right | About 24 takes were needed for 6 shots. Each was recorded in full, 30 to 50 seconds, only to show that a step named the wrong thing or that something stood in front | unaddressed | `narro demo --try`: the steps played at full speed without recording, one picture of each step on a sheet, and every fault at once instead of the first |
| Starting a long render from a script | The engine stops when the command that started it ends, and says so only in its own log | unaddressed | `narro render` could start it in a group of its own and wait |
| Recording a real app | A window at full Retina size gives about 38 new frames a second when the app draws 3D | in progress | A page inside the app can be slowed as `narro demo` does; for other apps, record at a smaller size |

## What the work costs

"u also monitor token efficiency so that u know where things is not moving smoothly and worth an improvement"

Measured from the session's own log for the first cavitas video, 95 turns: 142 thousand tokens written, 382 thousand read for the first time, and 37.6 million read again, because every turn reads the whole session. So what costs is the number of turns, not the length of an answer. In order of what they would save:

| Where the turns went | Turns or takes | What would save them |
|---|---|---|
| Takes repeated because a step or a view was wrong | about 18 of 24 takes | the rehearsal above |
| Pictures opened to check a shot | 35 | one sheet a take, made by the command itself |
| Finding out why frames repeated | 6 turns | `narro demo` says how many frames repeat while something moves |
