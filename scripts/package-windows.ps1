param(
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if ([string]::IsNullOrWhiteSpace($OutDir)) {
    $OutDir = Join-Path $RootDir "dist-release"
}

$env:CARGO_TARGET_DIR = "$env:LOCALAPPDATA\pandashot-target"
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:LOCALAPPDATA\pandashot-tools\mingw64\bin;$env:PATH"

$TessBin = Join-Path $RootDir "src-tauri\binaries\tesseract-x86_64-pc-windows-gnu.exe"
$TessData = Join-Path $RootDir "src-tauri\resources\tesseract\tessdata"
if (-not ((Test-Path $TessBin) -and (Test-Path (Join-Path $TessData "eng.traineddata")) -and (Test-Path (Join-Path $TessData "tur.traineddata")) -and (Test-Path (Join-Path $TessData "fra.traineddata")))) {
    & powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build-tesseract-windows.ps1") -StageIntoApp
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Push-Location $RootDir
try {
    npx tauri build --bundles nsis
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

    $nsisDir = Join-Path $env:CARGO_TARGET_DIR "release\bundle\nsis"
    $installer = Get-ChildItem $nsisDir -Filter "*-setup.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $installer) {
        throw "NSIS installer not found in $nsisDir"
    }
    $installerDst = Join-Path $OutDir "PandaShot-Setup.exe"
    Copy-Item -Force $installer.FullName $installerDst

    # Build clean portable zip copy (outside OneDrive temp staging).
    $stage = Join-Path $env:LOCALAPPDATA "pandashot-portable-stage"
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    $portableRoot = Join-Path $stage "PandaShot"
    New-Item -ItemType Directory -Force -Path $portableRoot, (Join-Path $portableRoot "tessdata") | Out-Null

    $exeSrc = Join-Path $env:CARGO_TARGET_DIR "release\pandashot.exe"
    Copy-Item -Force $exeSrc (Join-Path $portableRoot "pandashot.exe")
    $wvDll = Join-Path $env:CARGO_TARGET_DIR "release\WebView2Loader.dll"
    if (Test-Path $wvDll) {
        Copy-Item -Force $wvDll (Join-Path $portableRoot "WebView2Loader.dll")
    }
    Copy-Item -Force $TessBin (Join-Path $portableRoot "tesseract.exe")
    Copy-Item -Force (Join-Path $TessData "eng.traineddata") (Join-Path $portableRoot "tessdata\eng.traineddata")
    Copy-Item -Force (Join-Path $TessData "tur.traineddata") (Join-Path $portableRoot "tessdata\tur.traineddata")
    Copy-Item -Force (Join-Path $TessData "fra.traineddata") (Join-Path $portableRoot "tessdata\fra.traineddata")
    if (Test-Path (Join-Path $TessData "configs")) {
        Copy-Item -Recurse -Force (Join-Path $TessData "configs") (Join-Path $portableRoot "tessdata\configs")
    }
    Copy-Item -Force (Join-Path $RootDir "LICENSE") (Join-Path $portableRoot "LICENSE")
    Copy-Item -Force (Join-Path $RootDir "THIRD_PARTY.md") (Join-Path $portableRoot "THIRD_PARTY.md")
    Copy-Item -Force (Join-Path $RootDir "README.md") (Join-Path $portableRoot "README.md")

    $zipDst = Join-Path $OutDir "PandaShot-Windows-Portable.zip"
    if (Test-Path $zipDst) { Remove-Item -Force $zipDst }
    Compress-Archive -Path $portableRoot -DestinationPath $zipDst -CompressionLevel Optimal
    Remove-Item -Recurse -Force $stage

    Write-Output "=== Packaged Windows release artifacts ==="
    foreach ($f in @($installerDst, $zipDst)) {
        $hash = (Get-FileHash -Algorithm SHA256 $f).Hash.ToLowerInvariant()
        $sizeMb = [Math]::Round((Get-Item $f).Length / 1MB, 2)
        Write-Output "  $(Split-Path -Leaf $f) ($sizeMb MB) SHA-256: $hash"
    }
} finally {
    Pop-Location
}
