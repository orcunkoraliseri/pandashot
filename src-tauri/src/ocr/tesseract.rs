use std::fs::{self, File};
use std::io::{BufWriter, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use crate::i18n::Lang;
use crate::image_io::DecodedImage;
use crate::ocr::{OcrEngine, OcrError, OcrResult, OcrWord};

pub const DEFAULT_OCR_TIMEOUT_SECS: u64 = 20;

/// Picks the Tesseract `-l` language order for the active app language.
/// Tesseract 5 LSTM gives primary weight to the first two Latin models, so French mode
/// leads with `fra+eng+tur` while English and Turkish lead with `eng+tur+fra`.
pub fn ocr_lang_spec(lang: Lang) -> &'static str {
    match lang {
        Lang::Fr => "fra+eng+tur",
        Lang::En | Lang::Tr => "eng+tur+fra",
    }
}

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
    lang_spec: String,
}

impl TesseractOcrEngine {
    pub fn new(binary_path: PathBuf, tessdata_dir: PathBuf, timeout: Duration) -> Self {
        Self {
            binary_path,
            tessdata_dir,
            timeout,
            lang_spec: ocr_lang_spec(Lang::En).to_string(),
        }
    }

    pub fn with_lang_spec(mut self, lang_spec: impl Into<String>) -> Self {
        self.lang_spec = lang_spec.into();
        self
    }

    pub fn bundled() -> Self {
        Self::bundled_for_lang(Lang::En)
    }

    /// Resolves the bundled Tesseract executable and `tessdata/` directory, prioritizing `lang`.
    ///
    /// Inside an installed app bundle (macOS `.app` or packaged Windows install folder),
    /// never falls back to repository paths so a missing `tessdata/` cleanly triggers
    /// `OcrError::DataMissing`.
    pub fn bundled_for_lang(lang: Lang) -> Self {
        let exe = std::env::current_exe().unwrap_or_default();
        let exe_dir = exe.parent().unwrap_or_else(|| Path::new("."));

        #[cfg(target_os = "windows")]
        let (binary_path, tessdata_dir) = {
            let sidecar = exe_dir.join("tesseract.exe");
            let local_data = exe_dir.join("tessdata");
            if sidecar.is_file() {
                // Bundled / portable / installed layout: never silently fall back to repo tessdata.
                (sidecar, local_data)
            } else {
                let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
                let bin = [
                    manifest.join("binaries").join("tesseract-x86_64-pc-windows-gnu.exe"),
                    manifest.join("binaries").join("tesseract-x86_64-pc-windows-msvc.exe"),
                    manifest.join("binaries").join("tesseract.exe"),
                ]
                .into_iter()
                .find(|p| p.is_file())
                .unwrap_or_else(|| sidecar);
                let data = if local_data.is_dir() {
                    local_data
                } else {
                    manifest.join("resources").join("tesseract").join("tessdata")
                };
                (bin, data)
            }
        };

        #[cfg(not(target_os = "windows"))]
        let (binary_path, tessdata_dir) = {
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
            (binary_path, tessdata_dir)
        };

        Self {
            binary_path,
            tessdata_dir,
            timeout: Duration::from_secs(DEFAULT_OCR_TIMEOUT_SECS),
            lang_spec: ocr_lang_spec(lang).to_string(),
        }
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
        for code in self
            .lang_spec
            .split('+')
            .map(str::trim)
            .filter(|s| !s.is_empty())
        {
            let path = self.tessdata_dir.join(format!("{code}.traineddata"));
            if !path.is_file() {
                return Err(OcrError::DataMissing(path.display().to_string()));
            }
        }

        let start = Instant::now();
        let invert = mean_luminance(&image.rgb) < 128.0;
        let temp_png = write_temp_png(image, invert)?;
        let dpi = (72.0 * scale).round().clamp(70.0, 600.0) as u32;

        let mut cmd = Command::new(&self.binary_path);
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        cmd.arg(&temp_png.0)
            .arg("stdout")
            .arg("-l")
            .arg(&self.lang_spec)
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

    #[test]
    fn picks_optimal_ocr_language_order() {
        assert_eq!(ocr_lang_spec(Lang::En), "eng+tur+fra");
        assert_eq!(ocr_lang_spec(Lang::Tr), "eng+tur+fra");
        assert_eq!(ocr_lang_spec(Lang::Fr), "fra+eng+tur");
    }

    #[test]
    fn requires_only_languages_present_in_lang_spec() {
        let dir = std::env::temp_dir().join(format!(
            "pandashot_tess_lang_check_{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(&dir).unwrap();
        let fake_bin = dir.join("fake_tess");
        fs::write(&fake_bin, b"not-executable").unwrap();
        fs::write(dir.join("eng.traineddata"), b"stub").unwrap();
        fs::write(dir.join("tur.traineddata"), b"stub").unwrap();
        // Deliberately omit fra.traineddata.
        let img = DecodedImage {
            width: 8,
            height: 8,
            rgb: vec![255; 8 * 8 * 3],
            icc_profile: None,
        };

        // Requiring eng+tur+fra MUST report DataMissing for fra.traineddata.
        let eng_all = TesseractOcrEngine::new(fake_bin.clone(), dir.clone(), Duration::from_secs(5))
            .with_lang_spec("eng+tur+fra");
        let err_all = eng_all.recognize(&img, 1.0).unwrap_err();
        assert!(
            matches!(err_all, OcrError::DataMissing(ref p) if p.contains("fra.traineddata")),
            "expected DataMissing for fra.traineddata, got {err_all:?}"
        );

        // Requiring only eng+tur MUST NOT fail with DataMissing (it advances to launching the binary).
        let eng_two = TesseractOcrEngine::new(fake_bin, dir.clone(), Duration::from_secs(5))
            .with_lang_spec("eng+tur");
        let err_two = eng_two.recognize(&img, 1.0).unwrap_err();
        assert!(
            !matches!(err_two, OcrError::DataMissing(_)),
            "eng+tur should not fail with DataMissing when fra.traineddata is absent: {err_two:?}"
        );

        let _ = fs::remove_dir_all(&dir);
    }
}
