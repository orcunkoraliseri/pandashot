use std::fs::File;
use std::io::{BufWriter, Cursor, Read, Write};
use std::os::windows::ffi::OsStrExt;
use std::path::Path;

use flate2::read::ZlibDecoder;
use windows::core::{w, PCWSTR, VARIANT};
use windows::Data::Pdf::{PdfDocument, PdfPageRenderOptions};
use windows::Storage::Streams::{DataReader, DataWriter, InMemoryRandomAccessStream};
use windows::Win32::Graphics::Imaging::{
    CLSID_WICImagingFactory, GUID_ContainerFormatJpeg, GUID_ContainerFormatTiff,
    GUID_WICPixelFormat24bppBGR, IWICImagingFactory, WICTiffCompressionLZW,
};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER,
    COINIT_MULTITHREADED,
};
use windows::Win32::System::Com::StructuredStorage::PROPBAG2;
use windows::Win32::UI::Shell::SHCreateStreamOnFileEx;
use windows::Win32::System::Com::{STGM_CREATE, STGM_WRITE};

use crate::image_io::DecodedImage;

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

/// Decodes a PNG from memory into 8-bit RGB, compositing any alpha over opaque white
/// (matching macOS `CGContextFillRect` white background before drawing a PDF page).
fn decode_png_on_white(png_bytes: &[u8]) -> Result<DecodedImage, String> {
    let mut decoder = png::Decoder::new(Cursor::new(png_bytes));
    decoder.set_transformations(png::Transformations::EXPAND);
    let mut reader = decoder
        .read_info()
        .map_err(|e| format!("PNG read_info: {e}"))?;
    let icc_profile = reader
        .info()
        .icc_profile
        .as_deref()
        .filter(|b| !b.is_empty())
        .map(|b| b.to_vec());
    let buf_size = reader
        .output_buffer_size()
        .ok_or_else(|| "PNG buffer size overflow".to_string())?;
    let mut buf = vec![0u8; buf_size];
    let info = reader
        .next_frame(&mut buf)
        .map_err(|e| format!("PNG next_frame: {e}"))?;
    let bytes = &buf[..info.buffer_size()];
    if info.bit_depth != png::BitDepth::Eight {
        return Err(format!("Unsupported PNG bit depth: {:?}", info.bit_depth));
    }
    let pixel_count = (info.width as usize)
        .checked_mul(info.height as usize)
        .ok_or_else(|| "PNG dimensions overflow".to_string())?;

    let blend = |c: u8, a: u8| -> u8 {
        if a == 255 {
            c
        } else {
            let ca = c as u32 * a as u32 + 255 * (255 - a as u32) + 127;
            (ca / 255) as u8
        }
    };

    let rgb = match info.color_type {
        png::ColorType::Rgb => bytes.to_vec(),
        png::ColorType::Rgba => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for px in bytes.chunks_exact(4) {
                let a = px[3];
                out.push(blend(px[0], a));
                out.push(blend(px[1], a));
                out.push(blend(px[2], a));
            }
            out
        }
        png::ColorType::Grayscale => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for &g in bytes {
                out.extend_from_slice(&[g, g, g]);
            }
            out
        }
        png::ColorType::GrayscaleAlpha => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for px in bytes.chunks_exact(2) {
                let g = blend(px[0], px[1]);
                out.extend_from_slice(&[g, g, g]);
            }
            out
        }
        other => return Err(format!("Unsupported PNG color type: {other:?}")),
    };

    Ok(DecodedImage {
        width: info.width,
        height: info.height,
        rgb,
        icc_profile,
    })
}

