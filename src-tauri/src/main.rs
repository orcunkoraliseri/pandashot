#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if let Some(code) = pdfshot_lib::cli::maybe_run_cli(&args) {
        std::process::exit(code);
    }
    pdfshot_lib::run(&args);
}
