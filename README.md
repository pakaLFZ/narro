<p align="center"><img src="docs/images/icon.png" width="96" alt="The narro icon"></p>

# narro

Short videos and posters you and your AI agent make on one film of layers.

![The narro editor: a box drawn on a frame of the film, and beside it the comment and the agent's answer](docs/images/app.png)

A new narro opens empty, and this is where you start:

![An empty narro with the New button](docs/images/empty.png)

## Install

| Your computer | Do this |
|---|---|
| Mac (Apple silicon, macOS 14 or later) | Open `narro_<version>_arm64.dmg` from the [latest release](https://github.com/pakaLFZ/narro/releases/latest) and drag narro to Applications. It is signed and checked by Apple. |
| Windows 11 (x64) | Save `narro-<version>-windows-portable.exe` anywhere and open it: portable, nothing to install. The first start unpacks it, which takes about half a minute. It is not signed, so Windows may warn at first: choose More info, then Run anyway. Before it draws the first video it asks to get Chrome Headless Shell from Google, about 100 MB. It does not record the screen and has no computer voices. |

All it runs on is inside. The first time, it gets the browser that draws the frames, about 100 MB.

## Use it with your agent

1. Tell your agent: use narro, run `narro skill` first. The guide comes with the command, so there is no skill to install. The app puts the command in place when it opens, as `~/.local/bin/narro` on a Mac and in `%LOCALAPPDATA%\Microsoft\WindowsApps` on Windows, and leaves a `narro` of your own alone. "Copy a line for your agent" in the narro menu gives the line with the path your agent needs.
2. Ask it for a video in plain words, or make one yourself: press New, choose a shape, press Create.
3. Choose Region (R), point at the picture or drag a box, and say what should change. The agent gets your words with the place, the layer and the moment, and changes the film. Undo takes it back.

## What it does

| | |
|---|---|
| One film, four hands | You and the agent edit the same layers, keyframes and scenes, so either can do any part. |
| Notes on exact frames | A comment keeps its moment and its place in the picture until you mark it done. |
| Where a number comes from | A film keeps the script and the data its charts were made from. Ask your agent "where is this number from?", or run `narro find 0.674`. |
| Music and voice | Music composed on your computer to fit the scenes, captions, and your own voice through ElevenLabs if you connect it. |
| Demos | Record an app (on a Mac), or let the agent play a web page in a hidden browser, with clicks and zooms. |
| Posters | The same layers, holding still, out as PNG and PDF. |
| Exports ready to post | MP4 and a cover, checked for RedNote, Instagram and X. |

Every button, key and form: [the manual](docs/manual.md).

## Your files

Videos are plain folders in `~/Movies/narro` (`Videos\narro` on Windows): `film.json`, its music, and a copy of every picture and sound it uses. Everything runs on your computer; only words spoken by an ElevenLabs voice are sent out, and only if you connect it.

## Remove it

Your videos stay until you delete them too.

| | Delete |
|---|---|
| Mac | narro in Applications, `~/.local/bin/narro`, and `io.github.pakalfz.narro` in `~/Library/Application Support`, `~/Library/Caches` and `~/Library/WebKit` |
| Windows | the exe, `narro` and `narro.cmd` in `%LOCALAPPDATA%\Microsoft\WindowsApps`, and the folders `%LOCALAPPDATA%\narro`, `%APPDATA%\io.github.pakalfz.narro` and `%LOCALAPPDATA%\io.github.pakalfz.narro` |

If no other program uses HyperFrames, delete its folder `.cache/hyperframes` in your home folder as well.

## Build from source

`desktop/build.sh --install` builds the app and puts it in Applications. What it needs, the config and the tests: [set up, build and test](docs/develop.md).

## Built on

- [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache 2.0) turns the film into the MP4.
- [GSAP](https://gsap.com) moves the layers. It is not under narro's Apache 2.0 licence: it is copyright GreenSock, belongs to Webflow, and is under its own [Standard "No Charge" GSAP License](https://gsap.com/standard-license), which limits its use in tools that build animations without code. Read it before you build on narro.
- [Inter](https://rsms.me/inter/) is the typeface.
- [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) speaks, if you installed `[voice]`.
- [retake](https://github.com/rafabittt/retake) (MIT) is the reference for notes on exact frames that go from open to fixed to approved. No code is copied.

## Licence

[Apache-2.0](LICENSE). The app also holds programs of others, each under its own licence: [the list](desktop/licences/README.txt).

Part of [adnotae](https://fuzhili.me/adnotae/), apps you share with your agent: [paperbank](https://github.com/pakaLFZ/paperbank) (read papers), [canvae](https://github.com/pakaLFZ/canvae) (spread out your data) and [folio](https://github.com/pakaLFZ/folio) (make slides).
