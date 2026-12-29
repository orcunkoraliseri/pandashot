use std::collections::VecDeque;
use std::ffi::{CString, OsStr, OsString};
use std::os::raw::{c_char, c_double, c_int};
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::Path;
use std::sync::atomic::{AtomicIsize, Ordering};
use std::sync::{mpsc, Mutex, OnceLock};
use std::thread;
use std::time::Duration;

use serde_json::json;
use windows::core::{implement, w, PCWSTR};
use windows::Win32::Foundation::{
    COLORREF, HINSTANCE, HWND, LPARAM, LRESULT, POINT, RECT, SIZE, WPARAM,
};
use windows::Win32::Graphics::Gdi::{
    BeginPaint, CreateCompatibleDC, CreateDIBSection, CreateFontW, CreateSolidBrush, DeleteDC,
    DeleteObject, DrawTextW, EndPaint, FillRect, GetDC, InvalidateRect, ReleaseDC, SelectObject,
    SetBkMode, SetBrushOrgEx, SetStretchBltMode, SetTextColor, StretchDIBits, UpdateWindow,
    AC_SRC_ALPHA, AC_SRC_OVER, BI_RGB, BITMAPINFO, BITMAPINFOHEADER, BLENDFUNCTION,
    DIB_RGB_COLORS, DT_END_ELLIPSIS, DT_LEFT, DT_SINGLELINE, DT_VCENTER, HALFTONE, HBITMAP, HFONT,
    PAINTSTRUCT, SRCCOPY, TRANSPARENT,
};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize, CLSCTX_INPROC_SERVER,
    COINIT_APARTMENTTHREADED,
};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, OpenClipboard, SetClipboardData,
};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Memory::{GlobalAlloc, GlobalLock, GlobalUnlock, GMEM_MOVEABLE};
use windows::Win32::System::Ole::CF_HDROP;
use windows::Win32::UI::Controls::EM_SETREADONLY;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, RegisterHotKey, ReleaseCapture, SetCapture, SetFocus, TrackMouseEvent,
    UnregisterHotKey, HOT_KEY_MODIFIERS, MOD_NOREPEAT, TME_LEAVE, TRACKMOUSEEVENT, VK_ESCAPE,
    VK_LBUTTON, VK_RBUTTON, VK_RETURN,
};

const WM_MOUSELEAVE: u32 = 0x02A3;
const WM_SETCURSOR: u32 = 0x0020;
const WM_DPICHANGED: u32 = 0x02E0;
use windows::Win32::UI::Shell::Common::COMDLG_FILTERSPEC;
use windows::Win32::UI::Shell::{
    FileOpenDialog, FileSaveDialog, IFileDialog, IFileDialogEvents, IFileDialogEvents_Impl,
    IFileOpenDialog, IFileSaveDialog, SHFileOperationW, ShellExecuteW, DROPFILES,
    FDE_OVERWRITE_RESPONSE, FDE_SHAREVIOLATION_RESPONSE, FOS_FORCEFILESYSTEM, FOS_NOCHANGEDIR,
    FOS_OVERWRITEPROMPT, FOS_PATHMUSTEXIST, FOS_PICKFOLDERS, FOF_ALLOWUNDO, FOF_NOCONFIRMATION,
    FOF_WANTNUKEWARNING, FO_DELETE, SHFILEOPSTRUCTW, SIGDN_FILESYSPATH,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CallWindowProcW, CreateWindowExW, DefWindowProcW, DestroyWindow, DispatchMessageW,
    FindWindowW, GetClientRect, GetCursorPos, GetForegroundWindow, GetMessageW, GetWindowLongPtrW,
    GetWindowRect, GetWindowTextLengthW, GetWindowTextW, IsWindowVisible, KillTimer, LoadCursorW,
    PostMessageW, RegisterClassW, SendMessageW, SetForegroundWindow, SetTimer,
    SetWindowDisplayAffinity, SetWindowLongPtrW, SetWindowPos, SetWindowTextW, ShowWindow,
    TranslateMessage, UpdateLayeredWindow, BS_PUSHBUTTON, EN_KILLFOCUS, ES_AUTOHSCROLL,
    GWL_EXSTYLE, GWLP_WNDPROC, HWND_TOPMOST, IDCANCEL, IDC_ARROW, IDC_CROSS, IDC_HAND,
    MA_NOACTIVATE, MSG, SWP_NOACTIVATE, SWP_NOSIZE, SW_HIDE, SW_SHOW, SW_SHOWNA, ULW_ALPHA,
    WDA_EXCLUDEFROMCAPTURE, WM_APP, WM_CHAR, WM_CLOSE, WM_COMMAND, WM_ERASEBKGND, WM_HOTKEY,
    WM_KEYDOWN, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MOUSEACTIVATE, WM_MOUSEMOVE, WM_PAINT,
    WM_RBUTTONUP, WM_SETFONT, WM_TIMER, WNDCLASSW, WS_BORDER, WS_CAPTION, WS_CHILD,
    WS_EX_LAYERED, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_POPUP, WS_SYSMENU,
    WS_VISIBLE,
};

use crate::branding;
use crate::capture::windows::enumerate_win_monitors;
use crate::i18n::{self, Lang};
use crate::platform::windows::export_image::{extract_shot_image_from_pdf, render_pdf_page_winrt};

#[allow(non_snake_case)]
const fn RGB(r: u8, g: u8, b: u8) -> u32 {
    (r as u32) | ((g as u32) << 8) | ((b as u32) << 16)
}

const ICON_SOURCE_PNG: &[u8] = include_bytes!("../../../icon-source.png");

const WM_APP_CMD: u32 = WM_APP + 1;
pub const WM_APP_REOPEN: u32 = WM_APP + 2;

const HOTKEY_ID_MAIN_A: i32 = 10;
const HOTKEY_ID_MAIN_B: i32 = 11;
const HOTKEY_ID_TB_ENTER: i32 = 2;
const HOTKEY_ID_TB_ESC: i32 = 3;

const TIMER_TB_WATCH: usize = 101;
const TIMER_TB_TIMEOUT: usize = 102;
const TIMER_PV_HOVER: usize = 103;

const BTN_TB_AREA: isize = 201;
const BTN_TB_SCREEN: isize = 202;

const CTRL_PV_EDIT: isize = 300;
const BTN_PV_OPEN: isize = 301;
const BTN_PV_SAVE: isize = 302;
const BTN_PV_SAVE_AS: isize = 303;
const BTN_PV_RENAME: isize = 304;
const BTN_PV_COPY: isize = 305;
const BTN_PV_DELETE: isize = 306;

const BTN_TO_CONFIRM: isize = 401;
const BTN_TO_CANCEL: isize = 402;
const BTN_ERR_OK: isize = 501;

type VoidCb = extern "C" fn();
type MoveCb = extern "C" fn(c_double, c_double);
type StrCb = extern "C" fn(*const c_char);
type BoolCb = extern "C" fn(c_int);
type SaveAsCb = extern "C" fn(*const c_char, *const c_char);
type AreaCb = extern "C" fn(c_int, c_double, c_double, c_double, c_double);

fn to_wide(s: &str) -> Vec<u16> {
    OsStr::new(s).encode_wide().chain(Some(0)).collect()
}

fn from_wide(buf: &[u16]) -> String {
    let nul = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    OsString::from_wide(&buf[..nul])
        .to_string_lossy()
        .into_owned()
}

fn hwnd_u32(h: Option<HWND>) -> u32 {
    h.map(|w| w.0 as usize as u32).unwrap_or(0)
}

fn is_visible(h: Option<HWND>) -> bool {
    h.map(|w| unsafe { IsWindowVisible(w).as_bool() })
        .unwrap_or(false)
}

pub fn apply_exclude_from_capture(hwnd: HWND) {
    if let Err(err) = unsafe { SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE) } {
        eprintln!("WARNING: SetWindowDisplayAffinity failed for hwnd {:?}: {err}", hwnd);
    }
}

fn primary_scale() -> f64 {
    enumerate_win_monitors()
        .into_iter()
        .find(|m| m.info.is_main)
        .map(|m| m.info.scale)
        .unwrap_or(1.0)
}

fn scale_for_point(x: i32, y: i32) -> f64 {
    let mons = enumerate_win_monitors();
    mons.iter()
        .find(|m| {
            x >= m.phys_left
                && x < m.phys_left + m.phys_w
                && y >= m.phys_top
                && y < m.phys_top + m.phys_h
        })
        .or_else(|| mons.iter().find(|m| m.info.is_main))
        .map(|m| m.info.scale)
        .unwrap_or(1.0)
}

fn make_font(height_px: i32, bold: bool) -> HFONT {
    unsafe {
        CreateFontW(
            -height_px,
            0,
            0,
            0,
            if bold { 600 } else { 400 },
            0,
            0,
            0,
            1,
            0,
            0,
            5,
            0,
            w!("Segoe UI"),
        )
    }
}

// =========================================================================
// Shared live dialog tracking (for Save As running on its own STA thread)
// =========================================================================
#[derive(Default)]
struct LiveSaveDialog {
    opening: bool,
    visible: bool,
    name: String,
    hwnd: isize,
    pending_format_idx: Option<usize>,
}

static SAVE_DIALOG_STATE: OnceLock<Mutex<LiveSaveDialog>> = OnceLock::new();
static PREVIEW_ORIG_EDIT_PROC: AtomicIsize = AtomicIsize::new(0);

fn save_dialog_state() -> &'static Mutex<LiveSaveDialog> {
    SAVE_DIALOG_STATE.get_or_init(|| Mutex::new(LiveSaveDialog::default()))
}

static REOPEN_CALLBACK: OnceLock<Mutex<Option<Box<dyn Fn() + Send + Sync>>>> = OnceLock::new();
static REOPEN_WINDOW_TITLE: OnceLock<Mutex<Option<String>>> = OnceLock::new();

pub fn set_reopen_handler<F: Fn() + Send + Sync + 'static>(window_title: String, cb: F) {
    *REOPEN_WINDOW_TITLE.get_or_init(|| Mutex::new(None)).lock().unwrap() = Some(window_title.clone());
    *REOPEN_CALLBACK.get_or_init(|| Mutex::new(None)).lock().unwrap() = Some(Box::new(cb));
    // Ensure UI thread starts and updates its control window title so FindWindowW finds it.
    send_cmd(UiCmd::SetReopenTitle(window_title));
}

// =========================================================================
// Save As format helpers (matching macOS save_formats / apply_save_format)
// =========================================================================
const SAVE_FORMATS: [(&str, &str, &str, &[&str]); 4] = [
    ("pdf", "PDF (searchable)", "*.pdf", &["pdf"]),
    ("png", "PNG", "*.png", &["png"]),
    ("jpeg", "JPEG", "*.jpeg;*.jpg", &["jpeg", "jpg"]),
    ("tiff", "TIFF", "*.tiff;*.tif", &["tiff", "tif"]),
];

fn format_index_for_id(id: &str) -> usize {
    SAVE_FORMATS
        .iter()
        .position(|(fid, _, _, _)| fid.eq_ignore_ascii_case(id))
        .unwrap_or(0)
}

fn replace_known_extension(name: &str, format_idx: usize) -> String {
    let chosen = &SAVE_FORMATS[format_idx.min(SAVE_FORMATS.len() - 1)];
    let mut stem = name;
    if let Some((base, ext)) = name.rsplit_once('.') {
        let ext_lc = ext.to_ascii_lowercase();
        let known = SAVE_FORMATS
            .iter()
            .any(|(_, _, _, exts)| exts.iter().any(|e| *e == ext_lc));
        if known {
            stem = base;
        }
    }
    format!("{stem}.{}", chosen.3[0])
}

#[implement(IFileDialogEvents)]
struct SaveDialogEvents {
    current_name: Mutex<String>,
    last_idx: Mutex<usize>,
}

impl IFileDialogEvents_Impl for SaveDialogEvents_Impl {
    fn OnFileOk(&self, _pfd: Option<&IFileDialog>) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnFolderChanging(
        &self,
        _pfd: Option<&IFileDialog>,
        _psi: Option<&windows::Win32::UI::Shell::IShellItem>,
    ) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnFolderChange(&self, _pfd: Option<&IFileDialog>) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnSelectionChange(&self, _pfd: Option<&IFileDialog>) -> windows::core::Result<()> {
        Ok(())
    }
    fn OnShareViolation(
        &self,
        _pfd: Option<&IFileDialog>,
        _psi: Option<&windows::Win32::UI::Shell::IShellItem>,
    ) -> windows::core::Result<FDE_SHAREVIOLATION_RESPONSE> {
        Ok(windows::Win32::UI::Shell::FDESVR_DEFAULT)
    }
    fn OnTypeChange(&self, pfd: Option<&IFileDialog>) -> windows::core::Result<()> {
        if let Some(dlg) = pfd {
            if let Ok(idx1) = unsafe { dlg.GetFileTypeIndex() } {
                let idx = (idx1 as usize).saturating_sub(1).min(SAVE_FORMATS.len() - 1);
                {
                    let mut prev = self.last_idx.lock().unwrap();
                    if *prev == idx {
                        return Ok(());
                    }
                    *prev = idx;
                }
                let cur = unsafe { dlg.GetFileName() }
                    .ok()
                    .and_then(|pw| {
                        let s = unsafe { pw.to_string() }.ok();
                        unsafe { CoTaskMemFree(Some(pw.0 as *const _)) };
                        s
                    })
                    .unwrap_or_else(|| self.current_name.lock().unwrap().clone());
                let updated = replace_known_extension(&cur, idx);
                let w_name = to_wide(&updated);
                let _ = unsafe { dlg.SetFileName(PCWSTR(w_name.as_ptr())) };
                let w_ext = to_wide(SAVE_FORMATS[idx].3[0]);
                let _ = unsafe { dlg.SetDefaultExtension(PCWSTR(w_ext.as_ptr())) };
                *self.current_name.lock().unwrap() = updated.clone();
                if let Ok(mut st) = save_dialog_state().lock() {
                    st.name = updated;
                }
            }
        }
        Ok(())
    }
    fn OnOverwrite(
        &self,
        _pfd: Option<&IFileDialog>,
        _psi: Option<&windows::Win32::UI::Shell::IShellItem>,
    ) -> windows::core::Result<FDE_OVERWRITE_RESPONSE> {
        Ok(windows::Win32::UI::Shell::FDEOR_DEFAULT)
    }
}

// =========================================================================
// UI thread state and commands
// =========================================================================
enum UiCmd {
    SetReopenTitle(String),
    RegisterHotkey {
        vk: u32,
        mods: u32,
        cb: VoidCb,
        reply: mpsc::SyncSender<i32>,
    },
    UnregisterHotkey,
    SetShotButton {
        visible: bool,
        x: f64,
        y: f64,
        click_cb: VoidCb,
        move_cb: MoveCb,
        turn_off_cb: VoidCb,
    },
    ShowToolbar {
        x: f64,
        y: f64,
        selected_mode: String,
        mode_cb: StrCb,
    },
    HideToolbar,
    ShowPreview {
        pdf_path: String,
        warning: String,
        x: f64,
        y: f64,
        rename_cb: StrCb,
        action_cb: StrCb,
        hover_cb: BoolCb,
        save_as_cb: SaveAsCb,
    },
    HidePreview,
    SetSaveFormat(String),
    SetLanguage(Lang),
    SetPreviewNote {
        text: String,
        is_warning: bool,
    },
    UpdatePreviewPath(String),
    ShowAreaOverlay {
        phys_x: i32,
        phys_y: i32,
        phys_w: i32,
        phys_h: i32,
        scale: f64,
        cb: AreaCb,
    },
    ShowTestPanel {
        phys_x: i32,
        phys_y: i32,
        phys_w: i32,
        phys_h: i32,
        scale: f64,
        reply: mpsc::SyncSender<u32>,
    },
    HideTestPanel,
    ShowError {
        text: String,
        permission: bool,
    },
    ChooseFolder {
        reply: mpsc::SyncSender<Option<String>>,
    },
    UiStateJson {
        reply: mpsc::SyncSender<String>,
    },
    TestUi(String),
}

struct UiThreadHandle {
    ctrl_hwnd: isize,
    thread_id: thread::ThreadId,
    queue: Mutex<VecDeque<UiCmd>>,
}

static UI_THREAD: OnceLock<UiThreadHandle> = OnceLock::new();

// Single-threaded state owned exclusively by the Win32 UI thread.
struct UiState {
    hinstance: HINSTANCE,
    ctrl_hwnd: HWND,
    lang: Lang,

    // Hotkey state (alternating IDs so conflict keeps previous hotkey alive!)
    active_hk_id: Option<i32>,
    hotkey_cb: Option<VoidCb>,

