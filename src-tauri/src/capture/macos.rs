use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde_json::{json, Value};

use crate::branding;
use crate::capture::{CaptureBackend, CaptureError, CapturedFrame, MonitorInfo};
use crate::image_io::decode_png_exact;
use crate::platform::macos as mac;

const LAUNCH_TIMEOUT: Duration = Duration::from_secs(15);
const POST_READY_TIMEOUT: Duration = Duration::from_secs(5);

pub struct MacosCaptureBackend {
    helper_path: PathBuf,
    exclude_bundle_id: String,
    stop_log_path: Option<PathBuf>,
}

impl MacosCaptureBackend {
    pub fn bundled(stop_log_path: Option<PathBuf>) -> Self {
        let exe = std::env::current_exe().unwrap_or_default();
        let exe_dir = exe.parent().unwrap_or_else(|| Path::new("."));
        let helper_path = exe_dir.join("pandashot-capture-helper");
        Self {
            helper_path,
            exclude_bundle_id: branding::BUNDLE_ID.to_string(),
            stop_log_path,
        }
    }

    fn append_stop_log(&self, entry: &Value) {
        let Some(ref path) = self.stop_log_path else {
            return;
        };
        if let Some(parent) = path.parent() {
            let _ = fs::create_dir_all(parent);
        }
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
            let line = format!("{}\n", serde_json::to_string(entry).unwrap_or_default());
            let _ = file.write_all(line.as_bytes());
        }
    }
}

fn now_local_ms() -> String {
    let dur = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default();
    let secs = dur.as_secs() as libc::time_t;
    let ms = dur.subsec_millis();
    let mut tm: libc::tm = unsafe { std::mem::zeroed() };
    unsafe {
        libc::localtime_r(&secs, &mut tm);
    }
    format!(
        "{:04}-{:02}-{:02} {:02}:{:02}:{:02}.{:03}",
        tm.tm_year + 1900,
        tm.tm_mon + 1,
        tm.tm_mday,
        tm.tm_hour,
        tm.tm_min,
        tm.tm_sec,
        ms
    )
}

impl CaptureBackend for MacosCaptureBackend {
    fn list_monitors(&self) -> Result<Vec<MonitorInfo>, CaptureError> {
        let raw = mac::list_monitors_json();
        let mons: Vec<MonitorInfo> =
            serde_json::from_str(&raw).map_err(|e| CaptureError::HelperFailed(e.to_string()))?;
        if mons.is_empty() {
            return Err(CaptureError::NoMonitor);
        }
        Ok(mons)
    }

    fn pointer_location(&self) -> Result<(f64, f64), CaptureError> {
        mac::pointer_location()
            .ok_or_else(|| CaptureError::HelperFailed("Could not read pointer location".to_string()))
    }

