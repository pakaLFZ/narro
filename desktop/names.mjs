// Stops a build when a file in it names the home folder or the folder it was built in. Usage: node names.mjs <folder>
import { globSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";

const folder = process.argv[2];
const wanted = [];
for (const place of [homedir().replace(/^[a-z]:/i, ""), dirname(import.meta.dirname).replace(/^[a-z]:/i, "")]) {
  for (const written of new Set([place, place.replaceAll("\\", "/"), place.replaceAll("\\", "\\\\")])) wanted.push(Buffer.from(written), Buffer.from(written, "utf16le"));
}
const found = [];
for (const each of globSync("**/*", { cwd: folder, withFileTypes: true })) {
  if (!each.isFile()) continue;
  const path = join(each.parentPath, each.name);
  const bytes = readFileSync(path);
  if (wanted.some((name) => bytes.includes(name))) found.push(path);
}
if (found.length) {
  console.error(`${found.length} files name a folder of this computer:\n${found.slice(0, 20).join("\n")}`);
  process.exit(1);
}
console.log("no file names a folder of this computer");