    // Shot Button
    shot_btn_hwnd: Option<HWND>,
    shot_btn_scale: f64,
    shot_btn_dragging: bool,
    shot_btn_did_drag: bool,
    shot_btn_drag_start_cursor: POINT,
    shot_btn_drag_start_win: POINT,
    shot_btn_click_cb: Option<VoidCb>,
    shot_btn_move_cb: Option<MoveCb>,
    shot_btn_turn_off_cb: Option<VoidCb>,

    // Toolbar
    toolbar_hwnd: Option<HWND>,
    toolbar_area_btn: Option<HWND>,
    toolbar_screen_btn: Option<HWND>,
    toolbar_font: Option<HFONT>,
    toolbar_selected: String,
    toolbar_mode_cb: Option<StrCb>,
    toolbar_hotkeys_active: bool,
    toolbar_scale: f64,
    toolbar_prev_mouse_down: bool,

    // Preview
    preview_hwnd: Option<HWND>,
    preview_edit_hwnd: Option<HWND>,
    preview_btns: [Option<HWND>; 6],
    preview_font: Option<HFONT>,
    preview_pdf_path: String,
    preview_note: String,
    preview_note_is_warning: bool,
    preview_renaming: bool,
    preview_hovered: bool,
    preview_thumb_rgb: Option<(u32, u32, Vec<u8>)>,
    preview_scale: f64,
    preview_rename_cb: Option<StrCb>,
    preview_action_cb: Option<StrCb>,
    preview_hover_cb: Option<BoolCb>,
    preview_save_as_cb: Option<SaveAsCb>,
    save_format: String,

    // Area Overlay
    area_hwnd: Option<HWND>,
    area_cb: Option<AreaCb>,
    area_scale: f64,
    area_phys_w: i32,
    area_phys_h: i32,
    area_dragging: bool,
    area_start: POINT,
    area_cur: POINT,

    // Test visible magenta panel
    test_panel_hwnd: Option<HWND>,

    // Turn-off dialog & Error dialog
    turn_off_hwnd: Option<HWND>,
    turn_off_prior: Option<HWND>,
    turn_off_font: Option<HFONT>,
    turn_off_btns: [Option<HWND>; 2],
    turn_off_scale: f64,
    error_hwnd: Option<HWND>,
    error_prior: Option<HWND>,
    error_font: Option<HFONT>,
    error_ok_btn: Option<HWND>,
    error_scale: f64,
    error_text: String,

    // Cached icon pixels (RGBA)
    icon_rgba: Option<(u32, u32, Vec<u8>)>,
}

thread_local! {
    static UI_STATE: std::cell::RefCell<Option<UiState>> = const { std::cell::RefCell::new(None) };
}

fn with_ui_state<R>(f: impl FnOnce(&mut UiState) -> R) -> R {
    UI_STATE.with(|cell| {
        let mut borrow = cell.borrow_mut();
        f(borrow.as_mut().expect("UI state initialized"))
    })
}

fn ensure_ui_thread() -> &'static UiThreadHandle {
    UI_THREAD.get_or_init(|| {
        let (tx, rx) = mpsc::sync_channel::<(isize, thread::ThreadId)>(1);
        thread::Builder::new()
            .name("pandashot-win-ui".to_string())
            .spawn(move || run_ui_thread(tx))
            .expect("spawn win ui thread");
        let (ctrl_hwnd, thread_id) = rx.recv().expect("win ui thread ready");
        UiThreadHandle {
            ctrl_hwnd,
            thread_id,
            queue: Mutex::new(VecDeque::new()),
        }
    })
}

fn send_cmd(cmd: UiCmd) {
    let h = ensure_ui_thread();
    if thread::current().id() == h.thread_id {
        process_cmd(cmd);
        return;
    }
    h.queue.lock().unwrap().push_back(cmd);
    unsafe {
        let _ = PostMessageW(
            HWND(h.ctrl_hwnd as *mut _),
            WM_APP_CMD,
            WPARAM(0),
            LPARAM(0),
        );
    }
}

fn load_icon_rgba() -> Option<(u32, u32, Vec<u8>)> {
    let mut dec = png::Decoder::new(std::io::Cursor::new(ICON_SOURCE_PNG));
    dec.set_transformations(png::Transformations::EXPAND);
    let mut reader = dec.read_info().ok()?;
    let mut buf = vec![0u8; reader.output_buffer_size()?];
    let info = reader.next_frame(&mut buf).ok()?;
    let raw = &buf[..info.buffer_size()];
    let (w, h) = (info.width, info.height);
    let mut rgba = Vec::with_capacity((w * h * 4) as usize);
    match info.color_type {
        png::ColorType::Rgba => rgba.extend_from_slice(raw),
        png::ColorType::Rgb => {
            for px in raw.chunks_exact(3) {
                rgba.extend_from_slice(&[px[0], px[1], px[2], 255]);
            }
        }
        _ => return None,
    }
    // ICON_SOURCE_PNG is already a full-bleed rounded squircle with transparent corners (no macOS
    // icon.icns outer padding), so keep the full canvas intact.
    Some((w, h, rgba))
}

fn run_ui_thread(ready_tx: mpsc::SyncSender<(isize, thread::ThreadId)>) {
    unsafe {
        let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
    }
    let hinstance: HINSTANCE = unsafe { GetModuleHandleW(None).unwrap_or_default().into() };

    register_window_classes(hinstance);

    let init_title = REOPEN_WINDOW_TITLE
        .get()
        .and_then(|m| m.lock().ok())
        .and_then(|g| g.clone())
        .unwrap_or_else(|| "PandaShotWinControl".to_string());
    let w_title = to_wide(&init_title);
    let ctrl_hwnd = unsafe {
        CreateWindowExW(
            Default::default(),
            w!("PandaShotWinControlClass"),
            PCWSTR(w_title.as_ptr()),
            WS_POPUP,
            0,
            0,
            1,
            1,
            None,
            None,
            hinstance,
            None,
        )
    }
    .expect("create PandaShotWinControl");
    apply_exclude_from_capture(ctrl_hwnd);

    UI_STATE.with(|cell| {
        *cell.borrow_mut() = Some(UiState {
            hinstance,
            ctrl_hwnd,
            lang: Lang::from_code_or_default(&i18n::default_language()),
            active_hk_id: None,
            hotkey_cb: None,
            shot_btn_hwnd: None,
            shot_btn_scale: primary_scale(),
            shot_btn_dragging: false,
            shot_btn_did_drag: false,
            shot_btn_drag_start_cursor: POINT::default(),
            shot_btn_drag_start_win: POINT::default(),
            shot_btn_click_cb: None,
            shot_btn_move_cb: None,
            shot_btn_turn_off_cb: None,
            toolbar_hwnd: None,
            toolbar_area_btn: None,
            toolbar_screen_btn: None,
            toolbar_font: None,
            toolbar_selected: "screen".to_string(),
            toolbar_mode_cb: None,
            toolbar_hotkeys_active: false,
            toolbar_scale: primary_scale(),
            toolbar_prev_mouse_down: false,
            preview_hwnd: None,
            preview_edit_hwnd: None,
            preview_btns: [None; 6],
            preview_font: None,
            preview_pdf_path: String::new(),
            preview_note: String::new(),
            preview_note_is_warning: false,
            preview_renaming: false,
            preview_hovered: false,
            preview_thumb_rgb: None,
            preview_scale: primary_scale(),
            preview_rename_cb: None,
            preview_action_cb: None,
            preview_hover_cb: None,
            preview_save_as_cb: None,
            save_format: "pdf".to_string(),
            area_hwnd: None,
            area_cb: None,
            area_scale: 1.0,
            area_phys_w: 1,
            area_phys_h: 1,
            area_dragging: false,
            area_start: POINT::default(),
            area_cur: POINT::default(),
            test_panel_hwnd: None,
            turn_off_hwnd: None,
            turn_off_prior: None,
            turn_off_font: None,
            turn_off_btns: [None; 2],
            turn_off_scale: primary_scale(),
            error_hwnd: None,
            error_prior: None,
            error_font: None,
            error_ok_btn: None,
            error_scale: primary_scale(),
            error_text: String::new(),
            icon_rgba: load_icon_rgba(),
        });
    });

    let _ = ready_tx.send((ctrl_hwnd.0 as isize, thread::current().id()));

    let mut msg = MSG::default();
    unsafe {
        while GetMessageW(&mut msg, None, 0, 0).as_bool() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        CoUninitialize();
    }
}

fn register_window_classes(hinstance: HINSTANCE) {
    let classes: [(&str, unsafe extern "system" fn(HWND, u32, WPARAM, LPARAM) -> LRESULT, PCWSTR); 7] = [
        ("PandaShotWinControlClass", ctrl_wnd_proc, IDC_ARROW),
        ("PandaShotButtonClass", shot_btn_wnd_proc, IDC_HAND),
        ("PandaShotToolbarClass", toolbar_wnd_proc, IDC_ARROW),
        ("PandaShotPreviewClass", preview_wnd_proc, IDC_ARROW),
        ("PandaShotAreaOverlayClass", area_overlay_wnd_proc, IDC_CROSS),
        ("PandaShotTestPanelClass", test_panel_wnd_proc, IDC_ARROW),
        ("PandaShotDialogClass", dialog_wnd_proc, IDC_ARROW),
    ];
    for (name, proc_fn, cursor_id) in classes {
        let wname = to_wide(name);
        let wc = WNDCLASSW {
            lpfnWndProc: Some(proc_fn),
            hInstance: hinstance,
            hCursor: unsafe { LoadCursorW(None, cursor_id).unwrap_or_default() },
            lpszClassName: PCWSTR(wname.as_ptr()),
            ..Default::default()
        };
        unsafe {
            RegisterClassW(&wc);
        }
    }
}

fn drain_queue() {
    let Some(handle) = UI_THREAD.get() else { return };
    loop {
        let next = handle.queue.lock().unwrap().pop_front();
        match next {
            Some(cmd) => process_cmd(cmd),
            None => break,
        }
    }
}

fn process_cmd(cmd: UiCmd) {
    match cmd {
        UiCmd::SetReopenTitle(title) => {
            let hwnd = with_ui_state(|s| s.ctrl_hwnd);
            let wt = to_wide(&title);
            unsafe {
                let _ = SetWindowTextW(hwnd, PCWSTR(wt.as_ptr()));
            }
        }
        UiCmd::RegisterHotkey {
            vk,
            mods,
            cb,
            reply,
        } => {
            let st = with_ui_state(|s| {
                let new_id = match s.active_hk_id {
                    Some(HOTKEY_ID_MAIN_A) => HOTKEY_ID_MAIN_B,
                    _ => HOTKEY_ID_MAIN_A,
                };
                let ok = unsafe {
                    RegisterHotKey(s.ctrl_hwnd, new_id, HOT_KEY_MODIFIERS(mods | MOD_NOREPEAT.0), vk)
                };
                if ok.is_ok() {
                    if let Some(old_id) = s.active_hk_id {
                        unsafe {
                            let _ = UnregisterHotKey(s.ctrl_hwnd, old_id);
                        }
                    }
                    s.active_hk_id = Some(new_id);
                    s.hotkey_cb = Some(cb);
                    0
                } else {
                    1409 // ERROR_HOTKEY_ALREADY_REGISTERED
                }
            });
            let _ = reply.send(st);
        }
        UiCmd::UnregisterHotkey => {
            with_ui_state(|s| {
                if let Some(old_id) = s.active_hk_id.take() {
                    unsafe {
                        let _ = UnregisterHotKey(s.ctrl_hwnd, old_id);
                    }
                }
            });
        }
        UiCmd::SetShotButton {
            visible,
            x,
            y,
            click_cb,
            move_cb,
            turn_off_cb,
        } => {
            update_shot_button(visible, x, y, click_cb, move_cb, turn_off_cb);
        }
        UiCmd::ShowToolbar {
            x,
            y,
            selected_mode,
            mode_cb,
        } => {
            show_toolbar_impl(x, y, &selected_mode, mode_cb);
        }
        UiCmd::HideToolbar => close_toolbar_impl(),
        UiCmd::ShowPreview {
            pdf_path,
            warning,
            x,
            y,
            rename_cb,
            action_cb,
            hover_cb,
            save_as_cb,
        } => {
            show_preview_impl(
                &pdf_path,
                &warning,
                x,
                y,
                rename_cb,
                action_cb,
                hover_cb,
                save_as_cb,
            );
        }
        UiCmd::HidePreview => hide_preview_impl(),
        UiCmd::SetSaveFormat(fmt) => {
            with_ui_state(|s| s.save_format = fmt);
        }
        UiCmd::SetLanguage(lang) => {
            apply_language_to_windows(lang);
        }
        UiCmd::SetPreviewNote { text, is_warning } => {
            with_ui_state(|s| {
                s.preview_note = text;
                s.preview_note_is_warning = is_warning;
                if let Some(hwnd) = s.preview_hwnd {
                    unsafe {
                        let _ = InvalidateRect(hwnd, None, true);
                    }
                }
            });
        }
        UiCmd::UpdatePreviewPath(path) => {
            let edit_opt = with_ui_state(|s| {
                s.preview_pdf_path = path.clone();
                s.preview_edit_hwnd
            });
            if let Some(edit) = edit_opt {
                let fname = Path::new(&path)
                    .file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or(&path);
                let wname = to_wide(fname);
                unsafe {
                    let _ = SetWindowTextW(edit, PCWSTR(wname.as_ptr()));
                }
            }
        }
        UiCmd::ShowAreaOverlay {
            phys_x,
            phys_y,
            phys_w,
            phys_h,
            scale,
            cb,
        } => {
            show_area_overlay_impl(phys_x, phys_y, phys_w, phys_h, scale, cb);
        }
        UiCmd::ShowTestPanel {
            phys_x,
            phys_y,
            phys_w,
            phys_h,
            scale,
            reply,
        } => {
            let wid = show_test_panel_impl(phys_x, phys_y, phys_w, phys_h, scale);
            let _ = reply.send(wid);
        }
        UiCmd::HideTestPanel => {
            if let Some(h) = with_ui_state(|s| s.test_panel_hwnd.take()) {
                unsafe {
                    let _ = DestroyWindow(h);
                }
            }
        }
        UiCmd::ShowError { text, permission } => {
            show_error_dialog_impl(&text, permission);
        }
        UiCmd::ChooseFolder { reply } => {
            let chosen = open_folder_dialog_impl();
            let _ = reply.send(chosen);
        }
        UiCmd::UiStateJson { reply } => {
            let json_str = build_ui_state_json();
            let _ = reply.send(json_str);
        }
        UiCmd::TestUi(what) => {
            handle_test_ui(&what);
        }
    }
}

