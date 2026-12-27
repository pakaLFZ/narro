What is inside narro.app and not narro's own

Python 3.12, python.org: Python.txt. Built by python-build-standalone, https://github.com/astral-sh/python-build-standalone
NumPy and Pillow: the licence of each is in python/lib/python3.12/site-packages/NAME.dist-info/licenses
Node.js, https://nodejs.org: Node.txt
GSAP, which moves the layers, is not under narro's Apache 2.0 licence. It is copyright GreenSock, belongs to Webflow, and is under its own Standard "No Charge" GSAP License: https://gsap.com/standard-license. The notices in its files are left as they are.
HyperFrames (Apache 2.0), Inter (SIL Open Font License) and what they need: the licence of each is in its folder in engine/node_modules
ffmpeg and ffprobe: the GNU General Public License, version 3 or later: GPL-3.0.txt. They are programs of their own, which narro starts. Built by Martin Riedl, https://ffmpeg.martin-riedl.de, with the build scripts at https://git.martin-riedl.de/ffmpeg/build-script. The version and the options of the build are in ffmpeg-build.txt. The source is at https://ffmpeg.org/download.html

Chrome Headless Shell is not inside. narro gets it from Google when it is opened for the first time.
