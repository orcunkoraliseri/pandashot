import { measurePage, loadLatePictures, collectWords, hideBottomBars, hideAround, largestArea } from "./page.js";

const HOST = "org.pandashot.desktop";
const MAX_HEIGHT = 40000; // CSS pixels: endless pages must stop somewhere.
const EXTRA_DETAIL = 2; // Twice the dots of the screen, so that text stays sharp when zoomed in.
const MAX_DOTS = 130e6; // Longer pages get fewer dots, to save memory.
const STRIP = 2000;
const MAX_SHEET_PT = 14390; // PDF pages cannot be taller than 14400 points.
const PART = 40e6; // Characters per message (a multiple of 4); Chrome allows 64 MB.
const busy = new Set();
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg === "save-page" && sender.tab) savePage(sender.tab.id);
});
chrome.action.onClicked.addListener((tab) => savePage(tab.id));

// Tabs that were already open get the shortcut too.
chrome.runtime.onInstalled.addListener(async () => {
  for (const tab of await chrome.tabs.query({ url: ["http://*/*", "https://*/*"] })) {
    if (tab.url?.startsWith("https://docs.google.com/")) continue;
    chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, files: ["shortcut.js"] })
      .catch(() => {});
  }
});

function show(tabId, text, color, title) {
  chrome.action.setBadgeBackgroundColor({ tabId, color }).catch(() => {});
  chrome.action.setBadgeText({ tabId, text }).catch(() => {});
  chrome.action.setTitle({ tabId, title }).catch(() => {});
}

async function savePage(tabId) {
  if (busy.has(tabId)) return;
  busy.add(tabId);
  show(tabId, "...", "#777777", "PandaShot is saving the page");
  try {
    const { path, warnings } = await capture(tabId);
    const note = warnings.length ? ` ${warnings.join(" ")}` : "";
    show(tabId, warnings.length ? "!" : "OK", warnings.length ? "#c77700" : "#2e8b57", `Saved ${path}.${note}`);
  } catch (err) {
    console.error("PandaShot:", err);
    show(tabId, "!", "#c0392b", `PandaShot could not save this page: ${err.message}`);
    // Cmd+P must never do nothing: open the normal print window instead.
    chrome.scripting.executeScript({ target: { tabId }, func: () => setTimeout(() => print(), 0) })
      .catch(() => {});
  } finally {
    busy.delete(tabId);
  }
}

/** Connection to the PandaShot app. Each message gets one answer. */
function openApp() {
  const port = chrome.runtime.connectNative(HOST);
  let waiting = null;
  let closed = null;
  port.onMessage.addListener((m) => {
    if (m.error) waiting?.reject(new Error(m.error));
    else waiting?.resolve(m);
  });
  port.onDisconnect.addListener(() => {
    closed = new Error(chrome.runtime.lastError?.message || "PandaShot closed the connection.");
    waiting?.reject(closed);
  });
  return {
    send: (m) => new Promise((resolve, reject) => {
      if (closed) return reject(closed);
      waiting = { resolve, reject };
      port.postMessage(m);
    }),
    close: () => port.disconnect(),
  };
}

async function capture(tabId) {
  const target = { tabId };
  const cdp = (method, params = {}) => chrome.debugger.sendCommand(target, method, params);
  const run = async (func, ...args) =>
    (await chrome.scripting.executeScript({ target, func, args }))[0].result;

  const before = await run(measurePage); // Fails here on pages Chrome protects.
  const app = openApp();
  let attached = false;
  try {
    await app.send({ type: "hello" });
    await chrome.debugger.attach(target, "1.3");
    attached = true;
    await wait(300); // Chrome's "debugging" bar moves the page a little.
    const warnings = [];

    await run(loadLatePictures, MAX_HEIGHT);
    let page = await run(measurePage);
    if (page.docHeight > page.viewHeight) await run(hideBottomBars, true);
    if (page.inner) page = await openInnerArea(cdp, run, page, warnings);

    let clip = { x: 0, y: 0, width: page.width, height: page.docHeight };
    // In Gmail only the message area is the document; the menus around it are not.
    if (page.host === "mail.google.com" && page.area) {
      clip = page.area;
      await run(hideAround, true);
    }
    if (clip.height > MAX_HEIGHT) {
      clip.height = MAX_HEIGHT;
      warnings.push("The page is very long, so its end is missing.");
    }

    const { words, missedFrames } = await run(collectWords);
    if (missedFrames) warnings.push("Text inside embedded frames is not searchable.");
    await app.send({ type: "start", title: page.title, width: clip.width });
    const inClip = words
      .map(([t, x, y, w, h, line]) => [t, x - clip.x, y - clip.y, w, h, line])
      .filter(([, x, y, w, h]) => x >= -1 && y >= -1 && x + w <= clip.width + 1 && y + h <= clip.height + 1);
    const text = await saveWithRealText(cdp, app, page, clip, inClip);
    if (text) return { path: text, warnings };

    const screenDots = clip.width * clip.height * (await run(() => devicePixelRatio)) ** 2;
    const scale = Math.min(EXTRA_DETAIL, Math.sqrt(MAX_DOTS / screenDots));
    await sendPicture(cdp, app, "strip", clip, scale);
    const { path } = await app.send({ type: "finish", words: inClip });
    return { path, warnings };
  } finally {
    if (attached) {
      await cdp("Emulation.clearDeviceMetricsOverride").catch(() => {});
      await chrome.debugger.detach(target).catch(() => {});
    }
    run(hideAround, false).catch(() => {});
    run(hideBottomBars, false).catch(() => {});
    run((x, y) => scrollTo({ left: x, top: y, behavior: "instant" }), before.scrollX, before.scrollY)
      .catch(() => {});
    app.close();
  }
}

