use std::fs;
use std::path::PathBuf;
use std::thread;
use std::time::{Duration, Instant};

use serde_json::json;

use crate::capture::geometry::select_monitor_for_point;
#[cfg(target_os = "macos")]
use crate::capture::macos::MacosCaptureBackend;
#[cfg(target_os = "windows")]
use crate::capture::windows::WindowsCaptureBackend;
use crate::capture::CaptureBackend;
use crate::i18n::Lang;
use crate::image_io::decode_png_exact;
use crate::naming::{format_timestamp_local, write_bytes_atomic_no_overwrite};
use crate::ocr::tesseract::TesseractOcrEngine;
use crate::ocr::OcrEngine;
use crate::pdf_writer::write_searchable_pdf;
#[cfg(target_os = "macos")]
use crate::platform::macos as mac;
#[cfg(target_os = "windows")]
use crate::platform::windows as win;
use crate::settings::{default_config_dir, unsaved_dir_path};
use crate::shot::{self, AreaRectPt};

#[derive(Debug, Default)]
struct CliArgs {
    ocr_only: bool,
    image: Option<PathBuf>,
    scale: f64,
    shot_mode: Option<String>,
    rect: Option<AreaRectPt>,
    out_dir: Option<PathBuf>,
    config_dir: Option<PathBuf>,
    title: Option<String>,
    timestamp: Option<String>,
    status_file: Option<PathBuf>,
    test_visible_window: bool,
    window_ready: Option<PathBuf>,
    proceed_file: Option<PathBuf>,
    lang: Option<String>,
}

fn write_status(path: &Option<PathBuf>, value: &serde_json::Value) {
    if let Some(p) = path {
        if let Some(parent) = p.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let tmp = p.with_extension("tmp");
        let body = serde_json::to_string_pretty(value).unwrap_or_default();
        let _ = fs::write(&tmp, body);
        let _ = fs::rename(&tmp, p);
    }
}

fn parse_rect(spec: &str) -> Result<AreaRectPt, String> {
    let parts: Vec<&str> = spec.split(',').collect();
    if parts.len() != 4 {
        return Err(format!("Expected X,Y,W,H for --rect, got '{spec}'"));
    }
    let vals: Result<Vec<f64>, _> = parts.iter().map(|s| s.trim().parse::<f64>()).collect();
    let vals = vals.map_err(|_| format!("Invalid numbers in --rect '{spec}'"))?;
    Ok(AreaRectPt {
        x: vals[0],
        y: vals[1],
        w: vals[2],
        h: vals[3],
    })
}

/// Checks for hidden CLI mode arguments; returns `Some(exit_code)` when handled.
pub fn maybe_run_cli(args: &[String]) -> Option<i32> {
    let is_cli = args
        .iter()
        .any(|a| a == "--image" || a == "--shot" || a == "--ocr-only");
    if !is_cli {
        return None;
    }

    let mut parsed = CliArgs {
        scale: 1.0,
        ..Default::default()
    };
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--ocr-only" => {
                parsed.ocr_only = true;
                i += 1;
            }
            "--test-visible-window" => {
                parsed.test_visible_window = true;
                i += 1;
            }
            "--image" if i + 1 < args.len() => {
                parsed.image = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--shot" if i + 1 < args.len() => {
                parsed.shot_mode = Some(args[i + 1].clone());
                i += 2;
            }
            "--rect" if i + 1 < args.len() => {
                match parse_rect(&args[i + 1]) {
                    Ok(r) => parsed.rect = Some(r),
                    Err(err) => {
                        eprintln!("{err}");
                        return Some(1);
                    }
                }
                i += 2;
            }
            "--scale" if i + 1 < args.len() => {
                parsed.scale = match args[i + 1].parse::<f64>() {
                    Ok(v) if v.is_finite() && v > 0.0 => v,
                    _ => {
                        eprintln!("Invalid --scale value: {}", args[i + 1]);
                        return Some(1);
                    }
                };
                i += 2;
            }
            "--out" if i + 1 < args.len() => {
                parsed.out_dir = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--config-dir" if i + 1 < args.len() => {
                parsed.config_dir = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--title" if i + 1 < args.len() => {
                parsed.title = Some(args[i + 1].clone());
                i += 2;
            }
            "--timestamp" if i + 1 < args.len() => {
                parsed.timestamp = Some(args[i + 1].clone());
                i += 2;
            }
            "--status-file" if i + 1 < args.len() => {
                parsed.status_file = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--window-ready" if i + 1 < args.len() => {
                parsed.window_ready = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--proceed-file" if i + 1 < args.len() => {
                parsed.proceed_file = Some(PathBuf::from(&args[i + 1]));
                i += 2;
            }
            "--lang" if i + 1 < args.len() => {
                parsed.lang = Some(args[i + 1].clone());
                i += 2;
            }
            _ => {
                i += 1;
            }
        }
    }

    if let Some(mode) = parsed.shot_mode.clone() {
        return Some(run_shot_cli(parsed, &mode));
    }
    if parsed.ocr_only {
        return Some(run_ocr_only_cli(parsed));
    }
    Some(run_image_cli(parsed))
}

