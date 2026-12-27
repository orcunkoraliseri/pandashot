use crate::capture::MonitorInfo;

pub const SHOT_BUTTON_WIDTH: f64 = 52.0;
pub const SHOT_BUTTON_HEIGHT: f64 = 52.0;
pub const SHOT_BUTTON_MARGIN: f64 = 24.0;

/// Returns the default bottom-right AppKit-style `(x, y)` origin for the Shot Button
/// on the given monitor rect (where `visible_y` is the bottom of the usable frame).
pub fn default_button_position(
    origin_x: f64,
    origin_y: f64,
    width: f64,
    _height: f64,
) -> (f64, f64) {
    (
        (origin_x + width - SHOT_BUTTON_WIDTH - SHOT_BUTTON_MARGIN).round(),
        (origin_y + SHOT_BUTTON_MARGIN).round(),
    )
}

/// Validates a saved Shot Button position against currently connected monitor rects
/// (in AppKit bottom-left coordinates `(x, y, w, h)`). Resets to bottom-right of
/// `default_monitor` if off-screen or missing.
pub fn resolve_button_position(
    saved: Option<[f64; 2]>,
    monitors_appkit: &[(f64, f64, f64, f64)],
    default_monitor: (f64, f64, f64, f64),
) -> (f64, f64) {
    if let Some([sx, sy]) = saved {
        if sx.is_finite() && sy.is_finite() {
            let btn_cx = sx + SHOT_BUTTON_WIDTH / 2.0;
            let btn_cy = sy + SHOT_BUTTON_HEIGHT / 2.0;
            let on_some_screen = monitors_appkit.iter().any(|&(mx, my, mw, mh)| {
                btn_cx >= mx && btn_cx <= mx + mw && btn_cy >= my && btn_cy <= my + mh
            });
            if on_some_screen {
                return (sx.round(), sy.round());
            }
        }
    }
    default_button_position(
        default_monitor.0,
        default_monitor.1,
        default_monitor.2,
        default_monitor.3,
    )
}

/// Converts a Quartz top-left `MonitorInfo` rect into AppKit bottom-left coordinates.
pub fn quartz_monitor_to_appkit(mon: &MonitorInfo, primary_height_pt: f64) -> (f64, f64, f64, f64) {
    (
        mon.origin_x,
        primary_height_pt - (mon.origin_y + mon.height_pt),
        mon.width_pt,
        mon.height_pt,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_on_screen_position_and_resets_off_screen() {
        let screens = [(0.0, 0.0, 1512.0, 982.0)];
        let kept = resolve_button_position(Some([200.0, 300.0]), &screens, screens[0]);
        assert_eq!(kept, (200.0, 300.0));

        let reset = resolve_button_position(Some([-5000.0, -5000.0]), &screens, screens[0]);
        assert_eq!(reset, (1436.0, 24.0));

        let none = resolve_button_position(None, &screens, screens[0]);
        assert_eq!(none, (1436.0, 24.0));
    }
}
