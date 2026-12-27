pub mod branding;
pub mod capture;
pub mod cli;
pub mod export;
pub mod hotkey;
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
use crate::capture::macos::MacosCaptureBackend;
use crate::capture::CaptureBackend;
use crate::naming::{move_file_no_overwrite, move_file_to_chosen_path, rename_pdf_safe};
use crate::ocr::tesseract::TesseractOcrEngine;
use crate::preview_timer::{PreviewTimerState, PREVIEW_AUTO_CLOSE_SECS};
use crate::settings::{
    default_config_dir, list_unsaved_pdfs, load_settings, save_settings, unsaved_dir_path,
    AppSettings,
};
use crate::shot::{AreaRectPt, ShotOutcome};
use crate::ui_state::{quartz_monitor_to_appkit, resolve_button_position, toolbar_position};

const TRAY_IDLE_PNG: &[u8] = include_bytes!("../icons/tray-idle.png");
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
                let _ = tray.set_icon_templated(Some(icon));
            }
        }
    }
}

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
        platform::macos::set_shot_button(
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
    #[cfg(target_os = "macos")]
    {
        let raw = platform::macos::ui_state_json();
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
        platform::macos::show_toolbar(tx, ty, &last_mode, on_toolbar_mode_chosen);
    }
}

fn show_preview_ui(pdf_path: &str, warning: &str) {
    #[cfg(target_os = "macos")]
    {
        let (_, def_mon, _) = monitors_appkit_and_default();
        let x = def_mon.0 + def_mon.2 - 480.0;
        let y = def_mon.1 + 88.0;
        let format = {
            let rt = runtime();
            let mut st = rt.lock().unwrap();
            st.current_preview_pdf = Some(PathBuf::from(pdf_path));
            st.preview_timer.show(Instant::now());
            st.settings.last_save_format.clone()
        };
        platform::macos::set_save_format(&format);
        platform::macos::show_preview(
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
    let folder = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        st.settings
            .last_save_folder
            .clone()
            .unwrap_or_else(|| st.settings.output_folder.clone())
    };
    let home = settings::home_dir().display().to_string();
    let short = match folder.strip_prefix(&home) {
        Some(rest) if rest.is_empty() || rest.starts_with('/') => format!("~{rest}"),
        _ => folder,
    };
    #[cfg(target_os = "macos")]
    platform::macos::set_preview_note(&format!("Save goes to {short}"), false);
}

fn register_shortcut_checked(spec: &str) -> Result<(), String> {
    let (keycode, mods) = hotkey::parse_shortcut_macos(spec)?;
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
    #[cfg(target_os = "macos")]
    {
        let status = platform::macos::register_hotkey(keycode, mods, on_global_hotkey);
        if status != 0 {
            let msg = format!(
                "Shortcut '{spec}' is already in use by another app (OSStatus {status})."
            );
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
    let backend = MacosCaptureBackend::bundled(stop_log);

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
                    st.last_message = Some(format!("Saved {}", outcome.pdf_path));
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
            #[cfg(target_os = "macos")]
            if show_preview {
                platform::macos::show_error(&msg, err.is_permission_denied());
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
    let text = shot::add_text(&TesseractOcrEngine::bundled(), job);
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
            #[cfg(target_os = "macos")]
            Some(shown) if shown == path => platform::macos::set_preview_note(&warning, true),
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

#[cfg(target_os = "macos")]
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
        if let Ok(monitors) = backend.list_monitors() {
            let (px, py) = backend.pointer_location().unwrap_or((0.0, 0.0));
            if let Some(mon) = select_monitor_for_point(&monitors, px, py) {
                *AREA_MONITOR.lock().unwrap() = Some(mon.id);
                platform::macos::show_area_overlay(
                    mon.origin_x,
                    mon.origin_y,
                    mon.width_pt,
                    mon.height_pt,
                    on_area_selected,
                );
            }
        }
    }
}

#[cfg(target_os = "macos")]
extern "C" fn on_shot_button_click() {
    open_toolbar_ui();
}

#[cfg(target_os = "macos")]
extern "C" fn on_shot_button_turn_off() {
    platform::macos::hide_toolbar();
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
    #[cfg(target_os = "macos")]
    platform::macos::set_save_format(format);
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
    #[cfg(target_os = "macos")]
    platform::macos::hide_preview();
}

/// Save As in an image format: writes a copy to `dest`; the PDF stays where it is.
fn export_preview_as(
    src: &std::path::Path,
    dest: &std::path::Path,
    format: export::ImageFormat,
) -> Result<(), String> {
    let result = export::export_image(src, dest, format);
    let (msg, failed) = match &result {
        Ok(()) => {
            remember_save_format(format.id());
            (format!("Saved a copy: {}. The PDF is kept.", dest.display()), false)
        }
        Err(err) => (format!("Could not save the picture ({err}). The PDF is kept."), true),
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
        #[cfg(target_os = "macos")]
        platform::macos::set_preview_note(&msg, true);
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
    let still_shown = {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        let shown = st.current_preview_pdf.as_deref() == Some(src);
        if result.is_ok() {
            st.last_message = Some(format!("Saved {}", dest.display()));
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
            let msg = format!("Could not save there ({err}). The PDF is still in its first folder.");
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
    let (cur, folder) = {
        let rt = runtime();
        let st = rt.lock().unwrap();
        (
            st.current_preview_pdf.clone(),
            st.settings.last_save_folder.clone().map(PathBuf::from),
        )
    };
    let cur = cur.ok_or_else(|| "No active preview PDF".to_string())?;
    let result = match folder {
        Some(dir) if cur.parent() != Some(dir.as_path()) => {
            if dir.is_dir() {
                shot::move_tracked(&cur, || move_file_no_overwrite(&cur, &dir))
                    .map_err(|e| format!("Could not save to {} ({e}). Use Save As.", dir.display()))
            } else {
                Err(format!("{} is not there any more. Use Save As.", dir.display()))
            }
        }
        _ => Ok(cur.clone()),
    };
    let rt = runtime();
    match result {
        Ok(path) => {
            {
                let mut st = rt.lock().unwrap();
                st.last_message = Some(format!("Saved {}", path.display()));
                st.preview_timer.close();
                st.current_preview_pdf = None;
            }
            #[cfg(target_os = "macos")]
            platform::macos::hide_preview();
            Ok(path)
        }
        Err(msg) => {
            rt.lock().unwrap().last_message = Some(msg.clone());
            #[cfg(target_os = "macos")]
            platform::macos::set_preview_note(&msg, true);
            Err(msg)
        }
    }
}

#[cfg(target_os = "macos")]
extern "C" fn on_preview_save_as(src_ptr: *const c_char, dest_ptr: *const c_char) {
    use std::os::unix::ffi::OsStrExt;
    if src_ptr.is_null() || dest_ptr.is_null() {
        return;
    }
    let to_path = |p| {
        PathBuf::from(std::ffi::OsStr::from_bytes(
            unsafe { CStr::from_ptr(p) }.to_bytes(),
        ))
    };
    let (src, dest) = (to_path(src_ptr), to_path(dest_ptr));
    let work = move || {
        if let Err(msg) = save_preview_as(&src, &dest) {
            eprintln!("ERROR: {msg}");
        }
    };
    // Encoding a whole screen takes a moment: keep the interface responsive.
    if export::ImageFormat::from_path(&to_path(dest_ptr)).is_some() {
        thread::spawn(work);
    } else {
        work();
    }
}

#[cfg(target_os = "macos")]
extern "C" fn on_shot_button_moved(x: f64, y: f64) {
    let rt = runtime();
    if let Ok(mut st) = rt.lock() {
        st.settings.shot_button_pos = Some([x.round(), y.round()]);
        let _ = save_settings(&st.config_dir, &st.settings);
    };
}

#[cfg(target_os = "macos")]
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

#[cfg(target_os = "macos")]
extern "C" fn on_global_hotkey() {
    open_toolbar_ui();
}

#[cfg(target_os = "macos")]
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
        if let Ok(new_path) = shot::move_tracked(&cur, || rename_pdf_safe(&cur, &new_name)) {
            let p_str = new_path.display().to_string();
            {
                let rt = runtime();
                if let Ok(mut st) = rt.lock() {
                    st.current_preview_pdf = Some(new_path);
                    st.last_message = Some(format!("Renamed to {p_str}"));
                };
            }
            platform::macos::update_preview_path(&p_str);
        }
    }
}

#[cfg(target_os = "macos")]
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
            "save_as_end" => st.preview_timer.set_renaming(false, Instant::now()),
            "delete" | "close" => {
                st.preview_timer.close();
                st.current_preview_pdf = None;
            }
            _ => {}
        }
    };
}

#[cfg(target_os = "macos")]
extern "C" fn on_preview_hover(hovered: i32) {
    let rt = runtime();
    if let Ok(mut st) = rt.lock() {
        st.preview_timer.set_hovered(hovered != 0, Instant::now());
    };
}

fn open_settings_window() {
    if let Some(app) = app_handle() {
        if let Some(win) = app.get_webview_window("settings") {
            let _ = win.show();
            let _ = win.set_focus();
            return;
        }
        let _ = WebviewWindowBuilder::new(&app, "settings", WebviewUrl::App("index.html".into()))
            .title(format!("{} Settings", branding::PRODUCT_NAME))
            .inner_size(520.0, 460.0)
            .resizable(false)
            .build();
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
    let trimmed = path.trim();
    if trimmed.is_empty() {
        return Err("Folder path cannot be empty.".to_string());
    }
    let folder = settings::full_folder_path(trimmed)?.display().to_string();
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.last_message = Some(format!("Output folder set to {folder}"));
        st.settings.output_folder = folder;
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    Ok(build_view_state())
}

#[tauri::command]
fn choose_output_folder() -> Result<SettingsViewState, String> {
    #[cfg(target_os = "macos")]
    {
        if let Some(chosen) = platform::macos::choose_folder() {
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
        st.settings.shortcut = trimmed.clone();
        st.shortcut_conflict = None;
        st.last_message = Some(format!("Shortcut updated to {trimmed}"));
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    Ok(build_view_state())
}

#[tauri::command]
fn set_show_shot_button(show: bool) -> Result<SettingsViewState, String> {
    {
        let rt = runtime();
        let mut st = rt.lock().unwrap();
        st.settings.show_shot_button = show;
        st.last_message = Some(if show {
            "Shot Button shown.".to_string()
        } else {
            "Shot Button hidden.".to_string()
        });
        save_settings(&st.config_dir, &st.settings).map_err(|e| e.to_string())?;
    }
    apply_shot_button_from_state();
    Ok(build_view_state())
}

/// Asks for a folder and moves the PDFs from `unsaved/` there. Cancel changes nothing.
#[tauri::command]
fn recover_unsaved() -> Result<SettingsViewState, String> {
    #[cfg(target_os = "macos")]
    if let Some(chosen) = platform::macos::choose_folder() {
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
        st.settings.output_folder = dest.display().to_string();
        st.unsaved_banner_dismissed = false;
        st.last_message = Some(format!("Moved {} saved PDF(s) to {}", moved.len(), dest.display()));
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
            #[cfg(target_os = "macos")]
            platform::macos::hide_preview();
        }
        show_saved_web_page();
    });
}

/// Shows the preview for a web page that Chrome's Cmd+P has just saved.
fn show_saved_web_page() {
    let cfg_dir = runtime().lock().unwrap().config_dir.clone();
    if let Some(pdf) = page_host::take_saved_page(&cfg_dir) {
        let pdf = pdf.display().to_string();
        runtime().lock().unwrap().last_message = Some(format!("Saved {pdf}"));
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
                #[cfg(target_os = "macos")]
                { platform::macos::ui_state_json() }
                #[cfg(not(target_os = "macos"))]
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
            #[cfg(target_os = "macos")]
            platform::macos::hide_toolbar();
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
                        runtime().lock().unwrap().current_preview_pdf = Some(np);
                        #[cfg(target_os = "macos")]
                        platform::macos::update_preview_path(&s);
                        json!({ "ok": true, "pdf_path": s })
                    }
                    Err(e) => json!({ "ok": false, "error": e.to_string() }),
                },
                None => json!({ "ok": false, "error": "No active preview PDF" }),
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
            #[cfg(target_os = "macos")]
            platform::macos::test_ui(cmd.get("what").and_then(|v| v.as_str()).unwrap_or(""));
            json!({ "ok": true })
        }
        "preview_copy" => {
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur {
                Some(p) => {
                    let s = p.display().to_string();
                    #[cfg(target_os = "macos")]
                    let ok = platform::macos::copy_pdf_file(&s);
                    #[cfg(not(target_os = "macos"))]
                    let ok = false;
                    json!({ "ok": ok, "pdf_path": s })
                }
                None => json!({ "ok": false, "error": "No active preview PDF" }),
            }
        }
        "preview_delete" => {
            let cur = runtime().lock().unwrap().current_preview_pdf.clone();
            match cur {
                Some(p) => {
                    let s = p.display().to_string();
                    #[cfg(target_os = "macos")]
                    let trashed_path = platform::macos::trash_file(&s);
                    #[cfg(not(target_os = "macos"))]
                    let trashed_path: Option<String> = None;
                    #[cfg(target_os = "macos")]
                    platform::macos::hide_preview();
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
    let (settings, settings_warning) = load_settings(&config_dir);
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

            let area_item =
                MenuItem::with_id(app, "shot-area", "Area Shot", true, None::<&str>)?;
            let screen_item =
                MenuItem::with_id(app, "shot-screen", "Screen Shot", true, None::<&str>)?;
            let settings_item =
                MenuItem::with_id(app, "settings", "Settings...", true, None::<&str>)?;
            let sep = PredefinedMenuItem::separator(app)?;
            let quit_item = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(
                app,
                &[&area_item, &screen_item, &settings_item, &sep, &quit_item],
            )?;
            let idle_icon = Image::from_bytes(TRAY_IDLE_PNG)?;

            let _tray = TrayIconBuilder::with_id("pandashot-tray")
                .icon_templated(idle_icon)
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
                })
                .build(app)?;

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
