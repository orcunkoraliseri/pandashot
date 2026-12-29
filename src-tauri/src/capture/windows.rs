use std::ffi::OsString;
use std::fs;
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::PathBuf;
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

use windows::core::{w, Interface, PCWSTR};
use windows::Foundation::TypedEventHandler;
use windows::Graphics::Capture::{
    Direct3D11CaptureFrame, Direct3D11CaptureFramePool, GraphicsCaptureItem,
};
use windows::Graphics::DirectX::Direct3D11::IDirect3DDevice;
use windows::Graphics::DirectX::DirectXPixelFormat;
use windows::Win32::Foundation::{BOOL, HWND, LPARAM, POINT, RECT};
use windows::Win32::Graphics::Direct3D::{
    D3D_DRIVER_TYPE_HARDWARE, D3D_DRIVER_TYPE_WARP, D3D_FEATURE_LEVEL_11_0,
};
use windows::Win32::Graphics::Direct3D11::{
    D3D11CreateDevice, ID3D11Device, ID3D11Texture2D, D3D11_CPU_ACCESS_READ,
    D3D11_CREATE_DEVICE_BGRA_SUPPORT, D3D11_MAPPED_SUBRESOURCE, D3D11_MAP_READ, D3D11_SDK_VERSION,
    D3D11_TEXTURE2D_DESC, D3D11_USAGE_STAGING,
};
use windows::Win32::Graphics::Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED};
use windows::Win32::Graphics::Dxgi::IDXGIDevice;
use windows::Win32::Graphics::Gdi::{
    CreateDCW, DeleteDC, EnumDisplayMonitors, GetMonitorInfoW, HDC, HMONITOR, MONITORINFOEXW,
};
use windows::Win32::UI::ColorSystem::GetICMProfileW;
use windows::Win32::System::WinRT::Direct3D11::{
    CreateDirect3D11DeviceFromDXGIDevice, IDirect3DDxgiInterfaceAccess,
};
use windows::Win32::System::WinRT::Graphics::Capture::IGraphicsCaptureItemInterop;
use windows::Win32::System::WinRT::{RoInitialize, RO_INIT_MULTITHREADED};
use windows::Win32::UI::HiDpi::{GetDpiForMonitor, MDT_EFFECTIVE_DPI};
use windows::Win32::UI::WindowsAndMessaging::{
    EnumWindows, GetClassNameW, GetCursorPos, GetWindowDisplayAffinity, GetWindowLongW,
    GetWindowRect, GetWindowTextLengthW, GetWindowTextW, GetWindowThreadProcessId, IsIconic,
    IsWindowVisible, GWL_EXSTYLE, MONITORINFOF_PRIMARY, WDA_EXCLUDEFROMCAPTURE, WS_EX_TOOLWINDOW,
};

use crate::capture::{CaptureBackend, CaptureError, CapturedFrame, MonitorInfo};
use crate::image_io::DecodedImage;

#[derive(Debug, Clone)]
pub struct WinMonitor {
    pub info: MonitorInfo,
    pub hmonitor: isize,
    pub phys_left: i32,
    pub phys_top: i32,
    pub phys_w: i32,
    pub phys_h: i32,
    pub work_left: i32,
    pub work_top: i32,
    pub work_w: i32,
    pub work_h: i32,
    pub device_name: String,
}

fn stable_monitor_id(device_name: &str) -> u32 {
    let mut h: u32 = 2166136261;
    for b in device_name.as_bytes() {
        h ^= *b as u32;
        h = h.wrapping_mul(16777619);
    }
    if h == 0 {
        1
    } else {
        h
    }
}

