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
