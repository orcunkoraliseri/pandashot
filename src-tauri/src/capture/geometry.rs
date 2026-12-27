use crate::capture::MonitorInfo;

/// Selects the monitor containing `(px, py)` in Quartz global point coordinates.
/// Falls back to the main monitor, then the first monitor.
pub fn select_monitor_for_point(
    monitors: &[MonitorInfo],
    px: f64,
    py: f64,
) -> Option<MonitorInfo> {
    if monitors.is_empty() {
        return None;
    }
    for mon in monitors {
        let right = mon.origin_x + mon.width_pt;
        let bottom = mon.origin_y + mon.height_pt;
        if px >= mon.origin_x && px < right && py >= mon.origin_y && py < bottom {
            return Some(mon.clone());
        }
    }
    monitors
        .iter()
        .find(|m| m.is_main)
        .or_else(|| monitors.first())
        .cloned()
}

/// The monitor to capture: the one an Area was drawn on (`None` if it is gone), or for a
/// Screen Shot the one under the pointer.
pub fn monitor_to_capture(
    monitors: &[MonitorInfo],
    drawn_on: Option<u32>,
    pointer: (f64, f64),
) -> Option<MonitorInfo> {
    match drawn_on {
        Some(id) => monitors.iter().find(|m| m.id == id).cloned(),
        None => select_monitor_for_point(monitors, pointer.0, pointer.1),
    }
}

/// Converts a monitor-relative rectangle in logical points to whole pixel coordinates
/// `(x_px, y_px, w_px, h_px)`, clamping strictly to the monitor's pixel dimensions.
pub fn crop_rect_to_pixels(
    monitor: &MonitorInfo,
    rect_x: f64,
    rect_y: f64,
    rect_w: f64,
    rect_h: f64,
) -> Result<(u32, u32, u32, u32), String> {
    if !rect_x.is_finite()
        || !rect_y.is_finite()
        || !rect_w.is_finite()
        || !rect_h.is_finite()
    {
        return Err("Non-finite area rectangle".to_string());
    }
    let mon_px_w = (monitor.width_pt * monitor.scale).round() as i64;
    let mon_px_h = (monitor.height_pt * monitor.scale).round() as i64;

    let x0 = (rect_x * monitor.scale).round() as i64;
    let y0 = (rect_y * monitor.scale).round() as i64;
    let x1 = ((rect_x + rect_w) * monitor.scale).round() as i64;
    let y1 = ((rect_y + rect_h) * monitor.scale).round() as i64;

    let cx0 = x0.min(x1).clamp(0, mon_px_w);
    let cy0 = y0.min(y1).clamp(0, mon_px_h);
    let cx1 = x0.max(x1).clamp(0, mon_px_w);
    let cy1 = y0.max(y1).clamp(0, mon_px_h);

    let cw = cx1 - cx0;
    let ch = cy1 - cy0;
    if cw <= 0 || ch <= 0 {
        return Err("Area rectangle has zero width or height".to_string());
    }
    Ok((cx0 as u32, cy0 as u32, cw as u32, ch as u32))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn two_mixed_monitors() -> Vec<MonitorInfo> {
        vec![
            MonitorInfo {
                id: 1,
                origin_x: 0.0,
                origin_y: 0.0,
                width_pt: 1512.0,
                height_pt: 982.0,
                scale: 2.0,
                is_main: true,
            },
            MonitorInfo {
                id: 2,
                origin_x: -1920.0,
                origin_y: -120.0,
                width_pt: 1920.0,
                height_pt: 1080.0,
                scale: 1.0,
                is_main: false,
            },
        ]
    }

    #[test]
    fn selects_monitor_with_negative_origins_and_mixed_scales() {
        let mons = two_mixed_monitors();
        assert_eq!(select_monitor_for_point(&mons, 100.0, 200.0).unwrap().id, 1);
        assert_eq!(select_monitor_for_point(&mons, -10.0, 50.0).unwrap().id, 2);
        assert_eq!(
            select_monitor_for_point(&mons, -1920.0, -120.0).unwrap().id,
            2
        );
        // Out of bounds falls back to main monitor.
        assert_eq!(select_monitor_for_point(&mons, 9999.0, 9999.0).unwrap().id, 1);
    }

    #[test]
    fn area_stays_on_the_monitor_it_was_drawn_on() {
        let mons = two_mixed_monitors();
        let released_on_second = (-10.0, 50.0);
        let pick = |id| monitor_to_capture(&mons, id, released_on_second).map(|m| m.id);
        assert_eq!(pick(Some(1)), Some(1));
        assert_eq!(pick(None), Some(2));
        assert_eq!(pick(Some(9)), None);
    }

    #[test]
    fn crops_rect_for_1x_and_2x_with_edge_clamping() {
        let mons = two_mixed_monitors();
        let px_2x = crop_rect_to_pixels(&mons[0], 10.5, 20.5, 100.0, 50.0).unwrap();
        assert_eq!(px_2x, (21, 41, 200, 100));
        let clamped_2x = crop_rect_to_pixels(&mons[0], -50.0, 950.0, 200.0, 100.0).unwrap();
        assert_eq!(clamped_2x, (0, 1900, 300, 64));
        let px_1x = crop_rect_to_pixels(&mons[1], 100.0, 200.0, 300.0, 400.0).unwrap();
        assert_eq!(px_1x, (100, 200, 300, 400));
        let clamped_1x = crop_rect_to_pixels(&mons[1], 1900.0, 1000.0, 200.0, 200.0).unwrap();
        assert_eq!(clamped_1x, (1900, 1000, 20, 80));
        assert!(crop_rect_to_pixels(&mons[0], 10.0, 10.0, 0.0, 50.0).is_err());
    }
}
