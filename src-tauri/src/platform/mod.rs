#[cfg(target_os = "macos")]
pub mod macos {
    use std::ffi::{CStr, CString};
    use std::os::raw::{c_char, c_double, c_int};

    extern "C" {
        fn pdfshot_mac_free_str(p: *mut c_char);
        fn pdfshot_mac_list_monitors_json() -> *mut c_char;
        fn pdfshot_mac_pointer_location(out_x: *mut c_double, out_y: *mut c_double) -> c_int;
        fn pdfshot_mac_frontmost_window_title(
            mon_x: c_double,
            mon_y: c_double,
            mon_w: c_double,
            mon_h: c_double,
            exclude_bundle_id: *const c_char,
        ) -> *mut c_char;
        fn pdfshot_mac_show_test_panel(
            mon_x: c_double,
            mon_y: c_double,
            mon_w: c_double,
            mon_h: c_double,
        ) -> u32;
        fn pdfshot_mac_pump_events(seconds: c_double);
        fn pdfshot_mac_hide_test_panel();
        fn pdfshot_mac_show_area_overlay(
            mon_x: c_double,
            mon_y: c_double,
            mon_w: c_double,
            mon_h: c_double,
            callback: extern "C" fn(c_int, c_double, c_double, c_double, c_double),
        );
        fn pdfshot_mac_register_hotkey(
            keycode: u32,
            mods: u32,
            cb: extern "C" fn(),
        ) -> c_int;
        fn pdfshot_mac_unregister_hotkey();
        fn pdfshot_mac_set_shot_button(
            visible: c_int,
            x: c_double,
            y: c_double,
            click_cb: extern "C" fn(),
            move_cb: extern "C" fn(c_double, c_double),
            turn_off_cb: extern "C" fn(),
        );
        fn pdfshot_mac_test_ui(what: *const c_char);
        fn pdfshot_mac_show_toolbar(
            x: c_double,
            y: c_double,
            selected_mode: *const c_char,
            mode_cb: extern "C" fn(*const c_char),
        );
        fn pdfshot_mac_hide_toolbar();
        fn pdfshot_mac_show_preview(
            pdf_path: *const c_char,
            warning_text: *const c_char,
            x: c_double,
            y: c_double,
            rename_cb: extern "C" fn(*const c_char),
            action_cb: extern "C" fn(*const c_char),
            hover_cb: extern "C" fn(c_int),
            save_as_cb: extern "C" fn(*const c_char, *const c_char),
        );
        fn pdfshot_mac_hide_preview();
        fn pdfshot_mac_show_error(text: *const c_char, permission: c_int);
        fn pdfshot_mac_set_save_format(format: *const c_char);
        fn pdfshot_mac_export_image(
            pdf_path: *const c_char,
            dest: *const c_char,
            format: *const c_char,
        ) -> c_int;
        fn pdfshot_mac_set_preview_note(text: *const c_char, is_warning: c_int);
        fn pdfshot_mac_update_preview_path(pdf_path: *const c_char);
        fn pdfshot_mac_copy_pdf_file(path: *const c_char) -> c_int;
        fn pdfshot_mac_trash_file(path: *const c_char) -> *mut c_char;
        fn pdfshot_mac_choose_folder() -> *mut c_char;
        fn pdfshot_mac_ui_state_json() -> *mut c_char;
    }

    pub fn list_monitors_json() -> String {
        unsafe {
            let ptr = pdfshot_mac_list_monitors_json();
            if ptr.is_null() {
                return "[]".to_string();
            }
            let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
            pdfshot_mac_free_str(ptr);
            s
        }
    }

    pub fn pointer_location() -> Option<(f64, f64)> {
        let mut x = 0.0f64;
        let mut y = 0.0f64;
        let ok = unsafe { pdfshot_mac_pointer_location(&mut x, &mut y) };
        if ok != 0 { Some((x, y)) } else { None }
    }

    pub fn frontmost_window_title(
        mon_x: f64,
        mon_y: f64,
        mon_w: f64,
        mon_h: f64,
        exclude_bundle_id: &str,
    ) -> Option<String> {
        let c_excl = CString::new(exclude_bundle_id).ok()?;
        unsafe {
            let ptr = pdfshot_mac_frontmost_window_title(
                mon_x,
                mon_y,
                mon_w,
                mon_h,
                c_excl.as_ptr(),
            );
            if ptr.is_null() {
                return None;
            }
            let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
            pdfshot_mac_free_str(ptr);
            if s.trim().is_empty() { None } else { Some(s) }
        }
    }

    pub fn show_test_panel(mon_x: f64, mon_y: f64, mon_w: f64, mon_h: f64) -> u32 {
        unsafe { pdfshot_mac_show_test_panel(mon_x, mon_y, mon_w, mon_h) }
    }

    pub fn pump_events(seconds: f64) {
        unsafe { pdfshot_mac_pump_events(seconds) }
    }

    pub fn hide_test_panel() {
        unsafe { pdfshot_mac_hide_test_panel() }
    }

    pub fn show_area_overlay(
        mon_x: f64,
        mon_y: f64,
        mon_w: f64,
        mon_h: f64,
        callback: extern "C" fn(c_int, c_double, c_double, c_double, c_double),
    ) {
        unsafe { pdfshot_mac_show_area_overlay(mon_x, mon_y, mon_w, mon_h, callback) }
    }

