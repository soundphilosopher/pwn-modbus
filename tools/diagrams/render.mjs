// Render every docs/assets/*.excalidraw into a light + dark SVG pair.
//
// Needs Node, puppeteer and a Chrome/Chromium. See README.md. Drives a headless browser
// and loads @excalidraw/utils from a CDN, so it may be blocked in restricted sandboxes —
// use the Excalidraw app export (README path A) if this cannot run here.
//
//   node tools/diagrams/render.mjs

import { readdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import puppeteer from "puppeteer";

const assets = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../docs/assets");
const UTILS_CDN = "https://unpkg.com/@excalidraw/utils@0.1.2/dist/excalidraw-utils.min.js";

async function exportSvg(page, scene, dark) {
  return page.evaluate(
    async (scene, dark) => {
      const lib = window.ExcalidrawUtils || window.ExcalidrawLib;
      const svg = await lib.exportToSvg({
        elements: scene.elements,
        appState: {
          exportBackground: true,
          exportWithDarkMode: dark,
          viewBackgroundColor: dark ? "#161718" : "#ffffff",
          exportPadding: 16,
        },
        files: scene.files || {},
      });
      return svg.outerHTML;
    },
    scene,
    dark,
  );
}

const browser = await puppeteer.launch({ headless: "new", args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setContent("<!doctype html><html><body></body></html>");
await page.addScriptTag({ url: UTILS_CDN });

for (const file of await readdir(assets)) {
  if (!file.endsWith(".excalidraw")) continue;
  const name = file.replace(/\.excalidraw$/, "");
  const scene = JSON.parse(await readFile(path.join(assets, file), "utf8"));
  for (const dark of [false, true]) {
    const svg = await exportSvg(page, scene, dark);
    const out = path.join(assets, `${name}.${dark ? "dark" : "light"}.svg`);
    await writeFile(out, svg);
    console.log("wrote", path.relative(path.resolve(assets, "../.."), out));
  }
}

await browser.close();
