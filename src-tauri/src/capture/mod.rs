pub mod area;
pub mod geometry;
#[cfg(target_os = "macos")]
pub mod macos;

use std::fmt;

use serde::{Deserialize, Serialize};

use crate::image_io::DecodedImage;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct MonitorInfo {
    pub id: u32,
    pub origin_x: f64,
    pub origin_y: f64,
    pub width_pt: f64,
    pub height_pt: f64,
    pub scale: f64,
    pub is_main: bool,
}

#[derive(Debug, Clone)]
pub struct CapturedFrame {
    pub image: DecodedImage,
    pub monitor: MonitorInfo,
    pub stop_timed_out: bool,
    pub stop_ms: f64,
    pub stop_error: Option<String>,
    pub helper_pid: u32,
    pub helper_exit_local: String,
    pub force_ended: bool,
    pub anchor_window_id: u32,
    pub excluded_window_count: usize,
    pub icc_source: String,
}

#[derive(Debug, Clone)]
pub enum CaptureError {
    PermissionDenied(String),
    NotListed(String),
    HelperFailed(String),
    NoMonitor,
}

impl CaptureError {
    pub fn is_permission_denied(&self) -> bool {
        matches!(self, CaptureError::PermissionDenied(_))
    }

    pub fn user_message(&self) -> String {
        match self {
            CaptureError::PermissionDenied(_) => {
                "Screen Recording permission is needed to take a Shot. Open System Settings -> Privacy & Security -> Screen Recording, enable PandaShot, and try again. No file was saved.".to_string()
            }
            CaptureError::NotListed(msg) => {
                format!("Capture cancelled because a PandaShot window was not excluded safely: {msg}")
            }
            CaptureError::HelperFailed(msg) => format!("Capture failed: {msg}"),
            CaptureError::NoMonitor => "No display was found to capture.".to_string(),
        }
    }
}

impl fmt::Display for CaptureError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.user_message())
    }
}

impl std::error::Error for CaptureError {}

/// Platform-independent interface for screen capture.
pub trait CaptureBackend: Send + Sync {
    fn list_monitors(&self) -> Result<Vec<MonitorInfo>, CaptureError>;
    fn pointer_location(&self) -> Result<(f64, f64), CaptureError>;
    fn capture_monitor(
        &self,
        monitor: &MonitorInfo,
        expect_window_ids: &[u32],
    ) -> Result<CapturedFrame, CaptureError>;
    fn frontmost_window_title(
        &self,
        monitor: &MonitorInfo,
        exclude_bundle_id: &str,
    ) -> Option<String>;
}

/// Test backend that simulates a Screen Recording permission denial.
pub struct SimulatedDeniedBackend;

impl CaptureBackend for SimulatedDeniedBackend {
    fn list_monitors(&self) -> Result<Vec<MonitorInfo>, CaptureError> {
        Ok(vec![MonitorInfo {
            id: 1,
            origin_x: 0.0,
            origin_y: 0.0,
            width_pt: 1512.0,
            height_pt: 982.0,
            scale: 2.0,
            is_main: true,
        }])
    }

    fn pointer_location(&self) -> Result<(f64, f64), CaptureError> {
        Ok((100.0, 100.0))
    }

    fn capture_monitor(
        &self,
        _monitor: &MonitorInfo,
        _expect_window_ids: &[u32],
    ) -> Result<CapturedFrame, CaptureError> {
        Err(CaptureError::PermissionDenied(
            "simulated permission denial".to_string(),
        ))
    }

    fn frontmost_window_title(
        &self,
        _monitor: &MonitorInfo,
        _exclude_bundle_id: &str,
    ) -> Option<String> {
        None
    }
}