unsafe extern "system" fn monitor_enum_proc(
    hmon: HMONITOR,
    _hdc: HDC,
    _rect: *mut RECT,
    data: LPARAM,
) -> BOOL {
    let list = &mut *(data.0 as *mut Vec<WinMonitor>);
    let mut mi = MONITORINFOEXW::default();
    mi.monitorInfo.cbSize = std::mem::size_of::<MONITORINFOEXW>() as u32;
    if !GetMonitorInfoW(hmon, &mut mi.monitorInfo as *mut _ as *mut _).as_bool() {
        return BOOL(1);
    }
    let nul = mi
        .szDevice
        .iter()
        .position(|&c| c == 0)
        .unwrap_or(mi.szDevice.len());
    let device_name = OsString::from_wide(&mi.szDevice[..nul])
        .to_string_lossy()
        .into_owned();

    let mut dpi_x: u32 = 96;
    let mut dpi_y: u32 = 96;
    let _ = GetDpiForMonitor(hmon, MDT_EFFECTIVE_DPI, &mut dpi_x, &mut dpi_y);
    let scale = if dpi_x > 0 { dpi_x as f64 / 96.0 } else { 1.0 };

    let rc = mi.monitorInfo.rcMonitor;
    let wk = mi.monitorInfo.rcWork;
    let phys_w = (rc.right - rc.left).max(1);
    let phys_h = (rc.bottom - rc.top).max(1);
    let work_w = (wk.right - wk.left).max(1);
    let work_h = (wk.bottom - wk.top).max(1);
    let is_main = (mi.monitorInfo.dwFlags & MONITORINFOF_PRIMARY) != 0;

    list.push(WinMonitor {
        info: MonitorInfo {
            id: stable_monitor_id(&device_name),
            origin_x: rc.left as f64,
            origin_y: rc.top as f64,
            width_pt: phys_w as f64 / scale,
            height_pt: phys_h as f64 / scale,
            scale,
            is_main,
        },
        hmonitor: hmon.0 as isize,
        phys_left: rc.left,
        phys_top: rc.top,
        phys_w,
        phys_h,
        work_left: wk.left,
        work_top: wk.top,
        work_w,
        work_h,
        device_name,
    });
    BOOL(1)
}

pub fn enumerate_win_monitors() -> Vec<WinMonitor> {
    let mut list: Vec<WinMonitor> = Vec::new();
    unsafe {
        let _ = EnumDisplayMonitors(
            HDC::default(),
            None,
            Some(monitor_enum_proc),
            LPARAM(&mut list as *mut Vec<WinMonitor> as isize),
        );
    }
    list
}

/// Maps physical screen pointer coordinates `(px, py)` into the `MonitorInfo` coordinate space
/// so `select_monitor_for_point` always hits the true containing monitor even across mixed DPIs.
pub fn pointer_in_monitor_space(monitors: &[WinMonitor]) -> Option<(f64, f64)> {
    let mut pt = POINT::default();
    unsafe { GetCursorPos(&mut pt) }.ok()?;
    if let Some(m) = monitors.iter().find(|m| {
        pt.x >= m.phys_left
            && pt.x < m.phys_left + m.phys_w
            && pt.y >= m.phys_top
            && pt.y < m.phys_top + m.phys_h
    }) {
        return Some((
            m.info.origin_x + (pt.x - m.phys_left) as f64 / m.info.scale,
            m.info.origin_y + (pt.y - m.phys_top) as f64 / m.info.scale,
        ));
    }
    Some((pt.x as f64, pt.y as f64))
}

