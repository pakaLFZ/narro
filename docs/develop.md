# Set up, build and test narro

## Set up from a checkout

Needs Node 22.19 or newer and Python 3.10 or newer. No Homebrew and no sudo. Run in this folder, with `PY` the path of that Python:

```
"$PY" -m venv .venv && .venv/bin/pip install -e '.[voice]' pytest playwright
mkdir -p toolchain/engine toolchain/ffmpeg
cd toolchain/ffmpeg
for tool in ffmpeg ffprobe; do
  curl -fL -o $tool.zip https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release/$tool.zip
  unzip -o $tool.zip $tool && rm $tool.zip && ./$tool -version | head -1
done
cd ../engine && npm init -y
npm install --save-exact hyperframes@0.10.72 gsap @fontsource-variable/inter
export HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1
npx hyperframes browser ensure && npx hyperframes browser path
```

Write `~/.config/narro/config.json` with the fields below, then run `.venv/bin/narro doctor`. Leave `[voice]` out if you do not want computer voices.

## Config

narro reads `$NARRO_CONFIG`, else `./narro.json`, else `~/.config/narro/config.json`. Write full paths.

| Field | What it is |
|---|---|
| `studio` | folder that holds the videos, templates and your taste |
| `engine` | `toolchain/engine`, with `hyperframes`, `gsap` and `@fontsource-variable/inter` installed |
| `node_bin` | the folder of `node` |
| `ffmpeg_bin` | `toolchain/ffmpeg`, with `ffmpeg` and `ffprobe` |
| `chrome` | the `chrome-headless-shell` that the last install line printed |
| `command` | the `narro` command, such as `.venv/bin/narro` with its full path; the Mac app needs it |
| `port` | the editor's port on 127.0.0.1 (4340) |
| `workers` | browsers a render uses (4) |
| `open_command` | what opens an address on your screen, `["open"]` on a Mac; left out, `narro open` prints the address |
| `reveal_command` | what shows an export in its folder, `["open", "-R"]` on a Mac; left out, nothing opens |
| `exports` | folder for exported files, which the media library then does not list; left out, each video has its own `exports` folder |

## The Mac app

To only use it, open the disk image of the [newest release](https://github.com/pakaLFZ/narro/releases/latest) on a Mac with Apple silicon and drag narro into Applications. All it runs on is inside; the first time, it gets the browser that draws the frames. Your videos are then in `Movies/narro`.

To build it:

`desktop/build.sh --install` builds narro.app and puts it in `/Applications`. This is the build for every ordinary update: it uses the narro of this folder, takes a minute and sends nothing anywhere.

`desktop/publish.sh PROFILE` makes the app to give to others, only when one is wanted: a disk image in `desktop/published`, signed with the Developer ID in your keychain and checked by Apple. `PROFILE` is the name you gave `xcrun notarytool store-credentials`. The app holds all that narro runs on, so it needs no install; it is for Apple silicon and macOS 14 or newer. When it is opened for the first time it gets the browser that draws the frames from Google, about 100 MB. Videos are kept in `~/Movies/narro`. On a Mac with the config above it uses that config. The computer voices are not in it; voices of ElevenLabs are. Claude's skill is inside: `ln -s /Applications/narro.app/Contents/Resources/narro/skill ~/.claude/skills/narro`, with the command at `/Applications/narro.app/Contents/Resources/narro/bin/narro`.

Both need [Bun](https://bun.sh), [Rust](https://rustup.rs) and, to publish, [uv](https://docs.astral.sh/uv/). Without the app, `narro open` shows the same editor in the browser.

## Tests

`.venv/bin/python -m pytest tests` works a whole short, a poster and a review by hand in a headless browser, in a temporary studio.

## Build it on Windows

To build it, fill `toolchain/` as above, with `ffmpeg.exe` and `ffprobe.exe` of the release essentials from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), and run `powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1`. It needs uv, Bun, Rust and Node, and leaves the one exe in `desktop/published`, beside the folder it is made from. In a config written by hand, `open_command` is `["rundll32", "url.dll,FileProtocolHandler"]` and `reveal_command` is `["explorer", "/select,"]`. Set `PYTHONUTF8=1` before the tests.
