use std::fs;
use std::path::Path;
use std::sync::atomic::{AtomicU8, Ordering};

static ACTIVE_LANG: AtomicU8 = AtomicU8::new(0);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Lang {
    En,
    Tr,
    Fr,
}

impl Lang {
    pub fn from_code(raw: &str) -> Option<Self> {
        let s = raw.trim().to_lowercase();
        match s.as_str() {
            "en" | "en-us" | "en-gb" | "english" => Some(Self::En),
            "tr" | "tr-tr" | "turkish" | "türkçe" | "turkce" => Some(Self::Tr),
            "fr" | "fr-fr" | "fr-ca" | "french" | "français" | "francais" => Some(Self::Fr),
            _ => None,
        }
    }

    pub fn from_code_or_default(raw: &str) -> Self {
        Self::from_code(raw).unwrap_or(Self::En)
    }

    pub fn code(self) -> &'static str {
        match self {
            Self::En => "en",
            Self::Tr => "tr",
            Self::Fr => "fr",
        }
    }

    fn to_u8(self) -> u8 {
        match self {
            Self::En => 0,
            Self::Tr => 1,
            Self::Fr => 2,
        }
    }

    fn from_u8(v: u8) -> Self {
        match v {
            1 => Self::Tr,
            2 => Self::Fr,
            _ => Self::En,
        }
    }
}

pub fn set_active_lang(lang: Lang) {
    ACTIVE_LANG.store(lang.to_u8(), Ordering::Relaxed);
}

pub fn active_lang() -> Lang {
    Lang::from_u8(ACTIVE_LANG.load(Ordering::Relaxed))
}

/// Reads the language written by the Windows NSIS installer (`install-language.txt`) next to the executable.
pub fn read_install_language_beside(exe_dir: &Path) -> Option<Lang> {
    let raw = fs::read_to_string(exe_dir.join("install-language.txt")).ok()?;
    Lang::from_code(&raw)
}

/// Default app language when no explicit choice is saved in `settings.json`.
pub fn default_language() -> String {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().and_then(read_install_language_beside))
        .unwrap_or(Lang::En)
        .code()
        .to_string()
}

pub fn tray_labels(lang: Lang) -> (&'static str, &'static str, &'static str, &'static str) {
    match lang {
        Lang::En => ("Area Shot", "Screen Shot", "Settings...", "Quit"),
        Lang::Tr => ("Alan Çekimi", "Ekran Çekimi", "Ayarlar...", "Çıkış"),
        Lang::Fr => ("Capture de zone", "Capture d’écran", "Paramètres...", "Quitter"),
    }
}

pub fn settings_window_title(lang: Lang, product: &str) -> String {
    match lang {
        Lang::En => format!("{product} Settings"),
        Lang::Tr => format!("{product} Ayarları"),
        Lang::Fr => format!("Paramètres {product}"),
    }
}

pub fn toolbar_labels(lang: Lang) -> [&'static str; 2] {
    match lang {
        Lang::En => ["Area", "Screen"],
        Lang::Tr => ["Alan", "Ekran"],
        Lang::Fr => ["Zone", "Écran"],
    }
}

/// Labels and DIP button widths (sum = 496 DIP inside a 540 DIP preview panel).
pub fn preview_buttons(lang: Lang) -> [(&'static str, f64); 6] {
    match lang {
        Lang::En => [
            ("Open", 68.0),
            ("Save", 68.0),
            ("Save As…", 104.0),
            ("Rename", 92.0),
            ("Copy", 80.0),
            ("Delete", 84.0),
        ],
        Lang::Tr => [
            ("Aç", 56.0),
            ("Kaydet", 76.0),
            ("Farklı Kaydet…", 124.0),
            ("Ad Değiştir", 104.0),
            ("Kopyala", 80.0),
            ("Sil", 56.0),
        ],
        Lang::Fr => [
            ("Ouvrir", 64.0),
            ("Enregistrer", 88.0),
            ("Enregistrer sous…", 126.0),
            ("Renommer", 82.0),
            ("Copier", 60.0),
            ("Supprimer", 76.0),
        ],
    }
}

pub fn save_as_title(lang: Lang, product: &str) -> String {
    match lang {
        Lang::En => format!("Save As - {product}"),
        Lang::Tr => format!("Farklı Kaydet - {product}"),
        Lang::Fr => format!("Enregistrer sous - {product}"),
    }
}

pub fn save_as_pdf_filter(lang: Lang) -> &'static str {
    match lang {
        Lang::En => "PDF (searchable)",
        Lang::Tr => "PDF (aranabilir)",
        Lang::Fr => "PDF (consultable)",
    }
}

