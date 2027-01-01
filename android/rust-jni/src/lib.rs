use std::fs::{self, File};
use std::io::BufWriter;
use std::path::Path;

use jni::objects::{JByteArray, JClass, JString};
use jni::sys::{jboolean, jdouble, jint, jstring};
use jni::JNIEnv;
use pandashot_core::image_io::{crop_rgb_exact, decode_png_exact, extract_png_dpi, DecodedImage};
use pandashot_core::naming::{build_pdf_filename, sanitize_title};
use pandashot_core::ocr::parse_tsv_words;
use pandashot_core::pdf_writer::{
    compute_safe_scale, extract_shot_image_from_pdf, write_image_pdf_fast, write_searchable_pdf,
};
use serde::Serialize;

#[derive(Serialize)]
struct PdfBuildResult {
    ok: bool,
    width: Option<u32>,
    height: Option<u32>,
    scale: Option<f64>,
    page_w_pt: Option<f64>,
    page_h_pt: Option<f64>,
    words: Option<usize>,
    has_icc: Option<bool>,
    icc_bytes: Option<usize>,
    error: Option<String>,
}

fn pdf_error_json(msg: impl Into<String>) -> String {
    serde_json::to_string(&PdfBuildResult {
        ok: false,
        width: None,
        height: None,
        scale: None,
        page_w_pt: None,
        page_h_pt: None,
        words: None,
        has_icc: None,
        icc_bytes: None,
        error: Some(msg.into()),
    })
    .unwrap_or_else(|_| "{\"ok\":false,\"error\":\"serialization failed\"}".to_string())
}

fn get_required_string(env: &mut JNIEnv, jstr: &JString, name: &str) -> Result<String, String> {
    if jstr.is_null() {
        return Err(format!("Missing required string argument: {name}"));
    }
    env.get_string(jstr)
        .map(Into::into)
        .map_err(|e| format!("Invalid {name} string: {e}"))
}

fn get_optional_string(env: &mut JNIEnv, jstr: &JString) -> Option<String> {
    if jstr.is_null() {
        return None;
    }
    env.get_string(jstr).ok().and_then(|s| {
        let st: String = s.into();
        if st.trim().is_empty() {
            None
        } else {
            Some(st)
        }
    })
}

