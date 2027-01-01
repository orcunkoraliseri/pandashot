use std::fmt;
use std::fs::File;
use std::io::BufReader;
use std::path::Path;

use png::{BitDepth, ColorType, Decoder, Transformations};

#[derive(Debug, Clone)]
pub struct DecodedImage {
    pub width: u32,
    pub height: u32,
    /// Packed 8-bit RGB row-major pixels (`width * height * 3` bytes).
    pub rgb: Vec<u8>,
    /// Raw ICC profile bytes, if present in the source image.
    pub icc_profile: Option<Vec<u8>>,
}

#[derive(Debug)]
pub enum ImageError {
    Io(std::io::Error),
    Decode(String),
    UnsupportedFormat(String),
    HasTransparency,
}

impl fmt::Display for ImageError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ImageError::Io(e) => write!(f, "Image I/O error: {e}"),
            ImageError::Decode(msg) => write!(f, "Failed to decode PNG: {msg}"),
            ImageError::UnsupportedFormat(msg) => write!(f, "Unsupported PNG format: {msg}"),
            ImageError::HasTransparency => write!(
                f,
                "Image contains transparency; only opaque images can be saved as exact PDFs."
            ),
        }
    }
}

impl std::error::Error for ImageError {}

/// Decodes a PNG file into packed 8-bit RGB pixels plus its raw ICC profile bytes.
///
/// Drops a fully opaque alpha channel; refuses any image with real transparency.
pub fn decode_png_exact(path: &Path) -> Result<DecodedImage, ImageError> {
    let file = File::open(path).map_err(ImageError::Io)?;
    decode_png_reader(BufReader::new(file))
}

/// Same as [`decode_png_exact`], for a PNG that is already in memory or in a stream.
pub fn decode_png_reader<R: std::io::BufRead + std::io::Seek>(
    source: R,
) -> Result<DecodedImage, ImageError> {
    let mut decoder = Decoder::new(source);
    decoder.set_transformations(Transformations::EXPAND);
    let mut reader = decoder
        .read_info()
        .map_err(|e| ImageError::Decode(e.to_string()))?;

    let icc_profile = reader
        .info()
        .icc_profile
        .as_deref()
        .filter(|b| !b.is_empty())
        .map(|b| b.to_vec());

    let buf_size = reader
        .output_buffer_size()
        .ok_or_else(|| ImageError::Decode("Image buffer size overflow".to_string()))?;
    let mut buf = vec![0u8; buf_size];
    let info = reader
        .next_frame(&mut buf)
        .map_err(|e| ImageError::Decode(e.to_string()))?;
    let bytes = &buf[..info.buffer_size()];

    if info.bit_depth != BitDepth::Eight {
        return Err(ImageError::UnsupportedFormat(format!(
            "Expected 8-bit depth, got {:?}",
            info.bit_depth
        )));
    }

    let pixel_count = (info.width as usize)
        .checked_mul(info.height as usize)
        .ok_or_else(|| ImageError::Decode("Dimensions overflow".to_string()))?;

    let rgb = match info.color_type {
        ColorType::Rgb => bytes.to_vec(),
        ColorType::Rgba => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for px in bytes.chunks_exact(4) {
                if px[3] != 255 {
                    return Err(ImageError::HasTransparency);
                }
                out.extend_from_slice(&px[..3]);
            }
            out
        }
        ColorType::Grayscale => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for &g in bytes {
                out.extend_from_slice(&[g, g, g]);
            }
            out
        }
        ColorType::GrayscaleAlpha => {
            let mut out = Vec::with_capacity(pixel_count * 3);
            for px in bytes.chunks_exact(2) {
                if px[1] != 255 {
                    return Err(ImageError::HasTransparency);
                }
                out.extend_from_slice(&[px[0], px[0], px[0]]);
            }
            out
        }
        other => {
            return Err(ImageError::UnsupportedFormat(format!(
                "Unexpected expanded color type: {other:?}"
            )));
        }
    };

    Ok(DecodedImage {
        width: info.width,
        height: info.height,
        rgb,
        icc_profile,
    })
}

/// Crops a whole-pixel rectangle from an 8-bit RGB image without resampling.
pub fn crop_rgb_exact(
    src: &DecodedImage,
    x: u32,
    y: u32,
    width: u32,
    height: u32,
) -> Result<DecodedImage, ImageError> {
    if width == 0 || height == 0 {
        return Err(ImageError::UnsupportedFormat("Empty crop region".to_string()));
    }
    if x.saturating_add(width) > src.width || y.saturating_add(height) > src.height {
        return Err(ImageError::UnsupportedFormat(format!(
            "Crop ({x},{y} {width}x{height}) exceeds image ({}x{})",
            src.width, src.height
        )));
    }
    let src_stride = src.width as usize * 3;
    let dst_stride = width as usize * 3;
    let mut rgb = Vec::with_capacity(dst_stride * height as usize);
    for row in y..(y + height) {
        let start = row as usize * src_stride + x as usize * 3;
        rgb.extend_from_slice(&src.rgb[start..start + dst_stride]);
    }
    Ok(DecodedImage {
        width,
        height,
        rgb,
        icc_profile: src.icc_profile.clone(),
    })
}

/// Extracts DPI from a PNG `pHYs` chunk when `unit == 1` (meters) and X/Y match.
pub fn extract_png_dpi(png_bytes: &[u8]) -> Option<f64> {
    if png_bytes.len() < 8 || &png_bytes[..8] != b"\x89PNG\r\n\x1a\n" {
        return None;
    }
    let mut pos = 8usize;
    while pos + 12 <= png_bytes.len() {
        let len = u32::from_be_bytes(png_bytes[pos..pos + 4].try_into().ok()?) as usize;
        let chunk_type = &png_bytes[pos + 4..pos + 8];
        let data_start = pos + 8;
        let data_end = data_start.checked_add(len)?;
        if data_end + 4 > png_bytes.len() {
            break;
        }
        if chunk_type == b"pHYs" && len == 9 {
            let ppu_x = u32::from_be_bytes(png_bytes[data_start..data_start + 4].try_into().ok()?);
            let ppu_y =
                u32::from_be_bytes(png_bytes[data_start + 4..data_start + 8].try_into().ok()?);
            let unit = png_bytes[data_start + 8];
            if unit == 1 && ppu_x > 0 && ppu_x == ppu_y {
                return Some(ppu_x as f64 / 39.37007874);
            }
            return None;
        }
        if chunk_type == b"IDAT" || chunk_type == b"IEND" {
            break;
        }
        pos = data_end + 4;
    }
    None
}
