use std::io::{Read, Write};

use flate2::read::ZlibDecoder;
use flate2::write::ZlibEncoder;
use flate2::Compression;

use crate::image_io::DecodedImage;
use crate::ocr::OcrWord;
use crate::ttf_glyphless::{build_glyphless_font, build_to_unicode_cmap};

/// Maximum page extent in PDF 1.7 points (200 inches).
pub const MAX_PDF_MEDIABOX_PT: f64 = 14_400.0;

/// Returns a safe positive scale factor, clamping only if the resulting page
/// width or height would exceed PDF 1.7's 14,400 pt MediaBox limit.
pub fn compute_safe_scale(width_px: u32, height_px: u32, requested_scale: f64) -> Result<f64, String> {
    if !requested_scale.is_finite() || requested_scale <= 0.0 {
        return Err(format!("Invalid scale factor: {requested_scale}"));
    }
    let max_dim = width_px.max(height_px) as f64;
    if max_dim / requested_scale > MAX_PDF_MEDIABOX_PT {
        Ok(max_dim / MAX_PDF_MEDIABOX_PT)
    } else {
        Ok(requested_scale)
    }
}

fn format_pdf_float(val: f64) -> String {
    let s = format!("{val:.6}");
    let trimmed = s.trim_end_matches('0').trim_end_matches('.');
    if trimmed.is_empty() || trimmed == "-0" {
        "0".to_string()
    } else {
        trimmed.to_string()
    }
}

fn flate_compress(data: &[u8]) -> Vec<u8> {
    flate_compress_level(data, Compression::default())
}

fn flate_compress_level(data: &[u8], level: Compression) -> Vec<u8> {
    let mut enc = ZlibEncoder::new(Vec::new(), level);
    enc.write_all(data).expect("zlib write in memory");
    enc.finish().expect("zlib finish in memory")
}

/// Builds a valid one-page PDF 1.7 containing the exact lossless 8-bit RGB image
/// with no text layer.
pub fn write_image_pdf(img: &DecodedImage, scale: f64) -> Result<Vec<u8>, String> {
    write_searchable_pdf(img, scale, &[])
}

/// Same exact image as `write_image_pdf`, compressed for speed instead of size.
/// Used for the first save, before the final file replaces it.
pub fn write_image_pdf_fast(img: &DecodedImage, scale: f64) -> Result<Vec<u8>, String> {
    write_pdf(img, scale, &[], Compression::fast())
}

/// Builds a valid one-page PDF 1.7 containing the exact lossless 8-bit RGB image,
/// linked ICC profile, and an optional invisible (`3 Tr`) searchable text layer.
pub fn write_searchable_pdf(
    img: &DecodedImage,
    scale: f64,
    ocr_words: &[OcrWord],
) -> Result<Vec<u8>, String> {
    write_pdf(img, scale, ocr_words, Compression::default())
}

