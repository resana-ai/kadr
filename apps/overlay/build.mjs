import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const root = dirname(fileURLToPath(import.meta.url));
const out = resolve(root, process.env.OVERLAY_OUT ?? "dist");
const pkg = JSON.parse(await readFile(resolve(root, "package.json"), "utf8"));

const common = {
  bundle: true,
  minify: process.env.OVERLAY_MINIFY !== "false",
  sourcemap: false,
  target: ["chrome120", "firefox128"],
  loader: { ".css": "text" },
  legalComments: "none",
  logLevel: "warning",
};

await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });
await build({ ...common, entryPoints: [resolve(root, "src/background/index.ts")], outfile: resolve(out, "background.js"), format: "esm" });
await build({ ...common, entryPoints: [resolve(root, "src/content/index.ts")], outfile: resolve(out, "content.js"), format: "iife" });
await build({ ...common, entryPoints: [resolve(root, "src/pages/options.ts")], outfile: resolve(out, "options.js"), format: "iife" });
await build({ ...common, entryPoints: [resolve(root, "src/pages/popup.ts")], outfile: resolve(out, "popup.js"), format: "iife" });
for (const file of ["options.html", "popup.html", "pages.css"]) await cp(resolve(root, "src/pages", file), resolve(out, file));
await cp(resolve(root, "static/icons"), resolve(out, "icons"), { recursive: true });

const icons = { 16: "icons/16.png", 32: "icons/32.png", 48: "icons/48.png", 128: "icons/128.png" };
const manifest = {
  manifest_version: 3,
  name: "Resana browser companion",
  short_name: "Resana",
  version: pkg.version,
  description: "Posts jobs, imports applicants and captures profiles for Resana on sites that have no API.",
  minimum_chrome_version: "120",
  icons,
  action: { default_title: "Resana", default_popup: "popup.html", default_icon: icons },
  background: { service_worker: "background.js", type: "module" },
  options_ui: { page: "options.html", open_in_tab: true },
  permissions: ["storage", "alarms"],
  host_permissions: ["<all_urls>"],
  content_scripts: [{ matches: ["http://*/*", "https://*/*"], js: ["content.js"], run_at: "document_idle" }],
};
await writeFile(resolve(out, "manifest.json"), `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`built ${pkg.name}@${pkg.version} → ${out}`);
