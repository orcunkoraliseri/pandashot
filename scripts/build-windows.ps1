param(
    [switch]$Debug,
    [switch]$SkipWeb
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$env:CARGO_TARGET_DIR = "$env:LOCALAPPDATA\pandashot-target"
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:LOCALAPPDATA\pandashot-tools\mingw64\bin;$env:PATH"

$TessBin = Join-Path $RootDir "src-tauri\binaries\tesseract-x86_64-pc-windows-gnu.exe"
$EngData = Join-Path $RootDir "src-tauri\resources\tesseract\tessdata\eng.traineddata"
$TurData = Join-Path $RootDir "src-tauri\resources\tesseract\tessdata\tur.traineddata"
if (-not ((Test-Path $TessBin) -and (Test-Path $EngData) -and (Test-Path $TurData))) {
    Write-Output "Bundled Windows Tesseract missing; building it now..."
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build-tesseract-windows.ps1") -StageIntoApp
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Push-Location $RootDir
try {
    if (-not $SkipWeb) {
        npm run build:web
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    Push-Location (Join-Path $RootDir "src-tauri")
    try {
        if ($Debug) {
            cargo build
        } else {
            cargo build --release
        }
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
    $profile = if ($Debug) { "debug" } else { "release" }
    $exe = Join-Path $env:CARGO_TARGET_DIR "$profile\pandashot.exe"
    Write-Output "Built Windows binary: $exe"
} finally {
    Pop-Location
}