fn write_pdf(
    img: &DecodedImage,
    scale: f64,
    ocr_words: &[OcrWord],
    image_level: Compression,
) -> Result<Vec<u8>, String> {
    if !scale.is_finite() || scale <= 0.0 {
        return Err(format!("Invalid scale factor: {scale}"));
    }
    let page_w = img.width as f64 / scale;
    let page_h = img.height as f64 / scale;
    let pw = format_pdf_float(page_w);
    let ph = format_pdf_float(page_h);

    let compressed_rgb = flate_compress_level(&img.rgb, image_level);

    // Filter to non-empty words in reading order.
    let mut sorted_words: Vec<&OcrWord> = ocr_words
        .iter()
        .filter(|w| !w.text.trim().is_empty() && w.width_px > 0 && w.height_px > 0)
        .collect();
    sorted_words.sort_by_key(|w| (w.block_num, w.par_num, w.line_num, w.left_px, w.top_px));

    let has_text = !sorted_words.is_empty();

    // Reserve IDs 1=Catalog, 2=Pages, 3=Page, 4=Contents, 5=Image XObject.
    let mut objects: Vec<Vec<u8>> = vec![
        Vec::new(),
        Vec::new(),
        Vec::new(),
        Vec::new(),
        Vec::new(),
    ];

    let icc_obj_id = if let Some(ref icc) = img.icc_profile {
        let compressed_icc = flate_compress(icc);
        let icc_dict = format!(
            "<< /N 3 /Filter /FlateDecode /Length {} >>",
            compressed_icc.len()
        );
        let id = objects.len() + 1;
        objects.push(make_stream_object(Some(&icc_dict), &compressed_icc));
        Some(id)
    } else {
        None
    };

    let mut content = format!("q\n{pw} 0 0 {ph} 0 0 cm\n/Im0 Do\nQ\n");

    let font_obj_id = if has_text {
        let all_chars = sorted_words.iter().flat_map(|w| w.text.trim().chars());
        let font = build_glyphless_font(all_chars);
        let to_unicode = build_to_unicode_cmap(&font.gid_to_char);

        let ttf_comp = flate_compress(&font.ttf_bytes);
        let ttf_dict = format!(
            "<< /Length1 {} /Filter /FlateDecode /Length {} >>",
            font.ttf_bytes.len(),
            ttf_comp.len()
        );
        let ttf_id = objects.len() + 1;
        objects.push(make_stream_object(Some(&ttf_dict), &ttf_comp));

        let desc_id = objects.len() + 1;
        objects.push(
            format!(
                "<< /Type /FontDescriptor /FontName /PandaShotInvisible /Flags 4 \
                 /FontBBox [0 0 1000 1000] /ItalicAngle 0 /Ascent 1000 /Descent 0 \
                 /CapHeight 1000 /StemV 80 /FontFile2 {ttf_id} 0 R >>"
            )
            .into_bytes(),
        );

        let cid_id = objects.len() + 1;
        objects.push(
            format!(
                "<< /Type /Font /Subtype /CIDFontType2 /BaseFont /PandaShotInvisible \
                 /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> \
                 /FontDescriptor {desc_id} 0 R /DW 1000 /CIDToGIDMap /Identity >>"
            )
            .into_bytes(),
        );

        let tu_comp = flate_compress(&to_unicode);
        let tu_dict = format!(
            "<< /Filter /FlateDecode /Length {} >>",
            tu_comp.len()
        );
        let tu_id = objects.len() + 1;
        objects.push(make_stream_object(Some(&tu_dict), &tu_comp));

        let type0_id = objects.len() + 1;
        objects.push(
            format!(
                "<< /Type /Font /Subtype /Type0 /BaseFont /PandaShotInvisible \
                 /Encoding /Identity-H /DescendantFonts [{cid_id} 0 R] \
                 /ToUnicode {tu_id} 0 R >>"
            )
            .into_bytes(),
        );

        for word in &sorted_words {
            let trimmed = word.text.trim();
            let gids: Vec<u16> = trimmed
                .chars()
                .filter_map(|ch| font.char_to_gid.get(&ch).copied())
                .collect();
            if gids.is_empty() {
                continue;
            }
            let x_pt = word.left_px as f64 / scale;
            let w_pt = word.width_px as f64 / scale;
            let h_pt = word.height_px as f64 / scale;
            let y_pt = page_h - (word.top_px as f64 + word.height_px as f64) / scale;
            let sx = w_pt / gids.len() as f64;
            let mut hex = String::with_capacity(gids.len() * 4);
            for gid in gids {
                hex.push_str(&format!("{gid:04X}"));
            }
            content.push_str(&format!(
                "BT 3 Tr /F0 1 Tf {} 0 0 {} {} {} Tm <{hex}> Tj ET\n",
                format_pdf_float(sx),
                format_pdf_float(h_pt),
                format_pdf_float(x_pt),
                format_pdf_float(y_pt),
            ));
        }

        Some(type0_id)
    } else {
        None
    };

    let colorspace = match icc_obj_id {
        Some(id) => format!("[/ICCBased {id} 0 R]"),
        None => "/DeviceRGB".to_string(),
    };
    let resources = match font_obj_id {
        Some(fid) => {
            format!("<< /XObject << /Im0 5 0 R >> /Font << /F0 {fid} 0 R >> >>")
        }
        None => "<< /XObject << /Im0 5 0 R >> >>".to_string(),
    };

    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>".to_vec();
    objects[1] = b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>".to_vec();
    objects[2] = format!(
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {pw} {ph}] \
         /Resources {resources} /Contents 4 0 R >>"
    )
    .into_bytes();
    objects[3] = make_stream_object(None, content.as_bytes());
    let img_dict = format!(
        "<< /Type /XObject /Subtype /Image /Width {} /Height {} \
         /BitsPerComponent 8 /ColorSpace {colorspace} /Filter /FlateDecode /Length {} >>",
        img.width,
        img.height,
        compressed_rgb.len()
    );
    objects[4] = make_stream_object(Some(&img_dict), &compressed_rgb);

    Ok(assemble_pdf(&objects))
}

