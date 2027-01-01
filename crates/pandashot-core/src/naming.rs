use unicode_normalization::UnicodeNormalization;

pub const MAX_TITLE_CHARS: usize = 120;
pub const MAX_TITLE_BYTES: usize = 200;

/// Returns true if the base stem (before any `.`) is a Windows reserved device name.
fn is_windows_reserved_name(s: &str) -> bool {
    let base = s.split('.').next().unwrap_or(s);
    matches!(
        base.to_ascii_uppercase().as_str(),
        "CON"
            | "PRN"
            | "AUX"
            | "NUL"
            | "COM1"
            | "COM2"
            | "COM3"
            | "COM4"
            | "COM5"
            | "COM6"
            | "COM7"
            | "COM8"
            | "COM9"
            | "LPT1"
            | "LPT2"
            | "LPT3"
            | "LPT4"
            | "LPT5"
            | "LPT6"
            | "LPT7"
            | "LPT8"
            | "LPT9"
    )
}

/// Sanitizes a Shot title according to PandaShot naming defaults (safe on macOS, Windows, Android).
///
/// Applies Unicode NFC normalization, replaces `/`, `:`, `\`, `<`, `>`, `"`, `|`, `?`, `*`,
/// NUL, and control characters with `-`, strips leading/trailing dots and outer whitespace,
/// guards Windows reserved device names, and truncates to at most 120 characters and 200 UTF-8
/// bytes without splitting a character. Falls back to `fallback` if nothing remains.
pub fn sanitize_title(raw: &str, fallback: &str) -> String {
    let normalized: String = raw.nfc().collect();
    let replaced: String = normalized
        .chars()
        .map(|ch| {
            if matches!(ch, '/' | ':' | '\\' | '<' | '>' | '"' | '|' | '?' | '*' | '\0')
                || ch.is_control()
            {
                '-'
            } else {
                ch
            }
        })
        .collect();

    let mut cleaned = replaced.as_str();
    loop {
        let trimmed = cleaned.trim().trim_matches('.');
        if trimmed.len() == cleaned.len() {
            break;
        }
        cleaned = trimmed;
    }

    let mut out = String::new();
    let mut char_count = 0usize;
    let mut byte_count = 0usize;
    for ch in cleaned.chars() {
        let ch_bytes = ch.len_utf8();
        if char_count + 1 > MAX_TITLE_CHARS || byte_count + ch_bytes > MAX_TITLE_BYTES {
            break;
        }
        out.push(ch);
        char_count += 1;
        byte_count += ch_bytes;
    }

    let mut final_trimmed = out.as_str();
    loop {
        let t = final_trimmed.trim().trim_matches('.');
        if t.len() == final_trimmed.len() {
            break;
        }
        final_trimmed = t;
    }

    if final_trimmed.is_empty() {
        let fb = fallback.trim();
        if fb.is_empty() {
            "Shot".to_string()
        } else {
            fb.to_string()
        }
    } else if is_windows_reserved_name(final_trimmed) {
        if let Some((head, rest)) = final_trimmed.split_once('.') {
            format!("{head}_.{rest}")
        } else {
            format!("{final_trimmed}_")
        }
    } else {
        final_trimmed.to_string()
    }
}

/// Builds a candidate filename stem+extension, adding ` N` suffix when `suffix >= 2`.
pub fn build_pdf_filename(sanitized_title: &str, timestamp: &str, suffix: u32) -> String {
    if suffix <= 1 {
        format!("{sanitized_title} {timestamp}.pdf")
    } else {
        format!("{sanitized_title} {timestamp} {suffix}.pdf")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitizes_forbidden_chars_and_unicode() {
        assert_eq!(sanitize_title("a/b:c\\d*e?f", "Screen"), "a-b-c-d-e-f");
        assert_eq!(sanitize_title("...hidden...", "Screen"), "hidden");
        assert_eq!(sanitize_title("   ", "Screen"), "Screen");
        assert_eq!(sanitize_title("CON", "Screen"), "CON_");
        assert_eq!(sanitize_title("nul.txt", "Screen"), "nul_.txt");
        // NFD "I\u{0307}stanbul" -> NFC "İstanbul"
        assert_eq!(sanitize_title("I\u{0307}stanbul", "Screen"), "İstanbul");
    }

    #[test]
    fn enforces_char_and_byte_limits_without_splitting() {
        let letters = "a".repeat(300);
        let s_letters = sanitize_title(&letters, "Screen");
        assert_eq!(s_letters.chars().count(), MAX_TITLE_CHARS);
        assert!(s_letters.len() <= MAX_TITLE_BYTES);

        let emojis = "🐼".repeat(300);
        let s_emojis = sanitize_title(&emojis, "Screen");
        assert_eq!(s_emojis.len(), MAX_TITLE_BYTES); // 50 * 4 = 200 bytes
        assert_eq!(s_emojis.chars().count(), 50);

        let fname = build_pdf_filename(&s_emojis, "2026-12-31 18.30", 2);
        assert!(fname.len() <= 255);
        assert!(fname.ends_with(" 2026-12-31 18.30 2.pdf"));
    }
}
