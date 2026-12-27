// Functions that run inside the page. Each one must be self-contained.

/** Measures the page and its largest inner scrolling area (Gmail and many web apps have one). */
export function measurePage() {
  const root = document.scrollingElement || document.documentElement;
  let inner = null;
  for (const el of document.querySelectorAll("*")) {
    const overflow = el.scrollHeight - el.clientHeight;
    if (overflow < 20 || el === root || el === document.body) continue;
    if (el.clientWidth < innerWidth * 0.4 || el.clientHeight < innerHeight * 0.4) continue;
    const style = getComputedStyle(el);
    if (!/auto|scroll|overlay/.test(style.overflowY) || style.visibility === "hidden") continue;
    const area = el.clientWidth * el.clientHeight;
    if (!inner || area > inner.area) {
      const r = el.getBoundingClientRect();
      inner = { area, overflow, x: r.x, y: r.y, width: el.clientWidth, height: el.clientHeight };
    }
  }
  return {
    title: document.title,
    host: location.hostname,
    width: root.clientWidth,
    viewHeight: innerHeight,
    docHeight: Math.max(root.scrollHeight, innerHeight),
    scrollX, scrollY, inner,
  };
}

/** Scrolls down once so that pictures which load late are there, then returns to the top. */
export async function loadLatePictures(maxHeight) {
  const root = document.scrollingElement || document.documentElement;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const end = Math.min(root.scrollHeight, maxHeight);
  for (let y = 0; y < end; y += innerHeight) {
    scrollTo({ top: y, behavior: "instant" });
    await wait(80);
  }
  scrollTo({ top: 0, left: 0, behavior: "instant" });
  const pending = [...document.images].filter((i) => !i.complete);
  const loaded = pending.map((i) => new Promise((r) => { i.onload = i.onerror = r; }));
  await Promise.race([Promise.all(loaded), wait(3000)]);
  await wait(200);
}

/** Lists every visible word with its place on the page, for the searchable text. */
export function collectWords() {
  const words = [];
  let line = 0;
  const visible = (el) => !el.checkVisibility ||
    el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const add = (text, r, dx, dy, box) => {
    const left = Math.max(r.left, box.left), right = Math.min(r.right, box.right);
    const top = Math.max(r.top, box.top), bottom = Math.min(r.bottom, box.bottom);
    if (right - left < 1 || bottom - top < 1) return;
    words.push([text, left + dx, top + dy, right - left, bottom - top, line]);
  };
  // Text cut off by a box on the page is not visible, so it must not be searchable either.
  const clipBox = (el, cache) => {
    if (!el) return { left: -1e9, top: -1e9, right: 1e9, bottom: 1e9 };
    if (cache.has(el)) return cache.get(el);
    let box = clipBox(el.parentElement || el.getRootNode().host, cache);
    const s = getComputedStyle(el);
    const body = el === el.ownerDocument.body || el === el.ownerDocument.documentElement;
    if (!body && s.display !== "inline" && (s.overflowX !== "visible" || s.overflowY !== "visible")) {
      const r = el.getBoundingClientRect();
      box = {
        left: Math.max(box.left, r.left), top: Math.max(box.top, r.top),
        right: Math.min(box.right, r.right), bottom: Math.min(box.bottom, r.bottom),
      };
    }
    cache.set(el, box);
    return box;
  };
  let missedFrames = 0;
  const walk = (root, dx, dy, cache) => {
    const doc = root.ownerDocument || root;
    const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    const range = doc.createRange();
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.nodeType === Node.ELEMENT_NODE) {
        if (n.shadowRoot) walk(n.shadowRoot, dx, dy, cache);
        if (n.localName === "iframe" && visible(n)) {
          const r = n.getBoundingClientRect();
          let inside = null;
          try { inside = n.contentDocument; } catch { /* another site */ }
          if (inside?.body) walk(inside.body, dx + r.left + n.clientLeft, dy + r.top + n.clientTop, new Map());
          else if (r.width > 50 && r.height > 50) missedFrames++;
        }
        const field = (n.localName === "input" && /^(text|email|tel|url|search|number)$/.test(n.type)) ||
          n.localName === "textarea";
        if (field && n.value.trim() && visible(n)) {
          line++;
          add(n.value.trim().replace(/\s+/g, " "), n.getBoundingClientRect(), dx, dy, clipBox(n, cache));
        }
        continue;
      }
      const el = n.parentElement || n.getRootNode().host;
      if (!el || !n.data.trim() || /^(script|style|noscript|textarea)$/.test(el.localName) || !visible(el)) continue;
      const box = clipBox(el, cache);
      line++;
      let lastTop = null;
      for (const m of n.data.matchAll(/\S+/g)) {
        range.setStart(n, m.index);
        range.setEnd(n, m.index + m[0].length);
        const r = range.getClientRects()[0];
        if (!r) continue;
        if (lastTop !== null && Math.abs(r.top - lastTop) > r.height / 2) line++;
        lastTop = r.top;
        add(m[0], r, dx, dy, box);
      }
    }
  };
  walk(document.documentElement, scrollX, scrollY, new Map());
  return { words, missedFrames };
}