fn make_stream_object(explicit_dict: Option<&str>, body: &[u8]) -> Vec<u8> {
    let mut obj = Vec::with_capacity(body.len() + 128);
    if let Some(dict) = explicit_dict {
        obj.extend_from_slice(dict.as_bytes());
    } else {
        let header = format!("<< /Length {} >>", body.len());
        obj.extend_from_slice(header.as_bytes());
    }
    obj.extend_from_slice(b"\nstream\n");
    obj.extend_from_slice(body);
    obj.extend_from_slice(b"\nendstream");
    obj
}

pub fn assemble_pdf(objects: &[Vec<u8>]) -> Vec<u8> {
    let mut pdf = Vec::new();
    pdf.extend_from_slice(b"%PDF-1.7\n%\xE2\xE3\xCF\xD3\n");

    let mut offsets = Vec::with_capacity(objects.len() + 1);
    offsets.push(0usize);

    for (idx, body) in objects.iter().enumerate() {
        offsets.push(pdf.len());
        let obj_num = idx + 1;
        pdf.extend_from_slice(format!("{obj_num} 0 obj\n").as_bytes());
        pdf.extend_from_slice(body);
        pdf.extend_from_slice(b"\nendobj\n");
    }

    let xref_offset = pdf.len();
    pdf.extend_from_slice(format!("xref\n0 {}\n", objects.len() + 1).as_bytes());
    pdf.extend_from_slice(b"0000000000 65535 f \n");
    for &offset in &offsets[1..] {
        pdf.extend_from_slice(format!("{offset:010} 00000 n \n").as_bytes());
    }
    pdf.extend_from_slice(
        format!(
            "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n",
            objects.len() + 1
        )
        .as_bytes(),
    );
    pdf
}

/// Extracts the exact RGB image, ICC profile, and DPI from a PandaShot PDF's `/Im0` XObject.
pub fn extract_shot_image_from_pdf(pdf: &[u8]) -> Option<(DecodedImage, f64)> {
    let media_w = parse_mediabox_width(pdf)?;
    let im0_id = find_ref_after(pdf, b"/Im0 ")?;
    let (dict_bytes, raw_stream) = read_pdf_object_stream(pdf, im0_id)?;

    let width = parse_dict_usize(dict_bytes, b"/Width ")? as u32;
    let height = parse_dict_usize(dict_bytes, b"/Height ")? as u32;
    let bpc = parse_dict_usize(dict_bytes, b"/BitsPerComponent ")?;
    if width == 0 || height == 0 || bpc != 8 {
        return None;
    }

    let rgb = if contains_subslice(dict_bytes, b"/FlateDecode") {
        let mut dec = ZlibDecoder::new(raw_stream);
        let mut out = Vec::with_capacity((width as usize) * (height as usize) * 3);
        dec.read_to_end(&mut out).ok()?;
        out
    } else {
        raw_stream.to_vec()
    };

    if rgb.len() != (width as usize) * (height as usize) * 3 {
        return None;
    }

    let icc_profile = find_ref_after(dict_bytes, b"/ICCBased ").and_then(|icc_id| {
        let (icc_dict, icc_raw) = read_pdf_object_stream(pdf, icc_id)?;
        if contains_subslice(icc_dict, b"/FlateDecode") {
            let mut dec = ZlibDecoder::new(icc_raw);
            let mut out = Vec::new();
            dec.read_to_end(&mut out).ok()?;
            Some(out)
        } else {
            Some(icc_raw.to_vec())
        }
    });

    let dpi = if media_w > 0.0 {
        72.0 * (width as f64) / media_w
    } else {
        72.0
    };
    Some((
        DecodedImage {
            width,
            height,
            rgb,
            icc_profile,
        },
        dpi,
    ))
}

fn contains_subslice(haystack: &[u8], needle: &[u8]) -> bool {
    haystack.windows(needle.len()).any(|w| w == needle)
}

fn find_subslice(haystack: &[u8], from: usize, needle: &[u8]) -> Option<usize> {
    haystack
        .get(from..)?
        .windows(needle.len())
        .position(|w| w == needle)
        .map(|i| i + from)
}

