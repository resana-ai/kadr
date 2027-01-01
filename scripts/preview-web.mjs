import { setDefaultResultOrder } from "node:dns";
import { cpSync, existsSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const project = join(import.meta.dirname, "../apps/web");
const bundle = join(project, ".next/standalone/apps/web");
const entry = join(bundle, "server.js");

if (!existsSync(entry)) {
  throw new Error("Run pnpm --dir apps/web run build before starting the web preview.");
}

for (const folder of ["public", ".next/static"]) {
  cpSync(join(project, folder), join(bundle, folder), { recursive: true });
}

process.env.HOSTNAME = "localhost";
setDefaultResultOrder("ipv4first");
await import(pathToFileURL(entry).href);
