use std::collections::HashMap;
use std::io::Read;

use flate2::read::ZlibDecoder;
use serde_json::Value;

use crate::image_io::DecodedImage;
use crate::platform::windows::export_image::{read_pdf_object_stream, render_pdf_page_winrt};

/// Share of 8x8 blocks that look different from `view`; `None` if `pdf` is not a 1-page PDF.
pub fn page_difference(pdf: &[u8], view: &DecodedImage) -> Option<f64> {
    let (w, h) = (view.width as usize, view.height as usize);
    if w == 0 || h == 0 || view.rgb.len() < w * h * 3 {
        return None;
    }
    let (drawn, _dpi) = render_pdf_page_winrt(pdf, Some((view.width, view.height)), true)?;
    let (dw, dh) = (drawn.width as usize, drawn.height as usize);
    if dw == 0 || dh == 0 || drawn.rgb.len() < dw * dh * 3 {
        return Some(1.0);
    }

    let mut blocks = 0usize;
    let mut bad = 0usize;
    let mut by = 0usize;
    while by + 8 <= h {
        let mut bx = 0usize;
        while bx + 8 <= w {
            let mut d = [0i64; 3];
            for y in by..(by + 8) {
                let sy = (y * dh) / h;
                for x in bx..(bx + 8) {
                    let sx = (x * dw) / w;
                    let didx = (sy * dw + sx) * 3;
                    let vidx = (y * w + x) * 3;
                    for c in 0..3 {
                        d[c] += drawn.rgb[didx + c] as i64 - view.rgb[vidx + c] as i64;
                    }
                }
            }
            blocks += 1;
            if d[0].abs() + d[1].abs() + d[2].abs() > 3 * 64 * 24 {
                bad += 1;
            }
            bx += 8;
        }
        by += 8;
    }
    Some(if blocks > 0 {
        bad as f64 / blocks as f64
    } else {
        0.0
    })
}

fn find_sub(data: &[u8], from: usize, needle: &[u8]) -> Option<usize> {
    data.get(from..)?
        .windows(needle.len())
        .position(|w| w == needle)
        .map(|i| i + from)
}

/// Reads the latest definition of object `obj_id` (non-stream body) from `pdf`.
fn read_pdf_object_body(pdf: &[u8], obj_id: usize) -> Option<&[u8]> {
    let marker = format!("{obj_id} 0 obj");
    let mb = marker.as_bytes();
    let mut pos = 0usize;
    let mut best_start = None;
    while let Some(idx) = find_sub(pdf, pos, mb) {
        let ok_b = idx == 0 || matches!(pdf[idx - 1], b'\n' | b'\r' | b' ');
        let after = idx + mb.len();
        let ok_a = after < pdf.len() && matches!(pdf[after], b'\n' | b'\r' | b' ');
        if ok_b && ok_a {
            best_start = Some(after);
        }
        pos = idx + 1;
    }
    let start = best_start?;
    let end = find_sub(pdf, start, b"endobj")?;
    Some(&pdf[start..end])
}

fn decompress_stream(dict: &[u8], raw: &[u8]) -> Option<Vec<u8>> {
    if dict.windows(12).any(|w| w == b"/FlateDecode") {
        let mut dec = ZlibDecoder::new(raw);
        let mut out = Vec::new();
        dec.read_to_end(&mut out).ok()?;
        Some(out)
    } else {
        Some(raw.to_vec())
    }
}

fn decode_utf16be_hex(hex: &str) -> String {
    let bytes: Vec<u8> = (0..hex.len() / 2)
        .filter_map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).ok())
        .collect();
    if bytes.len() % 2 == 0 && !bytes.is_empty() {
        let u16s: Vec<u16> = bytes
            .chunks_exact(2)
            .map(|c| u16::from_be_bytes([c[0], c[1]]))
            .collect();
        String::from_utf16_lossy(&u16s)
    } else {
        String::from_utf8_lossy(&bytes).into_owned()
    }
}

fn parse_hex_u32(tok: &str) -> Option<(u32, usize)> {
    let s = tok.trim().strip_prefix('<')?.strip_suffix('>')?;
    let val = u32::from_str_radix(s, 16).ok()?;
    Some((val, (s.len() + 1) / 2))
}

#[derive(Default)]
struct ToUnicodeMap {
    /// code_len (1 or 2 bytes) -> code -> String
    single_byte: HashMap<u32, String>,
    two_byte: HashMap<u32, String>,
}

