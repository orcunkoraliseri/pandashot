use std::fs::{self, OpenOptions};
use std::io::{self, ErrorKind, Write};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use unicode_normalization::UnicodeNormalization;

pub const MAX_TITLE_CHARS: usize = 120;
pub const MAX_TITLE_BYTES: usize = 200;

/// Sanitizes a Shot title according to PandaShot naming defaults.
///
/// Applies Unicode NFC normalization, replaces `/`, `:`, NUL, and control
/// characters with `-`, strips leading dots and outer whitespace, and truncates
/// to at most 120 characters and 200 UTF-8 bytes without splitting a character.
/// Falls back to `fallback` if nothing remains.
pub fn sanitize_title(raw: &str, fallback: &str) -> String {
    let normalized: String = raw.nfc().collect();
    let replaced: String = normalized
        .chars()
        .map(|ch| {
            if ch == '/' || ch == ':' || ch == '\0' || ch.is_control() {
                '-'
            } else {
                ch
            }
        })
        .collect();

    let mut cleaned = replaced.as_str();
    loop {
        let trimmed = cleaned.trim().trim_start_matches('.');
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

    let final_trimmed = out.trim().trim_start_matches('.').to_string();
    if final_trimmed.is_empty() {
        let fb = fallback.trim();
        if fb.is_empty() {
            "Shot".to_string()
        } else {
            fb.to_string()
        }
    } else {
        final_trimmed
    }
}

/// Formats the current local wall-clock time as `YYYY-MM-DD HH.MM`.
pub fn format_timestamp_local() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs() as libc::time_t;
    let mut tm: libc::tm = unsafe { std::mem::zeroed() };
    unsafe {
        libc::localtime_r(&secs, &mut tm);
    }
    format!(
        "{:04}-{:02}-{:02} {:02}.{:02}",
        tm.tm_year + 1900,
        tm.tm_mon + 1,
        tm.tm_mday,
        tm.tm_hour,
        tm.tm_min
    )
}

/// Builds a candidate filename stem+extension, adding ` N` suffix when `suffix >= 2`.
pub fn build_pdf_filename(sanitized_title: &str, timestamp: &str, suffix: u32) -> String {
    if suffix <= 1 {
        format!("{sanitized_title} {timestamp}.pdf")
    } else {
        format!("{sanitized_title} {timestamp} {suffix}.pdf")
    }
}

/// Writes `bytes` to a unique PDF file inside `dir`, atomically and without overwriting.
///
/// Uses a temporary file + `sync_all` + POSIX `hard_link` (which fails with
/// `AlreadyExists` instead of overwriting) so the destination file appears only
/// once complete.
pub fn write_bytes_atomic_no_overwrite(
    dir: &Path,
    title: &str,
    fallback: &str,
    timestamp: &str,
    bytes: &[u8],
) -> io::Result<PathBuf> {
    fs::create_dir_all(dir)?;
    let safe_title = sanitize_title(title, fallback);
    let stamp_ns = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let pid = std::process::id();
    let tmp_path = dir.join(format!(".pandashot-tmp-{pid}-{stamp_ns}.part"));

    let write_res = (|| -> io::Result<()> {
        let mut file = OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&tmp_path)?;
        file.write_all(bytes)?;
        file.sync_all()?;
        Ok(())
    })();
    if let Err(err) = write_res {
        let _ = fs::remove_file(&tmp_path);
        return Err(err);
    }

    let mut suffix = 1u32;
    loop {
        let name = build_pdf_filename(&safe_title, timestamp, suffix);
        let candidate = dir.join(name);
        match move_new(&tmp_path, &candidate) {
            Ok(()) => return Ok(candidate),
            Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                suffix = suffix.saturating_add(1);
                if suffix > 10_000 {
                    let _ = fs::remove_file(&tmp_path);
                    return Err(io::Error::new(
                        ErrorKind::AlreadyExists,
                        "Too many colliding filenames",
                    ));
                }
            }
            Err(err) => {
                let _ = fs::remove_file(&tmp_path);
                return Err(err);
            }
        }
    }
}

/// Moves `src` to `dest` in the same folder tree, failing with `AlreadyExists` instead of
/// overwriting. Disks without hard links (exFAT USB sticks, some network disks) get an
/// empty placeholder first, which reserves the name just as safely.
fn move_new(src: &Path, dest: &Path) -> io::Result<()> {
    match fs::hard_link(src, dest) {
        Ok(()) => fs::remove_file(src),
        Err(err)
            if matches!(
                err.raw_os_error(),
                Some(libc::ENOTSUP) | Some(libc::EOPNOTSUPP) | Some(libc::EPERM) | Some(libc::ENOSYS)
            ) =>
        {
            OpenOptions::new().write(true).create_new(true).open(dest)?;
            fs::rename(src, dest).inspect_err(|_| {
                let _ = fs::remove_file(dest);
            })
        }
        Err(err) => Err(err),
    }
}