/// Reads the raw ICC/ICM colour profile bytes associated with `device_name`.
pub fn read_monitor_icc(device_name: &str) -> (Option<Vec<u8>>, String) {
    let dev_wide: Vec<u16> = OsString::from(device_name)
        .encode_wide()
        .chain(Some(0))
        .collect();
    let hdc = unsafe { CreateDCW(w!("DISPLAY"), PCWSTR(dev_wide.as_ptr()), PCWSTR::null(), None) };
    if !hdc.is_invalid() {
        let mut buf = vec![0u16; 512];
        let mut size = buf.len() as u32;
        let ok = unsafe { GetICMProfileW(hdc, &mut size, windows::core::PWSTR(buf.as_mut_ptr())) }
            .as_bool();
        unsafe {
            let _ = DeleteDC(hdc);
        }
        if ok {
            let nul = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
            let path = PathBuf::from(OsString::from_wide(&buf[..nul]));
            if let Ok(bytes) = fs::read(&path) {
                if !bytes.is_empty() {
                    let name = path
                        .file_name()
                        .and_then(|n| n.to_str())
                        .unwrap_or("display.icm");
                    return (Some(bytes), format!("monitor-icm:{name}"));
                }
            }
        }
    }

    let srgb = PathBuf::from(r"C:\Windows\System32\spool\drivers\color\sRGB Color Space Profile.icm");
    if let Ok(bytes) = fs::read(&srgb) {
        if !bytes.is_empty() {
            return (Some(bytes), "windows-srgb-fallback".to_string());
        }
    }
    (None, "none".to_string())
}

fn create_d3d_device() -> Result<ID3D11Device, CaptureError> {
    for driver in [D3D_DRIVER_TYPE_HARDWARE, D3D_DRIVER_TYPE_WARP] {
        let mut device = None;
        let levels = [D3D_FEATURE_LEVEL_11_0];
        let hr = unsafe {
            D3D11CreateDevice(
                None,
                driver,
                None,
                D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                Some(&levels),
                D3D11_SDK_VERSION,
                Some(&mut device),
                None,
                None,
            )
        };
        if hr.is_ok() {
            if let Some(dev) = device {
                return Ok(dev);
            }
        }
    }
    Err(CaptureError::HelperFailed(
        "Could not initialize Direct3D11 device for screen capture".to_string(),
    ))
}

