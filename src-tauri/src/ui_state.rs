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

pub const TOOLBAR_WIDTH: f64 = 200.0;
pub const TOOLBAR_HEIGHT: f64 = 50.0;
/// Room for the menu bar, including the taller one on Macs with a camera notch.
const MENU_BAR: f64 = 40.0;

/// Where the toolbar opens for a Shot Button at `(bx, by)`: above it, or below it near the
/// top of the screen, and always fully on the button's own monitor.
pub fn toolbar_position(
    (bx, by): (f64, f64),
    monitors_appkit: &[(f64, f64, f64, f64)],
    default_monitor: (f64, f64, f64, f64),
) -> (f64, f64) {
    let (cx, cy) = (bx + SHOT_BUTTON_WIDTH / 2.0, by + SHOT_BUTTON_HEIGHT / 2.0);
    let (mx, my, mw, mh) = monitors_appkit
        .iter()
        .copied()
        .find(|&(x, y, w, h)| cx >= x && cx <= x + w && cy >= y && cy <= y + h)
        .unwrap_or(default_monitor);
    let x = (bx + SHOT_BUTTON_WIDTH - TOOLBAR_WIDTH)
        .min(mx + mw - TOOLBAR_WIDTH - 12.0)
        .max(mx + 12.0);
    let above = by + SHOT_BUTTON_HEIGHT + 10.0;
    let y = if above + TOOLBAR_HEIGHT <= my + mh - MENU_BAR {
        above
    } else {
        by - TOOLBAR_HEIGHT - 10.0
    };
    (x, y.max(my + 12.0))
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

/// Default bottom-right Shot Button origin in top-left screen coordinates (Windows/Linux),
/// given a monitor work-area rect `(x, y, w, h)` and button size `(bw, bh)`.
pub fn default_button_position_top_left(
    work_rect: (f64, f64, f64, f64),
    btn_w: f64,
    btn_h: f64,
    margin: f64,
) -> (f64, f64) {
    let (mx, my, mw, mh) = work_rect;
    (
        (mx + mw - btn_w - margin).round(),
        (my + mh - btn_h - margin).round(),
    )
}

/// Validates a saved Shot Button position in top-left screen coordinates against
/// connected monitor rects `(x, y, w, h)`. Resets to bottom-right of `default_work`
/// if missing or off-screen.
pub fn resolve_button_position_top_left(
    saved: Option<[f64; 2]>,
    monitors: &[(f64, f64, f64, f64)],
    default_work: (f64, f64, f64, f64),
    btn_w: f64,
    btn_h: f64,
    margin: f64,
) -> (f64, f64) {
    if let Some([sx, sy]) = saved {
        if sx.is_finite() && sy.is_finite() {
            let cx = sx + btn_w / 2.0;
            let cy = sy + btn_h / 2.0;
            let on_some = monitors
                .iter()
                .any(|&(mx, my, mw, mh)| cx >= mx && cx <= mx + mw && cy >= my && cy <= my + mh);
            if on_some {
                return (sx.round(), sy.round());
            }
        }
    }
    default_button_position_top_left(default_work, btn_w, btn_h, margin)
}

/// Toolbar origin in top-left coordinates for a Shot Button at `(bx, by)`: opens above the
/// button, or below it when near the top of the monitor, staying fully within the monitor.
pub fn toolbar_position_top_left(
    (bx, by): (f64, f64),
    monitors: &[(f64, f64, f64, f64)],
    default_monitor: (f64, f64, f64, f64),
    btn_w: f64,
    btn_h: f64,
    tb_w: f64,
    tb_h: f64,
    gap: f64,
    pad: f64,
) -> (f64, f64) {
    let (cx, cy) = (bx + btn_w / 2.0, by + btn_h / 2.0);
    let (mx, my, mw, mh) = monitors
        .iter()
        .copied()
        .find(|&(x, y, w, h)| cx >= x && cx <= x + w && cy >= y && cy <= y + h)
        .unwrap_or(default_monitor);
    let x = (bx + btn_w - tb_w)
        .min(mx + mw - tb_w - pad)
        .max(mx + pad);
    let above = by - tb_h - gap;
    let y = if above >= my + pad {
        above
    } else {
        (by + btn_h + gap).min(my + mh - tb_h - pad)
    };
    (x.round(), y.max(my + pad).round())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn toolbar_opens_on_the_buttons_monitor_and_on_screen() {
        let screens = [(0.0, 0.0, 1512.0, 982.0), (-1920.0, 0.0, 1920.0, 1080.0)];
        let at = |x, y| toolbar_position((x, y), &screens, screens[0]);
        assert_eq!(at(1436.0, 24.0), (1288.0, 86.0));
        assert_eq!(at(1436.0, 900.0), (1288.0, 840.0)); // near the top: opens below
        assert_eq!(at(0.0, 300.0), (12.0, 362.0));
        assert_eq!(at(-500.0, 300.0), (-648.0, 362.0)); // second monitor
        assert_eq!(at(1480.0, 300.0), (1300.0, 362.0)); // partly off the right edge
    }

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

    #[test]
    fn top_left_button_and_toolbar_positioning() {
        let screens = [(0.0, 0.0, 1920.0, 1140.0), (-1920.0, 0.0, 1920.0, 1080.0)];
        let def = resolve_button_position_top_left(None, &screens, screens[0], 78.0, 78.0, 36.0);
        assert_eq!(def, (1806.0, 1026.0));
        let reset = resolve_button_position_top_left(Some([9999.0, 9999.0]), &screens, screens[0], 78.0, 78.0, 36.0);
        assert_eq!(reset, def);
        let kept = resolve_button_position_top_left(Some([-500.0, 200.0]), &screens, screens[0], 78.0, 78.0, 36.0);
        assert_eq!(kept, (-500.0, 200.0));

        // Near bottom: toolbar opens above.
        let tb_above = toolbar_position_top_left(def, &screens, screens[0], 78.0, 78.0, 300.0, 75.0, 15.0, 18.0);
        assert_eq!(tb_above, (1584.0, 936.0));
        // Near top: toolbar opens below.
        let tb_below = toolbar_position_top_left((1806.0, 10.0), &screens, screens[0], 78.0, 78.0, 300.0, 75.0, 15.0, 18.0);
        assert_eq!(tb_below, (1584.0, 103.0));
        // Negative origin monitor: stays on second monitor.
        let tb_second = toolbar_position_top_left((-500.0, 300.0), &screens, screens[0], 78.0, 78.0, 300.0, 75.0, 15.0, 18.0);
        assert_eq!(tb_second, (-722.0, 210.0));
    }
}