pub fn turn_off_dialog(lang: Lang) -> (&'static str, &'static str, &'static str, &'static str) {
    match lang {
        Lang::En => (
            "Turn off the Shot Button?",
            "You can still take Shots from the tray icon or with your shortcut. Open Settings from the tray icon to bring it back.",
            "Turn Off",
            "Cancel",
        ),
        Lang::Tr => (
            "Çekim Düğmesi kapatılsın mı?",
            "Sistem tepsisindeki simgeden veya kısayolunuzla çekim yapmaya devam edebilirsiniz. Geri getirmek için sistem tepsisinden Ayarlar'ı açın.",
            "Kapat",
            "İptal",
        ),
        Lang::Fr => (
            "Désactiver le bouton de capture ?",
            "Vous pouvez toujours faire des captures depuis l’icône de la barre ou avec votre raccourci. Ouvrez les Paramètres depuis la barre pour le réafficher.",
            "Désactiver",
            "Annuler",
        ),
    }
}

pub fn error_dialog(lang: Lang) -> (&'static str, &'static str) {
    match lang {
        Lang::En => ("The Shot was not taken", "OK"),
        Lang::Tr => ("Çekim alınamadı", "Tamam"),
        Lang::Fr => ("La capture n’a pas pu être prise", "OK"),
    }
}

pub fn not_deleted_note(lang: Lang) -> &'static str {
    match lang {
        Lang::En => "Not deleted: the file could not be moved to Recycle Bin.",
        Lang::Tr => "Silinemedi: dosya Geri Dönüşüm Kutusu'na taşınamadı.",
        Lang::Fr => "Non supprimé : le fichier n’a pas pu être placé dans la Corbeille.",
    }
}

pub fn save_goes_to(lang: Lang, short_folder: &str) -> String {
    match lang {
        Lang::En => format!("Save goes to {short_folder}"),
        Lang::Tr => format!("Kaydet konumu: {short_folder}"),
        Lang::Fr => format!("Enregistrer place le fichier dans {short_folder}"),
    }
}

pub fn saved_path(lang: Lang, path: &str) -> String {
    match lang {
        Lang::En => format!("Saved {path}"),
        Lang::Tr => format!("Kaydedildi: {path}"),
        Lang::Fr => format!("Enregistré : {path}"),
    }
}

pub fn saved_copy_kept_pdf(lang: Lang, dest: &str) -> String {
    match lang {
        Lang::En => format!("Saved a copy: {dest}. The PDF is kept."),
        Lang::Tr => format!("Kopya kaydedildi: {dest}. PDF korundu."),
        Lang::Fr => format!("Copie enregistrée : {dest}. Le PDF est conservé."),
    }
}

pub fn could_not_save_picture(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Could not save the picture ({err}). The PDF is kept."),
        Lang::Tr => format!("Görüntü kaydedilemedi ({err}). PDF korundu."),
        Lang::Fr => format!("Impossible d’enregistrer l’image ({err}). Le PDF est conservé."),
    }
}

pub fn could_not_save_there(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Could not save there ({err}). The PDF is still in its first folder."),
        Lang::Tr => format!("Buraya kaydedilemedi ({err}). PDF ilk klasöründe kaldı."),
        Lang::Fr => format!("Impossible d’enregistrer ici ({err}). Le PDF reste dans son dossier d’origine."),
    }
}

pub fn could_not_save_to_folder(lang: Lang, dir: &str, err: &str) -> String {
    match lang {
        Lang::En => format!("Could not save to {dir} ({err}). Use Save As."),
        Lang::Tr => format!("{dir} klasörüne kaydedilemedi ({err}). Farklı Kaydet kullanın."),
        Lang::Fr => format!("Impossible d’enregistrer dans {dir} ({err}). Utilisez Enregistrer sous."),
    }
}

pub fn folder_gone_use_save_as(lang: Lang, dir: &str) -> String {
    match lang {
        Lang::En => format!("{dir} is not there any more. Use Save As."),
        Lang::Tr => format!("{dir} artık mevcut değil. Farklı Kaydet kullanın."),
        Lang::Fr => format!("{dir} n’existe plus. Utilisez Enregistrer sous."),
    }
}

pub fn renamed_to(lang: Lang, path: &str) -> String {
    match lang {
        Lang::En => format!("Renamed to {path}"),
        Lang::Tr => format!("Yeniden adlandırıldı: {path}"),
        Lang::Fr => format!("Renommé en {path}"),
    }
}

