pub mod branding;
pub mod capture;
pub mod cli;
pub mod export;
pub mod hotkey;
pub mod i18n;
pub mod image_io;
pub mod naming;
pub mod ocr;
pub mod page_host;
pub mod pdf_writer;
pub mod platform;
pub mod preview_timer;
pub mod settings;
pub mod shot;
pub mod ttf_glyphless;
pub mod ui_state;

use std::ffi::CStr;
use std::fs;
use std::os::raw::c_char;
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use serde_json::{json, Value};
use tauri::image::Image;
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
#[cfg(target_os = "macos")]
use tauri::ActivationPolicy;
use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

use crate::capture::geometry::select_monitor_for_point;
#[cfg(target_os = "macos")]
use crate::capture::macos::MacosCaptureBackend;
#[cfg(target_os = "windows")]
use crate::capture::windows::WindowsCaptureBackend;
use crate::capture::CaptureBackend;
use crate::i18n::Lang;
use crate::naming::{move_file_no_overwrite, move_file_to_chosen_path, rename_pdf_safe};
use crate::ocr::tesseract::TesseractOcrEngine;
#[cfg(target_os = "macos")]
use crate::platform::macos as native;
#[cfg(target_os = "windows")]
use crate::platform::windows as native;
use crate::preview_timer::{PreviewTimerState, PREVIEW_AUTO_CLOSE_SECS};
use crate::settings::{
    default_config_dir, list_unsaved_pdfs, load_settings, save_settings, unsaved_dir_path,
    AppSettings,
};
use crate::shot::{AreaRectPt, ShotOutcome};
#[cfg(target_os = "macos")]
use crate::ui_state::{quartz_monitor_to_appkit, resolve_button_position, toolbar_position};
#[cfg(target_os = "windows")]
use crate::ui_state::{resolve_button_position_top_left, toolbar_position_top_left};

#[cfg(target_os = "windows")]
const TRAY_IDLE_PNG: &[u8] = include_bytes!("../icons/tray-win-idle.png");
#[cfg(target_os = "windows")]
const TRAY_BUSY_PNG: &[u8] = include_bytes!("../icons/tray-win-busy.png");
#[cfg(not(target_os = "windows"))]
const TRAY_IDLE_PNG: &[u8] = include_bytes!("../icons/tray-idle.png");
#[cfg(not(target_os = "windows"))]
const TRAY_BUSY_PNG: &[u8] = include_bytes!("../icons/tray-busy.png");

struct RuntimeState {
    config_dir: PathBuf,
    settings: AppSettings,
    settings_warning: Option<String>,
    shortcut_conflict: Option<String>,
    active_shortcut: Option<String>,
    unsaved_banner_dismissed: bool,
    last_message: Option<String>,
    last_shot: Option<ShotOutcome>,
    current_preview_pdf: Option<PathBuf>,
    preview_timer: PreviewTimerState,
}

static APP_HANDLE: OnceLock<Mutex<Option<AppHandle>>> = OnceLock::new();
static RUNTIME: OnceLock<Arc<Mutex<RuntimeState>>> = OnceLock::new();

fn runtime() -> Arc<Mutex<RuntimeState>> {
    RUNTIME
        .get()
        .expect("runtime initialized")
        .clone()
}

fn app_handle() -> Option<AppHandle> {
    APP_HANDLE.get()?.lock().ok()?.clone()
}

fn current_lang() -> Lang {
    let rt = runtime();
    let st = rt.lock().unwrap();
    Lang::from_code_or_default(&st.settings.language)
}

fn build_tray_menu(app: &AppHandle, lang: Lang) -> tauri::Result<Menu<tauri::Wry>> {
    let (area_lbl, screen_lbl, settings_lbl, quit_lbl) = i18n::tray_labels(lang);
    let area_item = MenuItem::with_id(app, "shot-area", area_lbl, true, None::<&str>)?;
    let screen_item = MenuItem::with_id(app, "shot-screen", screen_lbl, true, None::<&str>)?;
    let settings_item = MenuItem::with_id(app, "settings", settings_lbl, true, None::<&str>)?;
    let sep = PredefinedMenuItem::separator(app)?;
    let quit_item = MenuItem::with_id(app, "quit", quit_lbl, true, None::<&str>)?;
    Menu::with_items(app, &[&area_item, &screen_item, &settings_item, &sep, &quit_item])
}

fn apply_language_to_app(lang: Lang) {
    i18n::set_active_lang(lang);
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    native::set_language(lang.code());
    if let Some(app) = app_handle() {
        if let Some(tray) = app.tray_by_id("pandashot-tray") {
            if let Ok(menu) = build_tray_menu(&app, lang) {
                let _ = tray.set_menu(Some(menu));
            }
        }
        if let Some(win) = app.get_webview_window("settings") {
            let _ = win.set_title(&i18n::settings_window_title(lang, branding::PRODUCT_NAME));
        }
    }
}

/// Number of Shots being captured or recognised; the icon is busy while it is above 0.
static BUSY: Mutex<u32> = Mutex::new(0);

/// Captures in progress. The preview does not close by itself during one: the capture
/// refuses to run if a PandaShot window it was told about disappears.
static CAPTURING: Mutex<u32> = Mutex::new(0);

/// The monitor the Area selection is open on.
static AREA_MONITOR: Mutex<Option<u32>> = Mutex::new(None);

fn set_tray_busy(more: bool) {
    let mut count = BUSY.lock().unwrap();
    *count = if more { *count + 1 } else { count.saturating_sub(1) };
    let busy = *count > 0;
    if let Some(app) = app_handle() {
        if let Some(tray) = app.tray_by_id("pandashot-tray") {
            let bytes = if busy { TRAY_BUSY_PNG } else { TRAY_IDLE_PNG };
            if let Ok(icon) = Image::from_bytes(bytes) {
                #[cfg(target_os = "macos")]
                let _ = tray.set_icon_templated(Some(icon));
                #[cfg(not(target_os = "macos"))]
                let _ = tray.set_icon(Some(icon));
            }
        }
    }
}

#[cfg(target_os = "macos")]
fn monitors_appkit_and_default() -> (Vec<(f64, f64, f64, f64)>, (f64, f64, f64, f64), f64) {
    let backend = MacosCaptureBackend::bundled(None);
    let mons = backend.list_monitors().unwrap_or_default();
    let primary_h = mons
        .iter()
        .find(|m| m.is_main)
        .or_else(|| mons.first())
        .map(|m| m.height_pt)
        .unwrap_or(982.0);
    let appkit: Vec<(f64, f64, f64, f64)> = mons
        .iter()
        .map(|m| quartz_monitor_to_appkit(m, primary_h))
        .collect();
    let default_mon = mons
        .iter()
        .position(|m| m.is_main)
        .and_then(|idx| appkit.get(idx).copied())
        .or_else(|| appkit.first().copied())
        .unwrap_or((0.0, 0.0, 1512.0, 982.0));
    (appkit, default_mon, primary_h)
}

