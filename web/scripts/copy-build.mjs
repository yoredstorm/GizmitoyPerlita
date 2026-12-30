import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const dist = join(root, "web", "dist");
const target = join(root, "app", "static");
mkdirSync(target, { recursive: true });

for (const name of ["index.html", "styles.css", "workspace.css", "ui", "assets"]) {
  const path = join(target, name);
  if (existsSync(path)) rmSync(path, { recursive: true, force: true });
}

function copyDir(from, to) {
  mkdirSync(to, { recursive: true });
  for (const name of readdirSync(from)) {
    const src = join(from, name);
    const dest = join(to, name);
    if (statSync(src).isDirectory()) copyDir(src, dest);
    else copyFileSync(src, dest);
  }
}

copyDir(dist, target);