/// True if both paths are one file, as with `foo.pdf` and `Foo.pdf` on a Mac disk.
fn same_single_file(a: &Path, b: &Path) -> bool {
    use std::os::unix::fs::MetadataExt;
    match (fs::symlink_metadata(a), fs::symlink_metadata(b)) {
        (Ok(x), Ok(y)) => x.dev() == y.dev() && x.ino() == y.ino() && x.nlink() == 1,
        _ => false,
    }
}

/// Renames an existing PDF file safely within its directory without overwriting.
///
/// Strips an optional trailing `.pdf`, applies `sanitize_title`, keeps `.pdf`,
/// and adds ` 2`, ` 3`, ... on collision.
pub fn rename_pdf_safe(current_path: &Path, new_name_input: &str) -> io::Result<PathBuf> {
    let dir = current_path.parent().ok_or_else(|| {
        io::Error::new(ErrorKind::InvalidInput, "PDF path has no parent directory")
    })?;
    let trimmed_input = new_name_input.trim();
    let stem_input = trimmed_input
        .strip_suffix(".pdf")
        .or_else(|| trimmed_input.strip_suffix(".PDF"))
        .unwrap_or(trimmed_input);
    let safe_stem = sanitize_title(stem_input, "Shot");

    let mut suffix = 1u32;
    loop {
        let filename = if suffix <= 1 {
            format!("{safe_stem}.pdf")
        } else {
            format!("{safe_stem} {suffix}.pdf")
        };
        let target = dir.join(filename);
        if target == current_path {
            return Ok(target);
        }
        match move_new(current_path, &target) {
            Ok(()) => return Ok(target),
            Err(err)
                if err.kind() == ErrorKind::AlreadyExists
                    && same_single_file(current_path, &target) =>
            {
                fs::rename(current_path, &target)?;
                return Ok(target);
            }
            Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                suffix = suffix.saturating_add(1);
                if suffix > 10_000 {
                    return Err(io::Error::new(
                        ErrorKind::AlreadyExists,
                        "Too many colliding filenames",
                    ));
                }
            }
            Err(err) => return Err(err),
        }
    }
}

/// Moves `src` into `dest_dir` safely without overwriting any existing file.
pub fn move_file_no_overwrite(src: &Path, dest_dir: &Path) -> io::Result<PathBuf> {
    fs::create_dir_all(dest_dir)?;
    let raw_name = src
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("Shot.pdf");
    let stem = raw_name
        .strip_suffix(".pdf")
        .or_else(|| raw_name.strip_suffix(".PDF"))
        .unwrap_or(raw_name);
    let safe_stem = sanitize_title(stem, "Shot");

    let mut suffix = 1u32;
    loop {
        let filename = if suffix <= 1 {
            format!("{safe_stem}.pdf")
        } else {
            format!("{safe_stem} {suffix}.pdf")
        };
        let candidate = dest_dir.join(filename);
        match move_new(src, &candidate) {
            Ok(()) => return Ok(candidate),
            Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                suffix = suffix.saturating_add(1);
                if suffix > 10_000 {
                    return Err(io::Error::new(
                        ErrorKind::AlreadyExists,
                        "Too many colliding filenames",
                    ));
                }
            }
            Err(err) if err.raw_os_error() == Some(libc::EXDEV) => {
                let data = fs::read(src)?;
                let written = write_raw_name_no_overwrite(dest_dir, &safe_stem, &data)?;
                fs::remove_file(src)?;
                return Ok(written);
            }
            Err(err) => return Err(err),
        }
    }
}

/// Moves `src` to exactly `dest`, the path the user picked in the save dialog.
///
/// Replaces an existing `dest`, because the dialog has already asked about that.
/// On any error `src` is left in place.
pub fn move_file_to_chosen_path(src: &Path, dest: &Path) -> io::Result<()> {
    match fs::rename(src, dest) {
        Err(err) if err.raw_os_error() == Some(libc::EXDEV) => {
            copy_then_remove(src, dest)
        }
        other => other,
    }
}