#[cfg(target_os = "windows")]
fn win_monitors_work_and_default() -> (Vec<(f64, f64, f64, f64)>, (f64, f64, f64, f64), f64) {
    let mons = crate::capture::windows::enumerate_win_monitors();
    let rects: Vec<(f64, f64, f64, f64)> = mons
        .iter()
        .map(|m| (m.work_left as f64, m.work_top as f64, m.work_w as f64, m.work_h as f64))
        .collect();
    let main_idx = mons.iter().position(|m| m.info.is_main).unwrap_or(0);
    let def_work = rects
        .get(main_idx)
        .copied()
        .unwrap_or((0.0, 0.0, 1920.0, 1040.0));
    let scale = mons.get(main_idx).map(|m| m.info.scale).unwrap_or(1.0);
    (rects, def_work, scale)
}

fn apply_shot_button_from_state() {
    #[cfg(target_os = "macos")]
    {
        let (show, saved_pos) = {
            let rt = runtime();
            let st = rt.lock().unwrap();
            (st.settings.show_shot_button, st.settings.shot_button_pos)
        };
        let (appkit, def_mon, _) = monitors_appkit_and_default();
        let (x, y) = resolve_button_position(saved_pos, &appkit, def_mon);
        native::set_shot_button(
            show,
            x,
            y,
            on_shot_button_click,
            on_shot_button_moved,
            on_shot_button_turn_off,
        );
    }
    #[cfg(target_os = "windows")]
    {
        let (show, saved_pos) = {
            let rt = runtime();
            let st = rt.lock().unwrap();
            (st.settings.show_shot_button, st.settings.shot_button_pos)
        };
        let (rects, def_work, scale) = win_monitors_work_and_default();
        let btn = 52.0 * scale;
        let margin = 24.0 * scale;
        let (x, y) = resolve_button_position_top_left(saved_pos, &rects, def_work, btn, btn, margin);
        native::set_shot_button(
            show,
            x,
            y,
            on_shot_button_click,
            on_shot_button_moved,
            on_shot_button_turn_off,
        );
    }
}

fn current_panel_window_ids() -> Vec<u32> {
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    {
        let raw = native::ui_state_json();
        if let Ok(val) = serde_json::from_str::<Value>(&raw) {
            if let Some(arr) = val.get("panel_ids").and_then(|v| v.as_array()) {
                return arr
                    .iter()
                    .filter_map(|v| v.as_u64().map(|n| n as u32))
                    .collect();
            }
        }
    }
    Vec::new()
}

fn open_toolbar_ui() {
    #[cfg(target_os = "macos")]
    {
        let (show_btn, saved_pos, last_mode) = {
            let rt = runtime();
            let st = rt.lock().unwrap();
            (
                st.settings.show_shot_button,
                st.settings.shot_button_pos,
                st.settings.last_mode.clone(),
            )
        };
        let (tx, ty) = if show_btn {
            let (appkit, def_mon, _) = monitors_appkit_and_default();
            let (bx, by) = resolve_button_position(saved_pos, &appkit, def_mon);
            toolbar_position((bx, by), &appkit, def_mon)
        } else {
            let backend = MacosCaptureBackend::bundled(None);
            let mons = backend.list_monitors().unwrap_or_default();
            let primary_h = mons
                .iter()
                .find(|m| m.is_main)
                .map(|m| m.height_pt)
                .unwrap_or(982.0);
            let (px, py) = backend.pointer_location().unwrap_or((100.0, 100.0));
            let mon = select_monitor_for_point(&mons, px, py);
            let (mx, my, mw, _mh) = mon
                .as_ref()
                .map(|m| quartz_monitor_to_appkit(m, primary_h))
                .unwrap_or((0.0, 0.0, 1512.0, 982.0));
            (mx + mw - 224.0, my + 24.0)
        };
        native::show_toolbar(tx, ty, &last_mode, on_toolbar_mode_chosen);
    }
    #[cfg(target_os = "windows")]
    {
        let (show_btn, saved_pos, last_mode) = {
            let rt = runtime();
            let st = rt.lock().unwrap();
            (
                st.settings.show_shot_button,
                st.settings.shot_button_pos,
                st.settings.last_mode.clone(),
            )
        };
        let wmons = crate::capture::windows::enumerate_win_monitors();
        let (rects, def_work, scale) = win_monitors_work_and_default();
        let (tx, ty) = if show_btn {
            let btn_def = 52.0 * scale;
            let margin_def = 24.0 * scale;
            let (bx, by) = resolve_button_position_top_left(
                saved_pos,
                &rects,
                def_work,
                btn_def,
                btn_def,
                margin_def,
            );
            let mon_scale = wmons
                .iter()
                .find(|m| {
                    bx >= m.work_left as f64
                        && bx < (m.work_left + m.work_w) as f64
                        && by >= m.work_top as f64
                        && by < (m.work_top + m.work_h) as f64
                })
                .map(|m| m.info.scale)
                .unwrap_or(scale);
            let btn = 52.0 * mon_scale;
            toolbar_position_top_left(
                (bx, by),
                &rects,
                def_work,
                btn,
                btn,
                200.0 * mon_scale,
                50.0 * mon_scale,
                10.0 * mon_scale,
                12.0 * mon_scale,
            )
        } else {
            let wmons = crate::capture::windows::enumerate_win_monitors();
            let backend = WindowsCaptureBackend::bundled(None);
            let mons: Vec<_> = wmons.iter().map(|m| m.info.clone()).collect();
            let (px, py) = backend.pointer_location().unwrap_or((100.0, 100.0));
            let chosen = select_monitor_for_point(&mons, px, py);
            let wm = chosen
                .and_then(|c| wmons.iter().find(|m| m.info.id == c.id))
                .or_else(|| wmons.iter().find(|m| m.info.is_main))
                .or_else(|| wmons.first());
            if let Some(m) = wm {
                let s = m.info.scale;
                (
                    (m.work_left as f64 + m.work_w as f64 - 224.0 * s).round(),
                    (m.work_top as f64 + m.work_h as f64 - 74.0 * s).round(),
                )
            } else {
                (def_work.0 + def_work.2 - 224.0, def_work.1 + def_work.3 - 74.0)
            }
        };
        native::show_toolbar(tx, ty, &last_mode, on_toolbar_mode_chosen);
    }
}

fn show_preview_ui(pdf_path: &str, warning: &str) {
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    {
        #[cfg(target_os = "macos")]
        let (x, y) = {
            let (_, def_mon, _) = monitors_appkit_and_default();
            (def_mon.0 + def_mon.2 - 480.0, def_mon.1 + 88.0)
        };
        #[cfg(target_os = "windows")]
        let (x, y) = {
            let (_, def_work, scale) = win_monitors_work_and_default();
            (
                (def_work.0 + def_work.2 - 564.0 * scale).round(),
                (def_work.1 + def_work.3 - 302.0 * scale).round(),
            )
        };
        let format = {
            let rt = runtime();
            let mut st = rt.lock().unwrap();
            st.current_preview_pdf = Some(PathBuf::from(pdf_path));
            st.preview_timer.show(Instant::now());
            st.settings.last_save_format.clone()
        };
        native::set_save_format(&format);
        native::show_preview(
            pdf_path,
            warning,
            x,
            y,
            on_preview_rename,
            on_preview_action,
            on_preview_hover,
            on_preview_save_as,
        );
        if warning.is_empty() {
            show_save_hint();
        }
    }
}

