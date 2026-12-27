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