fn run_shot_cli(parsed: CliArgs, mode: &str) -> i32 {
    let Some(out_dir) = parsed.out_dir else {
        eprintln!("Usage: pandashot --shot screen|area [--rect X,Y,W,H] --out DIR");
        return 1;
    };
    let area = match mode {
        "screen" => None,
        "area" => {
            let Some(r) = parsed.rect else {
                eprintln!("--shot area requires --rect X,Y,W,H");
                return 1;
            };
            Some(r)
        }
        other => {
            eprintln!("Unknown --shot mode: {other}");
            return 1;
        }
    };

    let cfg_dir = parsed.config_dir.unwrap_or_else(default_config_dir);
    let unsaved = unsaved_dir_path(&cfg_dir);
    let stop_log = Some(cfg_dir.join("capture-stop-log.jsonl"));
    #[cfg(target_os = "macos")]
    let backend = MacosCaptureBackend::bundled(stop_log);
    #[cfg(target_os = "windows")]
    let backend = WindowsCaptureBackend::bundled(stop_log);
    let ocr = TesseractOcrEngine::bundled_for_lang(
        parsed
            .lang
            .as_deref()
            .and_then(Lang::from_code)
            .unwrap_or(Lang::En),
    );

    let mut expect_wids = Vec::new();
    if parsed.test_visible_window {
        let monitors = match backend.list_monitors() {
            Ok(m) => m,
            Err(e) => {
                eprintln!("{e}");
                return 1;
            }
        };
        let (px, py) = backend.pointer_location().unwrap_or((0.0, 0.0));
        let Some(mon) = select_monitor_for_point(&monitors, px, py) else {
            eprintln!("No monitor found");
            return 1;
        };
        #[cfg(target_os = "macos")]
        let wid = mac::show_test_panel(mon.origin_x, mon.origin_y, mon.width_pt, mon.height_pt);
        #[cfg(target_os = "windows")]
        let wid = {
            let wmons = crate::capture::windows::enumerate_win_monitors();
            if let Some(wm) = wmons.iter().find(|m| m.info.id == mon.id).or_else(|| wmons.first()) {
                win::show_test_panel(wm.phys_left, wm.phys_top, wm.phys_w, wm.phys_h, wm.info.scale)
            } else {
                0
            }
        };
        if wid > 0 {
            expect_wids.push(wid);
        }
        if let Some(ref ready_path) = parsed.window_ready {
            write_status(&Some(ready_path.clone()), &json!({ "window_id": wid }));
        }
        if let Some(ref proceed_path) = parsed.proceed_file {
            let deadline = Instant::now() + Duration::from_secs(15);
            while !proceed_path.is_file() && Instant::now() < deadline {
                #[cfg(target_os = "macos")]
                mac::pump_events(0.05);
                #[cfg(target_os = "windows")]
                win::pump_events(0.05);
                thread::sleep(Duration::from_millis(20));
            }
        }
    }

    let result = shot::take_shot(
        &backend,
        &ocr,
        &out_dir,
        &unsaved,
        area,
        &expect_wids,
        parsed.title.as_deref(),
        parsed.timestamp.as_deref(),
    );

    if parsed.test_visible_window {
        #[cfg(target_os = "macos")]
        mac::hide_test_panel();
        #[cfg(target_os = "windows")]
        win::hide_test_panel();
    }

    match result {
        Ok(outcome) => {
            if let Some(ref w) = outcome.folder_warning {
                eprintln!("WARNING: {w}");
            }
            if let Some(ref w) = outcome.ocr_warning {
                eprintln!("WARNING: {w}");
            }
            let val = serde_json::to_value(&outcome).unwrap_or_else(|_| json!({ "ok": true }));
            write_status(&parsed.status_file, &val);
            println!("{}", serde_json::to_string(&val).unwrap_or_default());
            0
        }
        Err(err) => {
            let msg = err.user_message();
            eprintln!("ERROR: {msg}");
            write_status(
                &parsed.status_file,
                &json!({
                    "ok": false,
                    "permission_denied": err.is_permission_denied(),
                    "error": msg,
                }),
            );
            1
        }
    }
}