// =========================================================================
// Control Window Proc (messages & global hotkeys)
// =========================================================================
unsafe extern "system" fn ctrl_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_APP_CMD => {
            drain_queue();
            LRESULT(0)
        }
        WM_APP_REOPEN => {
            thread::spawn(|| {
                if let Some(lock) = REOPEN_CALLBACK.get() {
                    if let Ok(guard) = lock.lock() {
                        if let Some(ref cb) = *guard {
                            cb();
                        }
                    }
                }
            });
            LRESULT(0)
        }
        WM_HOTKEY => {
            let id = wparam.0 as i32;
            let (is_main, main_cb, tb_vis, tb_sel, tb_cb) = with_ui_state(|s| {
                (
                    s.active_hk_id == Some(id),
                    s.hotkey_cb,
                    is_visible(s.toolbar_hwnd),
                    s.toolbar_selected.clone(),
                    s.toolbar_mode_cb,
                )
            });
            if is_main {
                if let Some(cb) = main_cb {
                    cb();
                }
            } else if id == HOTKEY_ID_TB_ENTER && tb_vis {
                close_toolbar_impl();
                if let Some(cb) = tb_cb {
                    if let Ok(c) = CString::new(tb_sel) {
                        cb(c.as_ptr());
                    }
                }
            } else if id == HOTKEY_ID_TB_ESC && tb_vis {
                close_toolbar_impl();
            }
            LRESULT(0)
        }
        WM_TIMER => {
            if wparam.0 == TIMER_TB_TIMEOUT {
                close_toolbar_impl();
            } else if wparam.0 == TIMER_TB_WATCH {
                let mut should_close = false;
                with_ui_state(|s| {
                    if !is_visible(s.toolbar_hwnd) {
                        return;
                    }
                    let ldown = (GetAsyncKeyState(VK_LBUTTON.0 as i32) as u16 & 0x8000) != 0;
                    let rdown = (GetAsyncKeyState(VK_RBUTTON.0 as i32) as u16 & 0x8000) != 0;
                    let down = ldown || rdown;
                    if down && !s.toolbar_prev_mouse_down {
                        let mut pt = POINT::default();
                        if GetCursorPos(&mut pt).is_ok() {
                            if let Some(tb) = s.toolbar_hwnd {
                                let mut rc = RECT::default();
                                if GetWindowRect(tb, &mut rc).is_ok() {
                                    let inside_tb = pt.x >= rc.left
                                        && pt.x <= rc.right
                                        && pt.y >= rc.top
                                        && pt.y <= rc.bottom;
                                    let inside_btn = s.shot_btn_hwnd.map_or(false, |b| {
                                        let mut brc = RECT::default();
                                        GetWindowRect(b, &mut brc).is_ok()
                                            && pt.x >= brc.left
                                            && pt.x <= brc.right
                                            && pt.y >= brc.top
                                            && pt.y <= brc.bottom
                                    });
                                    if !inside_tb && !inside_btn {
                                        should_close = true;
                                    }
                                }
                            }
                        }
                    }
                    s.toolbar_prev_mouse_down = down;
                });
                if should_close {
                    close_toolbar_impl();
                }
            } else if wparam.0 == TIMER_PV_HOVER {
                let notify_leave = with_ui_state(|s| {
                    let inside = if let Some(pv) = s.preview_hwnd {
                        if IsWindowVisible(pv).as_bool() {
                            let mut pt = POINT::default();
                            let mut rc = RECT::default();
                            GetCursorPos(&mut pt).is_ok()
                                && GetWindowRect(pv, &mut rc).is_ok()
                                && pt.x >= rc.left
                                && pt.x <= rc.right
                                && pt.y >= rc.top
                                && pt.y <= rc.bottom
                        } else {
                            false
                        }
                    } else {
                        false
                    };
                    if !inside {
                        let _ = KillTimer(s.ctrl_hwnd, TIMER_PV_HOVER);
                        if s.preview_hovered {
                            s.preview_hovered = false;
                            s.preview_hover_cb
                        } else {
                            None
                        }
                    } else {
                        None
                    }
                });
                if let Some(cb) = notify_leave {
                    cb(0);
                }
            }
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Shot Button implementation (layered non-activating floating panda button)
// =========================================================================
fn shot_button_icon_rect(size_px: i32, scale: f64) -> (i32, i32, i32) {
    let pad_x = ((3.0 * scale).round() as i32).clamp(1, (size_px / 6).max(1));
    let icon_sz = (size_px - 2 * pad_x).max(1);
    let icon_x = pad_x;
    let icon_y = ((1.5 * scale).round() as i32).clamp(1, pad_x);
    (icon_x, icon_y, icon_sz)
}

fn render_shot_button_bgra(
    size_px: i32,
    scale: f64,
    icon: Option<&(u32, u32, Vec<u8>)>,
) -> Vec<u8> {
    if size_px <= 0 {
        return Vec::new();
    }
    let sz = size_px as usize;
    let mut pixels = vec![0u8; sz * sz * 4];

    if let Some((iw, ih, rgba)) = icon {
        if *iw > 0 && *ih > 0 {
            let iw_usize = *iw as usize;
            let ih_usize = *ih as usize;
            let (icon_x, icon_y, icon_sz) = shot_button_icon_rect(size_px, scale);
            let isz = icon_sz as usize;

            // Exact fractional area-average box filter in premultiplied RGBA float space
            // so downscaling is crisp with smooth anti-aliased edges and zero dark halo.
            let mut icon_pm = vec![[0.0f64; 4]; isz * isz];
            for y in 0..isz {
                let sy0 = (y as f64) * (ih_usize as f64) / (isz as f64);
                let sy1 = ((y + 1) as f64) * (ih_usize as f64) / (isz as f64);
                let iy0 = (sy0.floor() as usize).min(ih_usize - 1);
                let iy1 = (sy1.ceil() as usize).clamp(iy0 + 1, ih_usize);
                for x in 0..isz {
                    let sx0 = (x as f64) * (iw_usize as f64) / (isz as f64);
                    let sx1 = ((x + 1) as f64) * (iw_usize as f64) / (isz as f64);
                    let ix0 = (sx0.floor() as usize).min(iw_usize - 1);
                    let ix1 = (sx1.ceil() as usize).clamp(ix0 + 1, iw_usize);

                    let mut pr = 0.0f64;
                    let mut pg = 0.0f64;
                    let mut pb = 0.0f64;
                    let mut pa = 0.0f64;
                    let mut wsum = 0.0f64;
                    for iy in iy0..iy1 {
                        let wy = ((iy + 1) as f64).min(sy1) - (iy as f64).max(sy0);
                        if wy <= 0.0 {
                            continue;
                        }
                        let row_off = iy * iw_usize;
                        for ix in ix0..ix1 {
                            let wx = ((ix + 1) as f64).min(sx1) - (ix as f64).max(sx0);
                            if wx <= 0.0 {
                                continue;
                            }
                            let w = wx * wy;
                            let sidx = (row_off + ix) * 4;
                            let a = (rgba[sidx + 3] as f64) / 255.0;
                            pr += ((rgba[sidx] as f64) / 255.0) * a * w;
                            pg += ((rgba[sidx + 1] as f64) / 255.0) * a * w;
                            pb += ((rgba[sidx + 2] as f64) / 255.0) * a * w;
                            pa += a * w;
                            wsum += w;
                        }
                    }
                    if wsum > 0.0 {
                        icon_pm[y * isz + x] = [pr / wsum, pg / wsum, pb / wsum, pa / wsum];
                    }
                }
            }

            // Build soft Gaussian drop shadow from the resampled icon alpha, shifted down slightly.
            let shadow_dy = (1.2 * scale).round() as i32;
            let mut mask = vec![0.0f64; sz * sz];
            for y in 0..icon_sz {
                let dy = icon_y + y + shadow_dy;
                if dy < 0 || dy >= size_px {
                    continue;
                }
                for x in 0..icon_sz {
                    let dx = icon_x + x;
                    if dx < 0 || dx >= size_px {
                        continue;
                    }
                    mask[(dy as usize) * sz + (dx as usize)] =
                        icon_pm[(y as usize) * isz + (x as usize)][3];
                }
            }

            let sigma = (1.3 * scale).max(1.0);
            let radius = (sigma * 2.5).ceil() as i32;
            let mut kernel = Vec::with_capacity((2 * radius + 1) as usize);
            let mut ksum = 0.0f64;
            for k in -radius..=radius {
                let v = (-0.5 * ((k as f64) / sigma).powi(2)).exp();
                kernel.push(v);
                ksum += v;
            }
            for v in &mut kernel {
                *v /= ksum;
            }

            let mut tmp = vec![0.0f64; sz * sz];
            for y in 0..size_px {
                let row = (y as usize) * sz;
                for x in 0..size_px {
                    let mut acc = 0.0f64;
                    for (ki, &kv) in kernel.iter().enumerate() {
                        let sx = x + (ki as i32) - radius;
                        if sx >= 0 && sx < size_px {
                            acc += mask[row + (sx as usize)] * kv;
                        }
                    }
                    tmp[row + (x as usize)] = acc;
                }
            }
            let mut shadow = vec![0.0f64; sz * sz];
            for y in 0..size_px {
                for x in 0..size_px {
                    let mut acc = 0.0f64;
                    for (ki, &kv) in kernel.iter().enumerate() {
                        let sy = y + (ki as i32) - radius;
                        if sy >= 0 && sy < size_px {
                            acc += tmp[(sy as usize) * sz + (x as usize)] * kv;
                        }
                    }
                    let edge_dist = x.min(size_px - 1 - x).min(y).min(size_px - 1 - y);
                    let edge_taper = match edge_dist {
                        0 => 0.0,
                        1 => 0.5,
                        _ => 1.0,
                    };
                    shadow[(y as usize) * sz + (x as usize)] = acc * 0.28 * edge_taper;
                }
            }

            // Composite premultiplied icon OVER black drop shadow (Porter-Duff source-over).
            for y in 0..size_px {
                for x in 0..size_px {
                    let idx_px = (y as usize) * sz + (x as usize);
                    let [pr, pg, pb, pa] = if x >= icon_x
                        && x < icon_x + icon_sz
                        && y >= icon_y
                        && y < icon_y + icon_sz
                    {
                        icon_pm[((y - icon_y) as usize) * isz + ((x - icon_x) as usize)]
                    } else {
                        [0.0; 4]
                    };
                    let sa = shadow[idx_px];
                    let out_a = (pa + sa * (1.0 - pa)).clamp(0.0, 1.0);
                    let a_u8 = (out_a * 255.0).round().clamp(0.0, 255.0) as u8;
                    let r_u8 = ((pr * 255.0).round().clamp(0.0, 255.0) as u8).min(a_u8);
                    let g_u8 = ((pg * 255.0).round().clamp(0.0, 255.0) as u8).min(a_u8);
                    let b_u8 = ((pb * 255.0).round().clamp(0.0, 255.0) as u8).min(a_u8);
                    let didx = idx_px * 4;
                    pixels[didx] = b_u8;
                    pixels[didx + 1] = g_u8;
                    pixels[didx + 2] = r_u8;
                    pixels[didx + 3] = a_u8;
                }
            }
            return pixels;
        }
    }

    // Smooth anti-aliased dark circle fallback
    let c = size_px as f64 / 2.0;
    let rad = (c - 2.0).max(1.0);
    for y in 0..size_px {
        for x in 0..size_px {
            let dx = (x as f64 + 0.5) - c;
            let dy = (y as f64 + 0.5) - c;
            let dist = (dx * dx + dy * dy).sqrt();
            let cov = (rad + 0.5 - dist).clamp(0.0, 1.0);
            if cov > 0.0 {
                let a = (240.0 * cov).round().clamp(0.0, 255.0) as u8;
                let ch = ((40.0 * (a as f64) / 255.0).round().clamp(0.0, 255.0) as u8).min(a);
                let idx = ((y as usize) * sz + (x as usize)) * 4;
                pixels[idx] = ch;
                pixels[idx + 1] = ch;
                pixels[idx + 2] = ch;
                pixels[idx + 3] = a;
            }
        }
    }
    pixels
}

fn paint_shot_button_layered(
    hwnd: HWND,
    size_px: i32,
    scale: f64,
    icon: Option<&(u32, u32, Vec<u8>)>,
) {
    unsafe {
        let screen_dc = GetDC(None);
        let mem_dc = CreateCompatibleDC(screen_dc);
        let bmi = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: size_px,
                biHeight: -size_px, // top-down
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                ..Default::default()
            },
            ..Default::default()
        };
        let mut bits_ptr: *mut std::ffi::c_void = std::ptr::null_mut();
        let hbm: HBITMAP =
            CreateDIBSection(mem_dc, &bmi, DIB_RGB_COLORS, &mut bits_ptr, None, 0).unwrap_or_default();
        if !hbm.is_invalid() && !bits_ptr.is_null() {
            let old = SelectObject(mem_dc, hbm);
            let pixels =
                std::slice::from_raw_parts_mut(bits_ptr as *mut u8, (size_px * size_px * 4) as usize);
            let rendered = render_shot_button_bgra(size_px, scale, icon);
            if rendered.len() == pixels.len() {
                pixels.copy_from_slice(&rendered);
            } else {
                pixels.fill(0);
            }

            let pt_src = POINT { x: 0, y: 0 };
            let sz = SIZE {
                cx: size_px,
                cy: size_px,
            };
            let blend = BLENDFUNCTION {
                BlendOp: AC_SRC_OVER as u8,
                BlendFlags: 0,
                SourceConstantAlpha: 255,
                AlphaFormat: AC_SRC_ALPHA as u8,
            };
            let _ = UpdateLayeredWindow(
                hwnd,
                screen_dc,
                None,
                Some(&sz),
                mem_dc,
                Some(&pt_src),
                COLORREF(0),
                Some(&blend),
                ULW_ALPHA,
            );
            SelectObject(mem_dc, old);
            let _ = DeleteObject(hbm);
        }
        let _ = DeleteDC(mem_dc);
        ReleaseDC(None, screen_dc);
    }
}

fn update_shot_button(
    visible: bool,
    x: f64,
    y: f64,
    click_cb: VoidCb,
    move_cb: MoveCb,
    turn_off_cb: VoidCb,
) {
    let (hinstance, existing_hwnd, icon_clone) = with_ui_state(|s| {
        s.shot_btn_click_cb = Some(click_cb);
        s.shot_btn_move_cb = Some(move_cb);
        s.shot_btn_turn_off_cb = Some(turn_off_cb);
        (s.hinstance, s.shot_btn_hwnd, s.icon_rgba.clone())
    });

    if !visible {
        if let Some(h) = existing_hwnd {
            unsafe {
                let _ = ShowWindow(h, SW_HIDE);
            }
        }
        return;
    }

    let px = x.round() as i32;
    let py = y.round() as i32;
    let scale = scale_for_point(px, py);
    let size_px = (52.0 * scale).round() as i32;

    let hwnd = if let Some(h) = existing_hwnd {
        h
    } else {
        let h = unsafe {
            CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_LAYERED,
                w!("PandaShotButtonClass"),
                w!("PandaShot Button"),
                WS_POPUP,
                px,
                py,
                size_px,
                size_px,
                None,
                None,
                hinstance,
                None,
            )
        }
        .expect("create shot button");
        apply_exclude_from_capture(h);
        with_ui_state(|s| {
            s.shot_btn_hwnd = Some(h);
        });
        h
    };

    with_ui_state(|s| {
        s.shot_btn_scale = scale;
    });

    unsafe {
        let _ = SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            px,
            py,
            size_px,
            size_px,
            SWP_NOACTIVATE,
        );
    }
    paint_shot_button_layered(hwnd, size_px, scale, icon_clone.as_ref());
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOWNA);
    }
}

/// A hand slips a few pixels while clicking. Only a longer move is a drag (12 px at 100 % scale,
/// the same as `kDragStartDistance` on the Mac).
const SHOT_BTN_DRAG_START: f64 = 12.0;

fn is_shot_btn_drag(dx: i32, dy: i32, scale: f64) -> bool {
    f64::from(dx).hypot(f64::from(dy)) > SHOT_BTN_DRAG_START * scale
}