fn parse_mediabox_width(pdf: &[u8]) -> Option<f64> {
    let at = find_subslice(pdf, 0, b"/MediaBox")?;
    let lb = find_subslice(pdf, at, b"[")? + 1;
    let rb = find_subslice(pdf, lb, b"]")?;
    let s = std::str::from_utf8(&pdf[lb..rb]).ok()?;
    let nums: Vec<f64> = s
        .split_whitespace()
        .filter_map(|t| t.parse::<f64>().ok())
        .collect();
    if nums.len() >= 4 {
        Some((nums[2] - nums[0]).abs())
    } else {
        None
    }
}

fn find_ref_after(data: &[u8], key: &[u8]) -> Option<usize> {
    let at = find_subslice(data, 0, key)? + key.len();
    let end = (at + 64).min(data.len());
    let tail = String::from_utf8_lossy(&data[at..end]);
    let mut parts = tail.split_whitespace();
    let id: usize = parts.next()?.parse().ok()?;
    let gen = parts.next()?;
    let r = parts.next()?;
    if gen == "0" && (r == "R" || r.starts_with('R')) {
        Some(id)
    } else {
        None
    }
}

fn parse_dict_usize(dict: &[u8], key: &[u8]) -> Option<usize> {
    let at = find_subslice(dict, 0, key)? + key.len();
    let end = (at + 32).min(dict.len());
    let tail = String::from_utf8_lossy(&dict[at..end]);
    let tok = tail
        .trim_start()
        .split(|c: char| !c.is_ascii_digit())
        .next()?;
    tok.parse().ok()
}

/// Finds the latest `N 0 obj ... stream ... endstream` definition in `pdf` and returns
/// `(dictionary_bytes, raw_stream_bytes)`.
pub fn read_pdf_object_stream(pdf: &[u8], obj_id: usize) -> Option<(&[u8], &[u8])> {
    let marker = format!("{obj_id} 0 obj");
    let mb = marker.as_bytes();
    let mut pos = 0usize;
    let mut best_start = None;
    while let Some(idx) = find_subslice(pdf, pos, mb) {
        let valid_before = idx == 0 || matches!(pdf[idx - 1], b'\n' | b'\r' | b' ');
        let after = idx + mb.len();
        let valid_after = after < pdf.len() && matches!(pdf[after], b'\n' | b'\r' | b' ');
        if valid_before && valid_after {
            best_start = Some(after);
        }
        pos = idx + 1;
    }
    let obj_start = best_start?;
    let stream_kw = find_subslice(pdf, obj_start, b"stream")?;
    let dict = &pdf[obj_start..stream_kw];
    let mut data_start = stream_kw + b"stream".len();
    if pdf.get(data_start) == Some(&b'\r') && pdf.get(data_start + 1) == Some(&b'\n') {
        data_start += 2;
    } else if pdf.get(data_start) == Some(&b'\n') {
        data_start += 1;
    }
    let data_end = if let Some(len) = parse_dict_usize(dict, b"/Length ") {
        let end = data_start.checked_add(len)?;
        if end <= pdf.len() {
            end
        } else {
            return None;
        }
    } else {
        let mut end = find_subslice(pdf, data_start, b"endstream")?;
        while end > data_start && matches!(pdf[end - 1], b'\n' | b'\r') {
            end -= 1;
        }
        end
    };
    Some((dict, &pdf[data_start..data_end]))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trips_exact_rgb_and_icc_from_pdf() {
        let rgb: Vec<u8> = (0..(16 * 12 * 3)).map(|i| ((i * 13) % 256) as u8).collect();
        let icc = b"fake-icc-profile-bytes-123456".to_vec();
        let img = DecodedImage {
            width: 16,
            height: 12,
            rgb: rgb.clone(),
            icc_profile: Some(icc.clone()),
        };
        let pdf = write_image_pdf(&img, 2.0).expect("write pdf");
        let (extracted, dpi) = extract_shot_image_from_pdf(&pdf).expect("extract im0");
        assert_eq!(extracted.width, 16);
        assert_eq!(extracted.height, 12);
        assert_eq!(extracted.rgb, rgb);
        assert_eq!(extracted.icc_profile.as_deref(), Some(icc.as_slice()));
        assert!((dpi - 144.0).abs() < 0.01);
    }

    #[test]
    fn clamps_extreme_mediabox_scale() {
        let s = compute_safe_scale(200, 60_000, 3.0).unwrap();
        assert!((60_000.0 / s - MAX_PDF_MEDIABOX_PT).abs() < 0.01);
    }
}
