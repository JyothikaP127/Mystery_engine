// Renders the PNG brand assets in public/ (app icons and the link-preview
// card) from public/favicon.svg, with the Playwright Chromium the e2e tests
// already install. Run from frontend/ after changing the mark:
//   node scripts/render-brand-assets.mjs
import { readFileSync, writeFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const pub = "public";
const favicon = readFileSync(`${pub}/favicon.svg`, "utf8");

const EMBLEM = `<svg viewBox="0 0 240 240" width="300" height="300" style="flex-shrink:0" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs><clipPath id="l"><circle cx="104" cy="104" r="74"/></clipPath>
  <radialGradient id="g"><stop offset="0" stop-color="#d9b45a" stop-opacity="0.18"/><stop offset="1" stop-color="#d9b45a" stop-opacity="0"/></radialGradient></defs>
  <circle cx="104" cy="104" r="104" fill="url(#g)"/>
  <g clip-path="url(#l)" stroke="#ede7da" stroke-opacity="0.25" stroke-width="3" stroke-linecap="round">
    <path d="M24 48h96M144 48v48M48 72h48v24M120 72h48M72 96v48h24M24 120h24M120 96v24h48M48 144v24h48M120 144h24v48M168 120v48M72 192h24"/></g>
  <g clip-path="url(#l)" stroke="#d9b45a" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="2 7">
    <path d="M30 60h102v24H60v24h24v24h48v24H108"/></g>
  <circle cx="108" cy="156" r="6" fill="#d9b45a"/>
  <circle cx="104" cy="104" r="74" stroke="#d9b45a" stroke-width="7"/>
  <circle cx="104" cy="104" r="84" stroke="#d9b45a" stroke-opacity="0.25" stroke-width="1"/>
  <path d="M160 160l50 50" stroke="#d9b45a" stroke-width="16" stroke-linecap="round"/></svg>`;

const OG = `<!doctype html><html><head><style>
  html,body{margin:0;width:1200px;height:630px;background:#0b1020;}
  body{display:flex;align-items:center;gap:72px;padding:0 96px;box-sizing:border-box;color:#ede7da;
    background-image:radial-gradient(ellipse 70% 60% at 25% 40%, rgba(217,180,90,0.10), transparent),
      linear-gradient(rgba(237,231,218,0.03) 1px, transparent 1px),linear-gradient(90deg, rgba(237,231,218,0.03) 1px, transparent 1px);
    background-size:100% 100%,40px 40px,40px 40px;}
  .k{font:600 18px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.28em;text-transform:uppercase;color:#d9b45a}
  h1{margin:22px 0 0;font:400 88px/1 "Palatino Linotype",Palatino,Georgia,serif;letter-spacing:.06em;text-transform:uppercase}
  h1 span{color:#d9b45a}
  p{margin:26px 0 0;font:italic 34px/1.3 "Palatino Linotype",Palatino,Georgia,serif;max-width:620px}
  .r{margin-top:30px;font:18px/1.5 "Segoe UI",Arial,sans-serif;color:#a9a59c}
</style></head><body>${EMBLEM}<div>
  <div class="k">Logic · Evidence · Invention</div>
  <h1>Enigma<span>Verse</span></h1>
  <p>Think deeper. Follow the clues. Solve the impossible.</p>
  <div class="r">Logic Puzzle Arena · Detective Cases · Mystery Lab</div>
</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage();
for (const [name, size] of [["apple-touch-icon.png", 180], ["icon-192.png", 192], ["icon-512.png", 512]]) {
  await page.setViewportSize({ width: size, height: size });
  // Square corners for app icons: the platform applies its own mask.
  const square = favicon.replace('rx="7"', 'rx="0"');
  await page.setContent(`<html><body style="margin:0">${square.replace("<svg ", `<svg width="${size}" height="${size}" `)}</body></html>`);
  writeFileSync(`${pub}/${name}`, await page.screenshot());
}
await page.setViewportSize({ width: 1200, height: 630 });
await page.setContent(OG);
writeFileSync(`${pub}/og-image.png`, await page.screenshot());
await browser.close();
console.log("Wrote public/apple-touch-icon.png, icon-192.png, icon-512.png and og-image.png");