unsafe extern "system" fn shot_btn_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_MOUSEACTIVATE => LRESULT(MA_NOACTIVATE as isize),
        WM_LBUTTONDOWN => {
            let mut cur = POINT::default();
            let mut rc = RECT::default();
            let _ = GetCursorPos(&mut cur);
            let _ = GetWindowRect(hwnd, &mut rc);
            with_ui_state(|s| {
                s.shot_btn_dragging = true;
                s.shot_btn_did_drag = false;
                s.shot_btn_drag_start_cursor = cur;
                s.shot_btn_drag_start_win = POINT { x: rc.left, y: rc.top };
            });
            SetCapture(hwnd);
            LRESULT(0)
        }
        WM_MOUSEMOVE => {
            let dragging = with_ui_state(|s| s.shot_btn_dragging);
            if dragging {
                let mut cur = POINT::default();
                let _ = GetCursorPos(&mut cur);
                let move_to = with_ui_state(|s| {
                    let dx = cur.x - s.shot_btn_drag_start_cursor.x;
                    let dy = cur.y - s.shot_btn_drag_start_cursor.y;
                    if is_shot_btn_drag(dx, dy, s.shot_btn_scale) {
                        s.shot_btn_did_drag = true;
                    }
                    if s.shot_btn_did_drag {
                        Some((
                            s.shot_btn_drag_start_win.x + dx,
                            s.shot_btn_drag_start_win.y + dy,
                        ))
                    } else {
                        None
                    }
                });
                if let Some((nx, ny)) = move_to {
                    let _ = SetWindowPos(
                        hwnd,
                        HWND_TOPMOST,
                        nx,
                        ny,
                        0,
                        0,
                        SWP_NOACTIVATE | SWP_NOSIZE,
                    );
                }
            }
            LRESULT(0)
        }
        WM_LBUTTONUP => {
            let (was_dragging, did_drag, click_cb, move_cb, icon_clone) = with_ui_state(|s| {
                let w = s.shot_btn_dragging;
                let d = s.shot_btn_did_drag;
                s.shot_btn_dragging = false;
                s.shot_btn_did_drag = false;
                (w, d, s.shot_btn_click_cb, s.shot_btn_move_cb, s.icon_rgba.clone())
            });
            let _ = ReleaseCapture();
            if was_dragging {
                if did_drag {
                    let mut rc = RECT::default();
                    if GetWindowRect(hwnd, &mut rc).is_ok() {
                        let new_scale = scale_for_point(rc.left, rc.top);
                        let old_scale = with_ui_state(|s| {
                            let prev = s.shot_btn_scale;
                            s.shot_btn_scale = new_scale;
                            prev
                        });
                        if (new_scale - old_scale).abs() > 0.01 {
                            let size_px = (52.0 * new_scale).round() as i32;
                            let _ = SetWindowPos(
                                hwnd,
                                HWND_TOPMOST,
                                rc.left,
                                rc.top,
                                size_px,
                                size_px,
                                SWP_NOACTIVATE,
                            );
                            paint_shot_button_layered(hwnd, size_px, new_scale, icon_clone.as_ref());
                        }
                        if let Some(cb) = move_cb {
                            cb(rc.left as f64, rc.top as f64);
                        }
                    }
                } else if let Some(cb) = click_cb {
                    cb();
                }
            }
            LRESULT(0)
        }
        WM_DPICHANGED => {
            let new_dpi = (wparam.0 & 0xFFFF) as f64;
            let new_scale = if new_dpi > 0.0 { new_dpi / 96.0 } else { primary_scale() };
            let size_px = (52.0 * new_scale).round() as i32;
            let icon_clone = with_ui_state(|s| {
                s.shot_btn_scale = new_scale;
                s.icon_rgba.clone()
            });
            let suggested = lparam.0 as *const RECT;
            if !suggested.is_null() {
                let r = *suggested;
                let _ = SetWindowPos(
                    hwnd,
                    HWND_TOPMOST,
                    r.left,
                    r.top,
                    size_px,
                    size_px,
                    SWP_NOACTIVATE,
                );
            }
            paint_shot_button_layered(hwnd, size_px, new_scale, icon_clone.as_ref());
            LRESULT(0)
        }
        WM_RBUTTONUP => {
            show_turn_off_dialog_impl();
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Compact Toolbar (EXACTLY Area and Screen; Document hidden)
// =========================================================================
fn layout_toolbar(hwnd: HWND, scale: f64) {
    let (area_btn, screen_btn, lang, old_font) = with_ui_state(|s| {
        s.toolbar_scale = scale;
        (s.toolbar_area_btn, s.toolbar_screen_btn, s.lang, s.toolbar_font)
    });
    let new_font = make_font((14.0 * scale).round() as i32, true);
    let pad_x = (10.0 * scale).round() as i32;
    let pad_y = (9.0 * scale).round() as i32;
    let bw = (86.0 * scale).round() as i32;
    let bh = (32.0 * scale).round() as i32;
    let gap = (8.0 * scale).round() as i32;
    let tb_labels = i18n::toolbar_labels(lang);
    if let Some(btn) = area_btn {
        let wt = to_wide(tb_labels[0]);
        unsafe {
            let _ = SetWindowTextW(btn, PCWSTR(wt.as_ptr()));
            SendMessageW(btn, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
            let _ = SetWindowPos(btn, None, pad_x, pad_y, bw, bh, SWP_NOACTIVATE);
        }
    }
    if let Some(btn) = screen_btn {
        let wt = to_wide(tb_labels[1]);
        unsafe {
            let _ = SetWindowTextW(btn, PCWSTR(wt.as_ptr()));
            SendMessageW(btn, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
            let _ = SetWindowPos(btn, None, pad_x + bw + gap, pad_y, bw, bh, SWP_NOACTIVATE);
        }
    }
    with_ui_state(|s| {
        s.toolbar_font = Some(new_font);
    });
    if let Some(of) = old_font {
        unsafe {
            let _ = DeleteObject(of);
        }
    }
    unsafe {
        let _ = InvalidateRect(hwnd, None, true);
    }
}

fn show_toolbar_impl(x: f64, y: f64, selected_mode: &str, mode_cb: StrCb) {
    let sel = if selected_mode == "area" {
        "area".to_string()
    } else {
        "screen".to_string()
    };
    let px = x.round() as i32;
    let py = y.round() as i32;
    let scale = scale_for_point(px, py);
    let w = (200.0 * scale).round() as i32;
    let h = (50.0 * scale).round() as i32;

    let (hinstance, existing_hwnd, lang) = with_ui_state(|s| {
        s.toolbar_mode_cb = Some(mode_cb);
        s.toolbar_selected = sel;
        s.toolbar_scale = scale;
        (s.hinstance, s.toolbar_hwnd, s.lang)
    });

    let hwnd = if let Some(h_existing) = existing_hwnd {
        h_existing
    } else {
        let tb_labels = i18n::toolbar_labels(lang);
        let w_area = to_wide(tb_labels[0]);
        let w_screen = to_wide(tb_labels[1]);
        let hwnd = unsafe {
            CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                w!("PandaShotToolbarClass"),
                w!("PandaShot Toolbar"),
                WS_POPUP | WS_BORDER,
                px,
                py,
                w,
                h,
                None,
                None,
                hinstance,
                None,
            )
        }
        .expect("create toolbar");
        apply_exclude_from_capture(hwnd);

        let pad_x = (10.0 * scale).round() as i32;
        let pad_y = (9.0 * scale).round() as i32;
        let bw = (86.0 * scale).round() as i32;
        let bh = (32.0 * scale).round() as i32;
        let gap = (8.0 * scale).round() as i32;

        let area_btn = unsafe {
            CreateWindowExW(
                Default::default(),
                w!("BUTTON"),
                PCWSTR(w_area.as_ptr()),
                WS_CHILD | WS_VISIBLE | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(BS_PUSHBUTTON as u32),
                pad_x,
                pad_y,
                bw,
                bh,
                hwnd,
                windows::Win32::UI::WindowsAndMessaging::HMENU(BTN_TB_AREA as *mut _),
                hinstance,
                None,
            )
        }
        .expect("create Area btn");
        let screen_btn = unsafe {
            CreateWindowExW(
                Default::default(),
                w!("BUTTON"),
                PCWSTR(w_screen.as_ptr()),
                WS_CHILD | WS_VISIBLE | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(BS_PUSHBUTTON as u32),
                pad_x + bw + gap,
                pad_y,
                bw,
                bh,
                hwnd,
                windows::Win32::UI::WindowsAndMessaging::HMENU(BTN_TB_SCREEN as *mut _),
                hinstance,
                None,
            )
        }
        .expect("create Screen btn");
        with_ui_state(|s| {
            s.toolbar_area_btn = Some(area_btn);
            s.toolbar_screen_btn = Some(screen_btn);
            s.toolbar_hwnd = Some(hwnd);
        });
        hwnd
    };

    unsafe {
        let _ = SetWindowPos(hwnd, HWND_TOPMOST, px, py, w, h, SWP_NOACTIVATE);
    }
    layout_toolbar(hwnd, scale);
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOWNA);
    }

    with_ui_state(|s| unsafe {
        if !s.toolbar_hotkeys_active {
            let _ = RegisterHotKey(s.ctrl_hwnd, HOTKEY_ID_TB_ENTER, MOD_NOREPEAT, VK_RETURN.0 as u32);
            let _ = RegisterHotKey(s.ctrl_hwnd, HOTKEY_ID_TB_ESC, MOD_NOREPEAT, VK_ESCAPE.0 as u32);
            s.toolbar_hotkeys_active = true;
        }
        s.toolbar_prev_mouse_down = true;
        let _ = SetTimer(s.ctrl_hwnd, TIMER_TB_WATCH, 35, None);
        let _ = SetTimer(s.ctrl_hwnd, TIMER_TB_TIMEOUT, 15_000, None);
    });
}

fn close_toolbar_impl() {
    let tb_hwnd = with_ui_state(|s| unsafe {
        let _ = KillTimer(s.ctrl_hwnd, TIMER_TB_WATCH);
        let _ = KillTimer(s.ctrl_hwnd, TIMER_TB_TIMEOUT);
        if s.toolbar_hotkeys_active {
            let _ = UnregisterHotKey(s.ctrl_hwnd, HOTKEY_ID_TB_ENTER);
            let _ = UnregisterHotKey(s.ctrl_hwnd, HOTKEY_ID_TB_ESC);
            s.toolbar_hotkeys_active = false;
        }
        s.toolbar_hwnd
    });
    if let Some(h) = tb_hwnd {
        unsafe {
            let _ = ShowWindow(h, SW_HIDE);
        }
    }
}

unsafe extern "system" fn toolbar_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_MOUSEACTIVATE => LRESULT(MA_NOACTIVATE as isize),
        WM_ERASEBKGND => LRESULT(1),
        WM_PAINT => {
            let mut ps = PAINTSTRUCT::default();
            let hdc = BeginPaint(hwnd, &mut ps);
            let mut rc = RECT::default();
            let _ = GetClientRect(hwnd, &mut rc);
            let bg = CreateSolidBrush(COLORREF(RGB(26, 31, 41)));
            FillRect(hdc, &rc, bg);
            let _ = DeleteObject(bg);
            // Small blue highlight bar under the preselected button.
            let (sel, scale) = with_ui_state(|s| (s.toolbar_selected.clone(), s.toolbar_scale));
            let bar_h = (3.0 * scale).round().max(2.0) as i32;
            let pad_x = (10.0 * scale).round() as i32;
            let bw = (86.0 * scale).round() as i32;
            let gap = (8.0 * scale).round() as i32;
            let bar_x = if sel == "area" { pad_x } else { pad_x + bw + gap };
            let bar_rc = RECT {
                left: bar_x,
                top: rc.bottom - bar_h - 3,
                right: bar_x + bw,
                bottom: rc.bottom - 3,
            };
            let accent = CreateSolidBrush(COLORREF(RGB(46, 122, 219)));
            FillRect(hdc, &bar_rc, accent);
            let _ = DeleteObject(accent);
            let _ = EndPaint(hwnd, &ps);
            LRESULT(0)
        }
        WM_DPICHANGED => {
            let new_dpi = (wparam.0 & 0xFFFF) as f64;
            let new_scale = if new_dpi > 0.0 { new_dpi / 96.0 } else { primary_scale() };
            let w = (200.0 * new_scale).round() as i32;
            let h = (50.0 * new_scale).round() as i32;
            let suggested = lparam.0 as *const RECT;
            if !suggested.is_null() {
                let r = *suggested;
                let _ = SetWindowPos(hwnd, HWND_TOPMOST, r.left, r.top, w, h, SWP_NOACTIVATE);
            }
            layout_toolbar(hwnd, new_scale);
            LRESULT(0)
        }
        WM_COMMAND => {
            let id = (wparam.0 & 0xFFFF) as isize;
            if id == BTN_TB_AREA || id == BTN_TB_SCREEN {
                let mode = if id == BTN_TB_AREA { "area" } else { "screen" };
                let cb = with_ui_state(|s| {
                    s.toolbar_selected = mode.to_string();
                    s.toolbar_mode_cb
                });
                close_toolbar_impl();
                if let Some(cb) = cb {
                    if let Ok(c) = CString::new(mode) {
                        cb(c.as_ptr());
                    }
                }
                return LRESULT(0);
            }
            DefWindowProcW(hwnd, msg, wparam, lparam)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Post-Shot Preview Panel
// =========================================================================
fn load_preview_thumb(pdf_path: &str, scale: f64) -> Option<(u32, u32, Vec<u8>)> {
    let bytes = std::fs::read(pdf_path).ok()?;
    let max_w = (516.0 * scale).round().max(1.0) as u32;
    let max_h = (112.0 * scale).round().max(1.0) as u32;
    let (img, _) = extract_shot_image_from_pdf(&bytes)
        .or_else(|| render_pdf_page_winrt(&bytes, Some((max_w, max_h * 2)), false))?;
    if img.width == 0 || img.height == 0 {
        return None;
    }
    let ratio = (max_w as f64 / img.width as f64)
        .min(max_h as f64 / img.height as f64)
        .min(1.0);
    let dw = ((img.width as f64 * ratio).round() as u32).max(1);
    let dh = ((img.height as f64 * ratio).round() as u32).max(1);
    let iw = img.width as usize;
    let ih = img.height as usize;
    let dw_u = dw as usize;
    let dh_u = dh as usize;
    let mut bgr = Vec::with_capacity(dw_u * dh_u * 3);
    // Exact fractional area-average box resample to top-down BGR24 for StretchDIBits.
    for y in 0..dh_u {
        let sy0 = (y as f64) * (ih as f64) / (dh_u as f64);
        let sy1 = ((y + 1) as f64) * (ih as f64) / (dh_u as f64);
        let iy0 = (sy0.floor() as usize).min(ih - 1);
        let iy1 = (sy1.ceil() as usize).clamp(iy0 + 1, ih);
        for x in 0..dw_u {
            let sx0 = (x as f64) * (iw as f64) / (dw_u as f64);
            let sx1 = ((x + 1) as f64) * (iw as f64) / (dw_u as f64);
            let ix0 = (sx0.floor() as usize).min(iw - 1);
            let ix1 = (sx1.ceil() as usize).clamp(ix0 + 1, iw);
            let mut sr = 0.0f64;
            let mut sg = 0.0f64;
            let mut sb = 0.0f64;
            let mut wsum = 0.0f64;
            for iy in iy0..iy1 {
                let wy = ((iy + 1) as f64).min(sy1) - (iy as f64).max(sy0);
                if wy <= 0.0 {
                    continue;
                }
                let row_off = iy * iw;
                for ix in ix0..ix1 {
                    let wx = ((ix + 1) as f64).min(sx1) - (ix as f64).max(sx0);
                    if wx <= 0.0 {
                        continue;
                    }
                    let w = wx * wy;
                    let idx = (row_off + ix) * 3;
                    sr += img.rgb[idx] as f64 * w;
                    sg += img.rgb[idx + 1] as f64 * w;
                    sb += img.rgb[idx + 2] as f64 * w;
                    wsum += w;
                }
            }
            if wsum > 0.0 {
                bgr.push((sb / wsum).round().clamp(0.0, 255.0) as u8);
                bgr.push((sg / wsum).round().clamp(0.0, 255.0) as u8);
                bgr.push((sr / wsum).round().clamp(0.0, 255.0) as u8);
            } else {
                bgr.extend_from_slice(&[0, 0, 0]);
            }
        }
    }
    Some((dw, dh, bgr))
}

fn layout_preview(hwnd: HWND, scale: f64) {
    let (edit_opt, btns, lang, old_font) = with_ui_state(|s| {
        s.preview_scale = scale;
        (s.preview_edit_hwnd, s.preview_btns, s.lang, s.preview_font)
    });
    let new_font = make_font((13.0 * scale).round() as i32, false);
    let w = (540.0 * scale).round() as i32;
    let pad = (12.0 * scale).round() as i32;
    let inner_w = w - 2 * pad;
    let edit_y = (130.0 * scale).round() as i32;
    let edit_h = (24.0 * scale).round() as i32;
    if let Some(edit) = edit_opt {
        unsafe {
            SendMessageW(edit, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
            let _ = SetWindowPos(edit, None, pad, edit_y, inner_w, edit_h, SWP_NOACTIVATE);
        }
    }
    let btn_specs = i18n::preview_buttons(lang);
    let btn_y = (178.0 * scale).round() as i32;
    let btn_h = (26.0 * scale).round() as i32;
    let gap = (4.0 * scale).round() as i32;
    let mut bx = pad;
    for (btn_opt, (title, bw_dip)) in btns.iter().zip(btn_specs.iter()) {
        let bw = (bw_dip * scale).round() as i32;
        if let Some(btn) = btn_opt {
            let wt = to_wide(title);
            unsafe {
                let _ = SetWindowTextW(*btn, PCWSTR(wt.as_ptr()));
                SendMessageW(*btn, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
                let _ = SetWindowPos(*btn, None, bx, btn_y, bw, btn_h, SWP_NOACTIVATE);
            }
        }
        bx += bw + gap;
    }
    with_ui_state(|s| {
        s.preview_font = Some(new_font);
    });
    if let Some(of) = old_font {
        unsafe {
            let _ = DeleteObject(of);
        }
    }
    unsafe {
        let _ = InvalidateRect(hwnd, None, true);
    }
}

#[allow(clippy::too_many_arguments)]
fn show_preview_impl(
    pdf_path: &str,
    warning: &str,
    x: f64,
    y: f64,
    rename_cb: StrCb,
    action_cb: StrCb,
    hover_cb: BoolCb,
    save_as_cb: SaveAsCb,
) {
    let px = x.round() as i32;
    let py = y.round() as i32;
    let scale = scale_for_point(px, py);
    let thumb = load_preview_thumb(pdf_path, scale);
    let w = (540.0 * scale).round() as i32;
    let h = (214.0 * scale).round() as i32;

    let (hinstance, existing_hwnd, existing_edit, lang) = with_ui_state(|s| {
        s.preview_rename_cb = Some(rename_cb);
        s.preview_action_cb = Some(action_cb);
        s.preview_hover_cb = Some(hover_cb);
        s.preview_save_as_cb = Some(save_as_cb);
        s.preview_renaming = false;
        s.preview_hovered = false;
        s.preview_pdf_path = pdf_path.to_string();
        s.preview_note = warning.to_string();
        s.preview_note_is_warning = !warning.is_empty();
        s.preview_thumb_rgb = thumb;
        s.preview_scale = scale;
        (s.hinstance, s.preview_hwnd, s.preview_edit_hwnd, s.lang)
    });

    let (hwnd, edit_hwnd) = if let Some(h_existing) = existing_hwnd {
        (h_existing, existing_edit)
    } else {
        let hwnd = unsafe {
            CreateWindowExW(
                WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                w!("PandaShotPreviewClass"),
                w!("PandaShot Preview"),
                WS_POPUP | WS_BORDER,
                px,
                py,
                w,
                h,
                None,
                None,
                hinstance,
                None,
            )
        }
        .expect("create preview");
        apply_exclude_from_capture(hwnd);

        let pad = (12.0 * scale).round() as i32;
        let inner_w = w - 2 * pad;
        let edit_y = (130.0 * scale).round() as i32;
        let edit_h = (24.0 * scale).round() as i32;

        let edit = unsafe {
            CreateWindowExW(
                Default::default(),
                w!("EDIT"),
                w!(""),
                WS_CHILD
                    | WS_VISIBLE
                    | WS_BORDER
                    | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(
                        ES_AUTOHSCROLL as u32,
                    ),
                pad,
                edit_y,
                inner_w,
                edit_h,
                hwnd,
                windows::Win32::UI::WindowsAndMessaging::HMENU(CTRL_PV_EDIT as *mut _),
                hinstance,
                None,
            )
        }
        .expect("create preview edit");
        unsafe {
            SendMessageW(edit, EM_SETREADONLY, WPARAM(1), LPARAM(0));
            let orig = SetWindowLongPtrW(
                edit,
                GWLP_WNDPROC,
                preview_edit_subclass_proc as *const () as isize,
            );
            PREVIEW_ORIG_EDIT_PROC.store(orig, Ordering::SeqCst);
        }

        let btn_specs = i18n::preview_buttons(lang);
        let ids: [isize; 6] = [
            BTN_PV_OPEN,
            BTN_PV_SAVE,
            BTN_PV_SAVE_AS,
            BTN_PV_RENAME,
            BTN_PV_COPY,
            BTN_PV_DELETE,
        ];
        let btn_y = (178.0 * scale).round() as i32;
        let btn_h = (26.0 * scale).round() as i32;
        let mut bx = pad;
        let mut created_btns: [Option<HWND>; 6] = [None; 6];
        for (i, ((title, bw_dip), id)) in btn_specs.iter().zip(ids.iter()).enumerate() {
            let bw = (bw_dip * scale).round() as i32;
            let wt = to_wide(title);
            let btn = unsafe {
                CreateWindowExW(
                    Default::default(),
                    w!("BUTTON"),
                    PCWSTR(wt.as_ptr()),
                    WS_CHILD
                        | WS_VISIBLE
                        | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(
                            BS_PUSHBUTTON as u32,
                        ),
                    bx,
                    btn_y,
                    bw,
                    btn_h,
                    hwnd,
                    windows::Win32::UI::WindowsAndMessaging::HMENU(*id as *mut _),
                    hinstance,
                    None,
                )
            }
            .expect("create preview button");
            created_btns[i] = Some(btn);
            bx += bw + (4.0 * scale).round() as i32;
        }

        with_ui_state(|s| {
            s.preview_hwnd = Some(hwnd);
            s.preview_edit_hwnd = Some(edit);
            s.preview_btns = created_btns;
        });
        (hwnd, Some(edit))
    };

    if let Some(edit) = edit_hwnd {
        let fname = Path::new(pdf_path)
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or(pdf_path);
        let wname = to_wide(fname);
        unsafe {
            let _ = SetWindowTextW(edit, PCWSTR(wname.as_ptr()));
            SendMessageW(edit, EM_SETREADONLY, WPARAM(1), LPARAM(0));
        }
    }
    // Ensure non-activating style is restored and re-layout for this monitor's DPI.
    unsafe {
        let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
        SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE.0 as isize);
        let _ = SetWindowPos(hwnd, HWND_TOPMOST, px, py, w, h, SWP_NOACTIVATE);
    }
    layout_preview(hwnd, scale);
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOWNA);
    }
}

