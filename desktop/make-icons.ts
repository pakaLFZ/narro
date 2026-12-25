// Renders icon.svg straight to every size the app needs: the macOS .icns through iconutil, and the PNGs Tauri lists.
import sharp from "sharp";
import { mkdirSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";

const here = import.meta.dir;
const icons = `${here}/src-tauri/icons`;
const iconset = `${here}/src-tauri/target/icon.iconset`;
const render = (size: number, file: string) => sharp(`${here}/icon.svg`, { density: (72 * size * 4) / 1024 }).resize(size, size).png().toFile(file);

rmSync(iconset, { recursive: true, force: true });
mkdirSync(iconset, { recursive: true });
for (const base of [16, 32, 128, 256, 512]) {
  await render(base, `${iconset}/icon_${base}x${base}.png`);
  await render(base * 2, `${iconset}/icon_${base}x${base}@2x.png`);
}
execFileSync("iconutil", ["-c", "icns", iconset, "-o", `${icons}/icon.icns`]);
await render(1024, `${icons}/icon.png`);
await render(32, `${icons}/32x32.png`);
await render(128, `${icons}/128x128.png`);
await render(256, `${icons}/128x128@2x.png`);
