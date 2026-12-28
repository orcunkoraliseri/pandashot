use std::io;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;

use serde::{Deserialize, Serialize};

use crate::branding;
use crate::capture::geometry::{crop_rect_to_pixels, monitor_to_capture};
use crate::capture::{CaptureBackend, CaptureError};
use crate::image_io::{crop_rgb_exact, DecodedImage};
use crate::naming::{
    format_timestamp_local, replace_pdf_if_unchanged, write_bytes_atomic_no_overwrite,
};
use crate::ocr::OcrEngine;
use crate::pdf_writer::{write_image_pdf_fast, write_searchable_pdf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ShotOutcome {
    pub ok: bool,
    pub pdf_path: String,
    pub saved_to_unsaved: bool,
    pub folder_warning: Option<String>,
    pub ocr_warning: Option<String>,
    pub ocr_words_count: usize,
    pub title: String,
    pub width: u32,
    pub height: u32,
    pub scale: f64,
    pub page_width_pt: f64,
    pub page_height_pt: f64,
    pub display_id: u32,
    pub stop_timed_out: bool,
    pub stop_ms: f64,
    pub stop_error: Option<String>,
    pub helper_pid: u32,
    pub helper_exit_local: String,
    pub force_ended: bool,
    pub anchor_window_id: u32,
    pub excluded_window_count: usize,
    pub icc_source: String,
    /// Milliseconds from the request until the PDF was saved and the preview shown.
    pub ready_ms: u64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct AreaRectPt {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
}

/// PDFs still waiting for their text, with where each one is now.
static PENDING: Mutex<Vec<(u64, PathBuf)>> = Mutex::new(Vec::new());
static NEXT_JOB: AtomicU64 = AtomicU64::new(1);
/// Text is recognised one Shot at a time, so a quick series does not overload the Mac.
static OCR_TURN: Mutex<()> = Mutex::new(());

/// A saved Shot whose searchable text has not been added yet.
pub struct PendingText {
    job: u64,
    image: DecodedImage,
    scale: f64,
    saved_bytes: Vec<u8>,
}

/// What `add_text` did. `path` is `None` if the PDF was deleted or edited meanwhile.
pub struct TextResult {
    pub path: Option<PathBuf>,
    pub words: usize,
    pub warning: Option<String>,
}

/// Runs `op`, which moves the PDF `src` and returns its new path, so that text still
/// being recognised for it reaches the new place.
pub fn move_tracked(
    src: &Path,
    op: impl FnOnce() -> io::Result<PathBuf>,
) -> io::Result<PathBuf> {
    let mut pending = PENDING.lock().unwrap();
    let dest = op()?;
    for entry in pending.iter_mut().filter(|e| e.1 == src) {
        entry.1 = dest.clone();
    }
    Ok(dest)
}

/// Recognises the text and replaces the saved PDF with the searchable one.
pub fn add_text(ocr: &dyn OcrEngine, job: PendingText) -> TextResult {
    let (ocr_words, mut warning) = {
        let _turn = OCR_TURN.lock().unwrap_or_else(|e| e.into_inner());
        match ocr.recognize(&job.image, job.scale) {
            Ok(res) => (res.words, None),
            Err(err) => (
                Vec::new(),
                Some(crate::i18n::ocr_failed_warning(
                    crate::i18n::active_lang(),
                    &err.to_string(),
                )),
            ),
        }
    };
    let bytes = write_searchable_pdf(&job.image, job.scale, &ocr_words);

    let mut pending = PENDING.lock().unwrap();
    let path = pending
        .iter()
        .position(|e| e.0 == job.job)
        .map(|i| pending.swap_remove(i).1);
    let mut words = ocr_words.len();
    let replaced = match (&path, bytes) {
        (Some(p), Ok(b)) => replace_pdf_if_unchanged(p, &job.saved_bytes, &b),
        (_, Err(err)) => Err(io::Error::other(err)),
        (None, _) => Ok(false),
    };
    let path = match replaced {
        Ok(true) => path,
        Ok(false) => None,
        Err(err) => {
            words = 0;
            warning = Some(crate::i18n::ocr_replace_failed_warning(
                crate::i18n::active_lang(),
                &err.to_string(),
            ));
            path
        }
    };
    TextResult { path, words, warning }
}

/// Captures, saves and adds text, returning once all of it is done.
#[allow(clippy::too_many_arguments)]
pub fn take_shot(
    backend: &dyn CaptureBackend,
    ocr: &dyn OcrEngine,
    output_dir: &Path,
    unsaved_dir: &Path,
    area: Option<AreaRectPt>,
    expect_window_ids: &[u32],
    title_override: Option<&str>,
    timestamp_override: Option<&str>,
) -> Result<ShotOutcome, CaptureError> {
    let (mut outcome, job) = capture_and_save(
        backend,
        output_dir,
        unsaved_dir,
        area,
        None,
        expect_window_ids,
        title_override,
        timestamp_override,
    )?;
    let text = add_text(ocr, job);
    outcome.ocr_words_count = text.words;
    outcome.ocr_warning = text.warning;
    Ok(outcome)
}

/// Captures a Screen Shot or Area Shot and saves the exact lossless PDF atomically to
/// `output_dir` (or `unsaved_dir` if `output_dir` fails). `add_text` finishes the job.
/// `area_monitor` is the monitor the Area was drawn on.
#[allow(clippy::too_many_arguments)]
pub fn capture_and_save(
    backend: &dyn CaptureBackend,
    output_dir: &Path,
    unsaved_dir: &Path,
    area: Option<AreaRectPt>,
    area_monitor: Option<u32>,
    expect_window_ids: &[u32],
    title_override: Option<&str>,
    timestamp_override: Option<&str>,
) -> Result<(ShotOutcome, PendingText), CaptureError> {
    let monitors = backend.list_monitors()?;
    let (px, py) = backend.pointer_location().unwrap_or((0.0, 0.0));
    let monitor =
        monitor_to_capture(&monitors, area_monitor, (px, py)).ok_or(CaptureError::NoMonitor)?;

    let fallback_title = if area.is_some() { "Area" } else { "Screen" };
    let title = title_override
        .map(|s| s.to_string())
        .or_else(|| backend.frontmost_window_title(&monitor, branding::BUNDLE_ID))
        .unwrap_or_else(|| fallback_title.to_string());

    let frame = backend.capture_monitor(&monitor, expect_window_ids)?;

    let image = if let Some(rect) = area {
        let (cx, cy, cw, ch) = crop_rect_to_pixels(&monitor, rect.x, rect.y, rect.w, rect.h)
            .map_err(CaptureError::HelperFailed)?;
        crop_rgb_exact(&frame.image, cx, cy, cw, ch)
            .map_err(|e| CaptureError::HelperFailed(e.to_string()))?
    } else {
        frame.image.clone()
    };

    let pdf_bytes =
        write_image_pdf_fast(&image, monitor.scale).map_err(CaptureError::HelperFailed)?;

    let ts = timestamp_override
        .map(|s| s.to_string())
        .unwrap_or_else(format_timestamp_local);

    let (pdf_path, saved_to_unsaved, folder_warning) = match write_bytes_atomic_no_overwrite(
        output_dir,
        &title,
        fallback_title,
        &ts,
        &pdf_bytes,
    ) {
        Ok(path) => (path, false, None),
        Err(primary_err) => {
            let fallback_path: PathBuf = write_bytes_atomic_no_overwrite(
                unsaved_dir,
                &title,
                fallback_title,
                &ts,
                &pdf_bytes,
            )
            .map_err(|e| {
                CaptureError::HelperFailed(crate::i18n::save_both_failed(
                    crate::i18n::active_lang(),
                    &output_dir.display().to_string(),
                    &primary_err.to_string(),
                    &unsaved_dir.display().to_string(),
                    &e.to_string(),
                ))
            })?;
            let msg = crate::i18n::saved_to_unsaved_warning(
                crate::i18n::active_lang(),
                &output_dir.display().to_string(),
                &primary_err.to_string(),
                &fallback_path.display().to_string(),
            );
            (fallback_path, true, Some(msg))
        }
    };

    let job = NEXT_JOB.fetch_add(1, Ordering::Relaxed);
    PENDING.lock().unwrap().push((job, pdf_path.clone()));

    let outcome = ShotOutcome {
        ok: true,
        pdf_path: pdf_path.display().to_string(),
        saved_to_unsaved,
        folder_warning,
        ocr_warning: None,
        ocr_words_count: 0,
        title,
        width: image.width,
        height: image.height,
        scale: monitor.scale,
        page_width_pt: image.width as f64 / monitor.scale,
        page_height_pt: image.height as f64 / monitor.scale,
        display_id: monitor.id,
        stop_timed_out: frame.stop_timed_out,
        stop_ms: frame.stop_ms,
        stop_error: frame.stop_error,
        helper_pid: frame.helper_pid,
        helper_exit_local: frame.helper_exit_local,
        force_ended: frame.force_ended,
        anchor_window_id: frame.anchor_window_id,
        excluded_window_count: frame.excluded_window_count,
        icc_source: frame.icc_source,
        ready_ms: 0,
    };
    let pending = PendingText {
        job,
        image,
        scale: monitor.scale,
        saved_bytes: pdf_bytes,
    };
    Ok((outcome, pending))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::capture::SimulatedDeniedBackend;
    use crate::image_io::DecodedImage;
    use crate::ocr::{OcrError, OcrResult};
    use std::fs;
    use std::time::{SystemTime, UNIX_EPOCH};

    struct DummyOcr;
    impl OcrEngine for DummyOcr {
        fn recognize(&self, _image: &DecodedImage, _scale: f64) -> Result<OcrResult, OcrError> {
            Ok(OcrResult {
                words: Vec::new(),
                inverted: false,
                elapsed_ms: 0,
            })
        }
    }

    /// A saved image-only PDF in its own folder, waiting for text.
    fn waiting_pdf(name: &str) -> (PathBuf, PathBuf, PendingText) {
        let dir = std::env::temp_dir().join(format!("pandashot-text-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(dir.join("x")).unwrap();
        let image = DecodedImage {
            width: 2,
            height: 1,
            rgb: vec![1, 2, 3, 4, 5, 6],
            icc_profile: None,
        };
        let saved_bytes = b"first version".to_vec();
        let path = dir.join("a.pdf");
        fs::write(&path, &saved_bytes).unwrap();
        let job = NEXT_JOB.fetch_add(1, Ordering::Relaxed);
        PENDING.lock().unwrap().push((job, path.clone()));
        (dir, path, PendingText { job, image, scale: 1.0, saved_bytes })
    }

    fn file_count(dir: &Path) -> usize {
        fs::read_dir(dir).unwrap().count()
    }

    #[test]
    fn text_follows_a_moved_pdf() {
        let (dir, path, job) = waiting_pdf("moved");
        let dest = dir.join("x/b.pdf");
        move_tracked(&path, || fs::rename(&path, &dest).map(|_| dest.clone())).unwrap();
        let res = add_text(&DummyOcr, job);
        assert_eq!(res.path.as_deref(), Some(dest.as_path()));
        assert!(fs::read(&dest).unwrap().starts_with(b"%PDF"));
        assert!(!path.exists());
        assert_eq!(file_count(&dir.join("x")), 1);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn text_never_restores_a_deleted_or_edited_pdf() {
        let (dir, path, job) = waiting_pdf("deleted");
        fs::remove_file(&path).unwrap();
        assert!(add_text(&DummyOcr, job).path.is_none());
        assert_eq!(file_count(&dir), 1); // only the empty folder "x"
        fs::remove_dir_all(&dir).unwrap();

        let (dir, path, job) = waiting_pdf("edited");
        fs::write(&path, b"edited by the user").unwrap();
        assert!(add_text(&DummyOcr, job).path.is_none());
        assert_eq!(fs::read(&path).unwrap(), b"edited by the user");
        assert_eq!(file_count(&dir), 2);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn simulated_permission_denied_saves_no_pdf() {
        let base = std::env::temp_dir().join(format!(
            "pandashot_denied_test_{}",
            SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos()
        ));
        let out_dir = base.join("out");
        let unsaved_dir = base.join("unsaved");
        let res = take_shot(
            &SimulatedDeniedBackend,
            &DummyOcr,
            &out_dir,
            &unsaved_dir,
            None,
            &[],
            None,
            Some("2026-12-26 19.49"),
        );
        let err = res.expect_err("expected permission denied error");
        assert!(err.is_permission_denied());
        assert!(err.user_message().contains("Screen Recording"));
        assert!(err.user_message().contains("No file was saved"));
        assert!(!out_dir.exists());
        assert!(!unsaved_dir.exists());
        let _ = fs::remove_dir_all(&base);
    }
}