pub fn output_folder_set(lang: Lang, folder: &str) -> String {
    match lang {
        Lang::En => format!("Output folder set to {folder}"),
        Lang::Tr => format!("Kayıt klasörü ayarlandı: {folder}"),
        Lang::Fr => format!("Dossier d’enregistrement défini sur {folder}"),
    }
}

pub fn empty_folder_error(lang: Lang) -> String {
    match lang {
        Lang::En => "Folder path cannot be empty.".to_string(),
        Lang::Tr => "Klasör yolu boş olamaz.".to_string(),
        Lang::Fr => "Le chemin du dossier ne peut pas être vide.".to_string(),
    }
}

pub fn shortcut_updated(lang: Lang, shortcut: &str) -> String {
    match lang {
        Lang::En => format!("Shortcut updated to {shortcut}"),
        Lang::Tr => format!("Kısayol güncellendi: {shortcut}"),
        Lang::Fr => format!("Raccourci mis à jour : {shortcut}"),
    }
}

pub fn shortcut_conflict(lang: Lang, spec: &str, status: i32) -> String {
    match lang {
        Lang::En => format!("Shortcut '{spec}' is already in use by another app (status {status})."),
        Lang::Tr => format!("'{spec}' kısayolu başka bir uygulama tarafından kullanılıyor (durum {status})."),
        Lang::Fr => format!("Le raccourci « {spec} » est déjà utilisé par une autre application (état {status})."),
    }
}

pub fn shot_button_toggled(lang: Lang, show: bool) -> String {
    match (lang, show) {
        (Lang::En, true) => "Shot Button shown.".to_string(),
        (Lang::En, false) => "Shot Button hidden.".to_string(),
        (Lang::Tr, true) => "Çekim Düğmesi gösteriliyor.".to_string(),
        (Lang::Tr, false) => "Çekim Düğmesi gizlendi.".to_string(),
        (Lang::Fr, true) => "Bouton de capture affiché.".to_string(),
        (Lang::Fr, false) => "Bouton de capture masqué.".to_string(),
    }
}

pub fn language_updated(lang: Lang) -> String {
    match lang {
        Lang::En => "Language updated to English.".to_string(),
        Lang::Tr => "Dil Türkçe olarak güncellendi.".to_string(),
        Lang::Fr => "Langue mise à jour en français.".to_string(),
    }
}

pub fn invalid_language_error(lang: Lang) -> String {
    match lang {
        Lang::En => "Unsupported language. Choose English, Turkish, or French.".to_string(),
        Lang::Tr => "Desteklenmeyen dil. İngilizce, Türkçe veya Fransızca seçin.".to_string(),
        Lang::Fr => "Langue non prise en charge. Choisissez anglais, turc ou français.".to_string(),
    }
}

pub fn moved_unsaved(lang: Lang, count: usize, dest: &str) -> String {
    match lang {
        Lang::En => format!("Moved {count} saved PDF(s) to {dest}"),
        Lang::Tr => format!("{count} kayıtlı PDF {dest} klasörüne taşındı"),
        Lang::Fr => format!("{count} PDF déplacé(s) vers {dest}"),
    }
}

pub fn choose_folder_title(lang: Lang, product: &str) -> String {
    match lang {
        Lang::En => format!("Choose Folder - {product}"),
        Lang::Tr => format!("Klasör Seç - {product}"),
        Lang::Fr => format!("Choisir un dossier - {product}"),
    }
}

pub fn copy_failed_note(lang: Lang) -> &'static str {
    match lang {
        Lang::En => "Not copied: the clipboard is busy or unavailable.",
        Lang::Tr => "Kopyalanamadı: pano meşgul veya kullanılamıyor.",
        Lang::Fr => "Non copié : le presse-papiers est occupé ou indisponible.",
    }
}

pub fn rename_failed_note(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Not renamed: {err}"),
        Lang::Tr => format!("Yeniden adlandırılamadı: {err}"),
        Lang::Fr => format!("Non renommé : {err}"),
    }
}

pub fn no_active_preview(lang: Lang) -> String {
    match lang {
        Lang::En => "No active preview PDF.".to_string(),
        Lang::Tr => "Etkin bir önizleme PDF'i yok.".to_string(),
        Lang::Fr => "Aucun PDF d’aperçu actif.".to_string(),
    }
}

