use std::io::Write;

use flate2::write::ZlibEncoder;
use flate2::Compression;

use crate::image_io::DecodedImage;
use crate::ocr::OcrWord;
use crate::ttf_glyphless::{build_glyphless_font, build_to_unicode_cmap};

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

pub(crate) fn assemble_pdf(objects: &[Vec<u8>]) -> Vec<u8> {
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