fn hide_preview_impl() {
    let hwnd = with_ui_state(|s| {
        unsafe {
            let _ = KillTimer(s.ctrl_hwnd, TIMER_PV_HOVER);
        }
        s.preview_renaming = false;
        s.preview_hovered = false;
        s.preview_hwnd
    });
    if let Some(h) = hwnd {
        unsafe {
            let _ = ShowWindow(h, SW_HIDE);
        }
    }
}

fn mark_preview_hovered() {
    let notify = with_ui_state(|s| {
        unsafe {
            let _ = SetTimer(s.ctrl_hwnd, TIMER_PV_HOVER, 100, None);
        }
        if !s.preview_hovered {
            s.preview_hovered = true;
            s.preview_hover_cb
        } else {
            None
        }
    });
    if let Some(cb) = notify {
        cb(1);
    }
}

fn commit_preview_rename() {
    let (was_renaming, edit_opt, rename_cb, pv_hwnd) = with_ui_state(|s| {
        let w = s.preview_renaming;
        s.preview_renaming = false;
        (w, s.preview_edit_hwnd, s.preview_rename_cb, s.preview_hwnd)
    });
    if !was_renaming {
        return;
    }
    let mut new_name = String::new();
    if let Some(edit) = edit_opt {
        unsafe {
            SendMessageW(edit, EM_SETREADONLY, WPARAM(1), LPARAM(0));
            let len = GetWindowTextLengthW(edit);
            if len > 0 {
                let mut buf = vec![0u16; (len + 1) as usize];
                let n = GetWindowTextW(edit, &mut buf) as usize;
                new_name = from_wide(&buf[..n]);
            }
        }
    }
    if let Some(h) = pv_hwnd {
        unsafe {
            let ex = GetWindowLongPtrW(h, GWL_EXSTYLE);
            SetWindowLongPtrW(h, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE.0 as isize);
        }
    }
    if let Some(cb) = rename_cb {
        if let Ok(c) = CString::new(new_name) {
            cb(c.as_ptr());
        }
    }
}

fn cancel_preview_rename() {
    let (was_renaming, edit_opt, orig_path, action_cb, pv_hwnd) = with_ui_state(|s| {
        let w = s.preview_renaming;
        s.preview_renaming = false;
        (
            w,
            s.preview_edit_hwnd,
            s.preview_pdf_path.clone(),
            s.preview_action_cb,
            s.preview_hwnd,
        )
    });
    if !was_renaming {
        return;
    }
    if let Some(edit) = edit_opt {
        let fname = Path::new(&orig_path)
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or(&orig_path);
        let wname = to_wide(fname);
        unsafe {
            let _ = SetWindowTextW(edit, PCWSTR(wname.as_ptr()));
            SendMessageW(edit, EM_SETREADONLY, WPARAM(1), LPARAM(0));
        }
    }
    if let Some(h) = pv_hwnd {
        unsafe {
            let ex = GetWindowLongPtrW(h, GWL_EXSTYLE);
            SetWindowLongPtrW(h, GWL_EXSTYLE, ex | WS_EX_NOACTIVATE.0 as isize);
        }
    }
    if let Some(cb) = action_cb {
        cb(c"rename_cancel".as_ptr());
    }
}

unsafe extern "system" fn preview_edit_subclass_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    if msg == WM_KEYDOWN && wparam.0 == VK_RETURN.0 as usize {
        commit_preview_rename();
        return LRESULT(0);
    }
    if msg == WM_KEYDOWN && wparam.0 == VK_ESCAPE.0 as usize {
        cancel_preview_rename();
        return LRESULT(0);
    }
    if msg == WM_CHAR && (wparam.0 == '\r' as usize || wparam.0 == 0x1B) {
        return LRESULT(0);
    }
    let orig = PREVIEW_ORIG_EDIT_PROC.load(Ordering::SeqCst);
    if orig != 0 {
        let f: unsafe extern "system" fn(HWND, u32, WPARAM, LPARAM) -> LRESULT =
            std::mem::transmute(orig);
        CallWindowProcW(Some(f), hwnd, msg, wparam, lparam)
    } else {
        DefWindowProcW(hwnd, msg, wparam, lparam)
    }
}

fn trigger_preview_save_as() {
    commit_preview_rename();
    let (src_path, save_fmt, lang, action_cb, save_as_cb) = with_ui_state(|s| {
        (
            s.preview_pdf_path.clone(),
            s.save_format.clone(),
            s.lang,
            s.preview_action_cb,
            s.preview_save_as_cb,
        )
    });
    if src_path.is_empty() {
        return;
    }
    {
        let mut st = save_dialog_state().lock().unwrap();
        if st.opening || st.visible {
            return;
        }
        let fname = Path::new(&src_path)
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("Shot.pdf");
        let idx = format_index_for_id(&save_fmt);
        let init_name = replace_known_extension(fname, idx);
        st.opening = true;
        st.visible = false;
        st.name = init_name;
        st.hwnd = 0;
        st.pending_format_idx = None;
    }

    if let Some(cb) = action_cb {
        cb(c"save_as_start".as_ptr());
    }

    // Run native IFileSaveDialog on its own STA thread so the UI thread stays responsive
    // for test_ui / ui_state_json polling while the modal Save As dialog is open!
    let prior_fg = unsafe { GetForegroundWindow() }.0 as isize;
    thread::spawn(move || {
        unsafe {
            let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
        }
        let chosen_path = run_native_save_dialog(&src_path, &save_fmt, lang);
        {
            let mut st = save_dialog_state().lock().unwrap();
            st.opening = false;
            st.visible = false;
            st.hwnd = 0;
            st.pending_format_idx = None;
        }
        if prior_fg != 0 {
            unsafe {
                let _ = SetForegroundWindow(HWND(prior_fg as *mut _));
            }
        }
        if let Some(cb) = action_cb {
            cb(c"save_as_end".as_ptr());
        }
        if let (Some(dest), Some(cb)) = (chosen_path, save_as_cb) {
            if let (Ok(cs), Ok(cd)) = (CString::new(src_path), CString::new(dest)) {
                cb(cs.as_ptr(), cd.as_ptr());
            }
        }
        unsafe {
            CoUninitialize();
        }
    });
}

fn run_native_save_dialog(src_path: &str, save_fmt: &str, lang: Lang) -> Option<String> {
    let dialog: IFileSaveDialog =
        unsafe { CoCreateInstance(&FileSaveDialog, None, CLSCTX_INPROC_SERVER) }.ok()?;

    let title_str = i18n::save_as_title(lang, branding::PRODUCT_NAME);
    let title_w = to_wide(&title_str);
    let _ = unsafe { dialog.SetTitle(PCWSTR(title_w.as_ptr())) };

    let mut opts = unsafe { dialog.GetOptions() }.ok()?;
    opts |= FOS_OVERWRITEPROMPT | FOS_PATHMUSTEXIST | FOS_NOCHANGEDIR | FOS_FORCEFILESYSTEM;
    let _ = unsafe { dialog.SetOptions(opts) };

    let pdf_label = i18n::save_as_pdf_filter(lang);
    let spec_w: Vec<(Vec<u16>, Vec<u16>)> = SAVE_FORMATS
        .iter()
        .enumerate()
        .map(|(i, (_, label, pat, _))| {
            let lbl = if i == 0 { pdf_label } else { *label };
            (to_wide(lbl), to_wide(pat))
        })
        .collect();
    let specs: Vec<COMDLG_FILTERSPEC> = spec_w
        .iter()
        .map(|(l, p)| COMDLG_FILTERSPEC {
            pszName: PCWSTR(l.as_ptr()),
            pszSpec: PCWSTR(p.as_ptr()),
        })
        .collect();
    let _ = unsafe { dialog.SetFileTypes(&specs) };

    let idx = format_index_for_id(save_fmt);
    let _ = unsafe { dialog.SetFileTypeIndex((idx + 1) as u32) };
    let def_ext = to_wide(SAVE_FORMATS[idx].3[0]);
    let _ = unsafe { dialog.SetDefaultExtension(PCWSTR(def_ext.as_ptr())) };

    let fname = Path::new(src_path)
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("Shot.pdf");
    let init_name = replace_known_extension(fname, idx);
    let init_w = to_wide(&init_name);
    let _ = unsafe { dialog.SetFileName(PCWSTR(init_w.as_ptr())) };

    let events: IFileDialogEvents = SaveDialogEvents {
        current_name: Mutex::new(init_name.clone()),
        last_idx: Mutex::new(idx),
    }
    .into();
    let cookie = unsafe { dialog.Advise(&events) }.ok();

    // Background watcher thread to find the dialog HWND (for test_ui cancel/format changes)
    // and ensure WDA_EXCLUDEFROMCAPTURE is applied to it.
    let stop_watch = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let stop_clone = stop_watch.clone();
    let watch_title = to_wide(&title_str);
    let watcher = thread::spawn(move || {
        while !stop_clone.load(std::sync::atomic::Ordering::Relaxed) {
            let h = unsafe { FindWindowW(PCWSTR::null(), PCWSTR(watch_title.as_ptr())) };
            if let Ok(hwnd) = h {
                if !hwnd.is_invalid() && unsafe { IsWindowVisible(hwnd).as_bool() } {
                    apply_exclude_from_capture(hwnd);
                    if let Ok(mut st) = save_dialog_state().lock() {
                        st.hwnd = hwnd.0 as isize;
                        st.visible = true;
                    }
                    break;
                }
            }
            thread::sleep(Duration::from_millis(25));
        }
    });

    let shown = unsafe { dialog.Show(None) };
    stop_watch.store(true, std::sync::atomic::Ordering::Relaxed);
    let _ = watcher.join();

    if let Some(c) = cookie {
        let _ = unsafe { dialog.Unadvise(c) };
    }

    if shown.is_err() {
        return None;
    }
    let item = unsafe { dialog.GetResult() }.ok()?;
    let pw = unsafe { item.GetDisplayName(SIGDN_FILESYSPATH) }.ok()?;
    let path = unsafe { pw.to_string() }.ok();
    unsafe { CoTaskMemFree(Some(pw.0 as *const _)) };
    path
}

fn do_preview_delete() {
    let (path, lang, action_cb) =
        with_ui_state(|s| (s.preview_pdf_path.clone(), s.lang, s.preview_action_cb));
    if !path.is_empty() {
        if trash_file_impl(&path).is_none() {
            let pv_hwnd = with_ui_state(|s| {
                s.preview_note = i18n::not_deleted_note(lang).to_string();
                s.preview_note_is_warning = true;
                s.preview_hwnd
            });
            if let Some(h) = pv_hwnd {
                unsafe {
                    let _ = InvalidateRect(h, None, true);
                }
            }
            return;
        }
    }
    hide_preview_impl();
    if let Some(cb) = action_cb {
        cb(c"delete".as_ptr());
    }
}

fn apply_language_to_windows(lang: Lang) {
    let (tb_hwnd, tb_scale, pv_hwnd, pv_scale) = with_ui_state(|s| {
        s.lang = lang;
        (s.toolbar_hwnd, s.toolbar_scale, s.preview_hwnd, s.preview_scale)
    });
    if let Some(h) = tb_hwnd {
        layout_toolbar(h, tb_scale);
    }
    if let Some(h) = pv_hwnd {
        layout_preview(h, pv_scale);
    }
}

