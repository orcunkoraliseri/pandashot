use std::fs;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

use crate::branding;

pub const DEFAULT_SHORTCUT: &str = "Cmd+Shift+7";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct AppSettings {
    pub output_folder: String,
    pub shortcut: String,
    pub show_shot_button: bool,
    pub shot_button_pos: Option<[f64; 2]>,
    pub last_mode: String,
    /// Folder last picked with Save As; the Save button moves PDFs there.
    pub last_save_folder: Option<String>,
    /// File type last picked in Save As: "pdf", "png", "jpeg" or "tiff".
    pub last_save_format: String,
}

impl Default for AppSettings {
    fn default() -> Self {
        Self {
            output_folder: default_output_folder().display().to_string(),
            shortcut: DEFAULT_SHORTCUT.to_string(),
            show_shot_button: true,
            shot_button_pos: None,
            last_mode: "screen".to_string(),
            last_save_folder: None,
            last_save_format: "pdf".to_string(),
        }
    }
}

pub fn home_dir() -> PathBuf {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."))
}

/// Turns a typed folder into a full path: `~` is the home folder, and anything that is
/// still not a full path is refused.
pub fn full_folder_path(typed: &str) -> Result<PathBuf, String> {
    let typed = typed.trim();
    let path = match typed.strip_prefix('~') {
        Some("") => home_dir(),
        Some(rest) if rest.starts_with('/') => home_dir().join(rest.trim_start_matches('/')),
        _ => PathBuf::from(typed),
    };
    if path.is_absolute() {
        Ok(path)
    } else {
        Err("Type a full folder path, such as ~/Documents/Shots.".to_string())
    }
}

pub fn default_output_folder() -> PathBuf {
    home_dir().join("Documents").join(branding::PRODUCT_NAME)
}

pub fn default_config_dir() -> PathBuf {
    home_dir()
        .join("Library")
        .join("Application Support")
        .join(branding::BUNDLE_ID)
}

/// The app was called pdfShot before. Copies its settings and unsaved PDFs once; the old
/// files stay where they are.
pub fn bring_old_settings(old_dir: &Path, new_dir: &Path, old_output: &Path) -> std::io::Result<()> {
    if settings_file_path(new_dir).exists() || !settings_file_path(old_dir).exists() {
        return Ok(());
    }
    let (mut settings, _) = load_settings(old_dir);
    if Path::new(&settings.output_folder) == old_output {
        settings.output_folder = default_output_folder().display().to_string();
    }
    for pdf in list_unsaved_pdfs(old_dir) {
        let dir = unsaved_dir_path(new_dir);
        fs::create_dir_all(&dir)?;
        if let Some(name) = pdf.file_name() {
            fs::copy(&pdf, dir.join(name))?;
        }
    }
    save_settings(new_dir, &settings)
}

pub fn bring_settings_from_old_name() -> std::io::Result<()> {
    let old_dir = home_dir().join("Library/Application Support/org.pdfshot.desktop");
    let old_output = home_dir().join("Documents/pdfShot");
    bring_old_settings(&old_dir, &default_config_dir(), &old_output)
}

pub fn settings_file_path(config_dir: &Path) -> PathBuf {
    config_dir.join("settings.json")
}

pub fn unsaved_dir_path(config_dir: &Path) -> PathBuf {
    config_dir.join("unsaved")
}

/// Loads settings from `config_dir/settings.json`; falls back to defaults with a
/// warning if the file is damaged or unreadable.
pub fn load_settings(config_dir: &Path) -> (AppSettings, Option<String>) {
    let path = settings_file_path(config_dir);
    if !path.is_file() {
        return (AppSettings::default(), None);
    }
    match fs::read_to_string(&path) {
        Ok(raw) => match serde_json::from_str::<AppSettings>(&raw) {
            Ok(mut s) => {
                if s.output_folder.trim().is_empty() {
                    s.output_folder = default_output_folder().display().to_string();
                }
                if s.shortcut.trim().is_empty() {
                    s.shortcut = DEFAULT_SHORTCUT.to_string();
                }
                if s.last_mode != "area" && s.last_mode != "screen" {
                    s.last_mode = "screen".to_string();
                }
                (s, None)
            }
            Err(err) => (
                AppSettings::default(),
                Some(format!(
                    "Settings file was damaged ({err}); restored defaults."
                )),
            ),
        },
        Err(err) => (
            AppSettings::default(),
            Some(format!(
                "Could not read settings file ({err}); restored defaults."
            )),
        ),
    }
}

/// Saves settings atomically to `config_dir/settings.json`.
pub fn save_settings(config_dir: &Path, settings: &AppSettings) -> std::io::Result<()> {
    fs::create_dir_all(config_dir)?;
    let path = settings_file_path(config_dir);
    let tmp = config_dir.join(format!("settings.tmp-{}", std::process::id()));
    let json = serde_json::to_string_pretty(settings)
        .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
    fs::write(&tmp, json)?;
    fs::rename(&tmp, &path)?;
    Ok(())
}

/// Lists pending PDF files inside `config_dir/unsaved/`.
pub fn list_unsaved_pdfs(config_dir: &Path) -> Vec<PathBuf> {
    let dir = unsaved_dir_path(config_dir);
    let Ok(entries) = fs::read_dir(dir) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_file()
            && path
                .extension()
                .and_then(|e| e.to_str())
                .map(|e| e.eq_ignore_ascii_case("pdf"))
                .unwrap_or(false)
        {
            out.push(path);
        }
    }
    out.sort();
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn typed_folders_become_full_paths() {
        assert_eq!(full_folder_path(" ~/A b ").unwrap(), home_dir().join("A b"));
        assert_eq!(full_folder_path("~").unwrap(), home_dir());
        assert_eq!(full_folder_path("/tmp/x").unwrap(), PathBuf::from("/tmp/x"));
        for bad in ["", "Shots", "~other/x"] {
            assert!(full_folder_path(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn damaged_settings_falls_back_with_warning() {
        let tmp = std::env::temp_dir().join(format!(
            "pandashot_settings_test_{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(&tmp).unwrap();
        fs::write(settings_file_path(&tmp), b"{ broken json").unwrap();
        let (s, warn) = load_settings(&tmp);
        assert!(warn.is_some());
        assert_eq!(s.shortcut, DEFAULT_SHORTCUT);
        assert!(s.show_shot_button);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn settings_from_the_old_name_come_along_once() {
        let base = std::env::temp_dir().join(format!("pandashot_old_name_{}", std::process::id()));
        let (old, new) = (base.join("old"), base.join("new"));
        fs::create_dir_all(unsaved_dir_path(&old)).unwrap();
        fs::write(unsaved_dir_path(&old).join("a.pdf"), b"%PDF").unwrap();
        let mut s = AppSettings { shortcut: "Cmd+Shift+5".into(), ..Default::default() };
        s.output_folder = "/x/pdfShot".into();
        save_settings(&old, &s).unwrap();
        bring_old_settings(&old, &new, Path::new("/x/pdfShot")).unwrap();
        let (got, _) = load_settings(&new);
        assert_eq!(got.shortcut, "Cmd+Shift+5");
        assert_eq!(got.output_folder, default_output_folder().display().to_string());
        assert!(unsaved_dir_path(&new).join("a.pdf").is_file());

        s.shortcut = "Cmd+Shift+8".into();
        save_settings(&old, &s).unwrap();
        bring_old_settings(&old, &new, Path::new("/x/pdfShot")).unwrap();
        assert_eq!(load_settings(&new).0.shortcut, "Cmd+Shift+5");
        fs::remove_dir_all(&base).unwrap();
    }
}