fn run_ocr_only_cli(parsed: CliArgs) -> i32 {
    let Some(img_path) = parsed.image else {
        eprintln!("Usage: pandashot --ocr-only --image FILE --scale N");
        return 1;
    };
    let decoded = match decode_png_exact(&img_path) {
        Ok(d) => d,
        Err(err) => {
            eprintln!("{err}");
            write_status(
                &parsed.status_file,
                &json!({ "ok": false, "error": err.to_string() }),
            );
            return 1;
        }
    };
    let engine = TesseractOcrEngine::bundled_for_lang(
        parsed
            .lang
            .as_deref()
            .and_then(Lang::from_code)
            .unwrap_or(Lang::En),
    );
    match engine.recognize(&decoded, parsed.scale) {
        Ok(res) => {
            let payload = json!({
                "ok": true,
                "inverted": res.inverted,
                "elapsed_ms": res.elapsed_ms,
                "words": res.words,
            });
            write_status(&parsed.status_file, &payload);
            println!("{}", serde_json::to_string(&payload).unwrap_or_default());
            0
        }
        Err(err) => {
            eprintln!("{err}");
            let payload = json!({ "ok": false, "error": err.to_string() });
            write_status(&parsed.status_file, &payload);
            1
        }
    }
}

fn run_image_cli(parsed: CliArgs) -> i32 {
    let (Some(img_path), Some(out_dir)) = (parsed.image, parsed.out_dir) else {
        eprintln!("Usage: pandashot --image FILE --scale N --out DIR");
        return 1;
    };

    let decoded = match decode_png_exact(&img_path) {
        Ok(d) => d,
        Err(err) => {
            eprintln!("{err}");
            write_status(
                &parsed.status_file,
                &json!({ "ok": false, "error": err.to_string() }),
            );
            return 1;
        }
    };

    let engine = TesseractOcrEngine::bundled_for_lang(
        parsed
            .lang
            .as_deref()
            .and_then(Lang::from_code)
            .unwrap_or(Lang::En),
    );
    let (ocr_words, ocr_warning, ocr_elapsed_ms) = match engine.recognize(&decoded, parsed.scale) {
        Ok(res) => (res.words, None, Some(res.elapsed_ms)),
        Err(err) => {
            let msg = format!(
                "Text recognition failed ({err}); PDF saved without searchable text."
            );
            eprintln!("WARNING: {msg}");
            (Vec::new(), Some(msg), None)
        }
    };

    let pdf_bytes = match write_searchable_pdf(&decoded, parsed.scale, &ocr_words) {
        Ok(b) => b,
        Err(err) => {
            eprintln!("{err}");
            write_status(&parsed.status_file, &json!({ "ok": false, "error": err }));
            return 1;
        }
    };

    let default_title = img_path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("Image");
    let raw_title = parsed.title.as_deref().unwrap_or(default_title);
    let ts = parsed.timestamp.unwrap_or_else(format_timestamp_local);

    match write_bytes_atomic_no_overwrite(&out_dir, raw_title, "Image", &ts, &pdf_bytes) {
        Ok(pdf_path) => {
            write_status(
                &parsed.status_file,
                &json!({
                    "ok": true,
                    "pdf_path": pdf_path.display().to_string(),
                    "width": decoded.width,
                    "height": decoded.height,
                    "scale": parsed.scale,
                    "page_width_pt": decoded.width as f64 / parsed.scale,
                    "page_height_pt": decoded.height as f64 / parsed.scale,
                    "has_icc": decoded.icc_profile.is_some(),
                    "icc_bytes": decoded.icc_profile.as_ref().map(|b| b.len()).unwrap_or(0),
                    "ocr_words_count": ocr_words.len(),
                    "ocr_elapsed_ms": ocr_elapsed_ms,
                    "ocr_warning": ocr_warning,
                }),
            );
            0
        }
        Err(err) => {
            eprintln!("Failed to save PDF: {err}");
            write_status(
                &parsed.status_file,
                &json!({ "ok": false, "error": err.to_string() }),
            );
            1
        }
    }
}