async function sendPicture(cdp, app, type, clip, scale) {
  for (let y = 0; y < clip.height; y += STRIP) {
    const { data } = await cdp("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: true,
      clip: { ...clip, y: clip.y + y, height: Math.min(STRIP, clip.height - y), scale },
    });
    await app.send({ type, data });
  }
}

/**
 * Lets Chrome write the page as one big sheet with real text, which is sharp at any zoom. The app
 * compares it with the screen and refuses it if anything moved; then a picture is saved instead.
 */
async function saveWithRealText(cdp, app, page, clip, words) {
  try {
    await sendPicture(cdp, app, "view", clip, 0.25);
    await cdp("Emulation.setEmulatedMedia", { media: "screen" });
    // Some pages come out a little taller than on screen and need extra room at the end.
    for (const extra of [2, 300]) {
      const sheet = page.docHeight + extra;
      const wanted = Math.min(1, MAX_SHEET_PT / (sheet * 0.75));
      const widthPt = Math.floor(page.width * 0.75 * wanted); // Chrome rounds to whole points.
      const scale = widthPt / (page.width * 0.75);
      const pt = 0.75 * scale;
      const toPoints = ([t, x, y, w, h]) => [t, x * pt, y * pt, w * pt, h * pt];
      const { data } = await cdp("Page.printToPDF", {
        printBackground: true, scale,
        paperWidth: widthPt / 72, paperHeight: (sheet * pt) / 72,
        marginTop: 0, marginBottom: 0, marginLeft: 0, marginRight: 0,
      });
      for (let i = 0; i < data.length; i += PART) {
        await app.send({ type: "text-part", data: data.slice(i, i + PART) });
      }
      const top = (sheet - clip.y) * pt;
      const long = words.filter(([w]) => w.length >= 4); // "the" is found everywhere.
      const sample = long.filter((_, i) => i % Math.ceil(long.length / 300) === 0);
      const answer = await app.send({
        type: "text-pdf",
        crop: [clip.x * pt, top - clip.height * pt, (clip.x + clip.width) * pt, top],
        words: sample.map(toPoints),
        text: words.map(toPoints),
      });
      if (answer.path) return answer.path;
      console.log("PandaShot saves a picture:", answer.refused);
    }
  } catch (err) {
    console.warn("PandaShot saves a picture:", err);
  } finally {
    await cdp("Emulation.setEmulatedMedia", { media: "" }).catch(() => {});
  }
  return null;
}

/** Makes the window taller, out of sight, until the inner scrolling area shows everything. */
async function openInnerArea(cdp, run, page, warnings) {
  let height = page.viewHeight;
  let area = null;
  for (let i = 0; i < 6 && page.inner && height < MAX_HEIGHT; i++) {
    const { overflow } = page.inner;
    const taller = Math.min(MAX_HEIGHT, Math.ceil(height + overflow));
    await cdp("Emulation.setDeviceMetricsOverride",
      { width: 0, height: taller, deviceScaleFactor: 0, mobile: false });
    await wait(700);
    const next = await run(measurePage);
    const left = next.inner?.overflow ?? 0;
    height = taller;
    page = next;
    if (left >= overflow) break; // This area has a fixed size.
  }
  if (page.inner) warnings.push("Part of a scrolling area is missing.");
  area = await run(largestArea);
  return { ...page, area };
}
