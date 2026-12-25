import { readFileSync, writeFileSync } from "node:fs";

for (const file of process.argv.slice(2)) {
  const source = readFileSync(file, "utf8");
  const stripped = source
    .replace(/\/\*\*[\s\S]*?\*\/\n?/g, "")
    .split("\n")
    .filter((line) => !/^\s*\/\//.test(line))
    .join("\n")
    .replace(/\n{3,}/g, "\n\n");
  writeFileSync(file, stripped);
}