pub fn ocr_failed_warning(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Text recognition failed ({err}); PDF saved without searchable text."),
        Lang::Tr => format!("Metin tanıma başarısız oldu ({err}); PDF aranabilir metin olmadan kaydedildi."),
        Lang::Fr => format!("La reconnaissance de texte a échoué ({err}) ; le PDF est enregistré sans texte consultable."),
    }
}

pub fn ocr_replace_failed_warning(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Could not add searchable text ({err}). The PDF itself is saved."),
        Lang::Tr => format!("Aranabilir metin eklenemedi ({err}). PDF dosyasının kendisi kaydedildi."),
        Lang::Fr => format!("Impossible d’ajouter le texte consultable ({err}). Le PDF lui-même est enregistré."),
    }
}

pub fn saved_to_unsaved_warning(lang: Lang, output_dir: &str, err: &str, fallback_path: &str) -> String {
    match lang {
        Lang::En => format!(
            "Could not save to {output_dir} ({err}). Saved in {fallback_path} instead. Use Choose Folder to move it."
        ),
        Lang::Tr => format!(
            "{output_dir} klasörüne kaydedilemedi ({err}). Bunun yerine {fallback_path} konumuna kaydedildi. Taşımak için Klasör Seç'i kullanın."
        ),
        Lang::Fr => format!(
            "Impossible d’enregistrer dans {output_dir} ({err}). Enregistré dans {fallback_path} à la place. Utilisez Choisir un dossier pour le déplacer."
        ),
    }
}

pub fn save_both_failed(lang: Lang, output_dir: &str, primary_err: &str, unsaved_dir: &str, fallback_err: &str) -> String {
    match lang {
        Lang::En => format!(
            "Could not save to {output_dir} ({primary_err}) or unsaved folder {unsaved_dir} ({fallback_err})"
        ),
        Lang::Tr => format!(
            "{output_dir} ({primary_err}) veya geçici {unsaved_dir} klasörüne ({fallback_err}) kaydedilemedi"
        ),
        Lang::Fr => format!(
            "Impossible d’enregistrer dans {output_dir} ({primary_err}) ou dans le dossier temporaire {unsaved_dir} ({fallback_err})"
        ),
    }
}

pub fn full_folder_path_hint(lang: Lang, windows: bool) -> String {
    match (lang, windows) {
        (Lang::En, true) => r"Type a full folder path, such as C:\Users\You\Documents\Shots.".to_string(),
        (Lang::En, false) => "Type a full folder path, such as ~/Documents/Shots.".to_string(),
        (Lang::Tr, true) => r"Tam bir klasör yolu yazın, örneğin C:\Users\Siz\Documents\Shots.".to_string(),
        (Lang::Tr, false) => "Tam bir klasör yolu yazın, örneğin ~/Documents/Shots.".to_string(),
        (Lang::Fr, true) => r"Saisissez un chemin complet, par exemple C:\Users\Vous\Documents\Shots.".to_string(),
        (Lang::Fr, false) => "Saisissez un chemin complet, par exemple ~/Documents/Shots.".to_string(),
    }
}

pub fn settings_damaged_warning(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Settings file was damaged ({err}); restored defaults."),
        Lang::Tr => format!("Ayar dosyası bozulmuş ({err}); varsayılanlar geri yüklendi."),
        Lang::Fr => format!("Le fichier de paramètres était endommagé ({err}) ; valeurs par défaut restaurées."),
    }
}

pub fn settings_unreadable_warning(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("Could not read settings file ({err}); restored defaults."),
        Lang::Tr => format!("Ayar dosyası okunamadı ({err}); varsayılanlar geri yüklendi."),
        Lang::Fr => format!("Impossible de lire le fichier de paramètres ({err}) ; valeurs par défaut restaurées."),
    }
}

pub fn capture_permission_denied(lang: Lang, is_macos: bool) -> String {
    match (lang, is_macos) {
        (Lang::En, true) => "Screen Recording permission is needed to take a Shot. Open System Settings -> Privacy & Security -> Screen Recording, enable PandaShot, and try again. No file was saved.".to_string(),
        (Lang::En, false) => "Screen Recording permission was denied by the system. No file was saved.".to_string(),
        (Lang::Tr, true) => "Çekim almak için Ekran Kaydı izni gerekiyor. Sistem Ayarları -> Gizlilik ve Güvenlik -> Ekran Kaydı yolunu açın, PandaShot'ı etkinleştirin ve tekrar deneyin. Dosya kaydedilmedi.".to_string(),
        (Lang::Tr, false) => "Ekran Kaydı izni sistem tarafından reddedildi. Dosya kaydedilmedi.".to_string(),
        (Lang::Fr, true) => "L’autorisation d’enregistrement de l’écran est requise. Ouvrez Réglages Système -> Confidentialité et sécurité -> Enregistrement de l’écran, activez PandaShot et réessayez. Aucun fichier n’a été enregistré.".to_string(),
        (Lang::Fr, false) => "L’autorisation d’enregistrement de l’écran a été refusée par le système. Aucun fichier n’a été enregistré.".to_string(),
    }
}

