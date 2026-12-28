//! Save As in an image format: writes a copy of a Shot and leaves its PDF alone.

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ImageFormat {
    Png,
    Jpeg,
    Tiff,
}

impl ImageFormat {
    /// The image format for a chosen file name; `None` means PDF.
    pub fn from_path(path: &Path) -> Option<Self> {
        match path.extension()?.to_str()?.to_ascii_lowercase().as_str() {
            "png" => Some(Self::Png),
            "jpg" | "jpeg" => Some(Self::Jpeg),
            "tif" | "tiff" => Some(Self::Tiff),
            _ => None,
        }
    }

    pub fn id(self) -> &'static str {
        match self {
            Self::Png => "png",
            Self::Jpeg => "jpeg",
            Self::Tiff => "tiff",
        }
    }
}

/// Writes the Shot in `pdf` to `dest`, replacing `dest` only once the copy is complete.
/// The save dialog has already asked about replacing.
pub fn export_image(pdf: &Path, dest: &Path, format: ImageFormat) -> Result<(), String> {
    let dir = dest.parent().ok_or("No destination folder")?;
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp: PathBuf = dir.join(format!(".pandashot-export-{}-{stamp}.part", std::process::id()));
    #[cfg(target_os = "macos")]
    let written = crate::platform::macos::export_image(pdf, &tmp, format.id());
    #[cfg(target_os = "windows")]
    let written = crate::platform::windows::export_image(pdf, &tmp, format.id());
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    let written: Result<(), String> = Err("Not available on this system".to_string());
    let result = written.and_then(|_| fs::rename(&tmp, dest).map_err(|e| e.to_string()));
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

#[cfg(all(test, any(target_os = "macos", target_os = "windows")))]
mod tests {
    use super::*;
    use crate::image_io::{decode_png_exact, DecodedImage};
    use crate::pdf_writer::write_image_pdf;

    #[test]
    fn exports_exact_png_and_other_formats_and_keeps_the_pdf() {
        let dir = std::env::temp_dir().join(format!("pandashot-export-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        let (w, h) = (64u32, 48u32);
        let rgb: Vec<u8> = (0..w * h * 3).map(|i| (i * 7 % 256) as u8).collect();
        let img = DecodedImage { width: w, height: h, rgb, icc_profile: None };
        let pdf = dir.join("a.pdf");
        let bytes = write_image_pdf(&img, 2.0).unwrap();
        fs::write(&pdf, &bytes).unwrap();

        for (name, magic) in [
            ("a.png", &b"\x89PNG"[..]),
            ("a.JPG", &b"\xff\xd8\xff"[..]),
            ("a.tiff", &b"MM\0*"[..]),
        ] {
            let dest = dir.join(name);
            fs::write(&dest, b"old").unwrap();
            export_image(&pdf, &dest, ImageFormat::from_path(&dest).unwrap()).unwrap();
            let got = fs::read(&dest).unwrap();
            assert!(
                got.starts_with(magic) || (name == "a.tiff" && got.starts_with(b"II*\0")),
                "{name}"
            );
        }
        assert_eq!(decode_png_exact(&dir.join("a.png")).unwrap().rgb, img.rgb);
        assert_eq!(fs::read(&pdf).unwrap(), bytes);

        // Failures leave no file behind.
        assert!(export_image(&pdf, &dir.join("no/x.png"), ImageFormat::Png).is_err());
        fs::write(dir.join("b.pdf"), b"not a pdf").unwrap();
        assert!(export_image(&dir.join("b.pdf"), &dir.join("b.png"), ImageFormat::Png).is_err());
        assert_eq!(fs::read_dir(&dir).unwrap().count(), 5);
        assert_eq!(ImageFormat::from_path(Path::new("x 19.49.pdf")), None);
        fs::remove_dir_all(&dir).unwrap();
    }
}
