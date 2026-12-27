(() => {
  const invoke = window.__TAURI__?.core?.invoke;
  if (!invoke) return;

  const unsavedBanner = document.getElementById("unsaved-banner");
  const unsavedText = document.getElementById("unsaved-text");
  const statusBanner = document.getElementById("status-banner");
  const folderInput = document.getElementById("folder-input");
  const shortcutInput = document.getElementById("shortcut-input");
  const showBtnCheckbox = document.getElementById("show-button-checkbox");

  function setStatus(text, isWarning = false) {
    if (!text) {
      statusBanner.classList.add("hidden");
      return;
    }
    statusBanner.textContent = text;
    statusBanner.classList.toggle("warning", isWarning);
    statusBanner.classList.remove("hidden");
  }

  function render(state) {
    folderInput.value = state.settings.output_folder;
    shortcutInput.value = state.settings.shortcut;
    showBtnCheckbox.checked = Boolean(state.settings.show_shot_button);

    if (state.unsaved_banner_visible && state.unsaved_pdfs.length > 0) {
      unsavedText.textContent =
        `${state.unsaved_pdfs.length} PDF(s) are stored in unsaved/. ` +
        `Dismissing this message will never delete them.`;
      unsavedBanner.classList.remove("hidden");
    } else {
      unsavedBanner.classList.add("hidden");
    }

    const msg = state.shortcut_conflict || state.settings_warning || state.last_message;
    const isWarn = Boolean(state.shortcut_conflict || state.settings_warning);
    setStatus(msg || "", isWarn);
  }

  async function refresh() {
    const state = await invoke("get_app_state");
    render(state);
  }

  document.getElementById("save-folder-btn").addEventListener("click", async () => {
    try {
      render(await invoke("set_output_folder", { path: folderInput.value }));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  document.getElementById("choose-folder-btn").addEventListener("click", async () => {
    try {
      render(await invoke("choose_output_folder"));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  document.getElementById("save-shortcut-btn").addEventListener("click", async () => {
    try {
      render(await invoke("set_shortcut", { shortcut: shortcutInput.value }));
    } catch (err) {
      setStatus(String(err), true);
      await refresh();
    }
  });

  showBtnCheckbox.addEventListener("change", async () => {
    try {
      render(await invoke("set_show_shot_button", { show: showBtnCheckbox.checked }));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  document.getElementById("choose-recovery-btn").addEventListener("click", async () => {
    try {
      const updated = await invoke("choose_output_folder");
      const target = updated.settings.output_folder;
      await invoke("move_unsaved_to_folder", { folder: target });
      await refresh();
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  document.getElementById("dismiss-unsaved-btn").addEventListener("click", async () => {
    render(await invoke("dismiss_unsaved_banner"));
  });

  refresh();
})();
