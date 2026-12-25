# narro

An agent writes a video as a script. A person watches it in the browser, marks frames and writes notes. The agent reads each note with its exact frame, renders the next version and answers.

```
narro new intro --title "Intro"            # studio/intro/script/index.html, a starter to edit
narro render intro --summary "First cut"   # the next version, checked by the engine's linter first
narro look intro --at 1,2.5,4              # those moments in one picture, for the agent's own check
narro open intro                           # the reviewer, on the person's screen
narro wait intro                           # blocks until the person presses Send
narro notes intro                          # open notes: moment, scene, words, picture with their drawing
narro reply intro 1a2b3c4d "Twice as big" --fixed
narro ask intro "Is this pause too long?" --at 3.2
```

## Config

`$NARRO_CONFIG`, else `./narro.json`, else `~/.config/narro/config.json`. `narro doctor` checks the paths.

| Key | What it is |
|---|---|
| `studio` | folder that holds the videos |
| `engine` | npm folder with `hyperframes`, `gsap` and `@fontsource-variable/inter` installed |
| `node_bin` | `bin` folder of Node 22.19 or newer |
| `ffmpeg_bin` | folder with `ffmpeg` and `ffprobe` |
| `chrome` | `chrome-headless-shell` executable |
| `port` | the reviewer's port on 127.0.0.1 (4340) |
| `workers` | browsers a render uses (4) |
| `open_command` | command that opens an address on the person's screen, as a list; left out, `narro open` prints the address |

## Set up on a Mac

```
brew install node ffmpeg
python3 -m venv .venv && .venv/bin/pip install -e .
mkdir -p ~/narro-engine && cd ~/narro-engine && npm init -y
npm install --save-exact hyperframes@0.10.72 gsap @fontsource-variable/inter
export HYPERFRAMES_NO_TELEMETRY=1
npx hyperframes browser ensure && npx hyperframes browser path
```

Then write `~/.config/narro/config.json` with full paths: `engine` is that folder, `node_bin` and `ffmpeg_bin` are Homebrew's `bin` (`brew --prefix`), `chrome` is the printed path, and `open_command` is `["open"]`. End with `narro doctor`. Not yet run on a Mac.

## Built on

- [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache 2.0) turns the script into the MP4.
- [retake](https://github.com/rafabittt/retake) (MIT) is the reference for notes on exact frames that go from open to fixed to approved. No code is copied.
- paperbank's theme gives the reviewer its colours, type and glass.
