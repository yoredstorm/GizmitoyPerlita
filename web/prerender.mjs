import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const root = dirname(fileURLToPath(import.meta.url));
const vite = await createServer({
  root,
  server: { middlewareMode: true },
  appType: "custom",
});
const { render } = await vite.ssrLoadModule("/src/entry-server.jsx");
const markup = render();
const template = readFileSync(join(root, "dist", "index.html"), "utf8");
const html = template.replace('<div id="root"></div>', `<div id="root">${markup}</div>`);
writeFileSync(join(root, "dist", "index.html"), html);
await vite.close();