/// Where Save puts the PDF, shown above the preview buttons.
fn show_save_hint() {
    let (folder, lang) = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        (
            st.settings
                .last_save_folder
                .clone()
                .unwrap_or_else(|| st.settings.output_folder.clone()),
            Lang::from_code_or_default(&st.settings.language),
        )
    };
    let home = settings::home_dir().display().to_string();
    let short = match folder.strip_prefix(&home) {
        Some(rest) if rest.is_empty() || rest.starts_with('/') || rest.starts_with('\\') => {
            format!("~{rest}")
        }
        _ => folder,
    };
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    native::set_preview_note(&i18n::save_goes_to(lang, &short), false);
}

fn register_shortcut_checked(spec: &str) -> Result<(), String> {
    #[cfg(target_os = "macos")]
    let (keycode, mods) = hotkey::parse_shortcut_macos(spec)?;
    #[cfg(target_os = "windows")]
    let (keycode, mods) = hotkey::parse_shortcut_windows(spec)?;
    let already_active = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        st.active_shortcut
            .as_deref()
            .map(|s| s.eq_ignore_ascii_case(spec))
            .unwrap_or(false)
    };
    if already_active {
        return Ok(());
    }
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    {
        let status = native::register_hotkey(keycode, mods, on_global_hotkey);
        if status != 0 {
            let msg = i18n::shortcut_conflict(current_lang(), spec, status);
            return Err(msg);
        }
    }
    let rt = runtime();
    let mut st = rt.lock().unwrap();
    st.active_shortcut = Some(spec.to_string());
    st.shortcut_conflict = None;
    Ok(())
}

fn execute_shot_blocking(
    area: Option<AreaRectPt>,
    area_monitor: Option<u32>,
    out_dir_override: Option<PathBuf>,
    title_override: Option<String>,
    show_preview: bool,
) -> Result<(ShotOutcome, thread::JoinHandle<ShotOutcome>), String> {
    let started = Instant::now();
    set_tray_busy(true);
    *CAPTURING.lock().unwrap() += 1;
    let expect_wids = current_panel_window_ids();
    let (cfg_dir, out_dir) = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        (
            st.config_dir.clone(),
            out_dir_override.unwrap_or_else(|| PathBuf::from(&st.settings.output_folder)),
        )
    };
    let unsaved = unsaved_dir_path(&cfg_dir);
    let stop_log = Some(cfg_dir.join("capture-stop-log.jsonl"));
    #[cfg(target_os = "macos")]
    let backend = MacosCaptureBackend::bundled(stop_log);
    #[cfg(target_os = "windows")]
    let backend = WindowsCaptureBackend::bundled(stop_log);

    let res = shot::capture_and_save(
        &backend,
        &out_dir,
        &unsaved,
        area,
        area_monitor,
        &expect_wids,
        title_override.as_deref(),
        None,
    );
    *CAPTURING.lock().unwrap() -= 1;

    match res {
        Ok((mut outcome, job)) => {
            let warn_joined = outcome.folder_warning.clone().unwrap_or_default();
            {
                let rt = runtime();
                let mut st = rt.lock().unwrap();
                st.last_shot = Some(outcome.clone());
                if outcome.saved_to_unsaved {
                    st.unsaved_banner_dismissed = false;
                }
                if !warn_joined.is_empty() {
                    st.last_message = Some(warn_joined.clone());
                } else {
                    let lang = Lang::from_code_or_default(&st.settings.language);
                    st.last_message = Some(i18n::saved_path(lang, &outcome.pdf_path));
                }
            }
            if show_preview {
                show_preview_ui(&outcome.pdf_path, &warn_joined);
            }
            if outcome.saved_to_unsaved {
                open_settings_window();
            }
            outcome.ready_ms = started.elapsed().as_millis() as u64;
            // The icon stays busy until the text is in.
            let first = outcome.clone();
            let text = thread::spawn(move || finish_text(first, job, show_preview));
            Ok((outcome, text))
        }
        Err(err) => {
            set_tray_busy(false);
            let msg = err.user_message();
            let rt = runtime();
            if let Ok(mut st) = rt.lock() {
                st.last_message = Some(msg.clone());
            }
            eprintln!("ERROR: {msg}");
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            if show_preview {
                native::show_error(&msg, err.is_permission_denied());
            }
            Err(msg)
        }
    }
}

/// Adds the searchable text to a saved Shot, then reports a problem if there was one.
fn finish_text(
    mut outcome: ShotOutcome,
    job: shot::PendingText,
    show_preview: bool,
) -> ShotOutcome {
    let text = shot::add_text(&TesseractOcrEngine::bundled_for_lang(current_lang()), job);
    set_tray_busy(false);
    outcome.ocr_words_count = text.words;
    outcome.ocr_warning = text.warning.clone();
    if let Some(ref path) = text.path {
        outcome.pdf_path = path.display().to_string();
    }
    let preview = {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        if let Some(ref w) = text.warning {
            st.last_message = Some(w.clone());
        }
        if st.last_shot.as_ref().map(|s| s.helper_pid) == Some(outcome.helper_pid) {
            st.last_shot = Some(outcome.clone());
        }
        st.current_preview_pdf.clone()
    };
    if let (Some(warning), Some(path), true) = (text.warning, text.path, show_preview) {
        match preview {
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            Some(shown) if shown == path => native::set_preview_note(&warning, true),
            None => show_preview_ui(&path.display().to_string(), &warning),
            _ => {}
        }
    }
    outcome
}

pub fn trigger_shot_async(area: Option<AreaRectPt>, area_monitor: Option<u32>) {
    thread::spawn(move || {
        let _ = execute_shot_blocking(area, area_monitor, None, None, true);
    });
}