    pub fn register_hotkey(keycode: u32, mods: u32, cb: extern "C" fn()) -> i32 {
        unsafe { pdfshot_mac_register_hotkey(keycode, mods, cb) }
    }

    pub fn unregister_hotkey() {
        unsafe { pdfshot_mac_unregister_hotkey() }
    }

    pub fn set_shot_button(
        visible: bool,
        x: f64,
        y: f64,
        click_cb: extern "C" fn(),
        move_cb: extern "C" fn(c_double, c_double),
        turn_off_cb: extern "C" fn(),
    ) {
        unsafe {
            pdfshot_mac_set_shot_button(if visible { 1 } else { 0 }, x, y, click_cb, move_cb, turn_off_cb)
        }
    }

    pub fn show_toolbar(
        x: f64,
        y: f64,
        selected_mode: &str,
        mode_cb: extern "C" fn(*const c_char),
    ) {
        if let Ok(cm) = CString::new(selected_mode) {
            unsafe { pdfshot_mac_show_toolbar(x, y, cm.as_ptr(), mode_cb) }
        }
    }

    pub fn hide_toolbar() {
        unsafe { pdfshot_mac_hide_toolbar() }
    }

    pub fn show_preview(
        pdf_path: &str,
        warning: &str,
        x: f64,
        y: f64,
        rename_cb: extern "C" fn(*const c_char),
        action_cb: extern "C" fn(*const c_char),
        hover_cb: extern "C" fn(c_int),
        save_as_cb: extern "C" fn(*const c_char, *const c_char),
    ) {
        if let (Ok(cp), Ok(cw)) = (CString::new(pdf_path), CString::new(warning)) {
            unsafe {
                pdfshot_mac_show_preview(
                    cp.as_ptr(),
                    cw.as_ptr(),
                    x,
                    y,
                    rename_cb,
                    action_cb,
                    hover_cb,
                    save_as_cb,
                )
            }
        }
    }

    /// Test control only: drives a real view (see `pdfshot_mac_test_ui`).
    pub fn test_ui(what: &str) {
        if let Ok(c) = CString::new(what) {
            unsafe { pdfshot_mac_test_ui(c.as_ptr()) }
        }
    }

    /// Tells the user that a Shot failed. `permission` adds a button to System Settings.
    pub fn show_error(text: &str, permission: bool) {
        if let Ok(c) = CString::new(text.replace('\0', " ")) {
            unsafe { pdfshot_mac_show_error(c.as_ptr(), permission as c_int) }
        }
    }

    pub fn hide_preview() {
        unsafe { pdfshot_mac_hide_preview() }
    }

    /// File type preselected in the Save As dialog: "pdf", "png", "jpeg" or "tiff".
    pub fn set_save_format(format: &str) {
        if let Ok(c) = CString::new(format) {
            unsafe { pdfshot_mac_set_save_format(c.as_ptr()) }
        }
    }

    pub fn export_image(
        pdf: &std::path::Path,
        dest: &std::path::Path,
        format: &str,
    ) -> Result<(), String> {
        use std::os::unix::ffi::OsStrExt;
        let c = |b: &[u8]| CString::new(b).map_err(|e| e.to_string());
        let (p, d, f) = (
            c(pdf.as_os_str().as_bytes())?,
            c(dest.as_os_str().as_bytes())?,
            c(format.as_bytes())?,
        );
        match unsafe { pdfshot_mac_export_image(p.as_ptr(), d.as_ptr(), f.as_ptr()) } {
            0 => Ok(()),
            1 => Err("the picture could not be read from the PDF".to_string()),
            _ => Err("the file could not be written".to_string()),
        }
    }

    pub fn set_preview_note(text: &str, is_warning: bool) {
        if let Ok(c) = CString::new(text) {
            unsafe { pdfshot_mac_set_preview_note(c.as_ptr(), is_warning as c_int) }
        }
    }

    pub fn update_preview_path(pdf_path: &str) {
        if let Ok(cp) = CString::new(pdf_path) {
            unsafe { pdfshot_mac_update_preview_path(cp.as_ptr()) }
        }
    }

    pub fn copy_pdf_file(path: &str) -> bool {
        let Ok(cp) = CString::new(path) else {
            return false;
        };
        unsafe { pdfshot_mac_copy_pdf_file(cp.as_ptr()) != 0 }
    }

    pub fn trash_file(path: &str) -> Option<String> {
        let cp = CString::new(path).ok()?;
        unsafe {
            let ptr = pdfshot_mac_trash_file(cp.as_ptr());
            if ptr.is_null() {
                return None;
            }
            let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
            pdfshot_mac_free_str(ptr);
            Some(s)
        }
    }

    pub fn choose_folder() -> Option<String> {
        unsafe {
            let ptr = pdfshot_mac_choose_folder();
            if ptr.is_null() {
                return None;
            }
            let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
            pdfshot_mac_free_str(ptr);
            if s.is_empty() { None } else { Some(s) }
        }
    }

    pub fn ui_state_json() -> String {
        unsafe {
            let ptr = pdfshot_mac_ui_state_json();
            if ptr.is_null() {
                return "{}".to_string();
            }
            let s = CStr::from_ptr(ptr).to_string_lossy().into_owned();
            pdfshot_mac_free_str(ptr);
            s
        }
    }
}