fn capture_monitor_wgc(win_mon: &WinMonitor) -> Result<(DecodedImage, f64), CaptureError> {
    // Capture runs on a short worker thread initialized in MTA so WinRT FreeThreaded callbacks work
    // cleanly regardless of whether the caller thread is STA (Tauri/UI) or uninitialized (CLI).
    let hmon_raw = win_mon.hmonitor;
    let device_name = win_mon.device_name.clone();
    let expected_w = win_mon.phys_w as u32;
    let expected_h = win_mon.phys_h as u32;

    let handle = std::thread::spawn(move || -> Result<(DecodedImage, f64), CaptureError> {
        unsafe {
            let _ = RoInitialize(RO_INIT_MULTITHREADED);
        }

        let d3d_device = create_d3d_device()?;
        let dxgi_device: IDXGIDevice = d3d_device
            .cast()
            .map_err(|e| CaptureError::HelperFailed(format!("IDXGIDevice cast: {e}")))?;
        let inspectable = unsafe { CreateDirect3D11DeviceFromDXGIDevice(&dxgi_device) }
            .map_err(|e| CaptureError::HelperFailed(format!("CreateDirect3D11Device: {e}")))?;
        let winrt_device: IDirect3DDevice = inspectable
            .cast()
            .map_err(|e| CaptureError::HelperFailed(format!("IDirect3DDevice cast: {e}")))?;

        let interop = windows::core::factory::<GraphicsCaptureItem, IGraphicsCaptureItemInterop>()
            .map_err(|e| CaptureError::HelperFailed(format!("GraphicsCaptureItem factory: {e}")))?;
        let item: GraphicsCaptureItem = unsafe {
            interop.CreateForMonitor(HMONITOR(hmon_raw as *mut std::ffi::c_void))
        }
        .map_err(|e| CaptureError::HelperFailed(format!("CreateForMonitor: {e}")))?;

        let size = item
            .Size()
            .map_err(|e| CaptureError::HelperFailed(format!("Capture item size: {e}")))?;
        let cap_w = (size.Width.max(1)) as u32;
        let cap_h = (size.Height.max(1)) as u32;

        let frame_pool = Direct3D11CaptureFramePool::CreateFreeThreaded(
            &winrt_device,
            DirectXPixelFormat::B8G8R8A8UIntNormalized,
            1,
            size,
        )
        .map_err(|e| CaptureError::HelperFailed(format!("CreateFreeThreaded: {e}")))?;

        let session = frame_pool
            .CreateCaptureSession(&item)
            .map_err(|e| CaptureError::HelperFailed(format!("CreateCaptureSession: {e}")))?;
        // Hide mouse cursor (Windows 10 2004+).
        let _ = session.SetIsCursorCaptureEnabled(false);
        // Hide yellow capture border (Windows 11+; harmlessly unsupported on Windows 10).
        let _ = session.SetIsBorderRequired(false);

        let slot: Arc<(Mutex<Option<Direct3D11CaptureFrame>>, Condvar)> =
            Arc::new((Mutex::new(None), Condvar::new()));
        let slot_cb = slot.clone();
        let token = frame_pool
            .FrameArrived(&TypedEventHandler::<
                Direct3D11CaptureFramePool,
                windows::core::IInspectable,
            >::new(move |sender, _| {
                if let Some(pool) = sender {
                    if let Ok(frame) = pool.TryGetNextFrame() {
                        let (lock, cvar) = &*slot_cb;
                        if let Ok(mut guard) = lock.lock() {
                            if guard.is_none() {
                                *guard = Some(frame);
                                cvar.notify_one();
                            }
                        }
                    }
                }
                Ok(())
            }))
            .map_err(|e| CaptureError::HelperFailed(format!("FrameArrived: {e}")))?;

        session
            .StartCapture()
            .map_err(|e| CaptureError::HelperFailed(format!("StartCapture: {e}")))?;

        let frame = {
            let (lock, cvar) = &*slot;
            let guard = lock.lock().unwrap();
            let (mut guard, _) = cvar
                .wait_timeout_while(guard, Duration::from_secs(5), |f| f.is_none())
                .unwrap();
            guard.take()
        };

        let stop_start = Instant::now();
        let _ = frame_pool.RemoveFrameArrived(token);
        let _ = session.Close();
        let _ = frame_pool.Close();
        let stop_ms = stop_start.elapsed().as_secs_f64() * 1000.0;

        let frame = frame.ok_or_else(|| {
            CaptureError::HelperFailed("Timed out waiting for Windows Graphics Capture frame".to_string())
        })?;

        let surface = frame
            .Surface()
            .map_err(|e| CaptureError::HelperFailed(format!("Frame surface: {e}")))?;
        let access: IDirect3DDxgiInterfaceAccess = surface
            .cast()
            .map_err(|e| CaptureError::HelperFailed(format!("DXGI access cast: {e}")))?;
        let src_tex: ID3D11Texture2D = unsafe { access.GetInterface() }
            .map_err(|e| CaptureError::HelperFailed(format!("GetInterface texture: {e}")))?;

        let mut desc = D3D11_TEXTURE2D_DESC::default();
        unsafe { src_tex.GetDesc(&mut desc) };

        let mut staging_desc = desc;
        staging_desc.Usage = D3D11_USAGE_STAGING;
        staging_desc.BindFlags = 0;
        staging_desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ.0 as u32;
        staging_desc.MiscFlags = 0;

        let mut staging_tex: Option<ID3D11Texture2D> = None;
        unsafe { d3d_device.CreateTexture2D(&staging_desc, None, Some(&mut staging_tex)) }
            .map_err(|e| CaptureError::HelperFailed(format!("CreateTexture2D staging: {e}")))?;
        let staging_tex = staging_tex.unwrap();

        let ctx = unsafe { d3d_device.GetImmediateContext() }
            .map_err(|e| CaptureError::HelperFailed(format!("GetImmediateContext: {e}")))?;
        unsafe { ctx.CopyResource(&staging_tex, &src_tex) };

        let mut mapped = D3D11_MAPPED_SUBRESOURCE::default();
        unsafe { ctx.Map(&staging_tex, 0, D3D11_MAP_READ, 0, Some(&mut mapped)) }
            .map_err(|e| CaptureError::HelperFailed(format!("Map staging texture: {e}")))?;

        let w = desc.Width.min(cap_w);
        let h = desc.Height.min(cap_h);
        if w != expected_w || h != expected_h {
            eprintln!(
                "NOTE: WGC captured {w}x{h} vs monitor {expected_w}x{expected_h} on {device_name}"
            );
        }

        let mut rgb = Vec::with_capacity((w as usize) * (h as usize) * 3);
        let row_pitch = mapped.RowPitch as usize;
        let base_ptr = mapped.pData as *const u8;
        for row in 0..(h as usize) {
            let row_slice =
                unsafe { std::slice::from_raw_parts(base_ptr.add(row * row_pitch), (w as usize) * 4) };
            for px in row_slice.chunks_exact(4) {
                // B8G8R8A8 -> R8G8B8
                rgb.push(px[2]);
                rgb.push(px[1]);
                rgb.push(px[0]);
            }
        }

        unsafe { ctx.Unmap(&staging_tex, 0) };
        let _ = frame.Close();

        let (icc_profile, _icc_src) = read_monitor_icc(&device_name);
        Ok((
            DecodedImage {
                width: w,
                height: h,
                rgb,
                icc_profile,
            },
            stop_ms,
        ))
    });

    handle
        .join()
        .map_err(|_| CaptureError::HelperFailed("Capture worker thread panicked".to_string()))?
}