pub fn capture_not_listed(lang: Lang, msg: &str) -> String {
    match lang {
        Lang::En => format!("Capture cancelled because a PandaShot window was not excluded safely: {msg}"),
        Lang::Tr => format!("Bir PandaShot penceresi güvenli biçimde hariç tutulamadığı için çekim iptal edildi: {msg}"),
        Lang::Fr => format!("Capture annulée car une fenêtre PandaShot n’a pas pu être exclue en toute sécurité : {msg}"),
    }
}

pub fn capture_helper_failed(lang: Lang, msg: &str) -> String {
    match lang {
        Lang::En => format!("Capture failed: {msg}"),
        Lang::Tr => format!("Çekim başarısız oldu: {msg}"),
        Lang::Fr => format!("Échec de la capture : {msg}"),
    }
}

pub fn capture_no_monitor(lang: Lang) -> String {
    match lang {
        Lang::En => "No display was found to capture.".to_string(),
        Lang::Tr => "Yakalanacak ekran bulunamadı.".to_string(),
        Lang::Fr => "Aucun écran trouvé à capturer.".to_string(),
    }
}

pub fn export_read_pdf_failed(lang: Lang) -> String {
    match lang {
        Lang::En => "the picture could not be read from the PDF".to_string(),
        Lang::Tr => "görüntü PDF dosyasından okunamadı".to_string(),
        Lang::Fr => "l’image n’a pas pu être lue depuis le PDF".to_string(),
    }
}

pub fn export_write_file_failed(lang: Lang) -> String {
    match lang {
        Lang::En => "the file could not be written".to_string(),
        Lang::Tr => "dosya yazılamadı".to_string(),
        Lang::Fr => "le fichier n’a pas pu être écrit".to_string(),
    }
}

pub fn export_write_file_failed_detail(lang: Lang, err: &str) -> String {
    match lang {
        Lang::En => format!("the file could not be written ({err})"),
        Lang::Tr => format!("dosya yazılamadı ({err})"),
        Lang::Fr => format!("le fichier n’a pas pu être écrit ({err})"),
    }
}

pub fn shortcut_needs_modifier_and_key(lang: Lang, spec: &str) -> String {
    match lang {
        Lang::En => format!("Shortcut '{spec}' needs at least one modifier and one key."),
        Lang::Tr => format!("'{spec}' kısayolu en az bir değiştirici tuş ve bir ana tuş gerektirir."),
        Lang::Fr => format!("Le raccourci « {spec} » nécessite au moins une touche de modification et une touche."),
    }
}

pub fn shortcut_unknown_modifier(lang: Lang, other: &str) -> String {
    match lang {
        Lang::En => format!("Unknown shortcut modifier: '{other}'"),
        Lang::Tr => format!("Bilinmeyen kısayol değiştirici tuşu: '{other}'"),
        Lang::Fr => format!("Touche de modification de raccourci inconnue : « {other} »"),
    }
}

pub fn shortcut_must_include_modifier(lang: Lang, spec: &str) -> String {
    match lang {
        Lang::En => format!("Shortcut '{spec}' must include a modifier key."),
        Lang::Tr => format!("'{spec}' kısayolu bir değiştirici tuş içermelidir."),
        Lang::Fr => format!("Le raccourci « {spec} » doit inclure une touche de modification."),
    }
}

