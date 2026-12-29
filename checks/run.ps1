param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$Ticket
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvPy = "$env:LOCALAPPDATA\pandashot-venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    throw "Python checks venv missing at $VenvPy"
}

$env:CARGO_TARGET_DIR = "$env:LOCALAPPDATA\pandashot-target"
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:LOCALAPPDATA\pandashot-tools\mingw64\bin;$env:PATH"

function Run-Check([string]$Script) {
    $full = Join-Path $PSScriptRoot $Script
    Write-Output "=========================================="
    Write-Output "Running $Script"
    Write-Output "=========================================="
    & $VenvPy $full
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

switch ($Ticket.ToUpperInvariant()) {
    "WT00"  { Run-Check "win_t00_trial.py" }
    "WT01"  { Run-Check "win_t01_app.py" }
    "WT02"  { Run-Check "win_t02_pdf.py" }
    "WT03A" { Run-Check "win_t03a_ocr.py" }
    "WT03B" { Run-Check "win_t03b_searchable_pdf.py" }
    "WT04"  { Run-Check "win_t04_screenshot.py" }
    "WT05"  { Run-Check "win_t05_areashot.py" }
    "WT06A" { Run-Check "win_t06a_shot_button.py" }
    "WT06B" { Run-Check "win_t06b_toolbar_shortcut.py" }
    "WT07A" { Run-Check "win_t07a_preview.py" }
    "WT07B" { Run-Check "win_t07b_settings_recovery.py" }
    "WT07C" { Run-Check "win_t07c_formats.py" }
    "WT08"  { Run-Check "win_t08_release.py" }
    "WT09"  { Run-Check "win_t09_webpage.py" }
    "WT10"  { Run-Check "win_t10_i18n.py" }
    "WT11"  { Run-Check "win_t11_fullscreen_input.py" }
    "WT12"  { Run-Check "win_t12_store_addon_and_slip.py" }
    "ALL" {
        foreach ($s in @(
            "win_t01_app.py",
            "win_t02_pdf.py",
            "win_t03a_ocr.py",
            "win_t03b_searchable_pdf.py",
            "win_t04_screenshot.py",
            "win_t05_areashot.py",
            "win_t06a_shot_button.py",
            "win_t06b_toolbar_shortcut.py",
            "win_t07a_preview.py",
            "win_t07b_settings_recovery.py",
            "win_t07c_formats.py",
            "win_t08_release.py",
            "win_t09_webpage.py",
            "win_t10_i18n.py",
            "win_t11_fullscreen_input.py",
            "win_t12_store_addon_and_slip.py"
        )) {
            Run-Check $s
        }
    }
    default {
        Write-Error "Unknown Windows ticket: $Ticket"
        exit 1
    }
}
