use crate::capture::geometry::crop_rect_to_pixels;
use crate::capture::MonitorInfo;
use crate::shot::AreaRectPt;

#[derive(Debug, Clone, PartialEq)]
pub enum DragOutcome {
    Selected(AreaRectPt),
    Cancelled,
}

/// Pure drag-selection state machine for Area Shot in monitor-relative points.
#[derive(Debug, Clone)]
pub struct AreaDragState {
    monitor: MonitorInfo,
    start: Option<(f64, f64)>,
    current: Option<(f64, f64)>,
    cancelled: bool,
}

impl AreaDragState {
    pub fn new(monitor: MonitorInfo) -> Self {
        Self {
            monitor,
            start: None,
            current: None,
            cancelled: false,
        }
    }

    pub fn begin(&mut self, x: f64, y: f64) {
        self.start = Some((x, y));
        self.current = Some((x, y));
        self.cancelled = false;
    }

    pub fn drag_to(&mut self, x: f64, y: f64) {
        if !self.cancelled && self.start.is_some() {
            self.current = Some((x, y));
        }
    }

    pub fn cancel(&mut self) -> DragOutcome {
        self.cancelled = true;
        self.start = None;
        self.current = None;
        DragOutcome::Cancelled
    }

    /// Returns the normalized, monitor-clamped current rectangle in points.
    pub fn current_rect(&self) -> Option<AreaRectPt> {
        let (sx, sy) = self.start?;
        let (cx, cy) = self.current?;
        let x0 = sx.min(cx).clamp(0.0, self.monitor.width_pt);
        let y0 = sy.min(cy).clamp(0.0, self.monitor.height_pt);
        let x1 = sx.max(cx).clamp(0.0, self.monitor.width_pt);
        let y1 = sy.max(cy).clamp(0.0, self.monitor.height_pt);
        Some(AreaRectPt {
            x: x0,
            y: y0,
            w: x1 - x0,
            h: y1 - y0,
        })
    }

    /// Completes the drag and returns `Selected` only if at least 1x1 whole pixel.
    pub fn finish(&mut self) -> DragOutcome {
        if self.cancelled {
            return DragOutcome::Cancelled;
        }
        let Some(rect) = self.current_rect() else {
            return DragOutcome::Cancelled;
        };
        if crop_rect_to_pixels(&self.monitor, rect.x, rect.y, rect.w, rect.h).is_ok() {
            DragOutcome::Selected(rect)
        } else {
            DragOutcome::Cancelled
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mon_2x() -> MonitorInfo {
        MonitorInfo {
            id: 1,
            origin_x: 0.0,
            origin_y: 0.0,
            width_pt: 1512.0,
            height_pt: 982.0,
            scale: 2.0,
            is_main: true,
        }
    }

    fn mon_1x() -> MonitorInfo {
        MonitorInfo {
            id: 2,
            origin_x: -1920.0,
            origin_y: 0.0,
            width_pt: 1920.0,
            height_pt: 1080.0,
            scale: 1.0,
            is_main: false,
        }
    }

    #[test]
    fn four_drag_directions_produce_same_rect() {
        let cases = [
            ((100.0, 200.0), (400.0, 500.0)),
            ((400.0, 500.0), (100.0, 200.0)),
            ((400.0, 200.0), (100.0, 500.0)),
            ((100.0, 500.0), (400.0, 200.0)),
        ];
        for (start, end) in cases {
            let mut st = AreaDragState::new(mon_2x());
            st.begin(start.0, start.1);
            st.drag_to(end.0, end.1);
            match st.finish() {
                DragOutcome::Selected(r) => {
                    assert_eq!((r.x, r.y, r.w, r.h), (100.0, 200.0, 300.0, 300.0));
                }
                DragOutcome::Cancelled => panic!("expected selection"),
            }
        }
    }

    #[test]
    fn drag_past_edges_clamps_to_monitor_1x_and_2x() {
        let mut st2 = AreaDragState::new(mon_2x());
        st2.begin(1400.0, 900.0);
        st2.drag_to(2000.0, 1200.0);
        assert_eq!(
            st2.finish(),
            DragOutcome::Selected(AreaRectPt {
                x: 1400.0,
                y: 900.0,
                w: 112.0,
                h: 82.0,
            })
        );
        let mut st1 = AreaDragState::new(mon_1x());
        st1.begin(50.0, 80.0);
        st1.drag_to(-200.0, -300.0);
        assert_eq!(
            st1.finish(),
            DragOutcome::Selected(AreaRectPt {
                x: 0.0,
                y: 0.0,
                w: 50.0,
                h: 80.0,
            })
        );
    }

    #[test]
    fn zero_size_click_and_cancel_save_nothing() {
        let mut st = AreaDragState::new(mon_2x());
        st.begin(200.0, 200.0);
        assert_eq!(st.finish(), DragOutcome::Cancelled);

        let mut st2 = AreaDragState::new(mon_2x());
        st2.begin(100.0, 100.0);
        st2.drag_to(300.0, 300.0);
        assert_eq!(st2.cancel(), DragOutcome::Cancelled);
        assert_eq!(st2.finish(), DragOutcome::Cancelled);
    }
}
