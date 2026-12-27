/// Single source of branding constants loaded at compile time from `src-tauri/tauri.conf.json`.
pub const PRODUCT_NAME: &str = env!("PDFSHOT_PRODUCT_NAME");
pub const BUNDLE_ID: &str = env!("PDFSHOT_BUNDLE_ID");

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn branding_values_are_non_empty() {
        assert!(!PRODUCT_NAME.trim().is_empty());
        assert!(BUNDLE_ID.contains('.'));
    }
}
