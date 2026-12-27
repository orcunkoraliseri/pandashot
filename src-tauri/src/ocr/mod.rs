pub mod tesseract;

use std::fmt;

use crate::image_io::DecodedImage;

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct OcrWord {
    pub text: String,
    pub left_px: u32,
    pub top_px: u32,
    pub width_px: u32,
    pub height_px: u32,
    pub confidence: f32,
    pub block_num: u32,
    pub par_num: u32,
    pub line_num: u32,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct OcrResult {
    pub words: Vec<OcrWord>,
    pub inverted: bool,
    pub elapsed_ms: u64,
}

#[derive(Debug)]
pub enum OcrError {
    BinaryMissing(String),
    DataMissing(String),
    Timeout(u64),
    Io(String),
    ProcessFailed(String),
}

impl fmt::Display for OcrError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            OcrError::BinaryMissing(msg) => write!(f, "OCR engine missing: {msg}"),
            OcrError::DataMissing(msg) => write!(f, "OCR language data missing: {msg}"),
            OcrError::Timeout(secs) => write!(f, "Text recognition timed out after {secs} seconds"),
            OcrError::Io(msg) => write!(f, "OCR I/O error: {msg}"),
            OcrError::ProcessFailed(msg) => write!(f, "OCR failed: {msg}"),
        }
    }
}

impl std::error::Error for OcrError {}

/// Platform-independent interface for on-device text recognition.
pub trait OcrEngine: Send + Sync {
    fn recognize(&self, image: &DecodedImage, scale: f64) -> Result<OcrResult, OcrError>;
}