unsafe extern "system" fn preview_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_MOUSEACTIVATE => {
            let renaming = with_ui_state(|s| s.preview_renaming);
            if renaming {
                DefWindowProcW(hwnd, msg, wparam, lparam)
            } else {
                LRESULT(MA_NOACTIVATE as isize)
            }
        }
        WM_MOUSEMOVE => {
            let mut tme = TRACKMOUSEEVENT {
                cbSize: std::mem::size_of::<TRACKMOUSEEVENT>() as u32,
                dwFlags: TME_LEAVE,
                hwndTrack: hwnd,
                dwHoverTime: 0,
            };
            let _ = TrackMouseEvent(&mut tme);
            mark_preview_hovered();
            LRESULT(0)
        }
        WM_SETCURSOR => {
            let hit_msg = ((lparam.0 >> 16) & 0xFFFF) as u32;
            if hit_msg == WM_MOUSEMOVE {
                mark_preview_hovered();
            }
            DefWindowProcW(hwnd, msg, wparam, lparam)
        }
        WM_MOUSELEAVE => {
            // Confirm pointer actually left the outer preview window rect (not just entered a child button).
            let mut pt = POINT::default();
            let mut rc = RECT::default();
            let inside = GetCursorPos(&mut pt).is_ok()
                && GetWindowRect(hwnd, &mut rc).is_ok()
                && pt.x >= rc.left
                && pt.x <= rc.right
                && pt.y >= rc.top
                && pt.y <= rc.bottom;
            if !inside {
                let notify = with_ui_state(|s| {
                    let _ = KillTimer(s.ctrl_hwnd, TIMER_PV_HOVER);
                    if s.preview_hovered {
                        s.preview_hovered = false;
                        s.preview_hover_cb
                    } else {
                        None
                    }
                });
                if let Some(cb) = notify {
                    cb(0);
                }
            } else {
                // Pointer moved onto a child control (e.g. Save button): poll until it leaves the window.
                with_ui_state(|s| {
                    let _ = SetTimer(s.ctrl_hwnd, TIMER_PV_HOVER, 100, None);
                });
            }
            LRESULT(0)
        }
        WM_DPICHANGED => {
            let new_dpi = (wparam.0 & 0xFFFF) as f64;
            let new_scale = if new_dpi > 0.0 { new_dpi / 96.0 } else { primary_scale() };
            let w = (540.0 * new_scale).round() as i32;
            let h = (214.0 * new_scale).round() as i32;
            let suggested = lparam.0 as *const RECT;
            if !suggested.is_null() {
                let r = *suggested;
                let _ = SetWindowPos(hwnd, HWND_TOPMOST, r.left, r.top, w, h, SWP_NOACTIVATE);
            }
            layout_preview(hwnd, new_scale);
            LRESULT(0)
        }
        WM_ERASEBKGND => LRESULT(1),
        WM_PAINT => {
            let mut ps = PAINTSTRUCT::default();
            let hdc = BeginPaint(hwnd, &mut ps);
            let mut rc = RECT::default();
            let _ = GetClientRect(hwnd, &mut rc);
            let bg = CreateSolidBrush(COLORREF(RGB(30, 35, 45)));
            FillRect(hdc, &rc, bg);
            let _ = DeleteObject(bg);

            let (scale, note, is_warn, thumb_clone) = with_ui_state(|s| {
                (
                    s.preview_scale,
                    s.preview_note.clone(),
                    s.preview_note_is_warning,
                    s.preview_thumb_rgb.clone(),
                )
            });

            let pad = (12.0 * scale).round() as i32;
            let thumb_area_w = (rc.right - rc.left) - 2 * pad;
            let thumb_area_h = (112.0 * scale).round() as i32;
            let thumb_bg_rc = RECT {
                left: pad,
                top: pad,
                right: pad + thumb_area_w,
                bottom: pad + thumb_area_h,
            };
            let tbg = CreateSolidBrush(COLORREF(RGB(20, 23, 30)));
            FillRect(hdc, &thumb_bg_rc, tbg);
            let _ = DeleteObject(tbg);

            if let Some((tw, th, ref bgr)) = thumb_clone {
                let fit = (thumb_area_w as f64 / tw as f64)
                    .min(thumb_area_h as f64 / th as f64);
                let dw = (tw as f64 * fit).round().max(1.0) as i32;
                let dh = (th as f64 * fit).round().max(1.0) as i32;
                let dx = pad + (thumb_area_w - dw) / 2;
                let dy = pad + (thumb_area_h - dh) / 2;

                // Row-pad BGR24 to 4-byte boundary for StretchDIBits.
                let stride = ((tw as usize * 3) + 3) & !3;
                let mut aligned = vec![0u8; stride * th as usize];
                for r in 0..th as usize {
                    let src = &bgr[r * tw as usize * 3..(r + 1) * tw as usize * 3];
                    aligned[r * stride..r * stride + src.len()].copy_from_slice(src);
                }
                let bmi = BITMAPINFO {
                    bmiHeader: BITMAPINFOHEADER {
                        biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                        biWidth: tw as i32,
                        biHeight: -(th as i32),
                        biPlanes: 1,
                        biBitCount: 24,
                        biCompression: BI_RGB.0,
                        ..Default::default()
                    },
                    ..Default::default()
                };
                SetStretchBltMode(hdc, HALFTONE);
                let _ = SetBrushOrgEx(hdc, 0, 0, None);
                StretchDIBits(
                    hdc,
                    dx,
                    dy,
                    dw,
                    dh,
                    0,
                    0,
                    tw as i32,
                    th as i32,
                    Some(aligned.as_ptr() as *const _),
                    &bmi,
                    DIB_RGB_COLORS,
                    SRCCOPY,
                );
            }

            if !note.is_empty() {
                let font = make_font((11.0 * scale).round().max(10.0) as i32, false);
                let old_f = SelectObject(hdc, font);
                SetBkMode(hdc, TRANSPARENT);
                SetTextColor(
                    hdc,
                    if is_warn {
                        COLORREF(RGB(255, 214, 70))
                    } else {
                        COLORREF(RGB(190, 195, 205))
                    },
                );
                let mut note_rc = RECT {
                    left: pad,
                    top: (158.0 * scale).round() as i32,
                    right: rc.right - pad,
                    bottom: (176.0 * scale).round() as i32,
                };
                let mut wn = to_wide(&note);
                wn.pop();
                DrawTextW(
                    hdc,
                    &mut wn,
                    &mut note_rc,
                    DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS,
                );
                SelectObject(hdc, old_f);
                let _ = DeleteObject(font);
            }

            let _ = EndPaint(hwnd, &ps);
            LRESULT(0)
        }
        WM_COMMAND => {
            let id = (wparam.0 & 0xFFFF) as isize;
            let notif = ((wparam.0 >> 16) & 0xFFFF) as u32;
            if id == CTRL_PV_EDIT && notif == EN_KILLFOCUS {
                commit_preview_rename();
                return LRESULT(0);
            }
            match id {
                BTN_PV_OPEN => {
                    let (path, cb) =
                        with_ui_state(|s| (s.preview_pdf_path.clone(), s.preview_action_cb));
                    if !path.is_empty() {
                        let wp = to_wide(&path);
                        ShellExecuteW(
                            None,
                            w!("open"),
                            PCWSTR(wp.as_ptr()),
                            PCWSTR::null(),
                            PCWSTR::null(),
                            SW_SHOW,
                        );
                    }
                    if let Some(cb) = cb {
                        cb(c"open".as_ptr());
                    }
                    LRESULT(0)
                }
                BTN_PV_SAVE => {
                    commit_preview_rename();
                    let cb = with_ui_state(|s| s.preview_action_cb);
                    if let Some(cb) = cb {
                        cb(c"save".as_ptr());
                    }
                    LRESULT(0)
                }
                BTN_PV_SAVE_AS => {
                    trigger_preview_save_as();
                    LRESULT(0)
                }
                BTN_PV_RENAME => {
                    let (edit_opt, cb) = with_ui_state(|s| {
                        s.preview_renaming = true;
                        (s.preview_edit_hwnd, s.preview_action_cb)
                    });
                    let ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE);
                    SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex & !(WS_EX_NOACTIVATE.0 as isize));
                    let _ = SetForegroundWindow(hwnd);
                    if let Some(edit) = edit_opt {
                        SendMessageW(edit, EM_SETREADONLY, WPARAM(0), LPARAM(0));
                        let _ = SetFocus(edit);
                    }
                    if let Some(cb) = cb {
                        cb(c"rename_start".as_ptr());
                    }
                    LRESULT(0)
                }
                BTN_PV_COPY => {
                    let (path, lang, cb) = with_ui_state(|s| {
                        (s.preview_pdf_path.clone(), s.lang, s.preview_action_cb)
                    });
                    if !path.is_empty() && !copy_pdf_file_impl(&path) {
                        with_ui_state(|s| {
                            s.preview_note = i18n::copy_failed_note(lang).to_string();
                            s.preview_note_is_warning = true;
                        });
                        let _ = InvalidateRect(hwnd, None, true);
                    }
                    if let Some(cb) = cb {
                        cb(c"copy".as_ptr());
                    }
                    LRESULT(0)
                }
                BTN_PV_DELETE => {
                    do_preview_delete();
                    LRESULT(0)
                }
                _ => DefWindowProcW(hwnd, msg, wparam, lparam),
            }
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Area Selection Overlay (dimmed backdrop + clear drag cutout + white border)
// =========================================================================
fn paint_area_overlay(hwnd: HWND) {
    let (w, h, dragging, start, cur) = with_ui_state(|s| {
        (
            s.area_phys_w,
            s.area_phys_h,
            s.area_dragging,
            s.area_start,
            s.area_cur,
        )
    });
    if w <= 0 || h <= 0 {
        return;
    }
    unsafe {
        let screen_dc = GetDC(None);
        let mem_dc = CreateCompatibleDC(screen_dc);
        let bmi = BITMAPINFO {
            bmiHeader: BITMAPINFOHEADER {
                biSize: std::mem::size_of::<BITMAPINFOHEADER>() as u32,
                biWidth: w,
                biHeight: -h,
                biPlanes: 1,
                biBitCount: 32,
                biCompression: BI_RGB.0,
                ..Default::default()
            },
            ..Default::default()
        };
        let mut bits_ptr: *mut std::ffi::c_void = std::ptr::null_mut();
        let hbm =
            CreateDIBSection(mem_dc, &bmi, DIB_RGB_COLORS, &mut bits_ptr, None, 0).unwrap_or_default();
        if !hbm.is_invalid() && !bits_ptr.is_null() {
            let old = SelectObject(mem_dc, hbm);
            let pixels =
                std::slice::from_raw_parts_mut(bits_ptr as *mut u32, (w as usize) * (h as usize));
            // Premultiplied black with 35% opacity (alpha=90 -> 0x5A000000).
            pixels.fill(0x5A00_0000);

            if dragging {
                let x0 = start.x.min(cur.x).clamp(0, w - 1);
                let y0 = start.y.min(cur.y).clamp(0, h - 1);
                let x1 = start.x.max(cur.x).clamp(0, w - 1);
                let y1 = start.y.max(cur.y).clamp(0, h - 1);
                if x1 > x0 && y1 > y0 {
                    // Clear selection interior (keep alpha=1 so mouse hits still land on overlay!).
                    for y in y0..=y1 {
                        let row = (y as usize) * (w as usize);
                        for x in x0..=x1 {
                            let border =
                                x <= x0 + 1 || x >= x1 - 1 || y <= y0 + 1 || y >= y1 - 1;
                            pixels[row + x as usize] = if border {
                                0xFFFF_FFFF // crisp white border
                            } else {
                                0x0100_0000 // virtually invisible hit-testable clear cutout
                            };
                        }
                    }
                }
            }

            let pt_src = POINT { x: 0, y: 0 };
            let sz = SIZE { cx: w, cy: h };
            let blend = BLENDFUNCTION {
                BlendOp: AC_SRC_OVER as u8,
                BlendFlags: 0,
                SourceConstantAlpha: 255,
                AlphaFormat: AC_SRC_ALPHA as u8,
            };
            let _ = UpdateLayeredWindow(
                hwnd,
                screen_dc,
                None,
                Some(&sz),
                mem_dc,
                Some(&pt_src),
                COLORREF(0),
                Some(&blend),
                ULW_ALPHA,
            );
            SelectObject(mem_dc, old);
            let _ = DeleteObject(hbm);
        }
        let _ = DeleteDC(mem_dc);
        ReleaseDC(None, screen_dc);
    }
}

fn show_area_overlay_impl(
    phys_x: i32,
    phys_y: i32,
    phys_w: i32,
    phys_h: i32,
    scale: f64,
    cb: AreaCb,
) {
    let (old, hinstance) = with_ui_state(|s| {
        s.area_cb = Some(cb);
        s.area_scale = scale;
        s.area_phys_w = phys_w;
        s.area_phys_h = phys_h;
        s.area_dragging = false;
        (s.area_hwnd.take(), s.hinstance)
    });
    if let Some(old_h) = old {
        unsafe {
            let _ = DestroyWindow(old_h);
        }
    }

    let hwnd = unsafe {
        CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED,
            w!("PandaShotAreaOverlayClass"),
            w!("PandaShot Area Selection"),
            WS_POPUP,
            phys_x,
            phys_y,
            phys_w,
            phys_h,
            None,
            None,
            hinstance,
            None,
        )
    }
    .expect("create area overlay");
    apply_exclude_from_capture(hwnd);
    with_ui_state(|s| {
        s.area_hwnd = Some(hwnd);
    });
    unsafe {
        let _ = SetWindowPos(hwnd, HWND_TOPMOST, phys_x, phys_y, phys_w, phys_h, Default::default());
        let _ = ShowWindow(hwnd, SW_SHOW);
        let _ = SetForegroundWindow(hwnd);
        let _ = SetFocus(hwnd);
    }
    paint_area_overlay(hwnd);
}

fn finish_area_overlay(selected: bool, rect_px: Option<(i32, i32, i32, i32)>) {
    let (hwnd_opt, cb, scale) = with_ui_state(|s| {
        s.area_dragging = false;
        (s.area_hwnd.take(), s.area_cb.take(), s.area_scale)
    });
    if let Some(h) = hwnd_opt {
        unsafe {
            let _ = ShowWindow(h, SW_HIDE);
            let _ = DestroyWindow(h);
        }
    }
    // Give DWM a short moment so the screen settles before capturing.
    thread::sleep(Duration::from_millis(60));
    if let Some(cb) = cb {
        if selected {
            if let Some((x, y, w, h)) = rect_px {
                cb(
                    1,
                    x as f64 / scale,
                    y as f64 / scale,
                    w as f64 / scale,
                    h as f64 / scale,
                );
                return;
            }
        }
        cb(0, 0.0, 0.0, 0.0, 0.0);
    }
}

unsafe extern "system" fn area_overlay_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_KEYDOWN => {
            if wparam.0 == VK_ESCAPE.0 as usize {
                finish_area_overlay(false, None);
                return LRESULT(0);
            }
            DefWindowProcW(hwnd, msg, wparam, lparam)
        }
        WM_RBUTTONUP => {
            finish_area_overlay(false, None);
            LRESULT(0)
        }
        WM_LBUTTONDOWN => {
            let x = (lparam.0 & 0xFFFF) as i16 as i32;
            let y = ((lparam.0 >> 16) & 0xFFFF) as i16 as i32;
            with_ui_state(|s| {
                s.area_dragging = true;
                s.area_start = POINT { x, y };
                s.area_cur = POINT { x, y };
            });
            SetCapture(hwnd);
            paint_area_overlay(hwnd);
            LRESULT(0)
        }
        WM_MOUSEMOVE => {
            let dragging = with_ui_state(|s| s.area_dragging);
            if dragging {
                let x = (lparam.0 & 0xFFFF) as i16 as i32;
                let y = ((lparam.0 >> 16) & 0xFFFF) as i16 as i32;
                with_ui_state(|s| {
                    s.area_cur = POINT {
                        x: x.clamp(0, s.area_phys_w),
                        y: y.clamp(0, s.area_phys_h),
                    };
                });
                paint_area_overlay(hwnd);
            }
            LRESULT(0)
        }
        WM_LBUTTONUP => {
            let _ = ReleaseCapture();
            let res = with_ui_state(|s| {
                if !s.area_dragging {
                    return None;
                }
                let x = ((lparam.0 & 0xFFFF) as i16 as i32).clamp(0, s.area_phys_w);
                let y = (((lparam.0 >> 16) & 0xFFFF) as i16 as i32).clamp(0, s.area_phys_h);
                let x0 = s.area_start.x.min(x).clamp(0, s.area_phys_w);
                let y0 = s.area_start.y.min(y).clamp(0, s.area_phys_h);
                let x1 = s.area_start.x.max(x).clamp(0, s.area_phys_w);
                let y1 = s.area_start.y.max(y).clamp(0, s.area_phys_h);
                let w = x1 - x0;
                let h = y1 - y0;
                if w < 1 || h < 1 {
                    Some(None)
                } else {
                    Some(Some((x0, y0, w, h)))
                }
            });
            if let Some(opt_rect) = res {
                finish_area_overlay(opt_rect.is_some(), opt_rect);
            }
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Test Visible Magenta Panel (for WT04 exclusion test)
// =========================================================================
fn show_test_panel_impl(phys_x: i32, phys_y: i32, phys_w: i32, phys_h: i32, scale: f64) -> u32 {
    let (old, hinstance) = with_ui_state(|s| (s.test_panel_hwnd.take(), s.hinstance));
    if let Some(old_h) = old {
        unsafe {
            let _ = DestroyWindow(old_h);
        }
    }
    let w = (240.0 * scale).round() as i32;
    let h = (140.0 * scale).round() as i32;
    let cx = phys_x + (phys_w - w) / 2;
    let cy = phys_y + (phys_h - h) / 2;

    let hwnd = unsafe {
        CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            w!("PandaShotTestPanelClass"),
            w!("PandaShot Test Panel"),
            WS_POPUP,
            cx,
            cy,
            w,
            h,
            None,
            None,
            hinstance,
            None,
        )
    }
    .expect("create test panel");
    apply_exclude_from_capture(hwnd);
    with_ui_state(|s| {
        s.test_panel_hwnd = Some(hwnd);
    });
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOWNA);
        let _ = UpdateWindow(hwnd);
    }
    hwnd.0 as usize as u32
}