/** Bars and chat bubbles fixed to the bottom would cover the middle of a long page. */
export function hideBottomBars(hide) {
  if (!hide) {
    for (const [el, old] of globalThis.pandaShotHidden || []) el.style.cssText = old;
    delete globalThis.pandaShotHidden;
    return;
  }
  globalThis.pandaShotHidden = [];
  for (const el of document.querySelectorAll("*")) {
    if (getComputedStyle(el).position !== "fixed") continue;
    const r = el.getBoundingClientRect();
    if (r.height && r.top > innerHeight * 0.5) {
      globalThis.pandaShotHidden.push([el, el.style.cssText]);
      el.style.setProperty("display", "none", "important");
    }
  }
}

/** The place of the main scrolling area on the page. */
export function largestArea() {
  let best = null;
  for (const el of document.querySelectorAll("*")) {
    if (!/auto|scroll|overlay/.test(getComputedStyle(el).overflowY)) continue;
    if (el === document.body || el === document.documentElement) continue;
    const r = el.getBoundingClientRect();
    const size = r.width * r.height;
    if (r.width >= innerWidth * 0.4 && r.height >= innerHeight * 0.4 && (!best || size > best.size)) {
      best = { size, x: r.x + scrollX, y: r.y + scrollY, width: el.clientWidth, height: el.clientHeight };
    }
  }
  return best && { x: best.x, y: best.y, width: best.width, height: best.height };
}

/** Hides everything around the main area, so that it is not left unseen inside the PDF. */
export function hideAround(hide) {
  if (!hide) {
    for (const [el, old] of globalThis.pandaShotAround || []) el.style.cssText = old;
    delete globalThis.pandaShotAround;
    return;
  }
  let main = null, best = 0;
  for (const el of document.querySelectorAll("*")) {
    if (!/auto|scroll|overlay/.test(getComputedStyle(el).overflowY)) continue;
    if (el === document.body || el === document.documentElement) continue;
    const r = el.getBoundingClientRect();
    if (r.width * r.height > best) { best = r.width * r.height; main = el; }
  }
  globalThis.pandaShotAround = [];
  for (let el = main; el && el !== document.body; el = el.parentElement) {
    for (const other of el.parentElement?.children || []) {
      if (other === el || !other.style) continue;
      globalThis.pandaShotAround.push([other, other.style.cssText]);
      other.style.setProperty("visibility", "hidden", "important");
      for (const inner of other.querySelectorAll("*")) {
        if (inner.style && getComputedStyle(inner).visibility === "visible") {
          globalThis.pandaShotAround.push([inner, inner.style.cssText]);
          inner.style.setProperty("visibility", "hidden", "important");
        }
      }
    }
  }
}
