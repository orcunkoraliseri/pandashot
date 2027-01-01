pub mod image_io;
pub mod ocr;
pub mod pdf_writer;
pub mod ttf_glyphless;

use std::fs;
use std::path::Path;

use jni::objects::{JClass, JString};
use jni::sys::{jdouble, jstring};
use jni::JNIEnv;
use serde::Serialize;

#[derive(Serialize)]
struct BuildResult {
    ok: bool,
    width: Option<u32>,
    height: Option<u32>,
    words: Option<usize>,
    has_icc: Option<bool>,
    icc_bytes: Option<usize>,
    error: Option<String>,
}

fn error_json(msg: impl Into<String>) -> String {
    serde_json::to_string(&BuildResult {
        ok: false,
        width: None,
        height: None,
        words: None,
        has_icc: None,
        icc_bytes: None,
        error: Some(msg.into()),
    })
    .unwrap_or_else(|_| "{\"ok\":false,\"error\":\"serialization failed\"}".to_string())
}

fn build_pdf_inner(
    png_path: &Path,
    pdf_out_path: &Path,
    scale: f64,
    tsv_path: Option<&Path>,
) -> Result<BuildResult, String> {
    let img = image_io::decode_png_exact(png_path).map_err(|e| e.to_string())?;
    let words = match tsv_path {
        Some(p) => {
            let tsv = fs::read_to_string(p)
                .map_err(|e| format!("Failed to read TSV {}: {e}", p.display()))?;
            ocr::parse_tsv_words(&tsv)
        }
        None => Vec::new(),
    };

    let pdf_bytes = pdf_writer::write_searchable_pdf(&img, scale, &words)?;
    let tmp_path = pdf_out_path.with_extension("pdf.tmp");
    fs::write(&tmp_path, &pdf_bytes)
        .map_err(|e| format!("Failed to write temp PDF {}: {e}", tmp_path.display()))?;
    fs::rename(&tmp_path, pdf_out_path)
        .map_err(|e| format!("Failed to finalize PDF {}: {e}", pdf_out_path.display()))?;

    Ok(BuildResult {
        ok: true,
        width: Some(img.width),
        height: Some(img.height),
        words: Some(words.len()),
        has_icc: Some(img.icc_profile.is_some()),
        icc_bytes: Some(img.icc_profile.as_ref().map_or(0, Vec::len)),
        error: None,
    })
}

#[no_mangle]
pub extern "system" fn Java_org_pandashot_trial_NativePdf_nativeBuildPdfFromPng<'local>(
    mut env: JNIEnv<'local>,
    _class: JClass<'local>,
    png_path: JString<'local>,
    pdf_out_path: JString<'local>,
    scale: jdouble,
    tsv_path: JString<'local>,
) -> jstring {
    let png_str: String = match env.get_string(&png_path) {
        Ok(s) => s.into(),
        Err(e) => {
            let out = error_json(format!("Invalid pngPath string: {e}"));
            return env.new_string(out).expect("jni string").into_raw();
        }
    };
    let out_str: String = match env.get_string(&pdf_out_path) {
        Ok(s) => s.into(),
        Err(e) => {
            let out = error_json(format!("Invalid pdfOutPath string: {e}"));
            return env.new_string(out).expect("jni string").into_raw();
        }
    };
    let tsv_opt: Option<String> = if tsv_path.is_null() {
        None
    } else {
        match env.get_string(&tsv_path) {
            Ok(s) => {
                let st: String = s.into();
                if st.trim().is_empty() {
                    None
                } else {
                    Some(st)
                }
            }
            Err(_) => None,
        }
    };

    let json = match build_pdf_inner(
        Path::new(&png_str),
        Path::new(&out_str),
        scale,
        tsv_opt.as_deref().map(Path::new),
    ) {
        Ok(res) => serde_json::to_string(&res).unwrap_or_else(|e| error_json(e.to_string())),
        Err(err) => error_json(err),
    };
    env.new_string(json).expect("jni string").into_raw()
}
