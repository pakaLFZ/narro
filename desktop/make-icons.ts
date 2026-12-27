// Renders icon.svg straight to every size the app needs: the macOS .icns through iconutil, which only a Mac has, the .ico of Windows, and the PNGs Tauri lists.
import sharp from "sharp";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const here = import.meta.dir;
const icons = `${here}/src-tauri/icons`;
const iconset = `${here}/src-tauri/target/icon.iconset`;
const source = readFileSync(`${here}/icon.svg`, "utf8");
const PLACE = "translate(232 232) scale(23.3333)";
const LINE = 'stroke-width="1.35"';
if (!source.includes(PLACE) || !source.includes(LINE)) throw new Error("icon.svg is not drawn on the family's 24 grid");

/** The drawing for one size, by the rule paperbank, canvae and folio share: larger with a line of at least 0.95 px up to 24 px, at least 1 px above. */
function drawn(size: number): string {
  const small = size <= 24;
  const scale = small ? 30 : 23.3333;
  const line = Math.max(1.35, ((small ? 0.95 : 1) * 1024) / size / scale);
  const at = 512 - 12 * scale;
  return source.replace(PLACE, `translate(${at} ${at}) scale(${scale})`).replace(LINE, `stroke-width="${line.toFixed(3)}"`);
}
const picture = (size: number) => sharp(Buffer.from(drawn(size)), { density: (72 * size * 4) / 1024 }).resize(size, size).png();
const render = (size: number, file: string) => picture(size).toFile(file);

/** One PNG for each size behind the index of an .ico, where 256 is written as 0. */
function ico(sizes: number[], pictures: Buffer[]): Buffer {
  const index = Buffer.alloc(6 + 16 * sizes.length);
  index.writeUInt16LE(1, 2);
  index.writeUInt16LE(sizes.length, 4);
  let place = index.length;
  sizes.forEach((size, number) => {
    const at = 6 + 16 * number;
    index.writeUInt8(size % 256, at);
    index.writeUInt8(size % 256, at + 1);
    index.writeUInt16LE(1, at + 4);
    index.writeUInt16LE(32, at + 6);
    index.writeUInt32LE(pictures[number].length, at + 8);
    index.writeUInt32LE(place, at + 12);
    place += pictures[number].length;
  });
  return Buffer.concat([index, ...pictures]);
}

if (process.platform === "darwin") {
  rmSync(iconset, { recursive: true, force: true });
  mkdirSync(iconset, { recursive: true });
  for (const base of [16, 32, 128, 256, 512]) {
    await render(base, `${iconset}/icon_${base}x${base}.png`);
    await render(base * 2, `${iconset}/icon_${base}x${base}@2x.png`);
  }
  execFileSync("iconutil", ["-c", "icns", iconset, "-o", `${icons}/icon.icns`]);
}
const ICO_SIZES = [16, 24, 32, 48, 64, 256];
const pictures: Buffer[] = [];
for (const size of ICO_SIZES) pictures.push(await picture(size).toBuffer());
writeFileSync(`${icons}/icon.ico`, ico(ICO_SIZES, pictures));
await render(1024, `${icons}/icon.png`);
await render(32, `${icons}/32x32.png`);
await render(128, `${icons}/128x128.png`);
await render(256, `${icons}/128x128@2x.png`);
