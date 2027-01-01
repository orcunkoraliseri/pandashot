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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_level_5_tsv_words() {
        let tsv = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n\
                   4\t1\t1\t1\t1\t0\t10\t20\t200\t30\t-1\t\n\
                   5\t1\t1\t1\t1\t1\t12\t22\t80\t24\t96.5\tİstanbul\n\
                   5\t1\t1\t1\t1\t2\t100\t22\t60\t24\t95.0\tcafé\n";
        let words = parse_tsv_words(tsv);
        assert_eq!(words.len(), 2);
        assert_eq!(words[0].text, "İstanbul");
        assert_eq!(words[1].text, "café");
        assert_eq!(words[0].left_px, 12);
        assert_eq!(words[1].width_px, 60);
    }
}