struct TitleSearch {
    mon_rect: RECT,
    own_pid: u32,
    found: Option<String>,
}

fn rect_intersects(a: &RECT, b: &RECT) -> bool {
    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
}

unsafe extern "system" fn title_enum_proc(hwnd: HWND, lparam: LPARAM) -> BOOL {
    let ctx = &mut *(lparam.0 as *mut TitleSearch);
    if !IsWindowVisible(hwnd).as_bool() || IsIconic(hwnd).as_bool() {
        return BOOL(1);
    }

    let mut pid: u32 = 0;
    let _ = GetWindowThreadProcessId(hwnd, Some(&mut pid));
    if pid == 0 || pid == ctx.own_pid {
        return BOOL(1);
    }

    let ex_style = GetWindowLongW(hwnd, GWL_EXSTYLE) as u32;
    if (ex_style & WS_EX_TOOLWINDOW.0) != 0 {
        return BOOL(1);
    }

    let mut cloaked: u32 = 0;
    if DwmGetWindowAttribute(
        hwnd,
        DWMWA_CLOAKED,
        &mut cloaked as *mut u32 as *mut _,
        std::mem::size_of::<u32>() as u32,
    )
    .is_ok()
        && cloaked != 0
    {
        return BOOL(1);
    }

    let mut rc = RECT::default();
    if GetWindowRect(hwnd, &mut rc).is_err() {
        return BOOL(1);
    }
    if (rc.right - rc.left) < 20 || (rc.bottom - rc.top) < 20 || !rect_intersects(&rc, &ctx.mon_rect) {
        return BOOL(1);
    }

    let mut class_buf = [0u16; 128];
    let clen = GetClassNameW(hwnd, &mut class_buf) as usize;
    let class_name = OsString::from_wide(&class_buf[..clen])
        .to_string_lossy()
        .into_owned();
    if matches!(
        class_name.as_str(),
        "Progman"
            | "WorkerW"
            | "Shell_TrayWnd"
            | "Shell_SecondaryTrayWnd"
            | "NotifyIconOverflowWindow"
            | "Windows.UI.Core.CoreWindow"
            | "EdgeUiInputTopWndClass"
    ) || class_name.starts_with("PandaShot")
    {
        return BOOL(1);
    }

    let tlen = GetWindowTextLengthW(hwnd);
    if tlen <= 0 {
        return BOOL(1);
    }
    let mut tbuf = vec![0u16; (tlen + 1) as usize];
    let read = GetWindowTextW(hwnd, &mut tbuf) as usize;
    if read > 0 {
        let title = OsString::from_wide(&tbuf[..read])
            .to_string_lossy()
            .trim()
            .to_string();
        if !title.is_empty() {
            ctx.found = Some(title);
            return BOOL(0);
        }
    }
    BOOL(1)
}

