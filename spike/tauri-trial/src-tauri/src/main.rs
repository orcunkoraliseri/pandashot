#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::fs;
use std::path::PathBuf;

fn smoke_output_path() -> Option<PathBuf> {
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--smoke-out" {
            return args.next().map(PathBuf::from);
        }
    }
    None
}

fn main() {
    let smoke_path = smoke_output_path();
    tauri::Builder::default()
        .setup(move |_app| {
            if let Some(path) = smoke_path {
                if let Some(parent) = path.parent() {
                    if !parent.as_os_str().is_empty() {
                        let _ = fs::create_dir_all(parent);
                    }
                }
                fs::write(&path, b"started\n")?;
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri trial application");
}
