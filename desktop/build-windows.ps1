# Builds narro for Windows: puts all that it runs on into desktop/bundled, then makes narro.exe and its installer.
# Needs uv, Bun, Rust and Node, and toolchain/ as README.md says how to fill it. Installs and publishes nothing.
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = Split-Path $here
$to = Join-Path $here "bundled"

function Run($program) {
    & $program @args
    if ($LASTEXITCODE) { throw "$program stopped with $LASTEXITCODE" }
}

if (Test-Path $to) { Remove-Item $to -Recurse -Force }
foreach ($folder in "bin", "node\bin", "ffmpeg", "licences") { New-Item (Join-Path $to $folder) -ItemType Directory | Out-Null }

Run uv python install 3.12
$python = Split-Path (Run uv python find --managed-python 3.12)
Copy-Item (Get-Item $python).FullName "$to\python" -Recurse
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
Get-ChildItem "$to\python" -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
Run "$to\python\python.exe" -m compileall -q --invalidation-mode unchecked-hash -s $to "$to\python\Lib"

Copy-Item (Get-Command node.exe).Source "$to\node\bin\node.exe"
Copy-Item "$root\toolchain\ffmpeg\ffmpeg.exe", "$root\toolchain\ffmpeg\ffprobe.exe" "$to\ffmpeg"
Copy-Item "$root\toolchain\engine" "$to\engine" -Recurse
Copy-Item "$root\skills\narro" "$to\skill" -Recurse
Copy-Item "$here\narro.cmd" "$to\bin"

Copy-Item "$here\licences\README-Windows.txt" "$to\licences\README.txt"
Copy-Item "$here\licences\GPL-3.0.txt", "$here\licences\Node.txt" "$to\licences"
Copy-Item "$root\LICENSE" "$to\licences\narro.txt"
Copy-Item "$to\python\LICENSE.txt" "$to\licences\Python.txt"
& "$to\ffmpeg\ffmpeg.exe" -version | Set-Content "$to\licences\ffmpeg-build.txt"

Push-Location $here
try {
    Run bun install
    Run bun make-icons.ts
    Run bunx tauri build
} finally {
    Pop-Location
}
Get-ChildItem "$here\src-tauri\target\release\bundle\nsis\*.exe" | Get-FileHash -Algorithm SHA256 | Format-List Path, Hash
