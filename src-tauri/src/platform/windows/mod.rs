pub mod export_image;
pub mod page_check;
pub mod ui_panels;

use std::ffi::OsStr;
use std::os::windows::ffi::OsStrExt;
use std::path::Path;
use std::sync::Mutex;

use windows::core::PCWSTR;
use windows::Win32::Foundation::{ERROR_ALREADY_EXISTS, GetLastError, LPARAM, WPARAM};
use windows::Win32::System::Threading::CreateMutexW;
use windows::Win32::UI::HiDpi::{
    SetProcessDpiAwarenessContext, DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
};
use windows::Win32::UI::WindowsAndMessaging::{FindWindowW, PostMessageW};

pub use export_image::export_image;
pub use page_check::{page_difference, words_in_place};
pub use ui_panels::{
    apply_exclude_from_capture, choose_folder, copy_pdf_file, hide_preview, hide_test_panel,
    hide_toolbar, pump_events, register_hotkey, set_language, set_preview_note, set_reopen_handler,
    set_save_format, set_shot_button, show_area_overlay, show_error, show_preview,
    show_test_panel, show_toolbar, test_ui, trash_file, ui_state_json, unregister_hotkey,
    update_preview_path, WM_APP_REOPEN,
};

static INSTANCE_MUTEX: Mutex<Option<isize>> = Mutex::new(None);

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(Some(0)).collect()
}

fn config_hash(config_dir: &Path) -> u64 {
    let mut h: u64 = 14695981039346656037;
    for b in config_dir.display().to_string().to_lowercase().as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(1099511628211);
    }
    h
}

pub fn reopen_window_title_for(config_dir: &Path) -> String {
    format!(
        "PandaShotReopen-{}-{:016x}",
        crate::branding::BUNDLE_ID,
        config_hash(config_dir)
    )
}

/// Enables PerMonitorV2 DPI awareness before any Windows API or Tauri window is created.
pub fn init_process() {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    }
}

/// Checks whether another PandaShot instance is already running for `config_dir`.
/// If so, signals it to open Settings and returns `true` so this second process can exit.
pub fn try_reopen_existing(config_dir: &Path) -> bool {
    let h = config_hash(config_dir);
    let mutex_name = to_wide(&format!(
        "Local\\{}.inst.{:016x}",
        crate::branding::BUNDLE_ID,
        h
    ));
    let handle = unsafe { CreateMutexW(None, false, PCWSTR(mutex_name.as_ptr())) };
    let Ok(handle) = handle else {
        return false;
    };
    let already = unsafe { GetLastError() } == ERROR_ALREADY_EXISTS;
    if already {
        let title = to_wide(&reopen_window_title_for(config_dir));
        let cls = to_wide("PandaShotWinControlClass");
        if let Ok(hwnd) = unsafe { FindWindowW(PCWSTR(cls.as_ptr()), PCWSTR(title.as_ptr())) } {
            if !hwnd.is_invalid() {
                unsafe {
                    let _ = PostMessageW(hwnd, WM_APP_REOPEN, WPARAM(0), LPARAM(0));
                }
            }
        }
        return true;
    }
    *INSTANCE_MUTEX.lock().unwrap() = Some(handle.0 as isize);
    false
}