pub fn shortcut_unsupported_key(lang: Lang, key: &str) -> String {
    match lang {
        Lang::En => format!("Unsupported shortcut key: '{key}'"),
        Lang::Tr => format!("Desteklenmeyen kısayol tuşu: '{key}'"),
        Lang::Fr => format!("Touche de raccourci non prise en charge : « {key} »"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn parses_supported_language_codes() {
        assert_eq!(Lang::from_code("en"), Some(Lang::En));
        assert_eq!(Lang::from_code("TR"), Some(Lang::Tr));
        assert_eq!(Lang::from_code("fr-FR"), Some(Lang::Fr));
        assert_eq!(Lang::from_code("Türkçe"), Some(Lang::Tr));
        assert_eq!(Lang::from_code("Français"), Some(Lang::Fr));
        assert_eq!(Lang::from_code("de"), None);
    }

    #[test]
    fn reads_install_language_file_beside_exe() {
        let dir = std::env::temp_dir().join(format!(
            "pandashot_i18n_test_{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir_all(&dir).unwrap();
        assert_eq!(read_install_language_beside(&dir), None);
        fs::write(dir.join("install-language.txt"), "tr\r\n").unwrap();
        assert_eq!(read_install_language_beside(&dir), Some(Lang::Tr));
        fs::write(dir.join("install-language.txt"), "fr").unwrap();
        assert_eq!(read_install_language_beside(&dir), Some(Lang::Fr));
        fs::write(dir.join("install-language.txt"), "invalid").unwrap();
        assert_eq!(read_install_language_beside(&dir), None);
        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn all_three_languages_have_non_empty_labels_and_matching_button_widths() {
        for lang in [Lang::En, Lang::Tr, Lang::Fr] {
            let (a, s, st, q) = tray_labels(lang);
            assert!(!a.is_empty() && !s.is_empty() && !st.is_empty() && !q.is_empty());
            let tb = toolbar_labels(lang);
            assert!(!tb[0].is_empty() && !tb[1].is_empty());
            let btns = preview_buttons(lang);
            let width_sum: f64 = btns.iter().map(|(lbl, w)| {
                assert!(!lbl.is_empty());
                *w
            }).sum();
            assert!((width_sum - 496.0).abs() < 0.01, "{lang:?} sum={width_sum}");
            let (tt, body, ok, cancel) = turn_off_dialog(lang);
            assert!(!tt.is_empty() && !body.is_empty() && !ok.is_empty() && !cancel.is_empty());
            let (et, eok) = error_dialog(lang);
            assert!(!et.is_empty() && !eok.is_empty());
            assert!(!save_as_title(lang, "PandaShot").is_empty());
            assert!(!save_as_pdf_filter(lang).is_empty());
            assert!(!not_deleted_note(lang).is_empty());
            assert!(!choose_folder_title(lang, "PandaShot").is_empty());
            assert!(!copy_failed_note(lang).is_empty());
            assert!(!rename_failed_note(lang, "err").is_empty());
            assert!(!no_active_preview(lang).is_empty());
            assert!(!ocr_failed_warning(lang, "err").is_empty());
            assert!(!ocr_replace_failed_warning(lang, "err").is_empty());
            assert!(!saved_to_unsaved_warning(lang, "a", "err", "b").is_empty());
            assert!(!save_both_failed(lang, "a", "e1", "b", "e2").is_empty());
            assert!(!full_folder_path_hint(lang, true).is_empty());
            assert!(!full_folder_path_hint(lang, false).is_empty());
            assert!(!settings_damaged_warning(lang, "err").is_empty());
            assert!(!settings_unreadable_warning(lang, "err").is_empty());
            assert!(!capture_permission_denied(lang, true).is_empty());
            assert!(!capture_permission_denied(lang, false).is_empty());
            assert!(!capture_not_listed(lang, "m").is_empty());
            assert!(!capture_helper_failed(lang, "m").is_empty());
            assert!(!capture_no_monitor(lang).is_empty());
            assert!(!export_read_pdf_failed(lang).is_empty());
            assert!(!export_write_file_failed(lang).is_empty());
            assert!(!export_write_file_failed_detail(lang, "e").is_empty());
            assert!(!shortcut_needs_modifier_and_key(lang, "7").is_empty());
            assert!(!shortcut_unknown_modifier(lang, "foo").is_empty());
            assert!(!shortcut_must_include_modifier(lang, "7").is_empty());
            assert!(!shortcut_unsupported_key(lang, "?").is_empty());
        }
        assert_ne!(toolbar_labels(Lang::En), toolbar_labels(Lang::Tr));
        assert_ne!(toolbar_labels(Lang::En), toolbar_labels(Lang::Fr));
        assert_ne!(toolbar_labels(Lang::Tr), toolbar_labels(Lang::Fr));
        assert_ne!(copy_failed_note(Lang::En), copy_failed_note(Lang::Tr));
        assert_ne!(copy_failed_note(Lang::En), copy_failed_note(Lang::Fr));
        assert_ne!(capture_no_monitor(Lang::En), capture_no_monitor(Lang::Tr));
        assert_ne!(capture_no_monitor(Lang::En), capture_no_monitor(Lang::Fr));
    }
}
