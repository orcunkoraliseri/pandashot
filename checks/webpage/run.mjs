// Presses Cmd+P in a separate, empty Chrome with the PandaShot extension.
// Usage: node run.mjs <pandashot binary> <work folder> [--headed] <url or test page>...
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import http from "node:http";
const args = process.argv.slice(2).filter((a) => a !== "--headed");
const headed = process.argv.includes("--headed");
const [bin, work, ...pages] = args;
const ext = path.resolve(import.meta.dirname, "../../extension");
const profile = path.join(work, "profile"), cfg = path.join(work, "cfg"), out = path.join(work, "out");
for (const d of [profile, cfg, out]) { fs.rmSync(d, { recursive: true, force: true }); fs.mkdirSync(d, { recursive: true }); }
fs.writeFileSync(path.join(cfg, "settings.json"), JSON.stringify({ output_folder: out }));
const id = fs.readFileSync(path.join(import.meta.dirname, "../../src-tauri/src/page_host.rs"), "utf8").match(/EXTENSION_ID: &str = "(\w+)"/)[1];
fs.mkdirSync(path.join(profile, "NativeMessagingHosts"));
fs.writeFileSync(path.join(profile, "NativeMessagingHosts/org.pandashot.desktop.json"), JSON.stringify({
  name: "org.pandashot.desktop", description: "test", path: path.resolve(bin), type: "stdio", allowed_origins: [`chrome-extension://${id}/`] }));
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  `--user-data-dir=${profile}`, "--remote-debugging-pipe", "--enable-unsafe-extension-debugging", "--no-first-run",
  "--no-default-browser-check", "--use-mock-keychain", "--window-size=1200,800", ...(headed ? [] : ["--headless=new", "--force-device-scale-factor=2"]), "about:blank"],
  { stdio: ["ignore", "ignore", "ignore", "pipe", "pipe"], env: { ...process.env, PANDASHOT_PAGE_CONFIG_DIR: cfg } });
let n = 0, buf = ""; const wait = new Map();
chrome.stdio[4].setEncoding("utf8").on("data", (d) => { buf += d; let i; while ((i = buf.indexOf("\0")) >= 0) {
  const m = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1); if (process.env.DEBUG && /exception|consoleAPI|attachedToTarget/i.test(m.method||"")) console.log(m.method, JSON.stringify(m.params).slice(0,600)); const w = wait.get(m.id); if (w) { wait.delete(m.id); m.error ? w[1](new Error(JSON.stringify(m.error))) : w[0](m.result); } } });
const cdp = (method, params = {}, sessionId) => new Promise((a, b) => { setTimeout(() => b(new Error(`${method} did not answer`)), 15000).unref(); wait.set(++n, [a, b]); chrome.stdio[3].write(JSON.stringify({ id: n, method, params, sessionId }) + "\0"); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let failed = 0;
// Chrome keeps extensions away from file:// pages, so the test pages come from a local server.
const server = http.createServer((q, r) => { if (q.url === "/favicon.ico") return r.writeHead(404).end(); r.setHeader("content-type", "text/html"); r.end(fs.readFileSync(path.join(import.meta.dirname, path.basename(q.url)))); });
await new Promise((r) => server.listen(0, "127.0.0.1", r));
try {
  const loaded = await cdp("Extensions.loadUnpacked", { path: ext });
  if (loaded.id !== id) throw new Error(`extension id ${loaded.id}, app expects ${id}`);
  await sleep(800);
  if (process.env.DEBUG) for (const t of (await cdp("Target.getTargets")).targetInfos) {
    console.log(t.type, t.url);
    if (t.type === "service_worker") { const s = await cdp("Target.attachToTarget", { targetId: t.targetId, flatten: true }); await cdp("Runtime.enable", {}, s.sessionId); }
  }
  for (const p of pages) {
    const url = /^https?:/.test(p) ? p : `http://127.0.0.1:${server.address().port}/${p}`;
    const { targetId } = await cdp("Target.createTarget", { url });
    const { sessionId } = await cdp("Target.attachToTarget", { targetId, flatten: true });
    if (process.env.DEBUG) await cdp('Runtime.enable', {}, sessionId);
    await sleep(/^https?:/.test(p) ? 5000 : 1000);
    const ev = async (e) => (await cdp("Runtime.evaluate", { expression: e, returnByValue: true }, sessionId)).result.value;
    await cdp("Emulation.setFocusEmulationEnabled", { enabled: true }, sessionId);
    await ev("window.print=()=>{window.printed=1};scrollTo(0,150)");
    const old = new Set(fs.readdirSync(out)), t0 = Date.now();
    const key = { modifiers: 4, key: "p", code: "KeyP", windowsVirtualKeyCode: 80 };
    await cdp("Input.dispatchKeyEvent", { type: "rawKeyDown", ...key }, sessionId);
    await cdp("Input.dispatchKeyEvent", { type: "keyUp", ...key }, sessionId);
    let file; while (!file && Date.now() - t0 < (process.env.DEBUG ? 25000 : 25000)) { await sleep(200); file = fs.readdirSync(out).find((f) => f.endsWith(".pdf") && !old.has(f)); }
    const ms = Date.now() - t0; await sleep(800);
    const sw = (await cdp("Target.getTargets")).targetInfos.find((t) => t.type === "service_worker" && t.url.includes(id));
    let note = "?"; if (sw) { const s = await cdp("Target.attachToTarget", { targetId: sw.targetId, flatten: true });
      note = (await cdp("Runtime.evaluate", { awaitPromise: true, returnByValue: true, expression: "chrome.tabs.query({}).then(async t=>{const o=[];for(const x of t){const s=await chrome.action.getTitle({tabId:x.id});if(!s.startsWith('Save the'))o.push(s)}return o.at(-1)})" }, s.sessionId)).result.value; }
    console.log(JSON.stringify({ page: p, file, ms, view: await ev("[innerWidth,innerHeight,scrollY,devicePixelRatio].join()"), note }));
    if (!file) failed++;
    await cdp("Target.closeTarget", { targetId });
  }
} catch (e) { console.log("ERROR", e.message); failed++; }
chrome.kill(); process.exit(failed ? 1 : 0);
