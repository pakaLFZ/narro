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