fn write_pdf_for_image(
    img: &DecodedImage,
    requested_scale: f64,
    fast: bool,
    tsv_path: Option<&Path>,
    pdf_out_path: &Path,
) -> Result<PdfBuildResult, String> {
    let safe_scale = compute_safe_scale(img.width, img.height, requested_scale)?;
    let words = match tsv_path {
        Some(p) => {
            let tsv = fs::read_to_string(p)
                .map_err(|e| format!("Failed to read TSV {}: {e}", p.display()))?;
            parse_tsv_words(&tsv)
        }
        None => Vec::new(),
    };

    let pdf_bytes = if fast && words.is_empty() {
        write_image_pdf_fast(img, safe_scale)?
    } else {
        write_searchable_pdf(img, safe_scale, &words)?
    };

    let tmp_path = pdf_out_path.with_extension("pdf.tmp");
    fs::write(&tmp_path, &pdf_bytes)
        .map_err(|e| format!("Failed to write temp PDF {}: {e}", tmp_path.display()))?;
    fs::rename(&tmp_path, pdf_out_path)
        .map_err(|e| format!("Failed to finalize PDF {}: {e}", pdf_out_path.display()))?;

    Ok(PdfBuildResult {
        ok: true,
        width: Some(img.width),
        height: Some(img.height),
        scale: Some(safe_scale),
        page_w_pt: Some(img.width as f64 / safe_scale),
        page_h_pt: Some(img.height as f64 / safe_scale),
        words: Some(words.len()),
        has_icc: Some(img.icc_profile.is_some()),
        icc_bytes: Some(img.icc_profile.as_ref().map_or(0, Vec::len)),
        error: None,
    })
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeBuildPdfFromPng<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    png_path: JString<'local>,
    pdf_out_path: JString<'local>,
    requested_scale: jdouble,
    fast: jboolean,
    tsv_path: JString<'local>,
) -> jstring {
    let json = (|| -> Result<String, String> {
        let png_str = get_required_string(&mut env, &png_path, "pngPath")?;
        let out_str = get_required_string(&mut env, &pdf_out_path, "pdfOutPath")?;
        let tsv_opt = get_optional_string(&mut env, &tsv_path);

        let png_bytes =
            fs::read(&png_str).map_err(|e| format!("Failed to read PNG {png_str}: {e}"))?;
        let img = decode_png_exact(Path::new(&png_str)).map_err(|e| e.to_string())?;
        let scale = if requested_scale.is_finite() && requested_scale > 0.0 {
            requested_scale
        } else if let Some(dpi) = extract_png_dpi(&png_bytes) {
            (dpi / 72.0).clamp(1.0, 10.0)
        } else {
            3.0
        };
        let res = write_pdf_for_image(
            &img,
            scale,
            fast != 0,
            tsv_opt.as_deref().map(Path::new),
            Path::new(&out_str),
        )?;
        serde_json::to_string(&res).map_err(|e| e.to_string())
    })()
    .unwrap_or_else(pdf_error_json);

    env.new_string(json).expect("jni string").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeBuildPdfFromRgb<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    rgb_path: JString<'local>,
    width: jint,
    height: jint,
    icc_bytes: JByteArray<'local>,
    pdf_out_path: JString<'local>,
    requested_scale: jdouble,
    fast: jboolean,
    tsv_path: JString<'local>,
) -> jstring {
    let json = (|| -> Result<String, String> {
        let rgb_str = get_required_string(&mut env, &rgb_path, "rgbPath")?;
        let out_str = get_required_string(&mut env, &pdf_out_path, "pdfOutPath")?;
        let tsv_opt = get_optional_string(&mut env, &tsv_path);
        if width <= 0 || height <= 0 {
            return Err(format!("Invalid RGB dimensions: {width}x{height}"));
        }
        let w = width as u32;
        let h = height as u32;
        let expected_len = (w as usize)
            .checked_mul(h as usize)
            .and_then(|v| v.checked_mul(3))
            .ok_or_else(|| "RGB size overflow".to_string())?;
        let rgb = fs::read(&rgb_str).map_err(|e| format!("Failed to read RGB {rgb_str}: {e}"))?;
        if rgb.len() != expected_len {
            return Err(format!(
                "RGB byte length mismatch: got {}, expected {}",
                rgb.len(),
                expected_len
            ));
        }

        let icc_profile = if icc_bytes.is_null() {
            None
        } else {
            let bytes = env
                .convert_byte_array(&icc_bytes)
                .map_err(|e| format!("Failed to read ICC byte array: {e}"))?;
            if bytes.is_empty() {
                None
            } else {
                Some(bytes)
            }
        };

        let img = DecodedImage {
            width: w,
            height: h,
            rgb,
            icc_profile,
        };
        let scale = if requested_scale.is_finite() && requested_scale > 0.0 {
            requested_scale
        } else {
            3.0
        };
        let res = write_pdf_for_image(
            &img,
            scale,
            fast != 0,
            tsv_opt.as_deref().map(Path::new),
            Path::new(&out_str),
        )?;
        serde_json::to_string(&res).map_err(|e| e.to_string())
    })()
    .unwrap_or_else(pdf_error_json);

    env.new_string(json).expect("jni string").into_raw()
}