/// Replaces the PDF at `path` with `bytes` in one step, only while it still holds
/// exactly `expected`. Returns `false`, changing nothing, if it is gone or was edited.
pub fn replace_pdf_if_unchanged(path: &Path, expected: &[u8], bytes: &[u8]) -> io::Result<bool> {
    let Some(dir) = path.parent() else {
        return Ok(false);
    };
    if !path.is_file() {
        return Ok(false);
    }
    let stamp_ns = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp = dir.join(format!(".pandashot-text-{}-{stamp_ns}.part", std::process::id()));
    let result = (|| {
        let mut out = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
        out.write_all(bytes)?;
        out.sync_all()?;
        match fs::read(path) {
            Ok(now) if now == expected => swap_into_place(&tmp, path),
            Ok(_) => Ok(false),
            Err(err) if err.kind() == ErrorKind::NotFound => Ok(false),
            Err(err) => Err(err),
        }
    })();
    // After a swap `tmp` is the earlier version; after a plain rename it is gone.
    let _ = fs::remove_file(&tmp);
    result
}

/// Puts `tmp` at `path`. On macOS this is a swap, which fails instead of bringing
/// back a file that was deleted a moment ago.
fn swap_into_place(tmp: &Path, path: &Path) -> io::Result<bool> {
    #[cfg(target_os = "macos")]
    {
        use std::os::unix::ffi::OsStrExt;
        let c = |p: &Path| std::ffi::CString::new(p.as_os_str().as_bytes());
        let (from, to) = (c(tmp)?, c(path)?);
        if unsafe { libc::renamex_np(from.as_ptr(), to.as_ptr(), libc::RENAME_SWAP) } == 0 {
            return Ok(true);
        }
        let err = io::Error::last_os_error();
        match err.raw_os_error() {
            Some(libc::ENOENT) => return Ok(false),
            // Some external disks cannot swap: use a plain rename.
            Some(libc::ENOTSUP) | Some(libc::EINVAL) => {}
            _ => return Err(err),
        }
    }
    fs::rename(tmp, path).map(|_| true)
}

/// Cross-volume move: the full copy lands beside `dest` before it replaces it.
fn copy_then_remove(src: &Path, dest: &Path) -> io::Result<()> {
    let dir = dest
        .parent()
        .ok_or_else(|| io::Error::new(ErrorKind::InvalidInput, "No destination folder"))?;
    let stamp_ns = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp = dir.join(format!(".pandashot-move-{}-{stamp_ns}.part", std::process::id()));
    let copied = (|| {
        let mut out = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
        out.write_all(&fs::read(src)?)?;
        out.sync_all()?;
        fs::rename(&tmp, dest)
    })();
    if copied.is_err() {
        let _ = fs::remove_file(&tmp);
        return copied;
    }
    fs::remove_file(src)
}

