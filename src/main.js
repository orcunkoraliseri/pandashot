(() => {
  const invoke = window.__TAURI__?.core?.invoke;
  if (!invoke) return;

  const isWindows = navigator.userAgent.includes("Windows");

  const STRINGS = {
    en: {
      title: "PandaShot Settings",
      unsavedHeading: "Unsaved PDFs waiting",
      unsavedText: (n) =>
        `${n} PDF(s) are stored in unsaved/. Dismissing this message will never delete them.`,
      chooseRecovery: "Choose Folder...",
      dismiss: "Dismiss",
      languageLabel: "Language",
      folderLabel: "Save Folder",
      chooseFolder: "Choose...",
      saveFolder: "Save",
      shortcutLabel: "Global Shortcut",
      applyShortcut: "Apply",
      shortcutHint: isWindows
        ? "Note: some Windows system shortcuts are reserved by the OS and cannot be detected automatically."
        : "Note: some macOS system shortcuts are reserved by the OS and cannot be detected automatically.",
      showButton: "Show floating Shot Button",
    },
    tr: {
      title: "PandaShot Ayarları",
      unsavedHeading: "Kaydedilmemiş PDF'ler bekliyor",
      unsavedText: (n) =>
        `${n} PDF, unsaved/ klasöründe saklanıyor. Bu mesajı kapatmak dosyaları silmez.`,
      chooseRecovery: "Klasör Seç...",
      dismiss: "Kapat",
      languageLabel: "Dil",
      folderLabel: "Kayıt Klasörü",
      chooseFolder: "Seç...",
      saveFolder: "Kaydet",
      shortcutLabel: "Genel Kısayol",
      applyShortcut: "Uygula",
      shortcutHint: isWindows
        ? "Not: Bazı Windows sistem kısayolları işletim sistemi tarafından ayrılmıştır ve otomatik algılanamaz."
        : "Not: Bazı macOS sistem kısayolları işletim sistemi tarafından ayrılmıştır ve otomatik algılanamaz.",
      showButton: "Yüzen Çekim Düğmesini göster",
    },
    fr: {
      title: "Paramètres PandaShot",
      unsavedHeading: "PDF non enregistrés en attente",
      unsavedText: (n) =>
        `${n} PDF sont conservés dans unsaved/. Fermer ce message ne les supprime jamais.`,
      chooseRecovery: "Choisir un dossier...",
      dismiss: "Fermer",
      languageLabel: "Langue",
      folderLabel: "Dossier d’enregistrement",
      chooseFolder: "Choisir...",
      saveFolder: "Enregistrer",
      shortcutLabel: "Raccourci global",
      applyShortcut: "Appliquer",
      shortcutHint: isWindows
        ? "Remarque : certains raccourcis système Windows sont réservés et ne peuvent pas être détectés automatiquement."
        : "Remarque : certains raccourcis système macOS sont réservés et ne peuvent pas être détectés automatiquement.",
      showButton: "Afficher le bouton de capture flottant",
    },
  };

  const pageHeading = document.getElementById("page-heading");
  const unsavedBanner = document.getElementById("unsaved-banner");
  const unsavedHeading = document.getElementById("unsaved-heading");
  const unsavedText = document.getElementById("unsaved-text");
  const chooseRecoveryBtn = document.getElementById("choose-recovery-btn");
  const dismissUnsavedBtn = document.getElementById("dismiss-unsaved-btn");
  const statusBanner = document.getElementById("status-banner");
  const languageLabel = document.getElementById("language-label");
  const languageSelect = document.getElementById("language-select");
  const folderLabel = document.getElementById("folder-label");
  const folderInput = document.getElementById("folder-input");
  const chooseFolderBtn = document.getElementById("choose-folder-btn");
  const saveFolderBtn = document.getElementById("save-folder-btn");
  const shortcutLabel = document.getElementById("shortcut-label");
  const shortcutInput = document.getElementById("shortcut-input");
  const saveShortcutBtn = document.getElementById("save-shortcut-btn");
  const shortcutHint = document.getElementById("shortcut-hint");
  const showBtnCheckbox = document.getElementById("show-button-checkbox");
  const showBtnLabel = document.getElementById("show-button-label");

  if (isWindows) {
    shortcutInput.placeholder = "Ctrl+Alt+7";
  }

  function getStrings(code) {
    return STRINGS[code] || STRINGS.en;
  }

  function applyLocale(code) {
    const t = getStrings(code);
    document.documentElement.lang = code in STRINGS ? code : "en";
    document.title = t.title;
    pageHeading.textContent = t.title;
    unsavedHeading.textContent = t.unsavedHeading;
    chooseRecoveryBtn.textContent = t.chooseRecovery;
    dismissUnsavedBtn.textContent = t.dismiss;
    languageLabel.textContent = t.languageLabel;
    folderLabel.textContent = t.folderLabel;
    chooseFolderBtn.textContent = t.chooseFolder;
    saveFolderBtn.textContent = t.saveFolder;
    shortcutLabel.textContent = t.shortcutLabel;
    saveShortcutBtn.textContent = t.applyShortcut;
    shortcutHint.textContent = t.shortcutHint;
    showBtnLabel.textContent = t.showButton;
  }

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
    const lang = state.settings.language || "en";
    applyLocale(lang);
    languageSelect.value = lang in STRINGS ? lang : "en";
    folderInput.value = state.settings.output_folder;
    shortcutInput.value = state.settings.shortcut;
    showBtnCheckbox.checked = Boolean(state.settings.show_shot_button);

    if (state.unsaved_banner_visible && state.unsaved_pdfs.length > 0) {
      unsavedText.textContent = getStrings(lang).unsavedText(state.unsaved_pdfs.length);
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

  languageSelect.addEventListener("change", async () => {
    try {
      render(await invoke("set_language", { language: languageSelect.value }));
    } catch (err) {
      setStatus(String(err), true);
      await refresh();
    }
  });

  saveFolderBtn.addEventListener("click", async () => {
    try {
      render(await invoke("set_output_folder", { path: folderInput.value }));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  chooseFolderBtn.addEventListener("click", async () => {
    try {
      render(await invoke("choose_output_folder"));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  saveShortcutBtn.addEventListener("click", async () => {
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

  chooseRecoveryBtn.addEventListener("click", async () => {
    try {
      render(await invoke("recover_unsaved"));
    } catch (err) {
      setStatus(String(err), true);
    }
  });

  dismissUnsavedBtn.addEventListener("click", async () => {
    render(await invoke("dismiss_unsaved_banner"));
  });

  refresh();
})();