    fn capture_monitor(
        &self,
        monitor: &MonitorInfo,
        expect_window_ids: &[u32],
    ) -> Result<CapturedFrame, CaptureError> {
        if !self.helper_path.is_file() {
            return Err(CaptureError::HelperFailed(format!(
                "Capture helper missing at {}",
                self.helper_path.display()
            )));
        }

        let stamp = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        let pid = std::process::id();
        let tmp_dir = std::env::temp_dir();
        let out_png = tmp_dir.join(format!("pandashot-cap-{pid}-{stamp}.png"));
        let status_json = tmp_dir.join(format!("pandashot-cap-{pid}-{stamp}.json"));

        let mut cmd = Command::new(&self.helper_path);
        cmd.arg("--display-id")
            .arg(monitor.id.to_string())
            .arg("--exclude-bundle-id")
            .arg(&self.exclude_bundle_id)
            .arg("--out")
            .arg(&out_png)
            .arg("--status")
            .arg(&status_json)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        for wid in expect_window_ids {
            cmd.arg("--expect-window-id").arg(wid.to_string());
        }

        let launch_local = now_local_ms();
        let launch_instant = Instant::now();
        let mut child = cmd
            .spawn()
            .map_err(|e| CaptureError::HelperFailed(format!("Failed to launch helper: {e}")))?;
        let helper_pid = child.id();

        let stdout = child.stdout.take().ok_or_else(|| {
            CaptureError::HelperFailed("Helper stdout pipe missing".to_string())
        })?;
        let mut stderr = child.stderr.take().ok_or_else(|| {
            CaptureError::HelperFailed("Helper stderr pipe missing".to_string())
        })?;

        let (ready_tx, ready_rx) = mpsc::channel::<Instant>();
        let out_thread = thread::spawn(move || {
            let reader = BufReader::new(stdout);
            let mut sent = false;
            for line in reader.lines().flatten() {
                if !sent && line.contains("IMAGE_READY") {
                    sent = true;
                    let _ = ready_tx.send(Instant::now());
                }
            }
        });
        let err_thread = thread::spawn(move || {
            let mut buf = String::new();
            let _ = stderr.read_to_string(&mut buf);
            buf
        });

        let mut ready_at: Option<Instant> = None;
        let mut force_ended = false;
        let mut force_reason = String::new();

        let exit_status = loop {
            if ready_at.is_none() {
                if let Ok(ts) = ready_rx.try_recv() {
                    ready_at = Some(ts);
                }
            }
            match child.try_wait() {
                Ok(Some(st)) => break st,
                Ok(None) => {
                    let timed_out = match ready_at {
                        Some(ts) => ts.elapsed() >= POST_READY_TIMEOUT,
                        None => launch_instant.elapsed() >= LAUNCH_TIMEOUT,
                    };
                    if timed_out {
                        force_ended = true;
                        force_reason = if ready_at.is_some() {
                            "5s_after_image_ready".to_string()
                        } else {
                            "15s_after_launch".to_string()
                        };
                        unsafe {
                            libc::kill(helper_pid as libc::pid_t, libc::SIGTERM);
                        }
                        let grace = Instant::now();
                        while grace.elapsed() < Duration::from_millis(250) {
                            if let Ok(Some(_st)) = child.try_wait() {
                                break;
                            }
                            thread::sleep(Duration::from_millis(20));
                        }
                        if child.try_wait().ok().flatten().is_none() {
                            let _ = child.kill();
                        }
                        break child
                            .wait()
                            .map_err(|e| CaptureError::HelperFailed(e.to_string()))?;
                    }
                    thread::sleep(Duration::from_millis(20));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(CaptureError::HelperFailed(e.to_string()));
                }
            }
        };

        let helper_exit_local = now_local_ms();
        let _ = out_thread.join();
        let stderr_text = err_thread.join().unwrap_or_default();

        let status_val: Value = fs::read_to_string(&status_json)
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        let _ = fs::remove_file(&status_json);

        let stop_timed_out = status_val
            .get("stop_timed_out")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let stop_ms = status_val
            .get("stop_ms")
            .and_then(|v| v.as_f64())
            .unwrap_or(0.0);
        let stop_error = status_val
            .get("stop_error")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string());
        let anchor_window_id = status_val
            .get("anchor_window_id")
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as u32;
        let excluded_window_count = status_val
            .get("excluded_window_count")
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as usize;
        let icc_source = status_val
            .get("icc_source")
            .and_then(|v| v.as_str())
            .unwrap_or("unknown")
            .to_string();

        self.append_stop_log(&json!({
            "helper_pid": helper_pid,
            "launch_local": launch_local,
            "helper_exit_local": helper_exit_local,
            "exit_code": exit_status.code(),
            "force_ended": force_ended,
            "force_reason": force_reason,
            "stop_timed_out": stop_timed_out,
            "stop_ms": stop_ms,
            "stop_error": stop_error,
            "display_id": monitor.id,
            "expect_window_ids": expect_window_ids,
        }));

        if status_val
            .get("permission_denied")
            .and_then(|v| v.as_bool())
            .unwrap_or(false)
        {
            let _ = fs::remove_file(&out_png);
            let msg = status_val
                .get("error")
                .and_then(|v| v.as_str())
                .unwrap_or("permission denied")
                .to_string();
            return Err(CaptureError::PermissionDenied(msg));
        }

        let helper_ok = status_val
            .get("ok")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        if !helper_ok || !out_png.is_file() {
            let _ = fs::remove_file(&out_png);
            let err_msg = status_val
                .get("error")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string())
                .unwrap_or_else(|| {
                    format!(
                        "exit={exit_status:?}, force_ended={force_ended} ({force_reason}), stderr={stderr_text}"
                    )
                });
            if err_msg.contains("not listed/excluded") {
                return Err(CaptureError::NotListed(err_msg));
            }
            return Err(CaptureError::HelperFailed(err_msg));
        }

        let decoded = decode_png_exact(&out_png)
            .map_err(|e| CaptureError::HelperFailed(e.to_string()));
        let _ = fs::remove_file(&out_png);
        let image = decoded?;

        Ok(CapturedFrame {
            image,
            monitor: monitor.clone(),
            stop_timed_out,
            stop_ms,
            stop_error,
            helper_pid,
            helper_exit_local,
            force_ended,
            anchor_window_id,
            excluded_window_count,
            icc_source,
        })
    }

    fn frontmost_window_title(
        &self,
        monitor: &MonitorInfo,
        exclude_bundle_id: &str,
    ) -> Option<String> {
        mac::frontmost_window_title(
            monitor.origin_x,
            monitor.origin_y,
            monitor.width_pt,
            monitor.height_pt,
            exclude_bundle_id,
        )
    }
}