unsafe extern "system" fn test_panel_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_MOUSEACTIVATE => LRESULT(MA_NOACTIVATE as isize),
        WM_PAINT => {
            let mut ps = PAINTSTRUCT::default();
            let hdc = BeginPaint(hwnd, &mut ps);
            let mut rc = RECT::default();
            let _ = GetClientRect(hwnd, &mut rc);
            let brush = CreateSolidBrush(COLORREF(RGB(235, 50, 245)));
            FillRect(hdc, &rc, brush);
            let _ = DeleteObject(brush);
            let _ = EndPaint(hwnd, &ps);
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Non-blocking Topmost Turn-Off & Error Dialogs
// =========================================================================
fn show_turn_off_dialog_impl() {
    let Some((hinstance, lang)) = with_ui_state(|s| {
        if s.turn_off_hwnd.is_some() {
            None
        } else {
            Some((s.hinstance, s.lang))
        }
    }) else {
        return;
    };
    let (title_s, _body_s, confirm_s, cancel_s) = i18n::turn_off_dialog(lang);
    let w_title = to_wide(title_s);
    let w_confirm = to_wide(confirm_s);
    let w_cancel = to_wide(cancel_s);
    let prior = unsafe { GetForegroundWindow() };
    let prior_opt = (!prior.is_invalid()).then_some(prior);
    let scale = primary_scale();
    let w = (420.0 * scale).round() as i32;
    let h = (185.0 * scale).round() as i32;
    let mon = enumerate_win_monitors()
        .into_iter()
        .find(|m| m.info.is_main);
    let (cx, cy) = mon
        .map(|m| (m.phys_left + (m.phys_w - w) / 2, m.phys_top + (m.phys_h - h) / 2))
        .unwrap_or((300, 300));

    let hwnd = unsafe {
        CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            w!("PandaShotDialogClass"),
            PCWSTR(w_title.as_ptr()),
            WS_POPUP | WS_CAPTION | WS_SYSMENU,
            cx,
            cy,
            w,
            h,
            None,
            None,
            hinstance,
            None,
        )
    }
    .expect("create turn off dialog");
    apply_exclude_from_capture(hwnd);

    let font = make_font((14.0 * scale).round() as i32, false);
    let bw = (110.0 * scale).round() as i32;
    let bh = (30.0 * scale).round() as i32;
    let by = h - bh - (46.0 * scale).round() as i32;
    let b1 = unsafe {
        CreateWindowExW(
            Default::default(),
            w!("BUTTON"),
            PCWSTR(w_confirm.as_ptr()),
            WS_CHILD
                | WS_VISIBLE
                | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(BS_PUSHBUTTON as u32),
            w - 2 * bw - (36.0 * scale).round() as i32,
            by,
            bw,
            bh,
            hwnd,
            windows::Win32::UI::WindowsAndMessaging::HMENU(BTN_TO_CONFIRM as *mut _),
            hinstance,
            None,
        )
    }
    .unwrap();
    let b2 = unsafe {
        CreateWindowExW(
            Default::default(),
            w!("BUTTON"),
            PCWSTR(w_cancel.as_ptr()),
            WS_CHILD
                | WS_VISIBLE
                | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(BS_PUSHBUTTON as u32),
            w - bw - (24.0 * scale).round() as i32,
            by,
            bw,
            bh,
            hwnd,
            windows::Win32::UI::WindowsAndMessaging::HMENU(BTN_TO_CANCEL as *mut _),
            hinstance,
            None,
        )
    }
    .unwrap();
    unsafe {
        SendMessageW(b1, WM_SETFONT, WPARAM(font.0 as usize), LPARAM(1));
        SendMessageW(b2, WM_SETFONT, WPARAM(font.0 as usize), LPARAM(1));
    }
    with_ui_state(|s| {
        s.turn_off_prior = prior_opt;
        s.turn_off_hwnd = Some(hwnd);
        s.turn_off_font = Some(font);
        s.turn_off_btns = [Some(b1), Some(b2)];
        s.turn_off_scale = scale;
    });
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOW);
        let _ = SetForegroundWindow(hwnd);
    }
}

fn close_turn_off_dialog(confirm: bool) {
    let (hwnd_opt, font_opt, prior, cb) = with_ui_state(|s| {
        s.turn_off_btns = [None; 2];
        (
            s.turn_off_hwnd.take(),
            s.turn_off_font.take(),
            s.turn_off_prior.take(),
            s.shot_btn_turn_off_cb,
        )
    });
    if let Some(h) = hwnd_opt {
        unsafe {
            let _ = DestroyWindow(h);
        }
    }
    if let Some(f) = font_opt {
        unsafe {
            let _ = DeleteObject(f);
        }
    }
    if let Some(p) = prior {
        unsafe {
            let _ = SetForegroundWindow(p);
        }
    }
    if confirm {
        if let Some(cb) = cb {
            cb();
        }
    }
}

fn show_error_dialog_impl(text: &str, _permission: bool) {
    let Some((hinstance, lang)) = with_ui_state(|s| {
        if s.error_hwnd.is_some() {
            None
        } else {
            Some((s.hinstance, s.lang))
        }
    }) else {
        return;
    };
    let (title_s, ok_s) = i18n::error_dialog(lang);
    let w_title = to_wide(title_s);
    let w_ok = to_wide(ok_s);
    let prior = unsafe { GetForegroundWindow() };
    let prior_opt = (!prior.is_invalid()).then_some(prior);
    let scale = primary_scale();
    let w = (440.0 * scale).round() as i32;
    let h = (180.0 * scale).round() as i32;
    let mon = enumerate_win_monitors()
        .into_iter()
        .find(|m| m.info.is_main);
    let (cx, cy) = mon
        .map(|m| (m.phys_left + (m.phys_w - w) / 2, m.phys_top + (m.phys_h - h) / 2))
        .unwrap_or((300, 300));

    let hwnd = unsafe {
        CreateWindowExW(
            WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            w!("PandaShotDialogClass"),
            PCWSTR(w_title.as_ptr()),
            WS_POPUP | WS_CAPTION | WS_SYSMENU,
            cx,
            cy,
            w,
            h,
            None,
            None,
            hinstance,
            None,
        )
    }
    .expect("create error dialog");
    apply_exclude_from_capture(hwnd);

    let font = make_font((14.0 * scale).round() as i32, false);
    let bw = (90.0 * scale).round() as i32;
    let bh = (30.0 * scale).round() as i32;
    let by = h - bh - (46.0 * scale).round() as i32;
    let b1 = unsafe {
        CreateWindowExW(
            Default::default(),
            w!("BUTTON"),
            PCWSTR(w_ok.as_ptr()),
            WS_CHILD
                | WS_VISIBLE
                | windows::Win32::UI::WindowsAndMessaging::WINDOW_STYLE(BS_PUSHBUTTON as u32),
            w - bw - (24.0 * scale).round() as i32,
            by,
            bw,
            bh,
            hwnd,
            windows::Win32::UI::WindowsAndMessaging::HMENU(BTN_ERR_OK as *mut _),
            hinstance,
            None,
        )
    }
    .unwrap();
    unsafe {
        SendMessageW(b1, WM_SETFONT, WPARAM(font.0 as usize), LPARAM(1));
    }
    with_ui_state(|s| {
        s.error_prior = prior_opt;
        s.error_text = text.to_string();
        s.error_hwnd = Some(hwnd);
        s.error_font = Some(font);
        s.error_ok_btn = Some(b1);
        s.error_scale = scale;
    });
    unsafe {
        let _ = ShowWindow(hwnd, SW_SHOW);
        let _ = SetForegroundWindow(hwnd);
    }
}

fn close_error_dialog() {
    let (hwnd_opt, font_opt, prior) = with_ui_state(|s| {
        s.error_text.clear();
        s.error_ok_btn = None;
        (s.error_hwnd.take(), s.error_font.take(), s.error_prior.take())
    });
    if let Some(h) = hwnd_opt {
        unsafe {
            let _ = DestroyWindow(h);
        }
    }
    if let Some(f) = font_opt {
        unsafe {
            let _ = DeleteObject(f);
        }
    }
    if let Some(p) = prior {
        unsafe {
            let _ = SetForegroundWindow(p);
        }
    }
}

