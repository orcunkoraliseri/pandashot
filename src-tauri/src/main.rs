#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    #[cfg(target_os = "windows")]
    pandashot_lib::platform::windows::init_process();

    let args: Vec<String> = std::env::args().skip(1).collect();
    // Chrome starts the app this way when Cmd+P / Ctrl+P is pressed on a web page.
    if pandashot_lib::page_host::started_by_browser(&args) {
        std::process::exit(pandashot_lib::page_host::run_page_host());
    }
    if let Some(code) = pandashot_lib::cli::maybe_run_cli(&args) {
        std::process::exit(code);
    }
    pandashot_lib::run(&args);
}
