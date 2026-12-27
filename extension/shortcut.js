// Cmd+P (Ctrl+P elsewhere) saves the whole page with PandaShot instead of printing it.
(() => {
  if (globalThis.pandaShotReady) return;
  globalThis.pandaShotReady = true;
  const mac = navigator.platform.startsWith("Mac");
  window.addEventListener("keydown", (e) => {
    const cmd = mac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
    if (!e.isTrusted || !cmd || e.shiftKey || e.altKey || e.key.toLowerCase() !== "p") return;
    if (!chrome.runtime?.id) return; // The extension was removed or reloaded: print normally.
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) chrome.runtime.sendMessage("save-page");
  }, true);
})();
