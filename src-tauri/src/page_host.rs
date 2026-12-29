//! Saves whole web pages for the Chrome extension (Cmd+P).
//!
//! Chrome starts this app as a "native messaging host" and sends the page as PNG strips plus
//! its words. Everything stays on this computer. Stdout belongs to Chrome: print nothing else.

use std::fs;
use std::io::{self, Cursor, Read, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use base64::Engine;
use flate2::{write::ZlibEncoder, Compression};
use serde_json::{json, Value};

use crate::branding;
use crate::image_io::{decode_png_reader, DecodedImage};
use crate::naming::{format_timestamp_local, write_bytes_atomic_no_overwrite};
use crate::ocr::OcrWord;
use crate::pdf_writer::write_searchable_pdf;
#[cfg(target_os = "macos")]
use crate::platform::macos::{page_difference, words_in_place};
#[cfg(target_os = "windows")]
use crate::platform::windows::{page_difference, words_in_place};
use crate::ttf_glyphless::{build_glyphless_font, build_to_unicode_cmap};
use crate::settings::{default_config_dir, load_settings, unsaved_dir_path};
#[cfg(target_os = "macos")]
use crate::settings::home_dir;

/// Fixed by the "key" in `extension/manifest.json`.
pub const EXTENSION_ID: &str = "amkejpppjkfgjpabhjfagbbkedakmofo";
/// Given by the Chrome Web Store, which does not accept our own "key".
pub const STORE_EXTENSION_ID: &str = "ielfefcfefnjceipiopmmdcjhgajocmp";
/// PDF pages cannot be taller than this many points.
const MAX_PAGE_PT: f64 = 14_400.0;
/// Chrome never sends a message above 64 MiB.
const MAX_MESSAGE: usize = 64 * 1024 * 1024;
const MAX_PIXELS_HIGH: usize = 100_000;
const SAVED_PAGE_FILE: &str = "saved-page.txt";

fn origins() -> [String; 2] {
    [EXTENSION_ID, STORE_EXTENSION_ID].map(|id| format!("chrome-extension://{id}/"))
}

pub fn started_by_browser(args: &[String]) -> bool {
    let known = origins();
    args.iter().any(|a| known.contains(a))
}

/// Tells Chrome where this app is. Runs at every start, so moving the app repairs itself.
pub fn register_with_chrome() -> io::Result<()> {
    #[cfg(target_os = "macos")]
    {
        let chrome = home_dir().join("Library/Application Support/Google/Chrome");
        if !chrome.is_dir() {
            return Ok(());
        }
        write_host_manifest(&chrome.join("NativeMessagingHosts"), &std::env::current_exe()?)
    }
    #[cfg(target_os = "windows")]
    {
        register_with_chrome_windows(&default_config_dir(), &std::env::current_exe()?)
    }
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    {
        Ok(())
    }
}

#[cfg(target_os = "windows")]
fn register_with_chrome_windows(config_dir: &Path, exe: &Path) -> io::Result<()> {
    use std::ffi::OsStr;
    use std::os::windows::ffi::OsStrExt;
    use windows::core::PCWSTR;
    use windows::Win32::System::Registry::{
        RegCloseKey, RegCreateKeyExW, RegSetValueExW, HKEY, HKEY_CURRENT_USER, KEY_WRITE,
        REG_OPTION_NON_VOLATILE, REG_SZ,
    };

    write_host_manifest(config_dir, exe)?;
    let manifest_path = config_dir.join(format!("{}.json", branding::BUNDLE_ID));
    let subkey: Vec<u16> = OsStr::new(&format!(
        r"Software\Google\Chrome\NativeMessagingHosts\{}",
        branding::BUNDLE_ID
    ))
    .encode_wide()
    .chain(Some(0))
    .collect();
    let val_wide: Vec<u16> = manifest_path
        .as_os_str()
        .encode_wide()
        .chain(Some(0))
        .collect();
    let val_bytes: &[u8] =
        unsafe { std::slice::from_raw_parts(val_wide.as_ptr() as *const u8, val_wide.len() * 2) };

    let mut hkey = HKEY::default();
    let res = unsafe {
        RegCreateKeyExW(
            HKEY_CURRENT_USER,
            PCWSTR(subkey.as_ptr()),
            0,
            PCWSTR::null(),
            REG_OPTION_NON_VOLATILE,
            KEY_WRITE,
            None,
            &mut hkey,
            None,
        )
    };
    if res.is_err() {
        return Err(io::Error::other(format!("RegCreateKeyExW failed: {res:?}")));
    }
    let set_res = unsafe { RegSetValueExW(hkey, PCWSTR::null(), 0, REG_SZ, Some(val_bytes)) };
    unsafe {
        let _ = RegCloseKey(hkey);
    }
    if set_res.is_err() {
        return Err(io::Error::other(format!(
            "RegSetValueExW failed: {set_res:?}"
        )));
    }
    Ok(())
}

fn write_host_manifest(dir: &Path, exe: &Path) -> io::Result<()> {
    let body = serde_json::to_string_pretty(&json!({
        "name": branding::BUNDLE_ID,
        "description": "Saves whole web pages as PDF",
        "path": exe,
        "type": "stdio",
        "allowed_origins": origins(),
    }))?;
    let file = dir.join(format!("{}.json", branding::BUNDLE_ID));
    if fs::read_to_string(&file).is_ok_and(|old| old == body) {
        return Ok(());
    }
    fs::create_dir_all(dir)?;
    fs::write(file, body)
}

/// The page saved a moment ago, once. An old note (the app was closed then) is dropped.
pub fn take_saved_page(config_dir: &Path) -> Option<PathBuf> {
    let note = config_dir.join(SAVED_PAGE_FILE);
    let age = fs::metadata(&note).ok()?.modified().ok()?;
    let path = fs::read_to_string(&note).ok()?;
    fs::remove_file(&note).ok()?;
    let fresh = SystemTime::now().duration_since(age).unwrap_or_default() < Duration::from_secs(10);
    Some(PathBuf::from(path)).filter(|p| fresh && p.is_file())
}

#[derive(Default)]
struct PageJob {
    title: String,
    css_width: f64,
    image: Option<DecodedImage>,
    /// Small picture of the page on screen, to check the text version against.
    view: Option<DecodedImage>,
    text_pdf: Vec<u8>,
}

/// The text version is refused above this share of different-looking blocks...
/// Lines that wrap a little differently and moving pictures already give 0.10 to 0.16.
const MAX_DIFFERENCE: f64 = 0.20;
/// ...or below this share of words near their place.
const MIN_WORDS_IN_PLACE: f64 = 0.85;

fn find(data: &[u8], from: usize, what: &[u8]) -> Option<usize> {
    data.get(from..)?.windows(what.len()).position(|w| w == what).map(|i| i + from)
}

fn rfind(data: &[u8], to: usize, what: &[u8]) -> Option<usize> {
    data[..to].windows(what.len()).rposition(|w| w == what)
}

/// Start and number of the PDF object around `inside`.
fn object_around(pdf: &[u8], inside: usize) -> Option<(usize, usize)> {
    let obj = rfind(pdf, inside, b" 0 obj")?;
    let start = pdf[..obj].iter().rposition(|b| !b.is_ascii_digit())? + 1;
    Some((start, std::str::from_utf8(&pdf[start..obj]).ok()?.parse().ok()?))
}

/// Chrome's PDF of one page, changed by adding an update to its end.
///
/// Keeps the first page and shows only `[x0, y0, x1, y1]` of it. Chrome sometimes adds an empty
/// page after it; the word check notices lost text.
///
/// With `words` (points, from the top left of the crop) it also gets our invisible search text.
/// Chrome stores variable fonts as Type 3 fonts, and macOS reads those backwards, so their own
/// search text is switched off.
fn finish_chrome_pdf(pdf: &[u8], crop: [f64; 4], words: Option<&[PlacedWord]>) -> Option<Vec<u8>> {
    let media = find(pdf, 0, b"/MediaBox")?;
    let media_end = find(pdf, media, b"]")? + 1;
    let (start, number) = object_around(pdf, media)?;
    let end = find(pdf, media, b"endobj")? + b"endobj".len();
    let (_, tree) = object_around(pdf, find(pdf, 0, b"/Type /Pages")?)?;
    let trailer = rfind(pdf, pdf.len(), b"trailer")?;
    let xref = rfind(pdf, pdf.len(), b"startxref")?;
    let text = |from: usize, to: usize| std::str::from_utf8(&pdf[from..to]).ok();
    let dict = text(trailer + b"trailer".len(), xref)?.trim().strip_suffix(">>")?.to_string();
    let previous: usize =
        text(xref + b"startxref".len(), pdf.len())?.split_whitespace().next()?.parse().ok()?;
    let size_at = dict.find("/Size ")? + "/Size ".len();
    let size_len = dict[size_at..].find(|c: char| !c.is_ascii_digit()).unwrap_or(dict[size_at..].len());
    let first_new: usize = dict[size_at..size_at + size_len].parse().ok()?;

    let [x0, y0, x1, y1] = crop;
    let mut page = pdf[start..media].to_vec();
    page.extend_from_slice(format!("/MediaBox [{x0:.3} {y0:.3} {x1:.3} {y1:.3}]").as_bytes());
    page.extend_from_slice(&pdf[media_end..end]);
    let mut out = pdf.to_vec();
    let mut objects: Vec<(usize, Vec<u8>)> = Vec::new();
    let mut size = first_new;

    if let Some(words) = words {
        let blank = ALL_SPACES.replace("BLANKS", &"<0020>".repeat(256));
        let mut at = 0;
        while let Some(font) = find(pdf, at, b"/Subtype /Type3") {
            let (from, _) = object_around(pdf, font)?;
            let to = find(pdf, font, b"endobj")?;
            if let Some(map) = find(&pdf[..to], from, b"/ToUnicode ") {
                let id = text(map + b"/ToUnicode ".len(), to)?.split_whitespace().next()?;
                let id: usize = id.parse().ok()?;
                objects.push((id, pdf_stream(id, blank.as_bytes())));
            }
            at = to;
        }
        let layer = SearchLayer::new(words, x0, y1, first_new);
        size += layer.objects.len();
        // Page: << ... /Font <<...>> ... /Contents N 0 R ... >>
        let fonts = find(&page, 0, b"/Font <<")? + b"/Font <<".len();
        let entry = format!("/PandaText {} 0 R ", layer.font);
        page.splice(fonts..fonts, entry.into_bytes());
        let contents = find(&page, 0, b"/Contents ")? + b"/Contents ".len();
        let len = page[contents..].iter().position(|b| *b == b'R')? + 1;
        let old = String::from_utf8(page[contents..contents + len].to_vec()).ok()?;
        let new = format!("[{} 0 R {old} {} 0 R]", layer.before, layer.after);
        page.splice(contents..contents + len, new.into_bytes());
        objects.extend(layer.objects);
    }
    objects.push((number, page));
    let tree_dict = format!("{tree} 0 obj\n<</Type /Pages /Count 1 /Kids [{number} 0 R]>>\nendobj");
    objects.push((tree, tree_dict.into_bytes()));

    let mut table = String::from("xref\n");
    for (id, body) in objects {
        out.push(b'\n');
        table.push_str(&format!("{id} 1\n{:010} 00000 n \n", out.len()));
        out.extend_from_slice(&body);
    }
    out.push(b'\n');
    let xref_at = out.len();
    let dict = format!("{}{size}{}", &dict[..size_at], &dict[size_at + size_len..]);
    let tail = format!("{table}trailer\n{dict}\n/Prev {previous}>>\nstartxref\n{xref_at}\n%%EOF\n");
    out.extend_from_slice(tail.as_bytes());
    Some(out)
}

/// Search text for a font whose own text is switched off: every letter is a space.
const ALL_SPACES: &str = "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n\
/CMapName /Blank def\n/CMapType 2 def\n1 begincodespacerange\n<00> <FF>\nendcodespacerange\n\
1 beginbfrange\n<00> <FF> [BLANKS]\nendbfrange\nendcmap\nend\nend\n";

fn pdf_stream(id: usize, data: &[u8]) -> Vec<u8> {
    let mut z = ZlibEncoder::new(Vec::new(), Compression::default());
    let _ = z.write_all(data);
    let z = z.finish().unwrap_or_default();
    let head = format!(
        "{id} 0 obj\n<</Filter /FlateDecode /Length1 {} /Length {}>> stream\n",
        data.len(),
        z.len()
    );
    [head.as_bytes(), &z, b"\nendstream\nendobj"].concat()
}

/// `(text, x, y, width, height)`
type PlacedWord = (String, f64, f64, f64, f64);

/// The invisible text, as PDF objects numbered from `first`.
struct SearchLayer {
    objects: Vec<(usize, Vec<u8>)>,
    font: usize,
    before: usize,
    after: usize,
}

impl SearchLayer {
    fn new(words: &[PlacedWord], left: f64, top: f64, first: usize) -> Self {
        let font = build_glyphless_font(words.iter().flat_map(|w| w.0.chars()));
        let mut content = String::from("Q\n");
        for (text, x, y, w, h) in words {
            let gids: Vec<u16> =
                text.chars().filter_map(|c| font.char_to_gid.get(&c).copied()).collect();
            if gids.is_empty() {
                continue;
            }
            let hex: String = gids.iter().map(|g| format!("{g:04X}")).collect();
            content.push_str(&format!(
                "BT 3 Tr /PandaText 1 Tf {:.4} 0 0 {h:.4} {:.4} {:.4} Tm <{hex}> Tj ET\n",
                w / gids.len() as f64,
                left + x,
                top - y - h,
            ));
        }
        let [ttf, desc, cid, unicode, main, before, after] = std::array::from_fn(|i| first + i);
        let object = |id: usize, body: String| (id, format!("{id} 0 obj\n{body}\nendobj").into_bytes());
        let stream = |id: usize, data: &[u8]| (id, pdf_stream(id, data));
        let objects = vec![
            stream(ttf, &font.ttf_bytes),
            object(desc, format!(
                "<</Type /FontDescriptor /FontName /PandaShotInvisible /Flags 4 \
                 /FontBBox [0 0 1000 1000] /ItalicAngle 0 /Ascent 1000 /Descent 0 \
                 /CapHeight 1000 /StemV 80 /FontFile2 {ttf} 0 R>>")),
            object(cid, format!(
                "<</Type /Font /Subtype /CIDFontType2 /BaseFont /PandaShotInvisible \
                 /CIDSystemInfo <</Registry (Adobe) /Ordering (Identity) /Supplement 0>> \
                 /FontDescriptor {desc} 0 R /DW 1000 /CIDToGIDMap /Identity>>")),
            stream(unicode, &build_to_unicode_cmap(&font.gid_to_char)),
            object(main, format!(
                "<</Type /Font /Subtype /Type0 /BaseFont /PandaShotInvisible /Encoding /Identity-H \
                 /DescendantFonts [{cid} 0 R] /ToUnicode {unicode} 0 R>>")),
            stream(before, b"q\n"),
            stream(after, content.as_bytes()),
        ];
        SearchLayer { objects, font: main, before, after }
    }
}

fn add_picture(to: &mut Option<DecodedImage>, png: &[u8]) -> Result<(), String> {
    let strip = decode_png_reader(Cursor::new(png)).map_err(|e| format!("{e:?}"))?;
    let Some(img) = to else {
        *to = Some(strip);
        return Ok(());
    };
    if img.width != strip.width {
        return Err("The page changed its width while it was saved.".to_string());
    }
    if (img.height + strip.height) as usize > MAX_PIXELS_HIGH {
        return Err("The page is too long.".to_string());
    }
    img.rgb.extend_from_slice(&strip.rgb);
    img.height += strip.height;
    Ok(())
}

impl PageJob {
    /// The page as Chrome wrote it, with real text, if it looks the same as on screen.
    /// `crop` is in points; the error says why it cannot be used.
    fn checked_text_pdf(&mut self, msg: &Value, config_dir: &Path) -> Result<Vec<u8>, String> {
        let pdf = std::mem::take(&mut self.text_pdf);
        let view = self.view.as_ref().ok_or("no picture to compare with")?;
        let crop: [f64; 4] =
            serde_json::from_value(msg["crop"].clone()).map_err(|e| e.to_string())?;
        let sheet = pdf;
        let layout = "unknown PDF layout";
        let mut pdf = finish_chrome_pdf(&sheet, crop, None).ok_or(layout)?;
        // Backwards text still shows that the word is in the right place.
        let mut words = words_in_place(&pdf, &msg["words"], true);
        if words_in_place(&pdf, &msg["words"], false) < MIN_WORDS_IN_PLACE {
            let all: Vec<PlacedWord> =
                serde_json::from_value(msg["text"].clone()).map_err(|e| e.to_string())?;
            pdf = finish_chrome_pdf(&sheet, crop, Some(&all)).ok_or(layout)?;
            let rescored = words_in_place(&pdf, &msg["words"], false);
            if rescored < MIN_WORDS_IN_PLACE {
                return Err("the text is not searchable".to_string());
            }
            words = rescored;
        }
        let different = page_difference(&pdf, view).unwrap_or(1.0);
        let result = format!("different {different:.3}, words in place {words:.3}");
        if different > MAX_DIFFERENCE || words < MIN_WORDS_IN_PLACE {
            // Only when someone made this folder to find out why a page is refused.
            let debug = config_dir.join("debug-pages");
            if debug.is_dir() {
                let _ = fs::write(debug.join("refused.pdf"), &pdf);
                let _ = fs::write(debug.join("refused.txt"), &result);
            }
            return Err(result);
        }
        eprintln!("text version: {result}");
        Ok(pdf)
    }

    fn to_pdf(&self, words: &Value) -> Result<Vec<u8>, String> {
        let img = self.image.as_ref().ok_or("No picture of the page arrived.")?;
        if self.css_width <= 0.0 {
            return Err("The page width is missing.".to_string());
        }
        let px = img.width as f64 / self.css_width;
        let scale = px.max(img.height as f64 / MAX_PAGE_PT);
        write_searchable_pdf(img, scale, &page_words(words, px))
    }
}

/// Words arrive as `[text, x, y, width, height, line]` in page units.
fn page_words(words: &Value, px: f64) -> Vec<OcrWord> {
    let rows = words.as_array().map(Vec::as_slice).unwrap_or_default();
    rows.iter()
        .filter_map(|row| {
            let n = |i: usize| row.get(i).and_then(Value::as_f64);
            let at = |v: f64| (v.max(0.0) * px).round() as u32;
            Some(OcrWord {
                text: row.get(0)?.as_str()?.to_string(),
                left_px: at(n(1)?),
                top_px: at(n(2)?),
                width_px: at(n(3)?),
                height_px: at(n(4)?),
                confidence: 100.0,
                block_num: 1,
                par_num: 1,
                line_num: n(5)? as u32,
            })
        })
        .collect()
}

fn save_page(config_dir: &Path, title: &str, pdf: &[u8]) -> Result<PathBuf, String> {
    let (settings, _) = load_settings(config_dir);
    let stamp = format_timestamp_local();
    let write = |dir: &Path| write_bytes_atomic_no_overwrite(dir, title, "Web page", &stamp, pdf);
    let path = write(Path::new(&settings.output_folder))
        .or_else(|_| write(&unsaved_dir_path(config_dir)))
        .map_err(|e| format!("The PDF could not be saved: {e}"))?;
    // The running app looks for this note and shows the preview.
    let _ = fs::write(config_dir.join(SAVED_PAGE_FILE), path.display().to_string());
    Ok(path)
}

fn answer(job: &mut PageJob, msg: &Value, config_dir: &Path) -> Result<Value, String> {
    let bytes = || {
        base64::engine::general_purpose::STANDARD
            .decode(msg["data"].as_str().unwrap_or_default())
            .map_err(|e| e.to_string())
    };
    match msg["type"].as_str() {
        Some("hello") => Ok(json!({"ok": true})),
        Some("start") => {
            *job = PageJob {
                title: msg["title"].as_str().unwrap_or_default().to_string(),
                css_width: msg["width"].as_f64().unwrap_or_default(),
                ..Default::default()
            };
            Ok(json!({"ok": true}))
        }
        Some("view") => add_picture(&mut job.view, &bytes()?).map(|()| json!({"ok": true})),
        Some("strip") => add_picture(&mut job.image, &bytes()?).map(|()| json!({"ok": true})),
        Some("text-part") => {
            job.text_pdf.extend(bytes()?);
            Ok(json!({"ok": true}))
        }
        Some("text-pdf") => match job.checked_text_pdf(msg, config_dir) {
            Ok(pdf) => Ok(json!({"path": save_page(config_dir, &job.title, &pdf)?})),
            Err(refused) => Ok(json!({"refused": refused})),
        },
        Some("finish") => {
            let pdf = job.to_pdf(&msg["words"])?;
            let path = save_page(config_dir, &job.title, &pdf)?;
            Ok(json!({"path": path}))
        }
        _ => Err("Unknown message.".to_string()),
    }
}

fn read_message(input: &mut impl Read) -> io::Result<Option<Value>> {
    let mut len = [0u8; 4];
    match input.read_exact(&mut len) {
        Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(None),
        other => other?,
    }
    let len = u32::from_ne_bytes(len) as usize;
    if len > MAX_MESSAGE {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "message too large"));
    }
    let mut body = vec![0u8; len];
    input.read_exact(&mut body)?;
    Ok(Some(serde_json::from_slice(&body)?))
}

