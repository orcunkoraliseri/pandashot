use std::fs;
use std::path::PathBuf;

fn main() {
    let manifest_dir =
        PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR"));
    let conf_path = manifest_dir.join("tauri.conf.json");
    println!("cargo:rerun-if-changed={}", conf_path.display());

    let raw = fs::read_to_string(&conf_path).expect("failed to read tauri.conf.json");
    let parsed: serde_json::Value =
        serde_json::from_str(&raw).expect("failed to parse tauri.conf.json");

    let product_name = parsed
        .get("productName")
        .and_then(|v| v.as_str())
        .expect("tauri.conf.json missing productName");
    let identifier = parsed
        .get("identifier")
        .and_then(|v| v.as_str())
        .expect("tauri.conf.json missing identifier");

    println!("cargo:rustc-env=PANDASHOT_PRODUCT_NAME={product_name}");
    println!("cargo:rustc-env=PANDASHOT_BUNDLE_ID={identifier}");

    #[cfg(target_os = "macos")]
    {
        let bridge = manifest_dir.join("src/platform/macos/macos_bridge.m");
        let ui_panels = manifest_dir.join("src/platform/macos/ui_panels.m");
        let export = manifest_dir.join("src/platform/macos/export_image.m");
        let page_check = manifest_dir.join("src/platform/macos/page_check.m");
        println!("cargo:rerun-if-changed={}", page_check.display());
        println!("cargo:rerun-if-changed={}", bridge.display());
        println!("cargo:rerun-if-changed={}", export.display());
        println!("cargo:rerun-if-changed={}", ui_panels.display());
        let mut build = cc::Build::new();
        build
            .flag("-fobjc-arc")
            .flag("-mmacosx-version-min=13.0");
        if bridge.is_file() {
            build.file(&bridge);
        }
        if ui_panels.is_file() {
            build.file(&ui_panels);
        }
        build.file(&export);
        build.file(&page_check);
        build.compile("pandashot_macos_bridge");
        println!("cargo:rustc-link-lib=framework=AppKit");
        println!("cargo:rustc-link-lib=framework=Carbon");
        println!("cargo:rustc-link-lib=framework=CoreGraphics");
        println!("cargo:rustc-link-lib=framework=Foundation");
        println!("cargo:rustc-link-lib=framework=ImageIO");
        println!("cargo:rustc-link-lib=framework=PDFKit");
        println!("cargo:rustc-link-lib=framework=UniformTypeIdentifiers");
    }

    tauri_build::build();
}