/// Renders page 1 of a PDF using WinRT `Windows.Data.Pdf.PdfDocument`.
///
/// If `require_single_page` is true, returns `None` if `PageCount != 1`.
/// If `target_size` is `Some((w, h))`, renders at that exact pixel size; otherwise renders at
/// up to 288 DPI (4x) capped at ~130 megapixels (matching `export_image.m`).
pub fn render_pdf_page_winrt(
    pdf_bytes: &[u8],
    target_size: Option<(u32, u32)>,
    require_single_page: bool,
) -> Option<(DecodedImage, f64)> {
    let bytes = pdf_bytes.to_vec();
    let handle = std::thread::spawn(move || -> Option<(DecodedImage, f64)> {
        fn log_err(step: &str, err: impl std::fmt::Display) {
            eprintln!("render_pdf_page_winrt failed at {step}: {err}");
        }
        unsafe {
            let _ = windows::Win32::System::WinRT::RoInitialize(
                windows::Win32::System::WinRT::RO_INIT_MULTITHREADED,
            );
        }
        let in_stream = match InMemoryRandomAccessStream::new() {
            Ok(s) => s,
            Err(e) => {
                log_err("InMemoryRandomAccessStream::new(in)", e);
                return None;
            }
        };
        let writer = match DataWriter::CreateDataWriter(&in_stream) {
            Ok(w) => w,
            Err(e) => {
                log_err("DataWriter::CreateDataWriter", e);
                return None;
            }
        };
        if let Err(e) = writer.WriteBytes(&bytes) {
            log_err("writer.WriteBytes", e);
            return None;
        }
        if let Err(e) = writer.StoreAsync().and_then(|op| op.get()) {
            log_err("writer.StoreAsync", e);
            return None;
        }
        if let Err(e) = writer.FlushAsync().and_then(|op| op.get()) {
            log_err("writer.FlushAsync", e);
            return None;
        }
        let _ = writer.DetachStream();
        if let Err(e) = in_stream.Seek(0) {
            log_err("in_stream.Seek(0)", e);
            return None;
        }

        let doc = match PdfDocument::LoadFromStreamAsync(&in_stream).and_then(|op| op.get()) {
            Ok(d) => d,
            Err(e) => {
                log_err("PdfDocument::LoadFromStreamAsync", e);
                return None;
            }
        };
        let count = match doc.PageCount() {
            Ok(c) => c,
            Err(e) => {
                log_err("doc.PageCount", e);
                return None;
            }
        };
        if count == 0 || (require_single_page && count != 1) {
            log_err("PageCount", format!("count={count}, require_single_page={require_single_page}"));
            return None;
        }
        let page = match doc.GetPage(0) {
            Ok(p) => p,
            Err(e) => {
                log_err("doc.GetPage(0)", e);
                return None;
            }
        };
        let size = match page.Size() {
            Ok(s) => s,
            Err(e) => {
                log_err("page.Size", e);
                return None;
            }
        };
        let pw = size.Width as f64;
        let ph = size.Height as f64;
        if pw <= 0.0 || ph <= 0.0 {
            log_err("page.Size", format!("non-positive {pw}x{ph}"));
            return None;
        }

        let (dest_w, dest_h, dpi) = if let Some((tw, th)) = target_size {
            (tw.max(1), th.max(1), 72.0 * (tw as f64) / pw)
        } else {
            let scale = 4.0f64.min((130_000_000.0 / (pw * ph)).sqrt());
            let w = (pw * scale).round().max(1.0) as u32;
            let h = (ph * scale).round().max(1.0) as u32;
            (w, h, 72.0 * scale)
        };

        let opts = match PdfPageRenderOptions::new() {
            Ok(o) => o,
            Err(e) => {
                log_err("PdfPageRenderOptions::new", e);
                return None;
            }
        };
        if let Err(e) = opts.SetDestinationWidth(dest_w) {
            log_err("opts.SetDestinationWidth", e);
            return None;
        }
        if let Err(e) = opts.SetDestinationHeight(dest_h) {
            log_err("opts.SetDestinationHeight", e);
            return None;
        }

        let out_stream = match InMemoryRandomAccessStream::new() {
            Ok(s) => s,
            Err(e) => {
                log_err("InMemoryRandomAccessStream::new(out)", e);
                return None;
            }
        };
        if let Err(e) = page
            .RenderWithOptionsToStreamAsync(&out_stream, &opts)
            .and_then(|op| op.get())
        {
            log_err("page.RenderWithOptionsToStreamAsync", e);
            return None;
        }
        let out_len = match out_stream.Size() {
            Ok(n) if n > 0 && n <= u32::MAX as u64 => n as u32,
            Ok(n) => {
                log_err("out_stream.Size", format!("unexpected size {n}"));
                return None;
            }
            Err(e) => {
                log_err("out_stream.Size", e);
                return None;
            }
        };
        if let Err(e) = out_stream.Seek(0) {
            log_err("out_stream.Seek(0)", e);
            return None;
        }
        let reader = match DataReader::CreateDataReader(&out_stream) {
            Ok(r) => r,
            Err(e) => {
                log_err("DataReader::CreateDataReader", e);
                return None;
            }
        };
        let mut png_bytes = Vec::with_capacity(out_len as usize);
        while png_bytes.len() < out_len as usize {
            let rem = (out_len as usize - png_bytes.len()) as u32;
            let loaded = match reader.LoadAsync(rem).and_then(|op| op.get()) {
                Ok(n) => n,
                Err(e) => {
                    log_err("reader.LoadAsync", e);
                    return None;
                }
            };
            if loaded == 0 {
                break;
            }
            let mut chunk = vec![0u8; loaded as usize];
            if let Err(e) = reader.ReadBytes(&mut chunk) {
                log_err("reader.ReadBytes", e);
                return None;
            }
            png_bytes.extend_from_slice(&chunk);
        }
        let _ = page.Close();

        if png_bytes.len() != out_len as usize {
            log_err(
                "reader.ReadBytes",
                format!("short read {} != {out_len}", png_bytes.len()),
            );
            return None;
        }

        match decode_png_on_white(&png_bytes) {
            Ok(decoded) => Some((decoded, dpi)),
            Err(e) => {
                log_err(
                    "decode_png_on_white",
                    format!("{e} (dest={dest_w}x{dest_h}, out_len={out_len})"),
                );
                None
            }
        }
    });
    handle.join().ok()?
}