fn serve(input: &mut impl Read, output: &mut impl Write, config_dir: &Path) -> io::Result<()> {
    let mut job = PageJob::default();
    while let Some(msg) = read_message(input)? {
        let reply = answer(&mut job, &msg, config_dir).unwrap_or_else(|e| json!({"error": e}));
        let body = serde_json::to_vec(&reply)?;
        output.write_all(&(body.len() as u32).to_ne_bytes())?;
        output.write_all(&body)?;
        output.flush()?;
    }
    Ok(())
}

pub fn run_page_host() -> i32 {
    // Only for the checks: Chrome passes its own environment on to this program.
    let config_dir = std::env::var_os("PANDASHOT_PAGE_CONFIG_DIR")
        .map_or_else(default_config_dir, PathBuf::from);
    match serve(&mut io::stdin().lock(), &mut io::stdout().lock(), &config_dir) {
        Ok(()) => 0,
        Err(err) => {
            eprintln!("ERROR: {err}");
            1
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn png(width: u32, height: u32) -> String {
        let mut out = Vec::new();
        let mut enc = png::Encoder::new(&mut out, width, height);
        enc.set_color(png::ColorType::Rgb);
        enc.set_depth(png::BitDepth::Eight);
        let mut w = enc.write_header().unwrap();
        w.write_image_data(&vec![200u8; (width * height * 3) as usize]).unwrap();
        w.finish().unwrap();
        base64::engine::general_purpose::STANDARD.encode(out)
    }

    #[test]
    fn only_our_extension_starts_the_page_host() {
        for known in origins() {
            assert!(started_by_browser(&[known]));
        }
        assert!(!started_by_browser(&["chrome-extension://other/".to_string()]));
        assert!(!started_by_browser(&[]));
    }

    #[test]
    fn strips_become_one_saved_pdf_and_one_note() {
        let dir = std::env::temp_dir().join(format!("pandashot-page-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let out = dir.join("out");
        fs::write(dir.join("settings.json"), json!({"output_folder": out}).to_string()).unwrap();
        let mut input = Vec::new();
        for msg in [
            json!({"type": "start", "title": "Çay / Tea", "width": 20}),
            json!({"type": "strip", "data": png(40, 30)}),
            json!({"type": "strip", "data": png(40, 10)}),
            json!({"type": "finish", "words": [["şeker", 1, 2, 8, 4, 1]]}),
            json!({"type": "strip", "data": png(41, 10)}),
        ] {
            let body = msg.to_string();
            input.extend_from_slice(&(body.len() as u32).to_ne_bytes());
            input.extend_from_slice(body.as_bytes());
        }
        let mut output = Vec::new();
        serve(&mut Cursor::new(input), &mut output, &dir).unwrap();
        let text = String::from_utf8_lossy(&output).to_string();
        assert!(text.contains("path"), "{text}");
        assert!(text.contains("changed its width"), "{text}");
        let saved = take_saved_page(&dir).expect("a fresh note");
        assert!(saved.starts_with(&out));
        let pdf = fs::read(&saved).unwrap();
        assert!(String::from_utf8_lossy(&pdf).contains("[0 0 20 20]"));
        assert!(take_saved_page(&dir).is_none());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn the_text_version_must_match_the_screen() {
        // Chrome writes the same kind of file: one page object with a plain MediaBox.
        let white = DecodedImage { width: 80, height: 80, rgb: vec![255; 80 * 80 * 3], icc_profile: None };
        let pdf = crate::pdf_writer::write_image_pdf(&white, 1.0).unwrap();
        let cropped = finish_chrome_pdf(&pdf, [10.0, 20.0, 50.0, 60.0], None).expect("a cropped page");
        assert!(cropped.len() > pdf.len());
        assert_eq!(page_difference(&cropped, &white), Some(0.0));
        let dark = DecodedImage { rgb: vec![0; 80 * 80 * 3], ..white };
        assert_eq!(page_difference(&cropped, &dark), Some(1.0));
        assert_eq!(page_difference(b"not a pdf", &dark), None);
        assert_eq!(words_in_place(&cropped, &json!([["missing", 1, 1, 9, 9]]), true), 0.0);
    }

    #[test]
    fn checked_text_pdf_accepts_rescued_search_layer_score() {
        let white = DecodedImage { width: 200, height: 100, rgb: vec![255; 200 * 100 * 3], icc_profile: None };
        // Build a 1-page PDF with an inline /Font <<>> dictionary and no text initially,
        // matching the layout finish_chrome_pdf expects when adding SearchLayer.
        let base_pdf = crate::pdf_writer::write_image_pdf(&white, 1.0).unwrap();
        let needle = b"/Resources <<";
        let pos = find(&base_pdf, 0, needle).unwrap() + needle.len();
        let mut with_font_dict = Vec::new();
        with_font_dict.extend_from_slice(&base_pdf[..pos]);
        with_font_dict.extend_from_slice(b" /Font << >>");
        with_font_dict.extend_from_slice(&base_pdf[pos..]);
        // Fix startxref offset after inserting 12 bytes.
        let s = String::from_utf8_lossy(&with_font_dict).into_owned();
        let sx = s.rfind("startxref\n").unwrap();
        let old_xref: usize = s[sx + 10..].split_whitespace().next().unwrap().parse().unwrap();
        let fixed_pdf = format!(
            "{}startxref\n{}\n%%EOF\n",
            &s[..sx],
            old_xref + 12
        )
        .into_bytes();

        let mut job = PageJob {
            title: "Rescued".to_string(),
            css_width: 200.0,
            image: None,
            view: Some(white),
            text_pdf: fixed_pdf,
        };
        let msg = json!({
            "type": "text-pdf",
            "crop": [0.0, 0.0, 200.0, 100.0],
            "words": [["Paragraph", 20.0, 20.0, 60.0, 12.0], ["Rescued", 90.0, 20.0, 50.0, 12.0]],
            "text": [["Paragraph", 20.0, 20.0, 60.0, 12.0], ["Rescued", 90.0, 20.0, 50.0, 12.0]]
        });
        let cfg = std::env::temp_dir().join(format!("pandashot-rescue-{}", std::process::id()));
        let res = job.checked_text_pdf(&msg, &cfg);
        assert!(res.is_ok(), "checked_text_pdf refused rescued PDF: {res:?}");
    }
}
