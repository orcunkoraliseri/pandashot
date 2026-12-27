use std::fs::{self, File};
use std::io::{BufWriter, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use crate::image_io::DecodedImage;
use crate::ocr::{OcrEngine, OcrError, OcrResult, OcrWord};

pub const DEFAULT_OCR_TIMEOUT_SECS: u64 = 20;

struct TempFileGuard(PathBuf);

impl Drop for TempFileGuard {
    fn drop(&mut self) {
        let _ = fs::remove_file(&self.0);
    }
}

pub struct TesseractOcrEngine {
    binary_path: PathBuf,
    tessdata_dir: PathBuf,
    timeout: Duration,
}

impl TesseractOcrEngine {
    pub fn new(binary_path: PathBuf, tessdata_dir: PathBuf, timeout: Duration) -> Self {
        Self {
            binary_path,
            tessdata_dir,
            timeout,
        }
    }

    /// Resolves the bundled Tesseract executable and `tessdata/` directory.
    ///
    /// Inside a macOS `.app` bundle, never falls back to repository paths so a
    /// missing `tessdata/` cleanly triggers `OcrError::DataMissing`.
    pub fn bundled() -> Self {
        let exe = std::env::current_exe().unwrap_or_default();
        let exe_dir = exe.parent().unwrap_or_else(|| Path::new("."));
        let in_macos_bundle = exe_dir.ends_with("Contents/MacOS");

        let binary_path = if in_macos_bundle {
            exe_dir.join("tesseract")
        } else {
            let candidate = exe_dir.join("tesseract");
            if candidate.is_file() {
                candidate
            } else {
                PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                    .join("binaries")
                    .join("tesseract-universal-apple-darwin")
            }
        };

        let tessdata_dir = if in_macos_bundle {
            exe_dir
                .parent()
                .unwrap_or(exe_dir)
                .join("Resources")
                .join("tessdata")
        } else {
            PathBuf::from(env!("CARGO_MANIFEST_DIR"))
                .join("resources")
                .join("tesseract")
                .join("tessdata")
        };

        Self::new(
            binary_path,
            tessdata_dir,
            Duration::from_secs(DEFAULT_OCR_TIMEOUT_SECS),
        )
    }
}

fn mean_luminance(rgb: &[u8]) -> f64 {
    if rgb.len() < 3 {
        return 255.0;
    }
    let mut sum = 0.0f64;
    let mut count = 0u64;
    // Sample every pixel up to 1e6; stride cleanly for very large images.
    let total_px = rgb.len() / 3;
    let stride = (total_px / 500_000).max(1);
    let mut idx = 0usize;
    while idx < total_px {
        let base = idx * 3;
        let r = rgb[base] as f64;
        let g = rgb[base + 1] as f64;
        let b = rgb[base + 2] as f64;
        sum += 0.299 * r + 0.587 * g + 0.114 * b;
        count += 1;
        idx += stride;
    }
    if count == 0 {
        255.0
    } else {
        sum / count as f64
    }
}

fn write_temp_png(image: &DecodedImage, invert: bool) -> Result<TempFileGuard, OcrError> {
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp_path = std::env::temp_dir().join(format!(
        "pandashot-ocr-{}-{stamp}.png",
        std::process::id()
    ));
    let guard = TempFileGuard(tmp_path.clone());

    let file = File::create(&tmp_path).map_err(|e| OcrError::Io(e.to_string()))?;
    let writer = BufWriter::new(file);
    let mut encoder = png::Encoder::new(writer, image.width, image.height);
    encoder.set_color(png::ColorType::Rgb);
    encoder.set_depth(png::BitDepth::Eight);
    encoder.set_compression(png::Compression::Fast);
    let mut png_writer = encoder
        .write_header()
        .map_err(|e| OcrError::Io(e.to_string()))?;

    if invert {
        let inverted: Vec<u8> = image.rgb.iter().map(|b| 255 - b).collect();
        png_writer
            .write_image_data(&inverted)
            .map_err(|e| OcrError::Io(e.to_string()))?;
    } else {
        png_writer
            .write_image_data(&image.rgb)
            .map_err(|e| OcrError::Io(e.to_string()))?;
    }
    png_writer
        .finish()
        .map_err(|e| OcrError::Io(e.to_string()))?;

    Ok(guard)
}

/// Parses Tesseract TSV output into level-5 word boxes.
pub fn parse_tsv_words(tsv: &str) -> Vec<OcrWord> {
    let mut words = Vec::new();
    for (line_idx, line) in tsv.lines().enumerate() {
        if line_idx == 0 {
            continue;
        }
        let cols: Vec<&str> = line.split('\t').collect();
        if cols.len() < 12 || cols[0] != "5" {
            continue;
        }
        let text = cols[11].trim();
        if text.is_empty() {
            continue;
        }
        let conf = cols[10].parse::<f32>().unwrap_or(-1.0);
        if conf < 0.0 {
            continue;
        }
        let block_num = cols[2].parse::<u32>().unwrap_or(0);
        let par_num = cols[3].parse::<u32>().unwrap_or(0);
        let line_num = cols[4].parse::<u32>().unwrap_or(0);
        let left_px = cols[6].parse::<u32>().unwrap_or(0);
        let top_px = cols[7].parse::<u32>().unwrap_or(0);
        let width_px = cols[8].parse::<u32>().unwrap_or(0);
        let height_px = cols[9].parse::<u32>().unwrap_or(0);
        if width_px == 0 || height_px == 0 {
            continue;
        }
        words.push(OcrWord {
            text: text.to_string(),
            left_px,
            top_px,
            width_px,
            height_px,
            confidence: conf,
            block_num,
            par_num,
            line_num,
        });
    }
    words
}

impl OcrEngine for TesseractOcrEngine {
    fn recognize(&self, image: &DecodedImage, scale: f64) -> Result<OcrResult, OcrError> {
        if !self.binary_path.is_file() {
            return Err(OcrError::BinaryMissing(
                self.binary_path.display().to_string(),
            ));
        }
        for lang in ["eng.traineddata", "tur.traineddata"] {
            let path = self.tessdata_dir.join(lang);
            if !path.is_file() {
                return Err(OcrError::DataMissing(path.display().to_string()));
            }
        }

        let start = Instant::now();
        let invert = mean_luminance(&image.rgb) < 128.0;
        let temp_png = write_temp_png(image, invert)?;
        let dpi = (72.0 * scale).round().clamp(70.0, 600.0) as u32;

        let mut cmd = Command::new(&self.binary_path);
        cmd.arg(&temp_png.0)
            .arg("stdout")
            .arg("-l")
            .arg("eng+tur")
            .arg("--oem")
            .arg("1")
            .arg("--psm")
            .arg("3")
            .arg("--dpi")
            .arg(dpi.to_string())
            .arg("--tessdata-dir")
            .arg(&self.tessdata_dir)
            .arg("tsv")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = cmd
            .spawn()
            .map_err(|e| OcrError::Io(format!("Failed to launch tesseract: {e}")))?;

        let mut stdout_pipe = child.stdout.take().ok_or_else(|| {
            OcrError::Io("Missing stdout pipe on tesseract".to_string())
        })?;
        let mut stderr_pipe = child.stderr.take().ok_or_else(|| {
            OcrError::Io("Missing stderr pipe on tesseract".to_string())
        })?;

        let out_handle = thread::spawn(move || {
            let mut buf = Vec::new();
            let _ = stdout_pipe.read_to_end(&mut buf);
            buf
        });
        let err_handle = thread::spawn(move || {
            let mut buf = Vec::new();
            let _ = stderr_pipe.read_to_end(&mut buf);
            buf
        });

        let status = loop {
            match child.try_wait() {
                Ok(Some(st)) => break st,
                Ok(None) => {
                    if start.elapsed() >= self.timeout {
                        let _ = child.kill();
                        let _ = child.wait();
                        let _ = out_handle.join();
                        let _ = err_handle.join();
                        return Err(OcrError::Timeout(self.timeout.as_secs()));
                    }
                    thread::sleep(Duration::from_millis(25));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    let _ = out_handle.join();
                    let _ = err_handle.join();
                    return Err(OcrError::Io(e.to_string()));
                }
            }
        };

        let stdout_bytes = out_handle.join().unwrap_or_default();
        let stderr_bytes = err_handle.join().unwrap_or_default();

        if !status.success() {
            let err_text = String::from_utf8_lossy(&stderr_bytes).trim().to_string();
            return Err(OcrError::ProcessFailed(format!(
                "exit {status}: {err_text}"
            )));
        }

        let tsv = String::from_utf8_lossy(&stdout_bytes);
        let words = parse_tsv_words(&tsv);
        let elapsed_ms = start.elapsed().as_millis() as u64;
        Ok(OcrResult {
            words,
            inverted: invert,
            elapsed_ms,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_valid_tsv_words() {
        let sample = "\
level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
4\t1\t1\t1\t1\t0\t10\t20\t200\t30\t-1\t
5\t1\t1\t1\t1\t1\t10\t20\t80\t24\t96.5\tİstanbul
5\t1\t1\t1\t1\t2\t100\t22\t60\t22\t94.0\tçalışma
5\t1\t1\t1\t1\t3\t170\t22\t0\t22\t99.0\tignored
";
        let words = parse_tsv_words(sample);
        assert_eq!(words.len(), 2);
        assert_eq!(words[0].text, "İstanbul");
        assert_eq!(words[1].text, "çalışma");
        assert_eq!(words[1].left_px, 100);
    }
}