impl ToUnicodeMap {
    fn parse(cmap: &str) -> Self {
        let mut out = Self::default();
        let mut in_bfchar = false;
        let mut in_bfrange = false;

        for line in cmap.lines() {
            let trimmed = line.trim();
            if trimmed.ends_with("beginbfchar") {
                in_bfchar = true;
                continue;
            }
            if trimmed == "endbfchar" {
                in_bfchar = false;
                continue;
            }
            if trimmed.ends_with("beginbfrange") {
                in_bfrange = true;
                continue;
            }
            if trimmed == "endbfrange" {
                in_bfrange = false;
                continue;
            }
            if in_bfchar {
                let hex_tokens: Vec<&str> = extract_angle_tokens(trimmed);
                let mut i = 0;
                while i + 1 < hex_tokens.len() {
                    if let Some((code, nbytes)) = parse_hex_u32(hex_tokens[i]) {
                        let dst_hex = hex_tokens[i + 1].trim_matches(|c| c == '<' || c == '>');
                        let txt = decode_utf16be_hex(dst_hex);
                        if nbytes <= 1 {
                            out.single_byte.insert(code, txt);
                        } else {
                            out.two_byte.insert(code, txt);
                        }
                    }
                    i += 2;
                }
            } else if in_bfrange {
                if let Some(lb) = trimmed.find('[') {
                    let before = &trimmed[..lb];
                    let inside = trimmed[lb + 1..].trim_end_matches(']');
                    let ends = extract_angle_tokens(before);
                    let vals = extract_angle_tokens(inside);
                    if ends.len() >= 2 {
                        if let (Some((start, nbytes)), Some((end, _))) =
                            (parse_hex_u32(ends[0]), parse_hex_u32(ends[1]))
                        {
                            for (offset, vtok) in vals.iter().enumerate() {
                                let code = start + offset as u32;
                                if code > end {
                                    break;
                                }
                                let txt = decode_utf16be_hex(vtok.trim_matches(|c| c == '<' || c == '>'));
                                if nbytes <= 1 {
                                    out.single_byte.insert(code, txt);
                                } else {
                                    out.two_byte.insert(code, txt);
                                }
                            }
                        }
                    }
                } else {
                    let toks = extract_angle_tokens(trimmed);
                    if toks.len() >= 3 {
                        if let (Some((start, nbytes)), Some((end, _)), Some((dst_start, _))) = (
                            parse_hex_u32(toks[0]),
                            parse_hex_u32(toks[1]),
                            parse_hex_u32(toks[2]),
                        ) {
                            let span = end.saturating_sub(start).min(4096);
                            for offset in 0..=span {
                                let code = start + offset;
                                let u = dst_start + offset;
                                if let Some(ch) = char::from_u32(u) {
                                    let txt = ch.to_string();
                                    if nbytes <= 1 {
                                        out.single_byte.insert(code, txt);
                                    } else {
                                        out.two_byte.insert(code, txt);
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        out
    }
}

fn extract_angle_tokens(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut i = 0;
    let b = s.as_bytes();
    while i < b.len() {
        if b[i] == b'<' {
            if let Some(end) = s[i..].find('>') {
                out.push(&s[i..=i + end]);
                i += end + 1;
                continue;
            }
        }
        i += 1;
    }
    out
}

fn find_first_page_body(pdf: &[u8]) -> Option<(&[u8], [f64; 4])> {
    // Locate the latest Page object that has a /MediaBox (matching finish_chrome_pdf).
    let mut pos = 0usize;
    let mut latest_id = None;
    while let Some(idx) = find_sub(pdf, pos, b"/MediaBox") {
        // Walk backwards to `N 0 obj`.
        let before = &pdf[..idx];
        if let Some(obj_kw) = before.windows(6).rposition(|w| w == b" 0 obj") {
            let num_start = before[..obj_kw]
                .iter()
                .rposition(|b| !b.is_ascii_digit())
                .map(|p| p + 1)
                .unwrap_or(0);
            if let Ok(s) = std::str::from_utf8(&before[num_start..obj_kw]) {
                if let Ok(id) = s.parse::<usize>() {
                    latest_id = Some(id);
                }
            }
        }
        pos = idx + 9;
    }
    let page_id = latest_id?;
    let body = read_pdf_object_body(pdf, page_id)?;
    let mb_at = find_sub(body, 0, b"/MediaBox")?;
    let lb = find_sub(body, mb_at, b"[")? + 1;
    let rb = find_sub(body, lb, b"]")?;
    let nums: Vec<f64> = std::str::from_utf8(&body[lb..rb])
        .ok()?
        .split_whitespace()
        .filter_map(|t| t.parse::<f64>().ok())
        .collect();
    if nums.len() < 4 {
        return None;
    }
    Some((body, [nums[0], nums[1], nums[2], nums[3]]))
}

#[derive(Default)]
struct FontInfo {
    to_unicode: ToUnicodeMap,
    /// True if character codes in content streams are 2 bytes (Identity-H / Type0).
    two_byte: bool,
    /// Glyph width by character code (in glyph space units, typically 1/1000 em).
    widths: HashMap<u32, f64>,
    /// Default glyph width when a code is missing from `widths`.
    default_width: f64,
    /// Horizontal scale from glyph space to text space (0.001 for standard fonts; FontMatrix[0] for Type3).
    scale_x: f64,
}

impl FontInfo {
    fn decode_glyphs(&self, bytes: &[u8]) -> Vec<(String, f64)> {
        let mut out = Vec::new();
        let use_two = self.two_byte || (!self.to_unicode.two_byte.is_empty() && bytes.len() % 2 == 0);
        if use_two && bytes.len() % 2 == 0 {
            for pair in bytes.chunks_exact(2) {
                let code = u16::from_be_bytes([pair[0], pair[1]]) as u32;
                let s = if let Some(mapped) = self.to_unicode.two_byte.get(&code) {
                    mapped.clone()
                } else if let Some(ch) = char::from_u32(code) {
                    ch.to_string()
                } else {
                    String::new()
                };
                let w = self.width_for_code(code, &s);
                out.push((s, w));
            }
            return out;
        }
        for &b in bytes {
            let code = b as u32;
            let s = if let Some(mapped) = self.to_unicode.single_byte.get(&code) {
                mapped.clone()
            } else if (0x20..=0x7E).contains(&b) {
                (b as char).to_string()
            } else {
                String::new()
            };
            let w = self.width_for_code(code, &s);
            out.push((s, w));
        }
        out
    }

    fn width_for_code(&self, code: u32, text: &str) -> f64 {
        if let Some(&w) = self.widths.get(&code) {
            return w;
        }
        if self.default_width > 0.0 {
            return self.default_width;
        }
        if text == " " {
            280.0
        } else {
            550.0
        }
    }
}

fn find_matching_dict(data: &[u8], open_at: usize) -> Option<&[u8]> {
    if data.get(open_at..open_at + 2) != Some(b"<<") {
        return None;
    }
    let mut depth = 0usize;
    let mut i = open_at;
    while i + 1 < data.len() {
        if data[i] == b'<' && data[i + 1] == b'<' {
            depth += 1;
            i += 2;
            continue;
        }
        if data[i] == b'>' && data[i + 1] == b'>' {
            depth = depth.saturating_sub(1);
            if depth == 0 {
                return Some(&data[open_at + 2..i]);
            }
            i += 2;
            continue;
        }
        i += 1;
    }
    None
}

fn find_matching_array(data: &[u8], open_at: usize) -> Option<&[u8]> {
    if data.get(open_at) != Some(&b'[') {
        return None;
    }
    let mut depth = 0usize;
    let mut i = open_at;
    while i < data.len() {
        if data[i] == b'[' {
            depth += 1;
        } else if data[i] == b']' {
            depth = depth.saturating_sub(1);
            if depth == 0 {
                return Some(&data[open_at + 1..i]);
            }
        }
        i += 1;
    }
    None
}

fn parse_indirect_ref(tail: &[u8]) -> Option<usize> {
    let s = std::str::from_utf8(tail).ok()?;
    let mut it = s.split_whitespace();
    let id = it.next()?.parse::<usize>().ok()?;
    let gen = it.next()?;
    let r = it.next()?;
    if gen == "0" && (r == "R" || r.starts_with('R')) {
        Some(id)
    } else {
        None
    }
}

fn parse_cid_w_array(arr: &[u8], widths: &mut HashMap<u32, f64>) {
    let toks = tokenize_content(arr);
    let mut i = 0;
    while i + 1 < toks.len() {
        let PdfTok::Word(ref first_s) = toks[i] else {
            i += 1;
            continue;
        };
        let Ok(first) = first_s.parse::<u32>() else {
            i += 1;
            continue;
        };
        match &toks[i + 1] {
            PdfTok::Array(sub) => {
                for (offset, el) in sub.iter().enumerate() {
                    if let PdfTok::Word(w_s) = el {
                        if let Ok(w) = w_s.parse::<f64>() {
                            widths.insert(first + offset as u32, w);
                        }
                    }
                }
                i += 2;
            }
            PdfTok::Word(last_s) if i + 2 < toks.len() => {
                if let (Ok(last), PdfTok::Word(w_s)) = (last_s.parse::<u32>(), &toks[i + 2]) {
                    if let Ok(w) = w_s.parse::<f64>() {
                        let span = last.saturating_sub(first).min(4096);
                        for off in 0..=span {
                            widths.insert(first + off, w);
                        }
                    }
                    i += 3;
                } else {
                    i += 1;
                }
            }
            _ => i += 1,
        }
    }
}

fn parse_single_font(pdf: &[u8], fbody: &[u8]) -> FontInfo {
    let mut info = FontInfo {
        to_unicode: ToUnicodeMap::default(),
        two_byte: false,
        widths: HashMap::new(),
        default_width: 0.0,
        scale_x: 0.001,
    };

    if find_sub(fbody, 0, b"/Subtype /Type0").is_some()
        || find_sub(fbody, 0, b"/Encoding /Identity-H").is_some()
    {
        info.two_byte = true;
    }

    if let Some(tu_at) = find_sub(fbody, 0, b"/ToUnicode") {
        if let Some(tu_id) = parse_indirect_ref(&fbody[tu_at + 10..]) {
            if let Some((d, raw)) = read_pdf_object_stream(pdf, tu_id) {
                if let Some(decompressed) = decompress_stream(d, raw) {
                    let cmap = String::from_utf8_lossy(&decompressed);
                    info.to_unicode = ToUnicodeMap::parse(&cmap);
                    if !info.to_unicode.two_byte.is_empty() && info.to_unicode.single_byte.is_empty()
                    {
                        info.two_byte = true;
                    }
                }
            }
        }
    }

    if let Some(fm_at) = find_sub(fbody, 0, b"/FontMatrix") {
        if let Some(lb) = find_sub(fbody, fm_at, b"[") {
            if let Some(arr) = find_matching_array(fbody, lb) {
                if let Ok(s) = std::str::from_utf8(arr) {
                    if let Some(sx) = s.split_whitespace().next().and_then(|t| t.parse::<f64>().ok())
                    {
                        if sx.abs() > 1e-9 {
                            info.scale_x = sx;
                        }
                    }
                }
            }
        }
    }

    // Type0 / CIDFont widths: /DescendantFonts [cid_id 0 R]
    if let Some(df_at) = find_sub(fbody, 0, b"/DescendantFonts") {
        let tail = &fbody[df_at + 16..];
        let cid_id = if let Some(lb) = find_sub(tail, 0, b"[") {
            find_matching_array(tail, lb).and_then(parse_indirect_ref)
        } else {
            parse_indirect_ref(tail)
        };
        if let Some(cid_id) = cid_id {
            if let Some(cbody) = read_pdf_object_body(pdf, cid_id) {
                if let Some(dw_at) = find_sub(cbody, 0, b"/DW") {
                    if let Ok(s) = std::str::from_utf8(&cbody[dw_at + 3..]) {
                        if let Some(dw) =
                            s.split_whitespace().next().and_then(|t| t.parse::<f64>().ok())
                        {
                            info.default_width = dw;
                        }
                    }
                } else {
                    info.default_width = 1000.0;
                }
                // Search for `/W` key (not `/Widths` or `/WinAnsi`).
                let mut pos = 0;
                while let Some(w_at) = find_sub(cbody, pos, b"/W") {
                    let next_b = cbody.get(w_at + 2).copied().unwrap_or(0);
                    if matches!(next_b, b' ' | b'\n' | b'\r' | b'\t' | b'[') {
                        let wtail = &cbody[w_at + 2..];
                        let trimmed = wtail
                            .iter()
                            .position(|b| !b.is_ascii_whitespace())
                            .map(|p| &wtail[p..])
                            .unwrap_or(wtail);
                        if trimmed.starts_with(b"[") {
                            if let Some(arr) = find_matching_array(trimmed, 0) {
                                parse_cid_w_array(arr, &mut info.widths);
                            }
                        } else if let Some(w_obj) = parse_indirect_ref(trimmed) {
                            if let Some(wb) = read_pdf_object_body(pdf, w_obj) {
                                if let Some(lb) = find_sub(wb, 0, b"[") {
                                    if let Some(arr) = find_matching_array(wb, lb) {
                                        parse_cid_w_array(arr, &mut info.widths);
                                    }
                                }
                            }
                        }
                        break;
                    }
                    pos = w_at + 2;
                }
            }
        }
    }

    // Simple font widths: /FirstChar N ... /Widths [...] or /Widths M 0 R
    if let Some(fc_at) = find_sub(fbody, 0, b"/FirstChar") {
        let first_char = std::str::from_utf8(&fbody[fc_at + 10..])
            .ok()
            .and_then(|s| s.split_whitespace().next())
            .and_then(|t| t.parse::<u32>().ok())
            .unwrap_or(0);
        if let Some(w_at) = find_sub(fbody, 0, b"/Widths") {
            let wtail = &fbody[w_at + 7..];
            let trimmed = wtail
                .iter()
                .position(|b| !b.is_ascii_whitespace())
                .map(|p| &wtail[p..])
                .unwrap_or(wtail);
            let arr_slice = if trimmed.starts_with(b"[") {
                find_matching_array(trimmed, 0)
            } else if let Some(w_obj) = parse_indirect_ref(trimmed) {
                read_pdf_object_body(pdf, w_obj)
                    .and_then(|wb| find_sub(wb, 0, b"[").and_then(|lb| find_matching_array(wb, lb)))
            } else {
                None
            };
            if let Some(arr) = arr_slice {
                if let Ok(s) = std::str::from_utf8(arr) {
                    for (idx, tok) in s.split_whitespace().enumerate() {
                        if let Ok(w) = tok.parse::<f64>() {
                            info.widths.insert(first_char + idx as u32, w);
                        }
                    }
                }
            }
        }
    }

    info
}

fn resolve_resources_dict<'a>(pdf: &'a [u8], container_body: &'a [u8]) -> &'a [u8] {
    let Some(res_at) = find_sub(container_body, 0, b"/Resources") else {
        return container_body;
    };
    let tail = &container_body[res_at + 10..];
    let trimmed = tail
        .iter()
        .position(|b| !b.is_ascii_whitespace())
        .map(|p| &tail[p..])
        .unwrap_or(tail);
    if trimmed.starts_with(b"<<") {
        if let Some(d) = find_matching_dict(trimmed, 0) {
            return d;
        }
    } else if let Some(res_id) = parse_indirect_ref(trimmed) {
        if let Some(rbody) = read_pdf_object_body(pdf, res_id) {
            return rbody;
        }
    }
    container_body
}

fn parse_page_fonts(pdf: &[u8], container_body: &[u8]) -> HashMap<String, FontInfo> {
    let mut maps = HashMap::new();
    let res_body = resolve_resources_dict(pdf, container_body);
    let Some(font_at) = find_sub(res_body, 0, b"/Font") else {
        return maps;
    };
    let tail = &res_body[font_at + 5..];
    let trimmed = tail
        .iter()
        .position(|b| !b.is_ascii_whitespace())
        .map(|p| &tail[p..])
        .unwrap_or(tail);
    let font_dict_bytes = if trimmed.starts_with(b"<<") {
        find_matching_dict(trimmed, 0)
    } else if let Some(fdict_id) = parse_indirect_ref(trimmed) {
        read_pdf_object_body(pdf, fdict_id)
            .and_then(|b| find_sub(b, 0, b"<<").and_then(|s| find_matching_dict(b, s)))
    } else {
        None
    };
    let Some(font_dict_bytes) = font_dict_bytes else {
        return maps;
    };
    let Ok(font_dict) = std::str::from_utf8(font_dict_bytes) else {
        return maps;
    };
    let toks: Vec<&str> = font_dict.split_whitespace().collect();
    let mut i = 0;
    while i + 3 < toks.len() {
        if toks[i].starts_with('/') && toks[i + 2] == "0" && toks[i + 3] == "R" {
            if let Ok(font_id) = toks[i + 1].parse::<usize>() {
                if let Some(fbody) = read_pdf_object_body(pdf, font_id) {
                    maps.insert(toks[i].to_string(), parse_single_font(pdf, fbody));
                }
            }
            i += 4;
        } else {
            i += 1;
        }
    }
    maps
}

fn parse_page_xobjects(pdf: &[u8], container_body: &[u8]) -> HashMap<String, usize> {
    let mut out = HashMap::new();
    let res_body = resolve_resources_dict(pdf, container_body);
    let Some(xo_at) = find_sub(res_body, 0, b"/XObject") else {
        return out;
    };
    let tail = &res_body[xo_at + 8..];
    let trimmed = tail
        .iter()
        .position(|b| !b.is_ascii_whitespace())
        .map(|p| &tail[p..])
        .unwrap_or(tail);
    let dict_bytes = if trimmed.starts_with(b"<<") {
        find_matching_dict(trimmed, 0)
    } else if let Some(id) = parse_indirect_ref(trimmed) {
        read_pdf_object_body(pdf, id)
            .and_then(|b| find_sub(b, 0, b"<<").and_then(|s| find_matching_dict(b, s)))
    } else {
        None
    };
    let Some(dict_bytes) = dict_bytes else {
        return out;
    };
    let Ok(dict_str) = std::str::from_utf8(dict_bytes) else {
        return out;
    };
    let toks: Vec<&str> = dict_str.split_whitespace().collect();
    let mut i = 0;
    while i + 3 < toks.len() {
        if toks[i].starts_with('/') && toks[i + 2] == "0" && toks[i + 3] == "R" {
            if let Ok(id) = toks[i + 1].parse::<usize>() {
                out.insert(toks[i].to_string(), id);
            }
            i += 4;
        } else {
            i += 1;
        }
    }
    out
}

fn collect_page_contents(pdf: &[u8], page_body: &[u8]) -> Vec<u8> {
    let mut combined = Vec::new();
    let Some(at) = find_sub(page_body, 0, b"/Contents") else {
        return combined;
    };
    let tail = &page_body[at + 9..];
    let trimmed = tail
        .iter()
        .position(|b| !b.is_ascii_whitespace())
        .map(|p| &tail[p..])
        .unwrap_or(tail);

    let mut ids = Vec::new();
    if trimmed.starts_with(b"[") {
        if let Some(rb) = trimmed.iter().position(|&b| b == b']') {
            if let Ok(s) = std::str::from_utf8(&trimmed[1..rb]) {
                let toks: Vec<&str> = s.split_whitespace().collect();
                let mut i = 0;
                while i + 2 < toks.len() {
                    if toks[i + 1] == "0" && toks[i + 2] == "R" {
                        if let Ok(id) = toks[i].parse::<usize>() {
                            ids.push(id);
                        }
                        i += 3;
                    } else {
                        i += 1;
                    }
                }
            }
        }
    } else if let Ok(s) = std::str::from_utf8(trimmed) {
        let mut it = s.split_whitespace();
        if let (Some(n), Some("0"), Some(r)) = (it.next(), it.next(), it.next()) {
            if r.starts_with('R') {
                if let Ok(id) = n.parse::<usize>() {
                    ids.push(id);
                }
            }
        }
    }

    for id in ids {
        if let Some((d, raw)) = read_pdf_object_stream(pdf, id) {
            if let Some(bytes) = decompress_stream(d, raw) {
                combined.extend_from_slice(&bytes);
                combined.push(b'\n');
            }
        }
    }
    combined
}

fn mul_mat(a: [f64; 6], b: [f64; 6]) -> [f64; 6] {
    [
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    ]
}

#[derive(Debug)]
enum PdfTok {
    Word(String),
    Literal(Vec<u8>),
    Hex(Vec<u8>),
    Array(Vec<PdfTok>),
}

fn tokenize_content(data: &[u8]) -> Vec<PdfTok> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < data.len() {
        let b = data[i];
        if b.is_ascii_whitespace() {
            i += 1;
            continue;
        }
        if b == b'%' {
            while i < data.len() && data[i] != b'\n' && data[i] != b'\r' {
                i += 1;
            }
            continue;
        }
        if b == b'(' {
            i += 1;
            let mut lit = Vec::new();
            let mut depth = 1usize;
            while i < data.len() && depth > 0 {
                match data[i] {
                    b'\\' if i + 1 < data.len() => {
                        i += 1;
                        let ch = match data[i] {
                            b'n' => b'\n',
                            b'r' => b'\r',
                            b't' => b'\t',
                            b'(' => b'(',
                            b')' => b')',
                            b'\\' => b'\\',
                            c => c,
                        };
                        lit.push(ch);
                        i += 1;
                    }
                    b'(' => {
                        depth += 1;
                        lit.push(b'(');
                        i += 1;
                    }
                    b')' => {
                        depth -= 1;
                        if depth > 0 {
                            lit.push(b')');
                        }
                        i += 1;
                    }
                    c => {
                        lit.push(c);
                        i += 1;
                    }
                }
            }
            out.push(PdfTok::Literal(lit));
            continue;
        }
        if b == b'<' && data.get(i + 1) != Some(&b'<') {
            i += 1;
            let mut hex = String::new();
            while i < data.len() && data[i] != b'>' {
                if !data[i].is_ascii_whitespace() {
                    hex.push(data[i] as char);
                }
                i += 1;
            }
            if i < data.len() {
                i += 1;
            }
            if hex.len() % 2 == 1 {
                hex.push('0');
            }
            let bytes: Vec<u8> = (0..hex.len() / 2)
                .filter_map(|k| u8::from_str_radix(&hex[2 * k..2 * k + 2], 16).ok())
                .collect();
            out.push(PdfTok::Hex(bytes));
            continue;
        }
        if b == b'[' {
            i += 1;
            let start = i;
            let mut depth = 1usize;
            let mut in_lit = false;
            while i < data.len() && depth > 0 {
                if in_lit {
                    if data[i] == b'\\' {
                        i += 2;
                        continue;
                    }
                    if data[i] == b')' {
                        in_lit = false;
                    }
                } else if data[i] == b'(' {
                    in_lit = true;
                } else if data[i] == b'[' {
                    depth += 1;
                } else if data[i] == b']' {
                    depth -= 1;
                }
                i += 1;
            }
            let inner = &data[start..i.saturating_sub(1)];
            out.push(PdfTok::Array(tokenize_content(inner)));
            continue;
        }
        let start = i;
        while i < data.len()
            && !data[i].is_ascii_whitespace()
            && !matches!(data[i], b'(' | b')' | b'<' | b'>' | b'[' | b']' | b'%')
        {
            i += 1;
        }
        if i == start {
            i += 1;
            continue;
        }
        out.push(PdfTok::Word(
            String::from_utf8_lossy(&data[start..i]).into_owned(),
        ));
    }
    out
}

#[derive(Clone)]
struct GState {
    ctm: [f64; 6],
    cur_font: String,
    font_size: f64,
    tc: f64,
    tw: f64,
    tz: f64,
}

impl Default for GState {
    fn default() -> Self {
        Self {
            ctm: [1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
            cur_font: String::new(),
            font_size: 1.0,
            tc: 0.0,
            tw: 0.0,
            tz: 100.0,
        }
    }
}

/// Extracted glyph span: `(text, x0_from_left, x1_from_left, y_from_top)`.
type GlyphSpan = (String, f64, f64, f64);

fn extract_spans_from_stream(
    pdf: &[u8],
    content: &[u8],
    fonts: &HashMap<String, FontInfo>,
    xobjects: &HashMap<String, usize>,
    media: [f64; 4],
    initial_ctm: [f64; 6],
    depth: usize,
    spans: &mut Vec<GlyphSpan>,
) {
    if depth > 4 || content.is_empty() {
        return;
    }
    let tokens = tokenize_content(content);
    let mut gs = GState {
        ctm: initial_ctm,
        ..Default::default()
    };
    let mut gs_stack: Vec<GState> = Vec::new();
    let mut tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
    let mut tlm = tm;
    let mut leading = 0.0f64;
    let mut operands: Vec<&PdfTok> = Vec::new();

    let num_at = |ops: &[&PdfTok], idx: usize| -> Option<f64> {
        match ops.get(idx) {
            Some(PdfTok::Word(w)) => w.parse::<f64>().ok(),
            _ => None,
        }
    };

    let emit_bytes = |bytes: &[u8],
                      gs: &GState,
                      tm: &mut [f64; 6],
                      fonts: &HashMap<String, FontInfo>,
                      spans: &mut Vec<GlyphSpan>| {
        let tz_scale = gs.tz / 100.0;
        let (scale_x, glyphs) = if let Some(fi) = fonts.get(&gs.cur_font) {
            (fi.scale_x, fi.decode_glyphs(bytes))
        } else {
            let decoded: Vec<(String, f64)> = String::from_utf8_lossy(bytes)
                .chars()
                .map(|c| {
                    let w = if c == ' ' { 280.0 } else { 550.0 };
                    (c.to_string(), w)
                })
                .collect();
            (0.001, decoded)
        };
        for (txt, w_units) in glyphs {
            let start = mul_mat(*tm, gs.ctm);
            let x0 = start[4] - media[0];
            let y_pt = media[3] - start[5];
            let is_space = txt == " ";
            let adv = (w_units * scale_x * gs.font_size + gs.tc + if is_space { gs.tw } else { 0.0 })
                * tz_scale;
            *tm = mul_mat([1.0, 0.0, 0.0, 1.0, adv, 0.0], *tm);
            let end = mul_mat(*tm, gs.ctm);
            let x1 = end[4] - media[0];
            if !txt.is_empty() {
                spans.push((txt, x0.min(x1), x0.max(x1), y_pt));
            }
        }
    };

    for tok in &tokens {
        if let PdfTok::Word(op) = tok {
            let is_operator = matches!(
                op.as_str(),
                "q" | "Q"
                    | "cm"
                    | "BT"
                    | "ET"
                    | "Tf"
                    | "Tc"
                    | "Tw"
                    | "Tz"
                    | "Tm"
                    | "Td"
                    | "TD"
                    | "TL"
                    | "T*"
                    | "Tj"
                    | "TJ"
                    | "'"
                    | "\""
                    | "Tr"
                    | "Ts"
                    | "Do"
                    | "re"
                    | "f"
                    | "f*"
                    | "F"
                    | "S"
                    | "s"
                    | "B"
                    | "W"
                    | "W*"
                    | "n"
                    | "rg"
                    | "RG"
                    | "g"
                    | "G"
                    | "k"
                    | "K"
                    | "sc"
                    | "SC"
                    | "scn"
                    | "SCN"
                    | "cs"
                    | "CS"
                    | "gs"
                    | "m"
                    | "l"
                    | "c"
                    | "v"
                    | "y"
                    | "h"
                    | "w"
                    | "J"
                    | "j"
                    | "M"
                    | "d"
                    | "ri"
                    | "i"
                    | "BDC"
                    | "BMC"
                    | "EMC"
                    | "MP"
                    | "DP"
            );
            if is_operator {
                match op.as_str() {
                    "q" => gs_stack.push(gs.clone()),
                    "Q" => {
                        if let Some(prev) = gs_stack.pop() {
                            gs = prev;
                        }
                    }
                    "cm" if operands.len() >= 6 => {
                        let base = operands.len() - 6;
                        if let (Some(a), Some(b), Some(c), Some(d), Some(e), Some(f)) = (
                            num_at(&operands, base),
                            num_at(&operands, base + 1),
                            num_at(&operands, base + 2),
                            num_at(&operands, base + 3),
                            num_at(&operands, base + 4),
                            num_at(&operands, base + 5),
                        ) {
                            gs.ctm = mul_mat([a, b, c, d, e, f], gs.ctm);
                        }
                    }
                    "BT" => {
                        tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
                        tlm = tm;
                    }
                    "Tf" if operands.len() >= 2 => {
                        if let PdfTok::Word(fname) = operands[operands.len() - 2] {
                            gs.cur_font = fname.clone();
                        }
                        if let Some(sz) = num_at(&operands, operands.len() - 1) {
                            gs.font_size = sz;
                        }
                    }
                    "Tc" if !operands.is_empty() => {
                        if let Some(v) = num_at(&operands, operands.len() - 1) {
                            gs.tc = v;
                        }
                    }
                    "Tw" if !operands.is_empty() => {
                        if let Some(v) = num_at(&operands, operands.len() - 1) {
                            gs.tw = v;
                        }
                    }
                    "Tz" if !operands.is_empty() => {
                        if let Some(v) = num_at(&operands, operands.len() - 1) {
                            gs.tz = v;
                        }
                    }
                    "TL" if !operands.is_empty() => {
                        if let Some(l) = num_at(&operands, operands.len() - 1) {
                            leading = l;
                        }
                    }
                    "Tm" if operands.len() >= 6 => {
                        let base = operands.len() - 6;
                        if let (Some(a), Some(b), Some(c), Some(d), Some(e), Some(f)) = (
                            num_at(&operands, base),
                            num_at(&operands, base + 1),
                            num_at(&operands, base + 2),
                            num_at(&operands, base + 3),
                            num_at(&operands, base + 4),
                            num_at(&operands, base + 5),
                        ) {
                            tm = [a, b, c, d, e, f];
                            tlm = tm;
                        }
                    }
                    "Td" | "TD" if operands.len() >= 2 => {
                        let base = operands.len() - 2;
                        if let (Some(tx), Some(ty)) =
                            (num_at(&operands, base), num_at(&operands, base + 1))
                        {
                            if op == "TD" {
                                leading = -ty;
                            }
                            tlm = mul_mat([1.0, 0.0, 0.0, 1.0, tx, ty], tlm);
                            tm = tlm;
                        }
                    }
                    "T*" => {
                        tlm = mul_mat([1.0, 0.0, 0.0, 1.0, 0.0, -leading], tlm);
                        tm = tlm;
                    }
                    "Tj" | "TJ" | "'" | "\"" if !operands.is_empty() => {
                        if op == "\"" && operands.len() >= 3 {
                            if let Some(aw) = num_at(&operands, operands.len() - 3) {
                                gs.tw = aw;
                            }
                            if let Some(ac) = num_at(&operands, operands.len() - 2) {
                                gs.tc = ac;
                            }
                        }
                        if op == "'" || op == "\"" {
                            tlm = mul_mat([1.0, 0.0, 0.0, 1.0, 0.0, -leading], tlm);
                            tm = tlm;
                        }
                        match operands.last().unwrap() {
                            PdfTok::Literal(b) | PdfTok::Hex(b) => {
                                emit_bytes(b, &gs, &mut tm, fonts, spans);
                            }
                            PdfTok::Array(arr) => {
                                let tz_scale = gs.tz / 100.0;
                                for el in arr {
                                    match el {
                                        PdfTok::Literal(b) | PdfTok::Hex(b) => {
                                            emit_bytes(b, &gs, &mut tm, fonts, spans);
                                        }
                                        PdfTok::Word(num_s) => {
                                            if let Ok(adj) = num_s.parse::<f64>() {
                                                let dx = (-adj / 1000.0) * gs.font_size * tz_scale;
                                                tm = mul_mat([1.0, 0.0, 0.0, 1.0, dx, 0.0], tm);
                                            }
                                        }
                                        _ => {}
                                    }
                                }
                            }
                            _ => {}
                        }
                    }
                    "Do" if !operands.is_empty() => {
                        if let PdfTok::Word(name) = operands[operands.len() - 1] {
                            if let Some(&obj_id) = xobjects.get(name) {
                                if let Some((xdict, xraw)) = read_pdf_object_stream(pdf, obj_id) {
                                    if find_sub(xdict, 0, b"/Subtype /Form").is_some() {
                                        if let Some(xbytes) = decompress_stream(xdict, xraw) {
                                            let mut form_mat = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0];
                                            if let Some(m_at) = find_sub(xdict, 0, b"/Matrix") {
                                                if let Some(lb) = find_sub(xdict, m_at, b"[") {
                                                    if let Some(arr) = find_matching_array(xdict, lb)
                                                    {
                                                        if let Ok(s) = std::str::from_utf8(arr) {
                                                            let nums: Vec<f64> = s
                                                                .split_whitespace()
                                                                .filter_map(|t| t.parse::<f64>().ok())
                                                                .collect();
                                                            if nums.len() >= 6 {
                                                                form_mat = [
                                                                    nums[0], nums[1], nums[2],
                                                                    nums[3], nums[4], nums[5],
                                                                ];
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                            let form_fonts = parse_page_fonts(pdf, xdict);
                                            let use_fonts = if form_fonts.is_empty() {
                                                fonts
                                            } else {
                                                &form_fonts
                                            };
                                            let form_xos = parse_page_xobjects(pdf, xdict);
                                            let use_xos = if form_xos.is_empty() {
                                                xobjects
                                            } else {
                                                &form_xos
                                            };
                                            let nested_ctm = mul_mat(form_mat, gs.ctm);
                                            extract_spans_from_stream(
                                                pdf,
                                                &xbytes,
                                                use_fonts,
                                                use_xos,
                                                media,
                                                nested_ctm,
                                                depth + 1,
                                                spans,
                                            );
                                        }
                                    }
                                }
                            }
                        }
                    }
                    _ => {}
                }
                operands.clear();
                continue;
            }
        }
        operands.push(tok);
    }
}

/// Share of `[text, x, y, width, height]` words (points, from the top left) found in place.
pub fn words_in_place(pdf: &[u8], words: &Value, or_backwards: bool) -> f64 {
    let Some(rows) = words.as_array() else {
        return 0.0;
    };
    if rows.is_empty() {
        return 1.0;
    }
    let Some((page_body, media)) = find_first_page_body(pdf) else {
        return 0.0;
    };
    let fonts = parse_page_fonts(pdf, page_body);
    let xobjects = parse_page_xobjects(pdf, page_body);
    let content = collect_page_contents(pdf, page_body);
    if content.is_empty() {
        return 0.0;
    }

    let mut spans: Vec<GlyphSpan> = Vec::new();
    extract_spans_from_stream(
        pdf,
        &content,
        &fonts,
        &xobjects,
        media,
        [1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
        0,
        &mut spans,
    );

    const NEAR: f64 = 18.0;
    let mut found = 0usize;
    for r in rows {
        let Some(arr) = r.as_array() else { continue };
        let Some(target) = arr.first().and_then(|v| v.as_str()) else {
            continue;
        };
        let x = arr.get(1).and_then(|v| v.as_f64()).unwrap_or(0.0);
        let y = arr.get(2).and_then(|v| v.as_f64()).unwrap_or(0.0);
        let w = arr.get(3).and_then(|v| v.as_f64()).unwrap_or(0.0);
        let h = arr.get(4).and_then(|v| v.as_f64()).unwrap_or(0.0);

        let mut region_text = String::new();
        let mut prev_x1: Option<f64> = None;
        let mut prev_y: Option<f64> = None;
        for (txt, gx0, gx1, gy) in &spans {
            if *gx1 >= x - NEAR
                && *gx0 <= x + w + NEAR
                && *gy >= y - NEAR
                && *gy <= y + h + NEAR
            {
                if let (Some(px1), Some(py)) = (prev_x1, prev_y) {
                    if (*gy - py).abs() > 4.0 || (*gx0 - px1) > 3.5 || *gx0 < px1 - 2.0 {
                        if !region_text.ends_with(' ') {
                            region_text.push(' ');
                        }
                    }
                }
                region_text.push_str(txt);
                prev_x1 = Some(*gx1);
                prev_y = Some(*gy);
            }
        }
        let target_lc = target.to_lowercase();
        let region_lc = region_text.to_lowercase();
        let mut hit = region_lc.contains(&target_lc);
        if !hit && or_backwards {
            let rev: String = region_lc.chars().rev().collect();
            hit = rev.contains(&target_lc);
        }
        if hit {
            found += 1;
        }
    }
    found as f64 / rows.len() as f64
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn words_in_place_tracks_per_word_positions_on_long_lines() {
        // Build a synthetic PDF with a single long TJ line spanning x=20..420 pt.
        // Helvetica-like uniform width 500 (= 6 pt per char at 12 pt font).
        let stream = b"BT /F1 12 Tf 1 0 0 1 20 80 Tm [(Firstword ) -10 (Secondword ) -5 (Thirdword ) (Fourthword ) (Fifthword)] TJ ET\n";
        let widths = "500 ".repeat(96);
        let objs: Vec<Vec<u8>> = vec![
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n".to_vec(),
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n".to_vec(),
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 100] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>\nendobj\n".to_vec(),
            format!(
                "4 0 obj\n<< /Length {} >>\nstream\n{}endstream\nendobj\n",
                stream.len(),
                std::str::from_utf8(stream).unwrap()
            )
            .into_bytes(),
            format!(
                "5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /FirstChar 32 /LastChar 127 /Widths [ {widths} ] >>\nendobj\n"
            )
            .into_bytes(),
        ];
        let mut pdf = b"%PDF-1.4\n".to_vec();
        let mut offs = Vec::new();
        for o in &objs {
            offs.push(pdf.len());
            pdf.extend_from_slice(o);
        }
        let xref = pdf.len();
        pdf.extend_from_slice(format!("xref\n0 {}\n0000000000 65535 f \n", objs.len() + 1).as_bytes());
        for off in offs {
            pdf.extend_from_slice(format!("{off:010} 00000 n \n").as_bytes());
        }
        pdf.extend_from_slice(
            format!("trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n", objs.len() + 1)
                .as_bytes(),
        );

        // At 6 pt/char:
        // "Firstword "  = 10 chars -> 60 pt -> x=20..74
        // "Secondword " = 11 chars -> 66 pt -> x=80..140
        // "Thirdword "  = 10 chars -> 60 pt -> x=146..200
        // "Fourthword " = 11 chars -> 66 pt -> x=206..266
        // "Fifthword"   =  9 chars -> 54 pt -> x=272..326
        // Baseline y_from_top = 100 - 80 = 20 pt; box y=10, h=12.
        let good = json!([
            ["Firstword", 20.0, 10.0, 54.0, 12.0],
            ["Secondword", 80.0, 10.0, 60.0, 12.0],
            ["Thirdword", 146.0, 10.0, 54.0, 12.0],
            ["Fourthword", 206.0, 10.0, 60.0, 12.0],
            ["Fifthword", 272.0, 10.0, 54.0, 12.0],
        ]);
        assert_eq!(words_in_place(&pdf, &good, false), 1.0);

        // Shifted far away must NOT match!
        let shifted = json!([
            ["Fifthword", 20.0, 10.0, 54.0, 12.0],
            ["Firstword", 300.0, 10.0, 54.0, 12.0],
        ]);
        assert_eq!(words_in_place(&pdf, &shifted, false), 0.0);
    }

    #[test]
    fn page_difference_checks_two_color_cropped_page() {
        // Top half red, bottom half blue (200x200).
        let mut rgb = Vec::with_capacity(200 * 200 * 3);
        for y in 0..200 {
            for _x in 0..200 {
                if y < 100 {
                    rgb.extend_from_slice(&[220, 30, 30]);
                } else {
                    rgb.extend_from_slice(&[30, 60, 220]);
                }
            }
        }
        let img = DecodedImage {
            width: 200,
            height: 200,
            rgb,
            icc_profile: None,
        };
        let pdf = crate::pdf_writer::write_image_pdf(&img, 1.0).unwrap();
        assert_eq!(page_difference(&pdf, &img), Some(0.0));
        let all_blue = DecodedImage {
            width: 200,
            height: 200,
            rgb: vec![30, 60, 220].repeat(200 * 200),
            icc_profile: None,
        };
        let d = page_difference(&pdf, &all_blue).unwrap();
        assert!(d > 0.4, "expected >0.4 diff, got {d}");
    }
}
