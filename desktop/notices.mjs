// Writes all notices of what the app carries into one file. Usage: node notices.mjs <folder of the parts> <file>
import { existsSync, globSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";

const [parts, file] = process.argv.slice(2);
const NOTICE = /^(licen[cs]e|copying|notice)|-notice\./i;
const all = (pattern) => globSync(pattern, { cwd: parts, withFileTypes: true }).filter((each) => each.isFile()).map((each) => join(each.parentPath, each.name)).sort();
const named = (path) => path.slice(join(parts, "/").length).replaceAll("\\", "/");
const texts = [join(parts, "licences", "README.txt"), ...all("licences/*").filter((path) => !path.endsWith("README.txt"))];
const carried = [...all("engine/node_modules/**/*"), ...all("python/{Lib,lib/python3.12}/site-packages/**/*")].filter((path) => NOTICE.test(path.split(/[\\/]/).at(-1)));

const without = [];
for (const path of [...all("engine/node_modules/*/package.json"), ...all("engine/node_modules/@*/*/package.json")]) {
  const { name, version, license, homepage, repository } = JSON.parse(readFileSync(path, "utf8"));
  const place = join(dirname(path), "/");
  if (!carried.some((text) => text.startsWith(place) && !text.slice(place.length).match(/[\\/]/))) without.push(`${name} ${version}: ${license}, ${homepage ?? repository?.url ?? repository ?? ""}`);
}
const said = [];
for (const path of new Set([...texts, ...carried])) if (existsSync(path)) said.push(`==== ${named(path)}\n${readFileSync(path, "utf8")}\n`);
if (without.length) said.splice(1, 0, `==== Packages of the engine that come without a text of their licence\n${without.join("\n")}\n`);
writeFileSync(file, said.join("\n"));
console.log(`${said.length} notices in ${file}`);