fn write_png_exact(img: &DecodedImage, out_path: &Path) -> Result<(), String> {
    let tmp = out_path.with_extension("png.tmp");
    let file = File::create(&tmp).map_err(|e| format!("Failed to create PNG {}: {e}", tmp.display()))?;
    let mut encoder = png::Encoder::new(BufWriter::new(file), img.width, img.height);
    encoder.set_color(png::ColorType::Rgb);
    encoder.set_depth(png::BitDepth::Eight);
    let mut writer = encoder
        .write_header()
        .map_err(|e| format!("PNG header failed: {e}"))?;
    if let Some(ref icc) = img.icc_profile {
        // Write standard PNG iCCP chunk before IDAT using zlib compression.
        let mut payload = Vec::with_capacity(16 + icc.len());
        payload.extend_from_slice(b"ICC\0\0");
        let mut z = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::default());
        std::io::Write::write_all(&mut z, icc).map_err(|e| e.to_string())?;
        let comp = z.finish().map_err(|e| e.to_string())?;
        payload.extend_from_slice(&comp);
        writer
            .write_chunk(png::chunk::iCCP, &payload)
            .map_err(|e| format!("Failed to write iCCP chunk: {e}"))?;
    }
    writer
        .write_image_data(&img.rgb)
        .map_err(|e| format!("PNG data write failed: {e}"))?;
    writer
        .finish()
        .map_err(|e| format!("PNG finish failed: {e}"))?;
    fs::rename(&tmp, out_path).map_err(|e| format!("PNG rename failed: {e}"))?;
    Ok(())
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeEncodeRgbToPng<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    rgb_path: JString<'local>,
    width: jint,
    height: jint,
    icc_bytes: JByteArray<'local>,
    out_png_path: JString<'local>,
) -> jstring {
    let json = (|| -> Result<String, String> {
        let rgb_str = get_required_string(&mut env, &rgb_path, "rgbPath")?;
        let out_str = get_required_string(&mut env, &out_png_path, "outPngPath")?;
        if width <= 0 || height <= 0 {
            return Err(format!("Invalid RGB dimensions: {width}x{height}"));
        }
        let w = width as u32;
        let h = height as u32;
        let expected_len = (w as usize)
            .checked_mul(h as usize)
            .and_then(|v| v.checked_mul(3))
            .ok_or_else(|| "RGB size overflow".to_string())?;
        let rgb = fs::read(&rgb_str).map_err(|e| format!("Failed to read RGB {rgb_str}: {e}"))?;
        if rgb.len() != expected_len {
            return Err(format!(
                "RGB byte length mismatch: got {}, expected {}",
                rgb.len(),
                expected_len
            ));
        }
        let icc_profile = if icc_bytes.is_null() {
            None
        } else {
            let bytes = env
                .convert_byte_array(&icc_bytes)
                .map_err(|e| format!("Failed to read ICC byte array: {e}"))?;
            if bytes.is_empty() {
                None
            } else {
                Some(bytes)
            }
        };
        let img = DecodedImage {
            width: w,
            height: h,
            rgb,
            icc_profile,
        };
        write_png_exact(&img, Path::new(&out_str))?;
        Ok(format!(
            "{{\"ok\":true,\"width\":{},\"height\":{},\"has_icc\":{}}}",
            img.width,
            img.height,
            img.icc_profile.is_some()
        ))
    })()
    .unwrap_or_else(pdf_error_json);

    env.new_string(json).expect("jni string").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeCropPngExact<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    png_path: JString<'local>,
    x: jint,
    y: jint,
    width: jint,
    height: jint,
    out_png_path: JString<'local>,
) -> jstring {
    let json = (|| -> Result<String, String> {
        let in_str = get_required_string(&mut env, &png_path, "pngPath")?;
        let out_str = get_required_string(&mut env, &out_png_path, "outPngPath")?;
        if x < 0 || y < 0 || width <= 0 || height <= 0 {
            return Err(format!("Invalid crop rect: ({x},{y} {width}x{height})"));
        }
        let src = decode_png_exact(Path::new(&in_str)).map_err(|e| e.to_string())?;
        let cropped = crop_rgb_exact(&src, x as u32, y as u32, width as u32, height as u32)
            .map_err(|e| e.to_string())?;
        write_png_exact(&cropped, Path::new(&out_str))?;
        Ok(format!(
            "{{\"ok\":true,\"width\":{},\"height\":{},\"has_icc\":{}}}",
            cropped.width,
            cropped.height,
            cropped.icc_profile.is_some()
        ))
    })()
    .unwrap_or_else(pdf_error_json);

    env.new_string(json).expect("jni string").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeExtractIm0ToPng<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    pdf_path: JString<'local>,
    out_png_path: JString<'local>,
) -> jstring {
    let json = (|| -> Result<String, String> {
        let in_str = get_required_string(&mut env, &pdf_path, "pdfPath")?;
        let out_str = get_required_string(&mut env, &out_png_path, "outPngPath")?;
        let pdf_bytes =
            fs::read(&in_str).map_err(|e| format!("Failed to read PDF {in_str}: {e}"))?;
        let (img, _dpi) = extract_shot_image_from_pdf(&pdf_bytes)
            .ok_or_else(|| "PDF does not contain an extractable PandaShot /Im0 image".to_string())?;
        write_png_exact(&img, Path::new(&out_str))?;
        Ok(format!(
            "{{\"ok\":true,\"width\":{},\"height\":{},\"has_icc\":{}}}",
            img.width,
            img.height,
            img.icc_profile.is_some()
        ))
    })()
    .unwrap_or_else(pdf_error_json);

    env.new_string(json).expect("jni string").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeSanitizeTitle<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    raw_title: JString<'local>,
    fallback: JString<'local>,
) -> jstring {
    let raw = get_optional_string(&mut env, &raw_title).unwrap_or_default();
    let fb = get_optional_string(&mut env, &fallback).unwrap_or_else(|| "Shot".to_string());
    let cleaned = sanitize_title(&raw, &fb);
    env.new_string(cleaned).expect("jni string").into_raw()
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_android_core_NativeCore_nativeBuildPdfFilename<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    sanitized_title: JString<'local>,
    timestamp: JString<'local>,
    suffix: jint,
) -> jstring {
    let title = get_optional_string(&mut env, &sanitized_title).unwrap_or_else(|| "Shot".to_string());
    let ts = get_optional_string(&mut env, &timestamp).unwrap_or_default();
    let name = build_pdf_filename(&title, &ts, suffix.max(1) as u32);
    env.new_string(name).expect("jni string").into_raw()
}
