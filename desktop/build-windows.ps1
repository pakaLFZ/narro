# Builds narro for Windows: a folder with narro.exe and all that it runs on, which works from anywhere, and one exe that carries that folder, in desktop/published (pack-exe.ts; src-tauri/src/portable.rs unpacks it on its first start).
# narro.exe finds the inner folder narro beside itself, or where NARRO_PARTS says.
# Needs uv, Bun, Rust and Node, and toolchain/ as README.md says how to fill it. Installs and publishes nothing.
$ErrorActionPreference = "Stop"
foreach ($name in "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV") { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
$here = $PSScriptRoot
$root = Split-Path $here
$version = (Get-Content "$here\src-tauri\tauri.conf.json" -Raw | ConvertFrom-Json).version
$out = Join-Path $here "published"
$app = Join-Path $out "narro"
$to = Join-Path $app "narro"

function Run($program) {
    & $program @args
    if ($LASTEXITCODE) { throw "$program stopped with $LASTEXITCODE" }
}

if (-not (Test-Path "$root\toolchain\engine\package-lock.json")) { throw "Install the engine in toolchain\engine with npm, as README.md says: narro reads npm's package-lock.json." }
if (Test-Path $app) { Remove-Item $app -Recurse -Force }
foreach ($folder in "bin", "node\bin", "ffmpeg", "licences") { New-Item (Join-Path $to $folder) -ItemType Directory | Out-Null }

Run uv python install --no-bin 3.12
# Never the .venv of this folder, which runs on a Python that others use too.
$python = Split-Path (Run uv python find --managed-python --system --no-project 3.12)
# uv's folder may be a link; what is in it goes into a new folder, so that nothing below reaches the original.
New-Item "$to\python" -ItemType Directory | Out-Null
Copy-Item "$python\*" "$to\python" -Recurse
$prefix = Run "$to\python\python.exe" -I -c "import sys; print(sys.prefix)"
if ($prefix -ne "$to\python") { throw "The copied Python belongs to $prefix, not to $to\python. Nothing was changed." }
$unused = "include", "libs", "tcl", "Scripts", "Lib\site-packages", "Lib\idlelib", "Lib\ensurepip", "Lib\tkinter", "Lib\turtledemo", "Lib\test", "DLLs\_tkinter.pyd", "DLLs\tcl86t.dll", "DLLs\tk86t.dll"
foreach ($name in $unused) { if (Test-Path "$to\python\$name") { Remove-Item "$to\python\$name" -Recurse -Force } }
New-Item "$to\python\Lib\site-packages" -ItemType Directory | Out-Null
$made = Join-Path $env:TEMP "narro-$PID"
New-Item "$made\src" -ItemType Directory | Out-Null
Copy-Item "$root\src\narro" "$made\src\narro" -Recurse
Copy-Item "$root\pyproject.toml" $made
Run uv pip install --quiet --python "$to\python\python.exe" --break-system-packages --link-mode copy $made
Remove-Item $made -Recurse -Force
Remove-Item "$to\python\Scripts" -Recurse -Force
Remove-Item "$to\python\Lib\site-packages\narro-*.dist-info\direct_url.json"
Get-ChildItem "$to\python\Lib\site-packages" -Recurse -Directory -Filter tests | Remove-Item -Recurse -Force
Get-ChildItem "$to\python" -Recurse -File -Include *.pyi, *.h, *.lib, *.pdb | Remove-Item -Force
Get-ChildItem "$to\python" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
Run "$to\python\python.exe" -m compileall -q --invalidation-mode unchecked-hash -s $to "$to\python\Lib"

Copy-Item (Get-Command node.exe).Source "$to\node\bin\node.exe"
Copy-Item "$root\toolchain\ffmpeg\ffmpeg.exe", "$root\toolchain\ffmpeg\ffprobe.exe" "$to\ffmpeg"
Copy-Item "$root\toolchain\engine" "$to\engine" -Recurse
# Node reads neither maps nor TypeScript. HyperFrames keeps its own, as it may read them. The readmes stay: some packages have their licence only there.
Get-ChildItem "$to\engine\node_modules" -Recurse -File -Include *.map | Remove-Item -Force
# Not with -Include after a pipe: Windows PowerShell 5.1 ignores it there, and every file would go.
Get-ChildItem "$to\engine\node_modules" -Recurse -File | Where-Object { $_.Extension -in ".ts", ".mts", ".cts" -and $_.FullName -notlike "$to\engine\node_modules\hyperframes\*" } | Remove-Item -Force
foreach ($name in (Get-Content "$to\engine\package-lock.json" -Raw | & "$to\node\bin\node.exe" -e "for (const [path, one] of Object.entries(JSON.parse(require('fs').readFileSync(0, 'utf8')).packages)) if (path && !one.optional && !one.dev) console.log(path)")) {
    if (-not (Test-Path "$to\engine\$name\package.json")) { throw "$name is not whole in the packed engine." }
}
Run "$to\node\bin\node.exe" "$to\engine\node_modules\hyperframes\bin\hyperframes.mjs" --version
Copy-Item "$root\skills\narro" "$to\skill" -Recurse
Copy-Item "$here\narro.cmd" "$to\bin"

Copy-Item "$here\licences\README-Windows.txt" "$to\licences\README.txt"
Copy-Item "$here\licences\GPL-3.0.txt", "$here\licences\Node.txt" "$to\licences"
Copy-Item "$root\LICENSE" "$to\licences\narro.txt"
Copy-Item "$to\python\LICENSE.txt" "$to\licences\Python.txt"
& "$to\ffmpeg\ffmpeg.exe" -version | Set-Content "$to\licences\ffmpeg-build.txt"
Run "$to\node\bin\node.exe" "$here\notices.mjs" $to "$to\NOTICES.txt"
Copy-Item "$to\NOTICES.txt" $app

# Rust writes the path of every library into the program; the home folder is not to be told with it.
$env:CARGO_ENCODED_RUSTFLAGS = "--remap-path-prefix=$env:USERPROFILE=home"
Push-Location $here
try {
    Run bun install
    Run bun make-icons.ts
    Run bunx tauri build --no-bundle
} finally {
    Pop-Location
}
Copy-Item "$here\src-tauri\target\release\narro.exe" $app
Run "$to\node\bin\node.exe" "$here\names.mjs" $app

$one = Join-Path $out "narro-$version-windows-portable.exe"
$longest = Get-ChildItem $app -Recurse | ForEach-Object { $_.FullName.Length - $out.Length } | Sort-Object -Descending | Select-Object -First 1
"$([math]::Round((Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)) MB, the longest path $longest letters"
Run bun "$here\pack-exe.ts" "$app\narro.exe" $to $one
Get-FileHash $one -Algorithm SHA256 | Format-List Path, Hash