/// Writes lossless exact PNG with DPI (`pHYs`) and optional ICC profile (`iCCP`).
fn write_png_exact(img: &DecodedImage, dpi: f64, dest: &Path) -> Result<(), String> {
    let file = File::create(dest).map_err(|e| {
        crate::i18n::export_write_file_failed_detail(crate::i18n::active_lang(), &e.to_string())
    })?;
    let writer = BufWriter::new(file);
    let mut enc = png::Encoder::new(writer, img.width, img.height);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    let ppm = (dpi / 0.0254).round().max(1.0) as u32;
    enc.set_pixel_dims(Some(png::PixelDimensions {
        xppu: ppm,
        yppu: ppm,
        unit: png::Unit::Meter,
    }));
    let mut png_writer = enc.write_header().map_err(|e| e.to_string())?;
    if let Some(ref icc) = img.icc_profile {
        if !icc.is_empty() {
            // Write standard PNG iCCP chunk: name + NUL + compression method (0) + zlib ICC.
            let mut z = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::default());
            let _ = z.write_all(icc);
            if let Ok(comp) = z.finish() {
                let mut chunk = Vec::with_capacity(12 + comp.len());
                chunk.extend_from_slice(b"ICC Profile\0\0");
                chunk.extend_from_slice(&comp);
                let _ = png_writer.write_chunk(png::chunk::iCCP, &chunk);
            }
        }
    }
    png_writer
        .write_image_data(&img.rgb)
        .map_err(|e| e.to_string())?;
    png_writer.finish().map_err(|e| e.to_string())?;
    Ok(())
}