fn save_last_mode(mode: &str) {
    let rt = runtime();
    let mut st = rt.lock().unwrap();
    st.settings.last_mode = if mode == "area" {
        "area".to_string()
    } else {
        "screen".to_string()
    };
    let _ = save_settings(&st.config_dir, &st.settings);
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_area_selected(selected: i32, x: f64, y: f64, w: f64, h: f64) {
    if selected == 0 {
        return;
    }
    save_last_mode("area");
    trigger_shot_async(Some(AreaRectPt { x, y, w, h }), *AREA_MONITOR.lock().unwrap());
}

pub fn begin_area_shot() {
    save_last_mode("area");
    #[cfg(target_os = "macos")]
    {
        let backend = MacosCaptureBackend::bundled(None);
        let picked = backend.list_monitors().and_then(|monitors| {
            let (px, py) = backend.pointer_location().unwrap_or((0.0, 0.0));
            select_monitor_for_point(&monitors, px, py).ok_or(crate::capture::CaptureError::NoMonitor)
        });
        match picked {
            Ok(mon) => {
                *AREA_MONITOR.lock().unwrap() = Some(mon.id);
                native::show_area_overlay(
                    mon.origin_x,
                    mon.origin_y,
                    mon.width_pt,
                    mon.height_pt,
                    on_area_selected,
                );
            }
            // Say so: a click that does nothing looks like a broken app.
            Err(err) => native::show_error(&err.user_message(), false),
        }
    }
    #[cfg(target_os = "windows")]
    {
        let wmons = crate::capture::windows::enumerate_win_monitors();
        let backend = WindowsCaptureBackend::bundled(None);
        let mons: Vec<_> = wmons.iter().map(|m| m.info.clone()).collect();
        let (px, py) = backend.pointer_location().unwrap_or((0.0, 0.0));
        if let Some(mon) = select_monitor_for_point(&mons, px, py) {
            if let Some(wm) = wmons.iter().find(|m| m.info.id == mon.id) {
                *AREA_MONITOR.lock().unwrap() = Some(mon.id);
                native::show_area_overlay(
                    wm.phys_left,
                    wm.phys_top,
                    wm.phys_w,
                    wm.phys_h,
                    wm.info.scale,
                    on_area_selected,
                );
            }
        }
    }
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_shot_button_click() {
    open_toolbar_ui();
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_shot_button_turn_off() {
    native::hide_toolbar();
    if let Err(err) = set_show_shot_button(false) {
        eprintln!("ERROR: could not save the Shot Button setting: {err}");
        apply_shot_button_from_state();
    }
    // Keep an open Settings window in step with the change.
    if let Some(win) = app_handle().and_then(|app| app.get_webview_window("settings")) {
        let _ = win.eval("window.location.reload()");
    }
}

/// Remembers the file type picked in Save As, for the next time.
fn remember_save_format(format: &str) {
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        if st.settings.last_save_format == format {
            return;
        }
        st.settings.last_save_format = format.to_string();
        if let Err(err) = save_settings(&st.config_dir, &st.settings) {
            eprintln!("ERROR: could not remember the file type: {err}");
        }
    }
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    native::set_save_format(format);
}

/// Closes the preview after a successful save, unless a newer Shot is already shown.
fn close_saved_preview(saved: &std::path::Path) {
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        if st.current_preview_pdf.as_deref() != Some(saved) {
            return;
        }
        st.preview_timer.close();
        st.current_preview_pdf = None;
    }
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    native::hide_preview();
}

/// Save As in an image format: writes a copy to `dest`; the PDF stays where it is.
fn export_preview_as(
    src: &std::path::Path,
    dest: &std::path::Path,
    format: export::ImageFormat,
) -> Result<(), String> {
    let lang = current_lang();
    let result = export::export_image(src, dest, format);
    let (msg, failed) = match &result {
        Ok(()) => {
            remember_save_format(format.id());
            (i18n::saved_copy_kept_pdf(lang, &dest.display().to_string()), false)
        }
        Err(err) => (i18n::could_not_save_picture(lang, err), true),
    };
    let still_shown = {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.last_message = Some(msg.clone());
        st.current_preview_pdf.as_deref() == Some(src)
    };
    if still_shown && !failed {
        close_saved_preview(src);
    } else if still_shown {
        #[cfg(any(target_os = "macos", target_os = "windows"))]
        native::set_preview_note(&msg, true);
    } else if failed && src.is_file() {
        show_preview_ui(&src.display().to_string(), &msg);
    }
    result.map_err(|_| msg)
}

/// Saves to the path chosen in the save dialog and closes the preview: a PDF is moved
/// there; an image type is written as a copy.
fn save_preview_as(src: &std::path::Path, dest: &std::path::Path) -> Result<(), String> {
    if let Some(format) = export::ImageFormat::from_path(dest) {
        return export_preview_as(src, dest, format);
    }
    let result = shot::move_tracked(src, || {
        move_file_to_chosen_path(src, dest).map(|_| dest.to_path_buf())
    })
    .map(|_| ());
    let lang = current_lang();
    let still_shown = {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        let shown = st.current_preview_pdf.as_deref() == Some(src);
        if result.is_ok() {
            st.last_message = Some(i18n::saved_path(lang, &dest.display().to_string()));
            // Save uses this folder from now on.
            st.settings.last_save_folder = dest.parent().map(|p| p.display().to_string());
            if let Err(err) = save_settings(&st.config_dir, &st.settings) {
                eprintln!("ERROR: could not remember the Save folder: {err}");
            }
        }
        shown
    };
    match result {
        Ok(()) => {
            remember_save_format("pdf");
            if still_shown {
                close_saved_preview(src);
            }
            Ok(())
        }
        Err(err) => {
            let msg = i18n::could_not_save_there(lang, &err.to_string());
            runtime().lock().unwrap().last_message = Some(msg.clone());
            if still_shown {
                show_preview_ui(&src.display().to_string(), &msg);
            }
            Err(msg)
        }
    }
}

/// Save: moves the previewed PDF to the last Save As folder without asking and closes
/// the preview. Before any Save As, the PDF simply stays in the normal folder.
fn save_preview() -> Result<PathBuf, String> {
    let (cur, folder, lang) = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        (
            st.current_preview_pdf.clone(),
            st.settings.last_save_folder.clone().map(PathBuf::from),
            Lang::from_code_or_default(&st.settings.language),
        )
    };
    let cur = cur.ok_or_else(|| i18n::no_active_preview(lang))?;
    let result = match folder {
        Some(dir) if cur.parent() != Some(dir.as_path()) => {
            if dir.is_dir() {
                shot::move_tracked(&cur, || move_file_no_overwrite(&cur, &dir))
                    .map_err(|e| i18n::could_not_save_to_folder(lang, &dir.display().to_string(), &e.to_string()))
            } else {
                Err(i18n::folder_gone_use_save_as(lang, &dir.display().to_string()))
            }
        }
        _ => Ok(cur.clone()),
    };
    let rt = runtime();
    match result {
        Ok(path) => {
            {
                let mut st = rt.lock().unwrap();
                st.last_message = Some(i18n::saved_path(lang, &path.display().to_string()));
                st.preview_timer.close();
                st.current_preview_pdf = None;
            }
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::hide_preview();
            Ok(path)
        }
        Err(msg) => {
            rt.lock().unwrap().last_message = Some(msg.clone());
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::set_preview_note(&msg, true);
            Err(msg)
        }
    }
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_preview_save_as(src_ptr: *const c_char, dest_ptr: *const c_char) {
    if src_ptr.is_null() || dest_ptr.is_null() {
        return;
    }
    let to_path = |p: *const c_char| -> PathBuf {
        #[cfg(unix)]
        {
            use std::os::unix::ffi::OsStrExt;
            PathBuf::from(std::ffi::OsStr::from_bytes(
                unsafe { CStr::from_ptr(p) }.to_bytes(),
            ))
        }
        #[cfg(not(unix))]
        {
            PathBuf::from(unsafe { CStr::from_ptr(p) }.to_string_lossy().into_owned())
        }
    };
    let (src, dest) = (to_path(src_ptr), to_path(dest_ptr));
    let is_image = export::ImageFormat::from_path(&dest).is_some();
    let work = move || {
        if let Err(msg) = save_preview_as(&src, &dest) {
            eprintln!("ERROR: {msg}");
        }
    };
    // Encoding a whole screen takes a moment: keep the interface responsive.
    if is_image {
        thread::spawn(work);
    } else {
        work();
    }
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_shot_button_moved(x: f64, y: f64) {
    let rt = runtime();
    if let Ok(mut st) = rt.lock() {
        st.settings.shot_button_pos = Some([x.round(), y.round()]);
        let _ = save_settings(&st.config_dir, &st.settings);
    };
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_toolbar_mode_chosen(mode_ptr: *const c_char) {
    if mode_ptr.is_null() {
        return;
    }
    let mode = unsafe { CStr::from_ptr(mode_ptr) }.to_string_lossy().into_owned();
    save_last_mode(&mode);
    if mode == "area" {
        begin_area_shot();
    } else {
        trigger_shot_async(None, None);
    }
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_global_hotkey() {
    open_toolbar_ui();
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_preview_rename(name_ptr: *const c_char) {
    if name_ptr.is_null() {
        return;
    }
    let new_name = unsafe { CStr::from_ptr(name_ptr) }.to_string_lossy().into_owned();
    let cur_opt = {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.preview_timer.set_renaming(false, Instant::now());
        st.current_preview_pdf.clone()
    };
    if let Some(cur) = cur_opt {
        match shot::move_tracked(&cur, || rename_pdf_safe(&cur, &new_name)) {
            Ok(new_path) => {
                let p_str = new_path.display().to_string();
                {
                    let rt = runtime();
                    if let Ok(mut st) = rt.lock() {
                        let lang = Lang::from_code_or_default(&st.settings.language);
                        st.current_preview_pdf = Some(new_path);
                        st.last_message = Some(i18n::renamed_to(lang, &p_str));
                    };
                }
                native::update_preview_path(&p_str);
            }
            Err(err) => {
                let cur_str = cur.display().to_string();
                let lang = current_lang();
                let msg = i18n::rename_failed_note(lang, &err.to_string());
                if let Ok(mut st) = runtime().lock() {
                    st.last_message = Some(msg.clone());
                }
                native::update_preview_path(&cur_str);
                native::set_preview_note(&msg, true);
            }
        }
    }
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_preview_action(action_ptr: *const c_char) {
    if action_ptr.is_null() {
        return;
    }
    let action = unsafe { CStr::from_ptr(action_ptr) }.to_string_lossy().into_owned();
    if action == "save" {
        if let Err(msg) = save_preview() {
            eprintln!("ERROR: {msg}");
        }
        return;
    }
    let rt = runtime();
    if let Ok(mut st) = rt.lock() {
        match action.as_str() {
            "rename_start" | "save_as_start" => {
                st.preview_timer.set_renaming(true, Instant::now())
            }
            "rename_cancel" | "save_as_end" => {
                st.preview_timer.set_renaming(false, Instant::now())
            }
            "delete" | "close" => {
                st.preview_timer.close();
                st.current_preview_pdf = None;
            }
            _ => {}
        }
    };
}

#[cfg(any(target_os = "macos", target_os = "windows"))]
extern "C" fn on_preview_hover(hovered: i32) {
    let rt = runtime();
    if let Ok(mut st) = rt.lock() {
        st.preview_timer.set_hovered(hovered != 0, Instant::now());
    };
}

fn open_settings_window() {
    if let Some(app) = app_handle() {
        let lang = current_lang();
        let title = i18n::settings_window_title(lang, branding::PRODUCT_NAME);
        if let Some(win) = app.get_webview_window("settings") {
            let _ = win.set_title(&title);
            let _ = win.show();
            let _ = win.set_focus();
            return;
        }
        if let Ok(win) =
            WebviewWindowBuilder::new(&app, "settings", WebviewUrl::App("index.html".into()))
                .title(title)
                .inner_size(520.0, 520.0)
                .resizable(false)
                .build()
        {
            #[cfg(target_os = "windows")]
            if let Ok(hwnd) = win.hwnd() {
                native::apply_exclude_from_capture(windows::Win32::Foundation::HWND(hwnd.0));
            }
        }
    }
}

#[derive(Serialize)]
struct SettingsViewState {
    settings: AppSettings,
    settings_warning: Option<String>,
    shortcut_conflict: Option<String>,
    unsaved_pdfs: Vec<String>,
    unsaved_banner_visible: bool,
    last_message: Option<String>,
}

fn build_view_state() -> SettingsViewState {
    let rt = runtime();
    let st = rt.lock().unwrap();
    let unsaved: Vec<String> = list_unsaved_pdfs(&st.config_dir)
        .into_iter()
        .map(|p| p.display().to_string())
        .collect();
    let visible = !unsaved.is_empty() && !st.unsaved_banner_dismissed;
    SettingsViewState {
        settings: st.settings.clone(),
        settings_warning: st.settings_warning.clone(),
        shortcut_conflict: st.shortcut_conflict.clone(),
        unsaved_pdfs: unsaved,
        unsaved_banner_visible: visible,
        last_message: st.last_message.clone(),
    }
}

#[tauri::command]
fn get_app_state() -> SettingsViewState {
    build_view_state()
}

#[tauri::command]
fn set_output_folder(path: String) -> Result<SettingsViewState, String> {
    let lang = current_lang();
    let trimmed = path.trim();
    if trimmed.is_empty() {
        return Err(i18n::empty_folder_error(lang));
    }
    let folder = settings::full_folder_path(trimmed)?.display().to_string();
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.last_message = Some(i18n::output_folder_set(lang, &folder));
        st.settings.output_folder = folder;
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    Ok(build_view_state())
}

#[tauri::command]
fn choose_output_folder() -> Result<SettingsViewState, String> {
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    {
        if let Some(chosen) = native::choose_folder() {
            return set_output_folder(chosen);
        }
    }
    Ok(build_view_state())
}

#[tauri::command]
fn set_shortcut(shortcut: String) -> Result<SettingsViewState, String> {
    let trimmed = shortcut.trim().to_string();
    if let Err(err) = register_shortcut_checked(&trimmed) {
        let rt = runtime();
        if let Ok(mut st) = rt.lock() {
            st.shortcut_conflict = Some(err.clone());
            st.last_message = Some(err.clone());
        }
        return Err(err);
    }
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        let lang = Lang::from_code_or_default(&st.settings.language);
        st.settings.shortcut = trimmed.clone();
        st.shortcut_conflict = None;
        st.last_message = Some(i18n::shortcut_updated(lang, &trimmed));
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    Ok(build_view_state())
}

#[tauri::command]
fn set_show_shot_button(show: bool) -> Result<SettingsViewState, String> {
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        let lang = Lang::from_code_or_default(&st.settings.language);
        st.settings.show_shot_button = show;
        st.last_message = Some(i18n::shot_button_toggled(lang, show));
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    apply_shot_button_from_state();
    Ok(build_view_state())
}

#[tauri::command]
fn set_language(language: String) -> Result<SettingsViewState, String> {
    let cur = current_lang();
    let Some(lang) = Lang::from_code(&language) else {
        return Err(i18n::invalid_language_error(cur));
    };
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.settings.language = lang.code().to_string();
        st.last_message = Some(i18n::language_updated(lang));
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    apply_language_to_app(lang);
    Ok(build_view_state())
}

/// Asks for a folder and moves the PDFs from `unsaved/` there. Cancel changes nothing.
#[tauri::command]
fn recover_unsaved() -> Result<SettingsViewState, String> {
    #[cfg(any(target_os = "macos", target_os = "windows"))]
    if let Some(chosen) = native::choose_folder() {
        move_unsaved_to_folder(chosen)?;
    }
    Ok(build_view_state())
}

fn move_unsaved_to_folder(folder: String) -> Result<Vec<String>, String> {
    let dest = PathBuf::from(folder.trim());
    let cfg_dir = runtime().lock().unwrap().config_dir.clone();
    let files = list_unsaved_pdfs(&cfg_dir);
    let mut moved = Vec::new();
    for src in files {
        let target = shot::move_tracked(&src, || move_file_no_overwrite(&src, &dest))
            .map_err(|e| e.to_string())?;
        moved.push(target.display().to_string());
    }
    if let Ok(mut st) = runtime().lock() {
        let lang = Lang::from_code_or_default(&st.settings.language);
        st.settings.output_folder = dest.display().to_string();
        st.unsaved_banner_dismissed = false;
        st.last_message = Some(i18n::moved_unsaved(lang, moved.len(), &dest.display().to_string()));
        let _ = save_settings(&st.config_dir, &st.settings);
    }
    Ok(moved)
}

#[tauri::command]
fn dismiss_unsaved_banner() -> SettingsViewState {
    if let Ok(mut st) = runtime().lock() {
        st.unsaved_banner_dismissed = true;
    }
    build_view_state()
}

fn start_preview_timer_thread() {
    thread::spawn(|| loop {
        thread::sleep(Duration::from_millis(250));
        // Held until the preview is hidden, so a capture cannot start in between.
        let capturing = CAPTURING.lock().unwrap();
        if *capturing > 0 {
            continue;
        }
        let should_hide = {
            let rt = runtime();
            let mut st = rt.lock().unwrap();
            let close = st.preview_timer.advance(Instant::now());
            if close {
                st.current_preview_pdf = None;
            }
            close
        };
        if should_hide {
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::hide_preview();
        }
        show_saved_web_page();
    });
}

/// Shows the preview for a web page that Chrome's Cmd+P has just saved.
fn show_saved_web_page() {
    let (cfg_dir, lang) = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        (st.config_dir.clone(), Lang::from_code_or_default(&st.settings.language))
    };
    if let Some(pdf) = page_host::take_saved_page(&cfg_dir) {
        let pdf = pdf.display().to_string();
        runtime().lock().unwrap().last_message = Some(i18n::saved_path(lang, &pdf));
        show_preview_ui(&pdf, "");
    }
}

fn start_test_control_loop(control_dir: PathBuf) {
    thread::spawn(move || {
        let _ = fs::create_dir_all(&control_dir);
        loop {
            thread::sleep(Duration::from_millis(50));
            let Ok(entries) = fs::read_dir(&control_dir) else {
                continue;
            };
            let mut cmds: Vec<PathBuf> = entries
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    p.file_name()
                        .and_then(|n| n.to_str())
                        .map(|n| n.starts_with("cmd_") && n.ends_with(".json"))
                        .unwrap_or(false)
                })
                .collect();
            cmds.sort();
            for cmd_path in cmds {
                let Ok(raw) = fs::read_to_string(&cmd_path) else {
                    continue;
                };
                let _ = fs::remove_file(&cmd_path);
                let Ok(cmd) = serde_json::from_str::<Value>(&raw) else {
                    continue;
                };
                let name = cmd_path
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("cmd_0");
                let suffix = name.strip_prefix("cmd_").unwrap_or("0");
                let resp_path = control_dir.join(format!("resp_{suffix}.json"));
                let resp = handle_test_command(&cmd);
                let tmp = control_dir.join(format!("tmp_resp_{suffix}.json"));
                let _ = fs::write(&tmp, serde_json::to_string_pretty(&resp).unwrap_or_default());
                let _ = fs::rename(&tmp, &resp_path);
                if cmd.get("action").and_then(|v| v.as_str()) == Some("quit") {
                    if let Some(app) = app_handle() {
                        app.exit(0);
                    }
                    return;
                }
            }
        }
    });
}

fn handle_test_command(cmd: &Value) -> Value {
    let action = cmd.get("action").and_then(|v| v.as_str()).unwrap_or("");
    match action {
        "get_state" => {
            let ui_raw = {
                #[cfg(any(target_os = "macos", target_os = "windows"))]
                { native::ui_state_json() }
                #[cfg(not(any(target_os = "macos", target_os = "windows")))]
                { "{}".to_string() }
            };
            let ui: Value = serde_json::from_str(&ui_raw).unwrap_or(json!({}));
            let vs = serde_json::to_value(build_view_state()).unwrap_or(json!({}));
            let last_shot = runtime().lock().unwrap().last_shot.clone();
            json!({ "ok": true, "ui": ui, "state": vs, "last_shot": last_shot })
        }
        "click_shot_button" => {
            open_toolbar_ui();
            json!({ "ok": true })
        }
        "open_toolbar" => {
            open_toolbar_ui();
            json!({ "ok": true })
        }
        "close_toolbar" => {
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::hide_toolbar();
            json!({ "ok": true })
        }
        "set_last_mode" => {
            let mode = cmd.get("mode").and_then(|v| v.as_str()).unwrap_or("screen");
            save_last_mode(mode);
            json!({ "ok": true, "last_mode": mode })
        }
        "move_shot_button" => {
            let x = cmd.get("x").and_then(|v| v.as_f64()).unwrap_or(0.0);
            let y = cmd.get("y").and_then(|v| v.as_f64()).unwrap_or(0.0);
            {
                let rt = runtime();
                let mut st = rt.lock().unwrap();
                st.settings.shot_button_pos = Some([x, y]);
                let _ = save_settings(&st.config_dir, &st.settings);
            }
            apply_shot_button_from_state();
            json!({ "ok": true })
        }
        "take_shot" => {
            let mode = cmd.get("mode").and_then(|v| v.as_str()).unwrap_or("screen");
            let out_dir = cmd
                .get("out_dir")
                .and_then(|v| v.as_str())
                .map(PathBuf::from);
            let title = cmd
                .get("title")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string());
            let show_preview = cmd
                .get("show_preview")
                .and_then(|v| v.as_bool())
                .unwrap_or(true);
            let area = if mode == "area" {
                let r = cmd.get("rect").and_then(|v| v.as_array());
                r.and_then(|a| {
                    if a.len() == 4 {
                        Some(AreaRectPt {
                            x: a[0].as_f64()?,
                            y: a[1].as_f64()?,
                            w: a[2].as_f64()?,
                            h: a[3].as_f64()?,
                        })
                    } else {
                        None
                    }
                })
            } else {
                None
            };
            match execute_shot_blocking(area, None, out_dir, title, show_preview) {
                Ok((first, text)) => {
                    // Checks read the finished PDF unless they ask for the first save.
                    let wait = cmd.get("wait_text").and_then(|v| v.as_bool()).unwrap_or(true);
                    let outcome = if wait { text.join().unwrap_or(first) } else { first };
                    serde_json::to_value(outcome).unwrap_or(json!({ "ok": true }))
                }
                Err(e) => json!({ "ok": false, "error": e }),
            }
        }
        "show_preview" => {
            let path = cmd.get("pdf_path").and_then(|v| v.as_str()).unwrap_or("");
            let warn = cmd.get("warning").and_then(|v| v.as_str()).unwrap_or("");
            show_preview_ui(path, warn);
            json!({ "ok": true })
        }
        "preview_rename" => {
            let new_name = cmd.get("new_name").and_then(|v| v.as_str()).unwrap_or("");
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur {
                Some(p) => match shot::move_tracked(&p, || rename_pdf_safe(&p, new_name)) {
                    Ok(np) => {
                        let s = np.display().to_string();
                        let lang = current_lang();
                        {
                            let rt = runtime();
                            let mut st = rt.lock().unwrap();
                            st.current_preview_pdf = Some(np);
                            st.last_message = Some(i18n::renamed_to(lang, &s));
                        }
                        #[cfg(any(target_os = "macos", target_os = "windows"))]
                        native::update_preview_path(&s);
                        json!({ "ok": true, "pdf_path": s })
                    }
                    Err(e) => {
                        let lang = current_lang();
                        let msg = i18n::rename_failed_note(lang, &e.to_string());
                        runtime().lock().unwrap().last_message = Some(msg.clone());
                        #[cfg(any(target_os = "macos", target_os = "windows"))]
                        {
                            native::update_preview_path(&p.display().to_string());
                            native::set_preview_note(&msg, true);
                        }
                        json!({ "ok": false, "error": msg })
                    }
                },
                None => json!({ "ok": false, "error": i18n::no_active_preview(current_lang()) }),
            }
        }
        "preview_save_as" => {
            let dest = PathBuf::from(cmd.get("dest").and_then(|v| v.as_str()).unwrap_or(""));
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur.map(|src| save_preview_as(&src, &dest)) {
                Some(Ok(())) => json!({ "ok": true }),
                Some(Err(e)) => json!({ "ok": false, "error": e }),
                None => json!({ "ok": false, "error": "No active preview PDF" }),
            }
        }
        "test_ui" => {
            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::test_ui(cmd.get("what").and_then(|v| v.as_str()).unwrap_or(""));
            json!({ "ok": true })
        }
        "preview_copy" => {
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur {
                Some(p) => {
                    let s = p.display().to_string();
                    #[cfg(any(target_os = "macos", target_os = "windows"))]
                    let ok = native::copy_pdf_file(&s);
                    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
                    let ok = false;
                    if !ok {
                        let note = i18n::copy_failed_note(current_lang()).to_string();
                        runtime().lock().unwrap().last_message = Some(note.clone());
                        #[cfg(any(target_os = "macos", target_os = "windows"))]
                        native::set_preview_note(&note, true);
                    }
                    json!({ "ok": ok, "pdf_path": s })
                }
                None => json!({ "ok": false, "error": i18n::no_active_preview(current_lang()) }),
            }
        }
        "preview_delete" => {
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur {
                Some(p) => {
                    let s = p.display().to_string();
                    #[cfg(any(target_os = "macos", target_os = "windows"))]
                    let trashed_path = native::trash_file(&s);
                    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
                    let trashed_path: Option<String> = None;
                    #[cfg(any(target_os = "macos", target_os = "windows"))]
                    native::hide_preview();
                    let rt = runtime();
                    let mut st = rt.lock().unwrap();
                    st.preview_timer.close();
                    st.current_preview_pdf = None;
                    json!({
                        "ok": trashed_path.is_some(),
                        "trashed": s,
                        "trashed_path": trashed_path,
                    })
                }
                None => json!({ "ok": false, "error": "No active preview PDF" }),
            }
        }
        "preview_hover" => {
            let hov = cmd.get("hovered").and_then(|v| v.as_bool()).unwrap_or(false);
            runtime().lock().unwrap().preview_timer.set_hovered(hov, Instant::now());
            json!({ "ok": true })
        }
        "set_output_folder" => {
            let p = cmd.get("path").and_then(|v| v.as_str()).unwrap_or("").to_string();
            match set_output_folder(p) {
                Ok(vs) => json!({ "ok": true, "state": vs }),
                Err(e) => json!({ "ok": false, "error": e }),
            }
        }
        "set_shortcut" => {
            let s = cmd.get("shortcut").and_then(|v| v.as_str()).unwrap_or("").to_string();
            match set_shortcut(s) {
                Ok(vs) => json!({ "ok": true, "state": vs }),
                Err(e) => json!({ "ok": false, "error": e, "state": build_view_state() }),
            }
        }
        "set_show_shot_button" => {
            let show = cmd.get("show").and_then(|v| v.as_bool()).unwrap_or(true);
            match set_show_shot_button(show) {
                Ok(vs) => json!({ "ok": true, "state": vs }),
                Err(e) => json!({ "ok": false, "error": e }),
            }
        }
        "set_language" => {
            let lang = cmd.get("language").and_then(|v| v.as_str()).unwrap_or("").to_string();
            match set_language(lang) {
                Ok(vs) => json!({ "ok": true, "state": vs }),
                Err(e) => json!({ "ok": false, "error": e }),
            }
        }
        "move_unsaved" => {
            let folder = cmd.get("folder").and_then(|v| v.as_str()).unwrap_or("").to_string();
            match move_unsaved_to_folder(folder) {
                Ok(moved) => json!({ "ok": true, "moved": moved }),
                Err(e) => json!({ "ok": false, "error": e }),
            }
        }
        "dismiss_unsaved" => {
            let vs = dismiss_unsaved_banner();
            json!({ "ok": true, "state": vs })
        }
        "open_settings" => {
            open_settings_window();
            json!({ "ok": true })
        }
        "settings_window" => {
            let win = app_handle().and_then(|app| app.get_webview_window("settings"));
            if cmd.get("close").and_then(|v| v.as_bool()).unwrap_or(false) {
                if let Some(ref w) = win {
                    let _ = w.close();
                }
            }
            json!({ "ok": true, "open": win.is_some() })
        }
        "quit" => json!({ "ok": true, "quitting": true }),
        other => json!({ "ok": false, "error": format!("Unknown command: {other}") }),
    }
}

/// Starts the PandaShot desktop application in the system bar with no Dock icon or window.
pub fn run(args: &[String]) {
    let mut cfg_dir_override: Option<PathBuf> = None;
    let mut test_control_dir: Option<PathBuf> = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--config-dir" if i + 1 < args.len() => {
                cfg_dir_override = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--test-control-dir" if i + 1 < args.len() => {
                test_control_dir = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            _ => i += 1,
        }
    }

    // Test runs use their own folder and must not touch the real Chrome setup.
    if cfg_dir_override.is_none() {
        if let Err(err) = settings::bring_settings_from_old_name() {
            eprintln!("WARNING: the old settings could not be copied: {err}");
        }
        if let Err(err) = page_host::register_with_chrome() {
            eprintln!("WARNING: Chrome could not be connected: {err}");
        }
    }
    let config_dir = cfg_dir_override.unwrap_or_else(default_config_dir);
    #[cfg(target_os = "windows")]
    if native::try_reopen_existing(&config_dir) {
        return;
    }
    let config_dir_reopen = config_dir.clone();
    let (settings, settings_warning) = load_settings(&config_dir);
    let init_lang_early = Lang::from_code_or_default(&settings.language);
    i18n::set_active_lang(init_lang_early);
    let init_state = Arc::new(Mutex::new(RuntimeState {
        config_dir,
        settings: settings.clone(),
        settings_warning,
        shortcut_conflict: None,
        active_shortcut: None,
        unsaved_banner_dismissed: false,
        last_message: None,
        last_shot: None,
        current_preview_pdf: None,
        preview_timer: PreviewTimerState::new(Duration::from_secs(PREVIEW_AUTO_CLOSE_SECS)),
    }));
    let _ = RUNTIME.set(init_state);

    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            get_app_state,
            set_output_folder,
            choose_output_folder,
            set_shortcut,
            set_show_shot_button,
            set_language,
            recover_unsaved,
            dismiss_unsaved_banner,
        ])
        .setup(move |app| {
            #[cfg(target_os = "macos")]
            app.set_activation_policy(ActivationPolicy::Accessory);

            let slot = APP_HANDLE.get_or_init(|| Mutex::new(None));
            if let Ok(mut guard) = slot.lock() {
                *guard = Some(app.handle().clone());
            }

            let init_lang = Lang::from_code_or_default(&settings.language);
            let menu = build_tray_menu(app.handle(), init_lang)?;
            let idle_icon = Image::from_bytes(TRAY_IDLE_PNG)?;

            let tray_builder = TrayIconBuilder::with_id("pandashot-tray")
                .tooltip(branding::PRODUCT_NAME)
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "quit" => app.exit(0),
                    "shot-area" => begin_area_shot(),
                    "shot-screen" => {
                        save_last_mode("screen");
                        trigger_shot_async(None, None);
                    }
                    "settings" => open_settings_window(),
                    _ => {}
                });
            #[cfg(target_os = "macos")]
            let _tray = tray_builder.icon_templated(idle_icon).build(app)?;
            #[cfg(not(target_os = "macos"))]
            let _tray = tray_builder.icon(idle_icon).build(app)?;

            #[cfg(any(target_os = "macos", target_os = "windows"))]
            native::set_language(init_lang.code());

            #[cfg(target_os = "windows")]
            native::set_reopen_handler(
                native::reopen_window_title_for(&config_dir_reopen),
                open_settings_window,
            );

            // Show floating Shot Button when enabled.
            apply_shot_button_from_state();

            // Register global shortcut (reports conflict and keeps running).
            if let Err(err) = register_shortcut_checked(&settings.shortcut) {
                eprintln!("WARNING: {err}");
                let rt = runtime();
                if let Ok(mut st) = rt.lock() {
                    st.shortcut_conflict = Some(err.clone());
                    st.last_message = Some(err);
                };
            }

            // Start 6 s preview auto-close timer monitor.
            start_preview_timer_thread();

            // If files remain in unsaved/ from an earlier run, surface recovery UI.
            let cfg_dir_now = runtime().lock().unwrap().config_dir.clone();
            // With the Shot Button off, nothing else would show that PandaShot is running.
            if test_control_dir.is_none()
                && (!settings.show_shot_button || !list_unsaved_pdfs(&cfg_dir_now).is_empty())
            {
                open_settings_window();
            }

            if let Some(ctrl_dir) = test_control_dir.clone() {
                start_test_control_loop(ctrl_dir);
            }

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while running PandaShot")
        .run(|_app, event| match event {
            // Opening PandaShot while it already runs: show something, as it has no Dock icon.
            #[cfg(target_os = "macos")]
            tauri::RunEvent::Reopen { .. } => open_settings_window(),
            // Closing the Settings window must not quit; only Quit does (it sets a code).
            tauri::RunEvent::ExitRequested { code: None, api, .. } => api.prevent_exit(),
            _ => {}
        });
}