fn write_raw_name_no_overwrite(dir: &Path, safe_stem: &str, bytes: &[u8]) -> io::Result<PathBuf> {
    let stamp_ns = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let tmp_path = dir.join(format!(".pandashot-move-{}-{stamp_ns}.part", std::process::id()));
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp_path)?;
    f.write_all(bytes)?;
    f.sync_all()?;
    let mut suffix = 1u32;
    loop {
        let name = if suffix <= 1 {
            format!("{safe_stem}.pdf")
        } else {
            format!("{safe_stem} {suffix}.pdf")
        };
        let candidate = dir.join(name);
        match move_new(&tmp_path, &candidate) {
            Ok(()) => return Ok(candidate),
            Err(err) if err.kind() == ErrorKind::AlreadyExists => {
                suffix = suffix.saturating_add(1);
            }
            Err(err) => {
                let _ = fs::remove_file(&tmp_path);
                return Err(err);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Set PANDASHOT_TEST_DIR to a folder on another disk (such as exFAT) to test it there.
    #[test]
    fn saves_moves_and_renames_without_overwriting() {
        let base = std::env::var_os("PANDASHOT_TEST_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(std::env::temp_dir);
        let dir = base.join(format!("pandashot-disk-{}", std::process::id()));
        let local = std::env::temp_dir().join(format!("pandashot-local-{}", std::process::id()));
        fs::create_dir_all(&local).unwrap();
        let save = |b: &[u8]| write_bytes_atomic_no_overwrite(&dir, "T", "S", "1", b).unwrap();
        let (a, b) = (save(b"a"), save(b"b"));
        assert!(a.ends_with("T 1.pdf") && b.ends_with("T 1 2.pdf"));
        let src = local.join("T 1.pdf");
        fs::write(&src, b"c").unwrap();
        let c = move_file_no_overwrite(&src, &dir).unwrap();
        assert!(c.ends_with("T 1 3.pdf") && !src.exists());
        let d = rename_pdf_safe(&c, "T 1").unwrap();
        assert!(d.ends_with("T 1 3.pdf"));
        // Changing only the case keeps one file and adds no number.
        let e = rename_pdf_safe(&a, "t 1").unwrap();
        assert!(e.ends_with("t 1.pdf"));
        assert!(replace_pdf_if_unchanged(&e, b"a", b"text").unwrap());
        let mut names: Vec<_> = fs::read_dir(&dir)
            .unwrap()
            .map(|f| f.unwrap().file_name().into_string().unwrap())
            .filter(|n| !n.starts_with("._"))
            .collect();
        names.sort();
        assert_eq!(names, ["T 1 2.pdf", "T 1 3.pdf", "t 1.pdf"]);
        let read = |p: &Path| fs::read(p).unwrap();
        assert_eq!((read(&e), read(&b), read(&d)), (b"text".to_vec(), b"b".to_vec(), b"c".to_vec()));
        fs::remove_dir_all(&dir).unwrap();
        fs::remove_dir_all(&local).unwrap();
    }

    #[test]
    fn move_to_chosen_path_moves_replaces_and_keeps_source_on_error() {
        let dir = std::env::temp_dir().join(format!("pandashot-saveas-{}", std::process::id()));
        fs::create_dir_all(dir.join("b")).unwrap();
        for mv in [move_file_to_chosen_path, copy_then_remove] {
            let (src, dest) = (dir.join("a.pdf"), dir.join("b/c.pdf"));
            fs::write(&src, b"new").unwrap();
            fs::write(&dest, b"old").unwrap();
            assert!(mv(&src, &dir.join("missing/c.pdf")).is_err());
            assert_eq!(fs::read(&src).unwrap(), b"new");
            mv(&src, &dest).unwrap();
            assert!(!src.exists());
            assert_eq!(fs::read(&dest).unwrap(), b"new");
            assert_eq!(fs::read_dir(dir.join("b")).unwrap().count(), 1);
        }
        // Choosing the same place and name must keep the file.
        let same = dir.join("b/c.pdf");
        move_file_to_chosen_path(&same, &same).unwrap();
        assert_eq!(fs::read(&same).unwrap(), b"new");
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn sanitize_table_cases() {
        assert_eq!(sanitize_title("a/b:c", "Screen"), "a-b-c");
        assert_eq!(sanitize_title(".secret", "Screen"), "secret");
        assert_eq!(sanitize_title("   ", "Screen"), "Screen");
        assert_eq!(sanitize_title("...   ", "Area"), "Area");
        let nfd: String = "İstanbul çağrı".nfd().collect();
        let nfc: String = "İstanbul çağrı".nfc().collect();
        assert_eq!(sanitize_title(&nfd, "Screen"), nfc);
        let long_ascii = "a".repeat(300);
        assert_eq!(sanitize_title(&long_ascii, "Screen").chars().count(), 120);
        let emoji = "😀".repeat(300);
        let cut = sanitize_title(&emoji, "Screen");
        assert_eq!(cut.len(), 200);
        assert_eq!(cut.chars().count(), 50);
        let with_ctrl = "Hello\0World\nTab\tEnd";
        assert_eq!(sanitize_title(with_ctrl, "Screen"), "Hello-World-Tab-End");
    }

    #[test]
    fn atomic_write_never_overwrites() {
        let tmp = std::env::temp_dir().join(format!(
            "pandashot_naming_test_{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let p1 = write_bytes_atomic_no_overwrite(&tmp, "Dup", "Image", "2026-12-26 19.49", b"one")
            .unwrap();
        let p2 = write_bytes_atomic_no_overwrite(&tmp, "Dup", "Image", "2026-12-26 19.49", b"two")
            .unwrap();
        let p3 = write_bytes_atomic_no_overwrite(&tmp, "Dup", "Image", "2026-12-26 19.49", b"three")
            .unwrap();
        assert_eq!(p1.file_name().unwrap(), "Dup 2026-12-26 19.49.pdf");
        assert_eq!(p2.file_name().unwrap(), "Dup 2026-12-26 19.49 2.pdf");
        assert_eq!(p3.file_name().unwrap(), "Dup 2026-12-26 19.49 3.pdf");
        assert_eq!(fs::read(&p1).unwrap(), b"one");
        let _ = fs::remove_dir_all(&tmp);
    }
}
