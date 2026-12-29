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
        return Err(crate::i18n::shortcut_needs_modifier_and_key(
            crate::i18n::active_lang(),
            spec,
        ));
    }

    let mut mods = 0u32;
    let key_part = parts.last().unwrap().as_str();
    for m in &parts[..parts.len() - 1] {
        match m.as_str() {
            "cmd" | "command" | "super" => mods |= CMD_KEY,
            "shift" => mods |= SHIFT_KEY,
            "alt" | "opt" | "option" => mods |= OPTION_KEY,
            "ctrl" | "control" => mods |= CONTROL_KEY,
            other => {
                return Err(crate::i18n::shortcut_unknown_modifier(
                    crate::i18n::active_lang(),
                    other,
                ))
            }
        }
    }
    if mods == 0 {
        return Err(crate::i18n::shortcut_must_include_modifier(
            crate::i18n::active_lang(),
            spec,
        ));
    }

    let keycode = match key_part {
        "a" => 0, "s" => 1, "d" => 2, "f" => 3, "h" => 4, "g" => 5, "z" => 6, "x" => 7,
        "c" => 8, "v" => 9, "b" => 11, "q" => 12, "w" => 13, "e" => 14, "r" => 15, "y" => 16,
        "t" => 17, "1" => 18, "2" => 19, "3" => 20, "4" => 21, "6" => 22, "5" => 23, "9" => 25,
        "7" => 26, "8" => 28, "0" => 29, "o" => 31, "u" => 32, "i" => 34, "p" => 35, "l" => 37,
        "j" => 38, "k" => 40, "n" => 45, "m" => 46,
        other => {
            return Err(crate::i18n::shortcut_unsupported_key(
                crate::i18n::active_lang(),
                other,
            ))
        }
    };
    Ok((keycode, mods))
}

/// Parses shortcut strings like `"Ctrl+Alt+7"` into `(win_vk, win_mod_flags)`.
pub fn parse_shortcut_windows(spec: &str) -> Result<(u32, u32), String> {
    // Win32 RegisterHotKey modifier flags
    const MOD_ALT: u32 = 0x0001;
    const MOD_CONTROL: u32 = 0x0002;
    const MOD_SHIFT: u32 = 0x0004;
    const MOD_WIN: u32 = 0x0008;

    let parts: Vec<String> = spec
        .split('+')
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    if parts.len() < 2 {
        return Err(crate::i18n::shortcut_needs_modifier_and_key(
            crate::i18n::active_lang(),
            spec,
        ));
    }

    let mut mods = 0u32;
    let key_part = parts.last().unwrap().as_str();
    for m in &parts[..parts.len() - 1] {
        match m.as_str() {
            "ctrl" | "control" => mods |= MOD_CONTROL,
            "alt" | "opt" | "option" => mods |= MOD_ALT,
            "shift" => mods |= MOD_SHIFT,
            "win" | "super" | "cmd" | "command" => mods |= MOD_WIN,
            other => {
                return Err(crate::i18n::shortcut_unknown_modifier(
                    crate::i18n::active_lang(),
                    other,
                ))
            }
        }
    }
    if mods == 0 {
        return Err(crate::i18n::shortcut_must_include_modifier(
            crate::i18n::active_lang(),
            spec,
        ));
    }

    let vk = if key_part.len() == 1 {
        let ch = key_part.chars().next().unwrap();
        if ch.is_ascii_lowercase() {
            ch.to_ascii_uppercase() as u32
        } else if ch.is_ascii_digit() {
            ch as u32
        } else {
            return Err(crate::i18n::shortcut_unsupported_key(
                crate::i18n::active_lang(),
                key_part,
            ));
        }
    } else if let Some(num) = key_part.strip_prefix('f') {
        let n: u32 = num
            .parse()
            .map_err(|_| crate::i18n::shortcut_unsupported_key(crate::i18n::active_lang(), key_part))?;
        if (1..=12).contains(&n) {
            0x70 + (n - 1)
        } else {
            return Err(crate::i18n::shortcut_unsupported_key(
                crate::i18n::active_lang(),
                key_part,
            ));
        }
    } else {
        return Err(crate::i18n::shortcut_unsupported_key(
            crate::i18n::active_lang(),
            key_part,
        ));
    };

    Ok((vk, mods))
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

    #[test]
    fn parses_windows_shortcuts() {
        let (vk, mods) = parse_shortcut_windows("Ctrl+Alt+7").unwrap();
        assert_eq!(vk, b'7' as u32);
        assert_eq!(mods, 0x0002 | 0x0001);
        let (vk2, mods2) = parse_shortcut_windows("Ctrl+Shift+S").unwrap();
        assert_eq!(vk2, b'S' as u32);
        assert_eq!(mods2, 0x0002 | 0x0004);
        let (vk3, mods3) = parse_shortcut_windows("Alt+F9").unwrap();
        assert_eq!(vk3, 0x78);
        assert_eq!(mods3, 0x0001);
        assert!(parse_shortcut_windows("7").is_err());
        assert!(parse_shortcut_windows("Ctrl+UnknownKey").is_err());
    }
}