unsafe extern "system" fn dialog_wnd_proc(
    hwnd: HWND,
    msg: u32,
    wparam: WPARAM,
    lparam: LPARAM,
) -> LRESULT {
    match msg {
        WM_PAINT => {
            let mut ps = PAINTSTRUCT::default();
            let hdc = BeginPaint(hwnd, &mut ps);
            let mut rc = RECT::default();
            let _ = GetClientRect(hwnd, &mut rc);
            let bg = CreateSolidBrush(COLORREF(RGB(245, 245, 245)));
            FillRect(hdc, &rc, bg);
            let _ = DeleteObject(bg);

            let (is_to, err_txt, lang, scale) = with_ui_state(|s| {
                let is_to = s.turn_off_hwnd == Some(hwnd);
                let sc = if is_to { s.turn_off_scale } else { s.error_scale };
                (is_to, s.error_text.clone(), s.lang, sc)
            });
            let body = if is_to {
                i18n::turn_off_dialog(lang).1.to_string()
            } else {
                err_txt
            };
            let font = make_font((14.0 * scale).round() as i32, false);
            let old_f = SelectObject(hdc, font);
            SetBkMode(hdc, TRANSPARENT);
            SetTextColor(hdc, COLORREF(RGB(25, 25, 25)));
            let pad = (16.0 * scale).round() as i32;
            let mut text_rc = RECT {
                left: pad,
                top: pad,
                right: rc.right - pad,
                bottom: rc.bottom - (50.0 * scale).round() as i32,
            };
            let mut wb = to_wide(&body);
            wb.pop();
            DrawTextW(
                hdc,
                &mut wb,
                &mut text_rc,
                windows::Win32::Graphics::Gdi::DT_LEFT
                    | windows::Win32::Graphics::Gdi::DT_WORDBREAK,
            );
            SelectObject(hdc, old_f);
            let _ = DeleteObject(font);
            let _ = EndPaint(hwnd, &ps);
            LRESULT(0)
        }
        WM_DPICHANGED => {
            let new_dpi = (wparam.0 & 0xFFFF) as f64;
            let new_scale = if new_dpi > 0.0 { new_dpi / 96.0 } else { primary_scale() };
            let (is_to, to_btns, err_btn, old_font) = with_ui_state(|s| {
                let is_to = s.turn_off_hwnd == Some(hwnd);
                if is_to {
                    s.turn_off_scale = new_scale;
                    (true, s.turn_off_btns, None, s.turn_off_font)
                } else {
                    s.error_scale = new_scale;
                    (false, [None; 2], s.error_ok_btn, s.error_font)
                }
            });
            let (w, h) = if is_to {
                ((420.0 * new_scale).round() as i32, (185.0 * new_scale).round() as i32)
            } else {
                ((440.0 * new_scale).round() as i32, (180.0 * new_scale).round() as i32)
            };
            let suggested = lparam.0 as *const RECT;
            if !suggested.is_null() {
                let r = *suggested;
                let _ = SetWindowPos(hwnd, HWND_TOPMOST, r.left, r.top, w, h, Default::default());
            }
            let new_font = make_font((14.0 * new_scale).round() as i32, false);
            let bh = (30.0 * new_scale).round() as i32;
            let by = h - bh - (46.0 * new_scale).round() as i32;
            if is_to {
                let bw = (110.0 * new_scale).round() as i32;
                if let Some(b1) = to_btns[0] {
                    SendMessageW(b1, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
                    let _ = SetWindowPos(
                        b1,
                        None,
                        w - 2 * bw - (36.0 * new_scale).round() as i32,
                        by,
                        bw,
                        bh,
                        SWP_NOACTIVATE,
                    );
                }
                if let Some(b2) = to_btns[1] {
                    SendMessageW(b2, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
                    let _ = SetWindowPos(
                        b2,
                        None,
                        w - bw - (24.0 * new_scale).round() as i32,
                        by,
                        bw,
                        bh,
                        SWP_NOACTIVATE,
                    );
                }
                with_ui_state(|s| s.turn_off_font = Some(new_font));
            } else {
                let bw = (90.0 * new_scale).round() as i32;
                if let Some(b1) = err_btn {
                    SendMessageW(b1, WM_SETFONT, WPARAM(new_font.0 as usize), LPARAM(1));
                    let _ = SetWindowPos(
                        b1,
                        None,
                        w - bw - (24.0 * new_scale).round() as i32,
                        by,
                        bw,
                        bh,
                        SWP_NOACTIVATE,
                    );
                }
                with_ui_state(|s| s.error_font = Some(new_font));
            }
            if let Some(of) = old_font {
                let _ = DeleteObject(of);
            }
            let _ = InvalidateRect(hwnd, None, true);
            LRESULT(0)
        }
        WM_COMMAND => {
            let id = (wparam.0 & 0xFFFF) as isize;
            match id {
                BTN_TO_CONFIRM => {
                    close_turn_off_dialog(true);
                    LRESULT(0)
                }
                BTN_TO_CANCEL => {
                    close_turn_off_dialog(false);
                    LRESULT(0)
                }
                BTN_ERR_OK => {
                    close_error_dialog();
                    LRESULT(0)
                }
                _ => DefWindowProcW(hwnd, msg, wparam, lparam),
            }
        }
        WM_CLOSE => {
            let is_to = with_ui_state(|s| s.turn_off_hwnd == Some(hwnd));
            if is_to {
                close_turn_off_dialog(false);
            } else {
                close_error_dialog();
            }
            LRESULT(0)
        }
        _ => DefWindowProcW(hwnd, msg, wparam, lparam),
    }
}

// =========================================================================
// Folder Picker, Clipboard CF_HDROP, Recycle Bin
// =========================================================================
fn open_folder_dialog_impl() -> Option<String> {
    let lang = with_ui_state(|s| s.lang);
    let title_str = i18n::choose_folder_title(lang, branding::PRODUCT_NAME);
    let title_w = to_wide(&title_str);

    let dialog: IFileOpenDialog =
        unsafe { CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER) }.ok()?;
    let _ = unsafe { dialog.SetTitle(PCWSTR(title_w.as_ptr())) };
    let mut opts = unsafe { dialog.GetOptions() }.ok()?;
    opts |= FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM;
    let _ = unsafe { dialog.SetOptions(opts) };

    // Exclude the native folder picker dialog from capture as soon as it becomes visible.
    let stop_watch = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let stop_clone = stop_watch.clone();
    let watch_title = title_w.clone();
    let watcher = thread::spawn(move || {
        while !stop_clone.load(std::sync::atomic::Ordering::Relaxed) {
            if let Ok(hwnd) =
                unsafe { FindWindowW(PCWSTR::null(), PCWSTR(watch_title.as_ptr())) }
            {
                if !hwnd.is_invalid() && unsafe { IsWindowVisible(hwnd).as_bool() } {
                    apply_exclude_from_capture(hwnd);
                    break;
                }
            }
            thread::sleep(Duration::from_millis(25));
        }
    });

    let shown = unsafe { dialog.Show(None) };
    stop_watch.store(true, std::sync::atomic::Ordering::Relaxed);
    let _ = watcher.join();
    shown.ok()?;

    let item = unsafe { dialog.GetResult() }.ok()?;
    let pw = unsafe { item.GetDisplayName(SIGDN_FILESYSPATH) }.ok()?;
    let path = unsafe { pw.to_string() }.ok();
    unsafe { CoTaskMemFree(Some(pw.0 as *const _)) };
    path
}

fn copy_pdf_file_impl(path: &str) -> bool {
    let wide_path: Vec<u16> = OsStr::new(path).encode_wide().chain([0u16, 0u16]).collect();
    let header_size = std::mem::size_of::<DROPFILES>();
    let total_bytes = header_size + wide_path.len() * 2;
    unsafe {
        if OpenClipboard(None).is_err() {
            return false;
        }
        let ok = (|| -> bool {
            if EmptyClipboard().is_err() {
                return false;
            }
            let Ok(hmem) = GlobalAlloc(GMEM_MOVEABLE, total_bytes) else {
                return false;
            };
            let ptr = GlobalLock(hmem) as *mut u8;
            if ptr.is_null() {
                return false;
            }
            let df = DROPFILES {
                pFiles: header_size as u32,
                pt: POINT { x: 0, y: 0 },
                fNC: windows::Win32::Foundation::BOOL(0),
                fWide: windows::Win32::Foundation::BOOL(1),
            };
            std::ptr::write(ptr as *mut DROPFILES, df);
            std::ptr::copy_nonoverlapping(
                wide_path.as_ptr() as *const u8,
                ptr.add(header_size),
                wide_path.len() * 2,
            );
            let _ = GlobalUnlock(hmem);
            SetClipboardData(CF_HDROP.0 as u32, windows::Win32::Foundation::HANDLE(hmem.0)).is_ok()
        })();
        let _ = CloseClipboard();
        ok
    }
}

/// Converts an extended-length Windows path (`\\?\...` or `\\?\UNC\...`) into a form accepted by
/// `SHFileOperationW`.
pub(crate) fn clean_shell_path(abs_str: &str) -> String {
    if let Some(rest) = abs_str.strip_prefix(r"\\?\UNC\") {
        format!(r"\\{rest}")
    } else if let Some(rest) = abs_str.strip_prefix(r"\\?\unc\") {
        format!(r"\\{rest}")
    } else if let Some(rest) = abs_str.strip_prefix(r"\\?\") {
        rest.to_string()
    } else {
        abs_str.to_string()
    }
}

fn trash_file_impl(path: &str) -> Option<String> {
    let p = Path::new(path);
    if !p.is_file() {
        return None;
    }
    let abs = p.canonicalize().unwrap_or_else(|_| p.to_path_buf());
    let abs_str = abs.display().to_string();
    let clean = clean_shell_path(&abs_str);
    let mut from_wide: Vec<u16> = OsStr::new(&clean).encode_wide().collect();
    from_wide.push(0);
    from_wide.push(0);

    // FOF_WANTNUKEWARNING warns the user if a volume has no Recycle Bin (e.g., USB or network share)
    // instead of silently destroying the file; omitting FOF_SILENT / FOF_NOERRORUI allows that warning.
    let mut op = SHFILEOPSTRUCTW {
        hwnd: HWND::default(),
        wFunc: FO_DELETE,
        pFrom: PCWSTR(from_wide.as_ptr()),
        pTo: PCWSTR::null(),
        fFlags: (FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_WANTNUKEWARNING).0 as u16,
        fAnyOperationsAborted: windows::Win32::Foundation::BOOL(0),
        hNameMappings: std::ptr::null_mut(),
        lpszProgressTitle: PCWSTR::null(),
    };
    let rc = unsafe { SHFileOperationW(&mut op) };
    if rc == 0 && !op.fAnyOperationsAborted.as_bool() && !p.exists() {
        Some(format!("RecycleBin:{clean}"))
    } else {
        None
    }
}

// =========================================================================
// UI state inspection & test_ui hooks (exact parity with ui_panels.m)
// =========================================================================
fn build_ui_state_json() -> String {
    with_ui_state(|s| {
        let mut panel_ids: Vec<u32> = Vec::new();
        for opt in [s.shot_btn_hwnd, s.toolbar_hwnd, s.preview_hwnd] {
            if is_visible(opt) {
                let id = hwnd_u32(opt);
                if id > 0 {
                    panel_ids.push(id);
                }
            }
        }
        let rect_of = |h_opt: Option<HWND>| -> [f64; 4] {
            if let Some(h) = h_opt {
                let mut rc = RECT::default();
                if unsafe { GetWindowRect(h, &mut rc) }.is_ok() {
                    return [
                        rc.left as f64,
                        rc.top as f64,
                        (rc.right - rc.left) as f64,
                        (rc.bottom - rc.top) as f64,
                    ];
                }
            }
            [0.0; 4]
        };
        let bf = rect_of(s.shot_btn_hwnd);
        let tf = rect_of(s.toolbar_hwnd);
        let pf = rect_of(s.preview_hwnd);
        let edit_text = if let Some(edit) = s.preview_edit_hwnd {
            unsafe {
                let len = GetWindowTextLengthW(edit);
                if len > 0 {
                    let mut buf = vec![0u16; (len + 1) as usize];
                    let n = GetWindowTextW(edit, &mut buf) as usize;
                    from_wide(&buf[..n])
                } else {
                    String::new()
                }
            }
        } else {
            String::new()
        };
        let tb_buttons: Vec<&str> = if s.toolbar_hwnd.is_some() {
            i18n::toolbar_labels(s.lang).to_vec()
        } else {
            Vec::new()
        };
        let pv_buttons: Vec<&str> = if s.preview_hwnd.is_some() {
            i18n::preview_buttons(s.lang)
                .iter()
                .map(|(lbl, _)| *lbl)
                .collect()
        } else {
            Vec::new()
        };

        let (sp_vis, sp_name) = {
            let st = save_dialog_state().lock().unwrap();
            (st.visible, st.name.clone())
        };

        let fg = unsafe { GetForegroundWindow() };
        let mut fg_pid: u32 = 0;
        if !fg.is_invalid() {
            unsafe {
                let _ = windows::Win32::UI::WindowsAndMessaging::GetWindowThreadProcessId(
                    fg,
                    Some(&mut fg_pid),
                );
            }
        }
        let app_active = fg_pid == std::process::id();

        json!({
            "language": s.lang.code(),
            "panel_ids": panel_ids,
            "shot_button_visible": is_visible(s.shot_btn_hwnd),
            "shot_button_window_id": hwnd_u32(s.shot_btn_hwnd),
            "shot_button_frame": bf,
            "toolbar_visible": is_visible(s.toolbar_hwnd),
            "toolbar_window_id": hwnd_u32(s.toolbar_hwnd),
            "toolbar_frame": tf,
            "toolbar_buttons": tb_buttons,
            "toolbar_selected": s.toolbar_selected,
            "preview_visible": is_visible(s.preview_hwnd),
            "preview_window_id": hwnd_u32(s.preview_hwnd),
            "preview_frame": pf,
            "preview_edit_hwnd": hwnd_u32(s.preview_edit_hwnd),
            "preview_edit_text": edit_text,
            "preview_pdf_path": s.preview_pdf_path,
            "preview_buttons": pv_buttons,
            "preview_note": s.preview_note,
            "save_panel_visible": sp_vis,
            "save_panel_name": sp_name,
            "turn_off_dialog_visible": is_visible(s.turn_off_hwnd),
            "error_dialog_text": if is_visible(s.error_hwnd) { s.error_text.as_str() } else { "" },
            "preview_renaming": s.preview_renaming,
            "app_is_active": app_active,
        })
        .to_string()
    })
}

fn handle_test_ui(what: &str) {
    if what == "right_click_button" {
        if let Some(h) = with_ui_state(|s| s.shot_btn_hwnd) {
            unsafe {
                let _ = PostMessageW(h, WM_RBUTTONUP, WPARAM(0), LPARAM(0));
            }
        }
    } else if what == "turn_off_confirm" {
        close_turn_off_dialog(true);
    } else if what == "turn_off_cancel" {
        close_turn_off_dialog(false);
    } else if what == "save_click" {
        if let Some(h) = with_ui_state(|s| s.preview_hwnd) {
            unsafe {
                let _ = PostMessageW(h, WM_COMMAND, WPARAM(BTN_PV_SAVE as usize), LPARAM(0));
            }
        }
    } else if what == "save_as_click" {
        trigger_preview_save_as();
    } else if let Some(idx_str) = what.strip_prefix("save_as_format:") {
        if let Ok(idx) = idx_str.parse::<usize>() {
            let mut st = save_dialog_state().lock().unwrap();
            if st.visible && idx < SAVE_FORMATS.len() {
                st.name = replace_known_extension(&st.name, idx);
                st.pending_format_idx = Some(idx);
            }
        }
    } else if what == "save_as_cancel" {
        let cancel_hwnd = |h: isize| unsafe {
            let hwnd = HWND(h as *mut _);
            let _ = PostMessageW(hwnd, WM_CLOSE, WPARAM(0), LPARAM(0));
            let _ = PostMessageW(hwnd, WM_COMMAND, WPARAM(IDCANCEL.0 as usize), LPARAM(0));
        };
        let dlg_hwnd = save_dialog_state().lock().unwrap().hwnd;
        if dlg_hwnd != 0 {
            cancel_hwnd(dlg_hwnd);
        } else {
            // If dialog is still opening, wait briefly and cancel once HWND is discovered.
            thread::spawn(move || {
                for _ in 0..40 {
                    let h = save_dialog_state().lock().unwrap().hwnd;
                    if h != 0 {
                        cancel_hwnd(h);
                        break;
                    }
                    thread::sleep(Duration::from_millis(50));
                }
            });
        }
    } else if what == "copy_click" {
        if let Some(h) = with_ui_state(|s| s.preview_hwnd) {
            unsafe {
                let _ = PostMessageW(h, WM_COMMAND, WPARAM(BTN_PV_COPY as usize), LPARAM(0));
            }
        }
    } else if what == "rename_click" {
        if let Some(h) = with_ui_state(|s| s.preview_hwnd) {
            unsafe {
                let _ = PostMessageW(h, WM_COMMAND, WPARAM(BTN_PV_RENAME as usize), LPARAM(0));
            }
        }
    } else if what == "delete_click" {
        do_preview_delete();
    } else if what == "error_close" {
        close_error_dialog();
    }
}

// =========================================================================
// Public Rust API matching platform::macos
// =========================================================================
pub fn register_hotkey(vk: u32, mods: u32, cb: VoidCb) -> i32 {
    let (tx, rx) = mpsc::sync_channel(1);
    send_cmd(UiCmd::RegisterHotkey {
        vk,
        mods,
        cb,
        reply: tx,
    });
    rx.recv().unwrap_or(-1)
}

pub fn unregister_hotkey() {
    send_cmd(UiCmd::UnregisterHotkey);
}

pub fn set_shot_button(
    visible: bool,
    x: f64,
    y: f64,
    click_cb: VoidCb,
    move_cb: MoveCb,
    turn_off_cb: VoidCb,
) {
    send_cmd(UiCmd::SetShotButton {
        visible,
        x,
        y,
        click_cb,
        move_cb,
        turn_off_cb,
    });
}

pub fn show_toolbar(x: f64, y: f64, selected_mode: &str, mode_cb: StrCb) {
    send_cmd(UiCmd::ShowToolbar {
        x,
        y,
        selected_mode: selected_mode.to_string(),
        mode_cb,
    });
}

pub fn hide_toolbar() {
    send_cmd(UiCmd::HideToolbar);
}

#[allow(clippy::too_many_arguments)]
pub fn show_preview(
    pdf_path: &str,
    warning: &str,
    x: f64,
    y: f64,
    rename_cb: StrCb,
    action_cb: StrCb,
    hover_cb: BoolCb,
    save_as_cb: SaveAsCb,
) {
    send_cmd(UiCmd::ShowPreview {
        pdf_path: pdf_path.to_string(),
        warning: warning.to_string(),
        x,
        y,
        rename_cb,
        action_cb,
        hover_cb,
        save_as_cb,
    });
}

pub fn hide_preview() {
    send_cmd(UiCmd::HidePreview);
}

pub fn set_save_format(format: &str) {
    send_cmd(UiCmd::SetSaveFormat(format.to_string()));
}

pub fn set_language(code: &str) {
    send_cmd(UiCmd::SetLanguage(Lang::from_code_or_default(code)));
}

pub fn set_preview_note(text: &str, is_warning: bool) {
    send_cmd(UiCmd::SetPreviewNote {
        text: text.to_string(),
        is_warning,
    });
}

pub fn update_preview_path(pdf_path: &str) {
    send_cmd(UiCmd::UpdatePreviewPath(pdf_path.to_string()));
}

pub fn show_area_overlay(
    phys_x: i32,
    phys_y: i32,
    phys_w: i32,
    phys_h: i32,
    scale: f64,
    cb: AreaCb,
) {
    send_cmd(UiCmd::ShowAreaOverlay {
        phys_x,
        phys_y,
        phys_w,
        phys_h,
        scale,
        cb,
    });
}

pub fn show_test_panel(phys_x: i32, phys_y: i32, phys_w: i32, phys_h: i32, scale: f64) -> u32 {
    let (tx, rx) = mpsc::sync_channel(1);
    send_cmd(UiCmd::ShowTestPanel {
        phys_x,
        phys_y,
        phys_w,
        phys_h,
        scale,
        reply: tx,
    });
    rx.recv().unwrap_or(0)
}

pub fn pump_events(seconds: f64) {
    thread::sleep(Duration::from_secs_f64(seconds.max(0.0)));
}

pub fn hide_test_panel() {
    send_cmd(UiCmd::HideTestPanel);
}

pub fn show_error(text: &str, permission: bool) {
    send_cmd(UiCmd::ShowError {
        text: text.to_string(),
        permission,
    });
}

pub fn copy_pdf_file(path: &str) -> bool {
    copy_pdf_file_impl(path)
}

pub fn trash_file(path: &str) -> Option<String> {
    trash_file_impl(path)
}

pub fn choose_folder() -> Option<String> {
    let (tx, rx) = mpsc::sync_channel(1);
    send_cmd(UiCmd::ChooseFolder { reply: tx });
    rx.recv().ok().flatten()
}

pub fn ui_state_json() -> String {
    let (tx, rx) = mpsc::sync_channel(1);
    send_cmd(UiCmd::UiStateJson { reply: tx });
    rx.recv().unwrap_or_else(|_| "{}".to_string())
}

pub fn test_ui(what: &str) {
    send_cmd(UiCmd::TestUi(what.to_string()));
}

#[cfg(test)]
mod tests {
    use super::{clean_shell_path, load_icon_rgba, render_shot_button_bgra, shot_button_icon_rect};

    #[test]
    fn small_slip_is_a_click_and_long_move_is_a_drag() {
        assert!(!super::is_shot_btn_drag(4, 4, 1.0));
        assert!(!super::is_shot_btn_drag(-12, 0, 1.0));
        assert!(super::is_shot_btn_drag(13, 0, 1.0));
        assert!(super::is_shot_btn_drag(-10, 10, 1.0));
        assert!(!super::is_shot_btn_drag(20, 0, 2.0));
        assert!(super::is_shot_btn_drag(25, 0, 2.0));
    }

    #[test]
    fn clean_shell_path_handles_local_and_unc_paths() {
        assert_eq!(
            clean_shell_path(r"\\?\C:\Users\Alice\Documents\Shot.pdf"),
            r"C:\Users\Alice\Documents\Shot.pdf"
        );
        assert_eq!(
            clean_shell_path(r"\\?\UNC\fileserver\team\Shot.pdf"),
            r"\\fileserver\team\Shot.pdf"
        );
        assert_eq!(
            clean_shell_path(r"C:\plain\Shot.pdf"),
            r"C:\plain\Shot.pdf"
        );
    }

    #[test]
    fn icon_source_preserves_full_rounded_corners() {
        let (w, h, rgba) = load_icon_rgba().expect("load_icon_rgba");
        assert_eq!((w, h), (1024, 1024));
        let alpha_at = |x: usize, y: usize| rgba[(y * w as usize + x) * 4 + 3];
        assert_eq!(alpha_at(0, 0), 0, "top-left corner must be transparent");
        assert_eq!(alpha_at(50, 50), 0, "rounded corner cutout must be transparent");
        assert_eq!(alpha_at(100, 100), 255, "interior must be opaque");
    }

    #[test]
    fn shot_button_render_is_rounded_antialiased_with_shadow() {
        let icon = load_icon_rgba().expect("load_icon_rgba");
        for (size_px, scale) in [(52i32, 1.0f64), (78i32, 1.5f64)] {
            let bgra = render_shot_button_bgra(size_px, scale, Some(&icon));
            assert_eq!(bgra.len(), (size_px * size_px * 4) as usize);
            let px = |x: i32, y: i32| -> [u8; 4] {
                let i = ((y * size_px + x) as usize) * 4;
                [bgra[i], bgra[i + 1], bgra[i + 2], bgra[i + 3]]
            };

            // Outer canvas corners must be completely transparent.
            for (cx, cy) in [
                (0, 0),
                (size_px - 1, 0),
                (0, size_px - 1),
                (size_px - 1, size_px - 1),
            ] {
                assert_eq!(px(cx, cy)[3], 0, "outer corner ({cx},{cy}) should be transparent");
            }

            // Inner icon bounding-box corners must NOT be solid opaque (proves rounded squircle).
            let (ix, iy, isz) = shot_button_icon_rect(size_px, scale);
            for (cx, cy) in [
                (ix, iy),
                (ix + isz - 1, iy),
                (ix, iy + isz - 1),
                (ix + isz - 1, iy + isz - 1),
            ] {
                assert!(
                    px(cx, cy)[3] < 90,
                    "icon corner ({cx},{cy}) at scale {scale} should be rounded, got alpha {}",
                    px(cx, cy)[3]
                );
            }

            // Center must be opaque.
            assert_eq!(px(size_px / 2, size_px / 2)[3], 255);

            // Soft black drop shadow right below the icon bottom center.
            let sh = px(size_px / 2, iy + isz + 1);
            assert!(
                sh[3] > 0 && sh[3] < 120 && sh[0] == 0 && sh[1] == 0 && sh[2] == 0,
                "expected soft black drop shadow below icon at scale {scale}, got {sh:?}"
            );

            // Smooth anti-aliasing band + premultiplied alpha invariant for every pixel.
            let mut aa_count = 0usize;
            for p in bgra.chunks_exact(4) {
                let (b, g, r, a) = (p[0], p[1], p[2], p[3]);
                assert!(
                    b <= a && g <= a && r <= a,
                    "premultiplied invariant violated: BGRA=({b},{g},{r},{a})"
                );
                if a > 10 && a < 245 {
                    aa_count += 1;
                }
            }
            assert!(
                aa_count >= 40,
                "expected smooth anti-aliased pixels at scale {scale}, got {aa_count}"
            );
        }
    }
}