pub fn frontmost_window_title_on_monitor(win_mon: &WinMonitor) -> Option<String> {
    let mut search = TitleSearch {
        mon_rect: RECT {
            left: win_mon.phys_left,
            top: win_mon.phys_top,
            right: win_mon.phys_left + win_mon.phys_w,
            bottom: win_mon.phys_top + win_mon.phys_h,
        },
        own_pid: std::process::id(),
        found: None,
    };
    unsafe {
        let _ = EnumWindows(
            Some(title_enum_proc),
            LPARAM(&mut search as *mut TitleSearch as isize),
        );
    }
    search.found
}

pub struct WindowsCaptureBackend;

impl WindowsCaptureBackend {
    pub fn bundled(_stop_log_path: Option<PathBuf>) -> Self {
        Self
    }
}

impl CaptureBackend for WindowsCaptureBackend {
    fn list_monitors(&self) -> Result<Vec<MonitorInfo>, CaptureError> {
        let mons: Vec<MonitorInfo> = enumerate_win_monitors()
            .into_iter()
            .map(|m| m.info)
            .collect();
        if mons.is_empty() {
            Err(CaptureError::NoMonitor)
        } else {
            Ok(mons)
        }
    }

    fn pointer_location(&self) -> Result<(f64, f64), CaptureError> {
        let mons = enumerate_win_monitors();
        pointer_in_monitor_space(&mons).ok_or_else(|| {
            CaptureError::HelperFailed("Could not read pointer location".to_string())
        })
    }

    fn capture_monitor(
        &self,
        monitor: &MonitorInfo,
        expect_window_ids: &[u32],
    ) -> Result<CapturedFrame, CaptureError> {
        // Verify every expected PandaShot window handle has WDA_EXCLUDEFROMCAPTURE set.
        let mut excluded_count = 0usize;
        for &wid in expect_window_ids {
            if wid == 0 {
                continue;
            }
            let hwnd = HWND(wid as usize as *mut std::ffi::c_void);
            if unsafe { IsWindowVisible(hwnd).as_bool() } {
                let mut affinity: u32 = 0;
                let ok = unsafe { GetWindowDisplayAffinity(hwnd, &mut affinity) }.is_ok();
                if !ok || affinity != WDA_EXCLUDEFROMCAPTURE.0 {
                    return Err(CaptureError::NotListed(format!(
                        "Window 0x{wid:x} does not have WDA_EXCLUDEFROMCAPTURE set (affinity={affinity})"
                    )));
                }
                excluded_count += 1;
            }
        }

        let mons = enumerate_win_monitors();
        let win_mon = mons
            .iter()
            .find(|m| m.info.id == monitor.id)
            .or_else(|| mons.iter().find(|m| m.info.is_main))
            .or_else(|| mons.first())
            .ok_or(CaptureError::NoMonitor)?;

        let (_icc_unused, icc_source) = read_monitor_icc(&win_mon.device_name);
        let (image, stop_ms) = capture_monitor_wgc(win_mon)?;

        Ok(CapturedFrame {
            image,
            monitor: win_mon.info.clone(),
            stop_timed_out: false,
            stop_ms,
            stop_error: None,
            helper_pid: std::process::id(),
            helper_exit_local: String::new(),
            force_ended: false,
            anchor_window_id: 0,
            excluded_window_count: excluded_count,
            icc_source,
        })
    }

    fn frontmost_window_title(
        &self,
        monitor: &MonitorInfo,
        _exclude_bundle_id: &str,
    ) -> Option<String> {
        let mons = enumerate_win_monitors();
        let win_mon = mons
            .iter()
            .find(|m| m.info.id == monitor.id)
            .or_else(|| mons.iter().find(|m| m.info.is_main))
            .or_else(|| mons.first())?;
        frontmost_window_title_on_monitor(win_mon)
    }
}