/// Writes JPEG (quality 0.92) or lossless LZW TIFF with DPI and optional ICC via WIC.
fn write_wic_image(
    img: &DecodedImage,
    dpi: f64,
    dest: &Path,
    is_tiff: bool,
) -> Result<(), String> {
    let width = img.width;
    let height = img.height;
    let rgb = img.rgb.clone();
    let icc = img.icc_profile.clone();
    let dest_buf = dest.to_path_buf();

    // Run WIC on a fresh MTA worker so COM initialization never conflicts with caller thread.
    let handle = std::thread::spawn(move || -> Result<(), String> {
        let com_init = unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) }.is_ok();
        let res = (|| -> Result<(), String> {
            let factory: IWICImagingFactory =
                unsafe { CoCreateInstance(&CLSID_WICImagingFactory, None, CLSCTX_INPROC_SERVER) }
                    .map_err(|e| format!("WIC factory: {e}"))?;

            let wide: Vec<u16> = dest_buf.as_os_str().encode_wide().chain(Some(0)).collect();
            let stream = unsafe {
                SHCreateStreamOnFileEx(
                    PCWSTR(wide.as_ptr()),
                    (STGM_WRITE.0 | STGM_CREATE.0) as u32,
                    0,
                    true,
                    None,
                )
            }
            .map_err(|e| {
                crate::i18n::export_write_file_failed_detail(
                    crate::i18n::active_lang(),
                    &e.to_string(),
                )
            })?;

            let container = if is_tiff {
                GUID_ContainerFormatTiff
            } else {
                GUID_ContainerFormatJpeg
            };
            let encoder = unsafe { factory.CreateEncoder(&container, std::ptr::null()) }
                .map_err(|e| format!("WIC CreateEncoder: {e}"))?;
            unsafe {
                encoder
                    .Initialize(&stream, windows::Win32::Graphics::Imaging::WICBitmapEncoderNoCache)
            }
            .map_err(|e| format!("WIC Initialize: {e}"))?;

            let mut frame = None;
            let mut props = None;
            unsafe { encoder.CreateNewFrame(&mut frame, &mut props) }
                .map_err(|e| format!("WIC CreateNewFrame: {e}"))?;
            let frame = frame.ok_or("WIC frame missing")?;

            if let Some(ref bag) = props {
                if is_tiff {
                    let mut p = PROPBAG2::default();
                    p.pstrName = windows::core::PWSTR(w!("TiffCompressionMethod").as_ptr() as *mut _);
                    let val = VARIANT::from(WICTiffCompressionLZW.0 as u8);
                    let _ = unsafe { bag.Write(1, &p, &val) };
                } else {
                    let mut p = PROPBAG2::default();
                    p.pstrName = windows::core::PWSTR(w!("ImageQuality").as_ptr() as *mut _);
                    let val = VARIANT::from(0.92f32);
                    let _ = unsafe { bag.Write(1, &p, &val) };
                }
            }

            unsafe { frame.Initialize(props.as_ref()) }
                .map_err(|e| format!("WIC frame init: {e}"))?;
            unsafe { frame.SetSize(width, height) }.map_err(|e| format!("WIC SetSize: {e}"))?;
            let mut fmt = GUID_WICPixelFormat24bppBGR;
            unsafe { frame.SetPixelFormat(&mut fmt) }
                .map_err(|e| format!("WIC SetPixelFormat: {e}"))?;
            unsafe { frame.SetResolution(dpi, dpi) }
                .map_err(|e| format!("WIC SetResolution: {e}"))?;

            if let Some(ref icc_bytes) = icc {
                if !icc_bytes.is_empty() {
                    if let Ok(ctx) = unsafe { factory.CreateColorContext() } {
                        if unsafe { ctx.InitializeFromMemory(icc_bytes) }.is_ok() {
                            let arr = [Some(ctx)];
                            let _ = unsafe { frame.SetColorContexts(&arr) };
                        }
                    }
                }
            }

            // Convert RGB -> BGR (24bppBGR).
            let mut bgr = Vec::with_capacity(rgb.len());
            for px in rgb.chunks_exact(3) {
                bgr.push(px[2]);
                bgr.push(px[1]);
                bgr.push(px[0]);
            }
            let stride = width * 3;
            unsafe { frame.WritePixels(height, stride, &bgr) }
                .map_err(|e| format!("WIC WritePixels: {e}"))?;
            unsafe { frame.Commit() }.map_err(|e| format!("WIC frame Commit: {e}"))?;
            unsafe { encoder.Commit() }.map_err(|e| format!("WIC encoder Commit: {e}"))?;
            Ok(())
        })();
        if com_init {
            unsafe { CoUninitialize() };
        }
        res
    });

    handle
        .join()
        .map_err(|_| "Image export worker panicked".to_string())?
}

/// Writes the Shot in `pdf` to `dest` as `"png"`, `"jpeg"`, or `"tiff"`.
pub fn export_image(pdf: &Path, dest: &Path, format: &str) -> Result<(), String> {
    let lang = crate::i18n::active_lang();
    let pdf_bytes =
        std::fs::read(pdf).map_err(|_| crate::i18n::export_read_pdf_failed(lang))?;
    let (img, dpi) = extract_shot_image_from_pdf(&pdf_bytes)
        .or_else(|| render_pdf_page_winrt(&pdf_bytes, None, false))
        .ok_or_else(|| crate::i18n::export_read_pdf_failed(lang))?;

    match format {
        "png" => write_png_exact(&img, dpi, dest),
        "jpeg" => write_wic_image(&img, dpi, dest, false),
        "tiff" => write_wic_image(&img, dpi, dest, true),
        other => Err(format!("Unsupported image format: {other}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn winrt_renders_pdf_at_various_sizes() {
        let img = DecodedImage {
            width: 80,
            height: 80,
            rgb: vec![200, 100, 50].repeat(80 * 80),
            icc_profile: None,
        };
        let pdf = crate::pdf_writer::write_image_pdf(&img, 1.0).unwrap();
        for (w, h) in [(156, 156), (157, 157), (400, 300), (500, 50), (600, 1200)] {
            let res = render_pdf_page_winrt(&pdf, Some((w, h)), true);
            assert!(res.is_some(), "render_pdf_page_winrt failed for {w}x{h}");
        }
    }
}
