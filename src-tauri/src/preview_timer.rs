use std::time::{Duration, Instant};

pub const PREVIEW_AUTO_CLOSE_SECS: u64 = 6;

/// Pure timer logic for the post-Shot preview panel: closes after 6 seconds
/// unless the pointer hovers over the panel or rename mode is active.
#[derive(Debug, Clone)]
pub struct PreviewTimerState {
    auto_close: Duration,
    remaining: Duration,
    last_tick: Option<Instant>,
    hovered: bool,
    renaming: bool,
    visible: bool,
}

impl PreviewTimerState {
    pub fn new(auto_close: Duration) -> Self {
        Self {
            auto_close,
            remaining: auto_close,
            last_tick: None,
            hovered: false,
            renaming: false,
            visible: false,
        }
    }

    pub fn show(&mut self, now: Instant) {
        self.visible = true;
        self.hovered = false;
        self.renaming = false;
        self.remaining = self.auto_close;
        self.last_tick = Some(now);
    }

    pub fn close(&mut self) {
        self.visible = false;
        self.hovered = false;
        self.renaming = false;
        self.last_tick = None;
    }

    pub fn set_hovered(&mut self, hovered: bool, now: Instant) {
        self.advance(now);
        self.hovered = hovered;
        if !hovered && self.visible && !self.renaming {
            self.last_tick = Some(now);
        }
    }

    pub fn set_renaming(&mut self, renaming: bool, now: Instant) {
        self.advance(now);
        self.renaming = renaming;
        if !renaming && self.visible && !self.hovered {
            self.last_tick = Some(now);
        }
    }

    /// Advances the timer and returns `true` when the preview should auto-close.
    pub fn advance(&mut self, now: Instant) -> bool {
        if !self.visible {
            return false;
        }
        if let Some(prev) = self.last_tick {
            if !self.hovered && !self.renaming {
                let elapsed = now.saturating_duration_since(prev);
                self.remaining = self.remaining.saturating_sub(elapsed);
            }
        }
        self.last_tick = Some(now);
        if self.remaining.is_zero() && !self.hovered && !self.renaming {
            self.visible = false;
            return true;
        }
        false
    }

    pub fn is_visible(&self) -> bool {
        self.visible
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn closes_at_6_seconds_and_pauses_while_hovered() {
        let t0 = Instant::now();
        let mut timer = PreviewTimerState::new(Duration::from_secs(PREVIEW_AUTO_CLOSE_SECS));
        timer.show(t0);
        assert!(!timer.advance(t0 + Duration::from_secs(5)));
        assert!(timer.advance(t0 + Duration::from_secs(6)));
        assert!(!timer.is_visible());

        // Hover pause keeps preview open past 6 s, resumes after leave.
        let t1 = t0 + Duration::from_secs(10);
        timer.show(t1);
        assert!(!timer.advance(t1 + Duration::from_secs(3)));
        timer.set_hovered(true, t1 + Duration::from_secs(3));
        assert!(!timer.advance(t1 + Duration::from_secs(20)));
        assert!(timer.is_visible());
        timer.set_hovered(false, t1 + Duration::from_secs(20));
        assert!(!timer.advance(t1 + Duration::from_secs(22)));
        assert!(timer.advance(t1 + Duration::from_secs(23)));
    }
}