#[cfg(all(test, target_os = "windows"))]
mod win_tray_tests {
    use super::{TRAY_BUSY_PNG, TRAY_IDLE_PNG};

    fn contrast_fraction(png_bytes: &[u8], bg: u8) -> f64 {
        let mut dec = png::Decoder::new(std::io::Cursor::new(png_bytes));
        dec.set_transformations(png::Transformations::EXPAND);
        let mut reader = dec.read_info().expect("tray png info");
        let mut buf = vec![0u8; reader.output_buffer_size().unwrap()];
        let info = reader.next_frame(&mut buf).expect("tray png frame");
        let raw = &buf[..info.buffer_size()];
        let mut strong = 0usize;
        let mut total = 0usize;
        for px in raw.chunks_exact(4) {
            let a = px[3] as f64 / 255.0;
            let lum = 0.299 * px[0] as f64 + 0.587 * px[1] as f64 + 0.114 * px[2] as f64;
            let comp = lum * a + (bg as f64) * (1.0 - a);
            if (comp - bg as f64).abs() >= 80.0 {
                strong += 1;
            }
            total += 1;
        }
        strong as f64 / total.max(1) as f64
    }

    #[test]
    fn windows_tray_icons_visible_on_light_and_dark_taskbars() {
        assert_ne!(TRAY_IDLE_PNG, TRAY_BUSY_PNG);
        for (name, bytes) in [("idle", TRAY_IDLE_PNG), ("busy", TRAY_BUSY_PNG)] {
            let on_dark = contrast_fraction(bytes, 0);
            let on_light = contrast_fraction(bytes, 255);
            assert!(
                on_dark >= 0.20,
                "{name} Windows tray icon too faint on dark taskbar (contrast fraction {on_dark:.3})"
            );
            assert!(
                on_light >= 0.20,
                "{name} Windows tray icon too faint on light taskbar (contrast fraction {on_light:.3})"
            );
        }
    }
}
