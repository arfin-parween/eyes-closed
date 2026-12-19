#!/usr/bin/env node
// Render a page in headless Chrome or Edge and print the resulting HTML, with every stylesheet
// inlined, so listen.py can check pages that JavaScript builds (React, Vue, Svelte, ...).
//
//   node render.mjs http://localhost:3000/signup [--wait 2000] > rendered.html
//   python3 listen.py rendered.html --step ...
//
// Needs Node 22+ (built-in fetch and WebSocket) and Chrome, Chromium or Edge. Set CHROME=/path to choose.
import { spawn, execSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const args = process.argv.slice(2);
const waitAt = args.indexOf("--wait");
const wait = waitAt >= 0 ? Number(args.splice(waitAt, 2)[1]) : 1500;
let target = args[0];
if (!target) {
  console.error("usage: node render.mjs <url-or-file> [--wait ms] > rendered.html");
  process.exit(2);
}
if (!/^[a-z]+:\/\//i.test(target)) target = pathToFileURL(resolve(target)).href;

function findBrowser() {
  if (process.env.CHROME) return process.env.CHROME;
  const paths = [
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
  ];
  for (const p of paths) if (existsSync(p)) return p;
  for (const name of ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"]) {
    try { return execSync(`command -v ${name}`, { stdio: ["ignore", "pipe", "ignore"] }).toString().trim(); } catch {}
  }
  return null;
}

const browser = findBrowser();
if (!browser) {
  console.error("render.mjs: no Chrome, Chromium or Edge found. Set CHROME=/path/to/browser.");
  process.exit(2);
}
const port = 9300 + Math.floor(Math.random() * 600);
const profile = mkdtempSync(join(tmpdir(), "eyes-closed-"));
const proc = spawn(browser, ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const done = (code) => { try { proc.kill(); } catch {} ; setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} ; process.exit(code); }, 300); };

let page;
for (let i = 0; i < 75 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page"); } catch {}
  if (!page) await sleep(200);
}
if (!page) { console.error("render.mjs: the browser did not start"); done(2); }
else {
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let n = 0; const pending = new Map();
  const sheets = [];  // every stylesheet the page loads, read through DevTools (works for file:// and other origins)
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.method === "CSS.styleSheetAdded" && m.params.header.origin === "regular") sheets.push(m.params.header);
    if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  const send = (method, params = {}) => new Promise((r) => { const id = ++n; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
  await send("Page.enable");
  await send("DOM.enable");
  await send("CSS.enable");
  await send("Page.navigate", { url: target });
  await sleep(wait);
  const css = [];
  for (const h of sheets) {
    const r = await send("CSS.getStyleSheetText", { styleSheetId: h.styleSheetId });
    if (r.result) css.push(r.result.text);
  }
  const expr = `(() => {
    const css = ${JSON.stringify(css)};
    const doc = document.documentElement.cloneNode(true);
    doc.querySelectorAll('link[rel~="stylesheet"], style').forEach((x) => x.remove());
    const st = document.createElement("style");
    st.textContent = css.join("\\n");
    (doc.querySelector("head") || doc).prepend(st);
    return "<!DOCTYPE html>\\n" + doc.outerHTML;
  })()`;
  const res = await send("Runtime.evaluate", { expression: expr, returnByValue: true });
  ws.close();
  if (res.result?.exceptionDetails) { console.error("render.mjs: " + JSON.stringify(res.result.exceptionDetails)); done(2); }
  else { process.stdout.write(res.result.result.value); done(0); }
}
