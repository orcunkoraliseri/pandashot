/// Parses shortcut strings like `"Cmd+Shift+7"` into `(mac_virtual_keycode, carbon_mods)`.
pub fn parse_shortcut_macos(spec: &str) -> Result<(u32, u32), String> {
    // Carbon modifier masks (from CarbonEvents.h / Events.h)
    const CMD_KEY: u32 = 1 << 8;
    const SHIFT_KEY: u32 = 1 << 9;
    const OPTION_KEY: u32 = 1 << 11;
    const CONTROL_KEY: u32 = 1 << 12;

    let parts: Vec<String> = spec
        .split('+')
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    if parts.len() < 2 {
        return Err(format!("Shortcut '{spec}' needs at least one modifier and one key."));
    }

    let mut mods = 0u32;
    let key_part = parts.last().unwrap().as_str();
    for m in &parts[..parts.len() - 1] {
        match m.as_str() {
            "cmd" | "command" | "super" => mods |= CMD_KEY,
            "shift" => mods |= SHIFT_KEY,
            "alt" | "opt" | "option" => mods |= OPTION_KEY,
            "ctrl" | "control" => mods |= CONTROL_KEY,
            other => return Err(format!("Unknown shortcut modifier: '{other}'")),
        }
    }
    if mods == 0 {
        return Err(format!("Shortcut '{spec}' must include a modifier key."));
    }

    let keycode = match key_part {
        "a" => 0, "s" => 1, "d" => 2, "f" => 3, "h" => 4, "g" => 5, "z" => 6, "x" => 7,
        "c" => 8, "v" => 9, "b" => 11, "q" => 12, "w" => 13, "e" => 14, "r" => 15, "y" => 16,
        "t" => 17, "1" => 18, "2" => 19, "3" => 20, "4" => 21, "6" => 22, "5" => 23, "9" => 25,
        "7" => 26, "8" => 28, "0" => 29, "o" => 31, "u" => 32, "i" => 34, "p" => 35, "l" => 37,
        "j" => 38, "k" => 40, "n" => 45, "m" => 46,
        other => return Err(format!("Unsupported shortcut key: '{other}'")),
    };
    Ok((keycode, mods))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_default_and_custom_shortcuts() {
        let (kc, mods) = parse_shortcut_macos("Cmd+Shift+7").unwrap();
        assert_eq!(kc, 26);
        assert_eq!(mods, (1 << 8) | (1 << 9));
        let (kc2, mods2) = parse_shortcut_macos("Ctrl+Option+S").unwrap();
        assert_eq!(kc2, 1);
        assert_eq!(mods2, (1 << 12) | (1 << 11));
        assert!(parse_shortcut_macos("7").is_err());
    }
}
