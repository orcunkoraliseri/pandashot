param(
    [string]$WorkDir = "$env:LOCALAPPDATA\pandashot-tesseract-work",
    [string]$OutDir = "$env:LOCALAPPDATA\pandashot-tesseract-out",
    [string]$ToolsDir = "$env:LOCALAPPDATA\pandashot-tools",
    [switch]$VerifyOnly,
    [switch]$StageIntoApp
)

$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$WinLibsUrl = "https://github.com/brechtsanders/winlibs_mingw/releases/download/16.2.0posix-23.1.3-14.0.0-ucrt-r3/winlibs-x86_64-posix-seh-gcc-16.2.0-mingw-w64ucrt-14.0.0-r3.zip"
$WinLibsSha256 = "3c69305081e4a647144339a936244fcf7d3d9e558319e1ad7be2cd2886d4b6a1"

# Exact same pinned versions and SHA-256 checksums as scripts/build-tesseract.sh
$ZlibVer = "1.3.1"
$LibpngVer = "1.6.44"
$LeptVer = "1.85.0"
$TessVer = "5.5.0"
$TessdataTag = "4.1.0"

$Downloads = @(
    @{
        Name = "zlib-$ZlibVer.tar.gz"
        Url = "https://github.com/madler/zlib/releases/download/v$ZlibVer/zlib-$ZlibVer.tar.gz"
        Sha256 = "9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23"
    },
    @{
        Name = "libpng-$LibpngVer.tar.gz"
        Url = "https://github.com/pnggroup/libpng/archive/refs/tags/v$LibpngVer.tar.gz"
        Sha256 = "0ef5b633d0c65f780c4fced27ff832998e71478c13b45dfb6e94f23a82f64f7c"
    },
    @{
        Name = "leptonica-$LeptVer.tar.gz"
        Url = "https://github.com/DanBloomberg/leptonica/releases/download/$LeptVer/leptonica-$LeptVer.tar.gz"
        Sha256 = "3745ae3bf271a6801a2292eead83ac926e3a9bc1bf622e9cd4dd0f3786e17205"
    },
    @{
        Name = "tesseract-$TessVer.tar.gz"
        Url = "https://github.com/tesseract-ocr/tesseract/archive/refs/tags/$TessVer.tar.gz"
        Sha256 = "f2fb34ca035b6d087a42875a35a7a5c4155fa9979c6132365b1e5a28ebc3fc11"
    },
    @{
        Name = "eng.traineddata"
        Url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/$TessdataTag/eng.traineddata"
        Sha256 = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"
    },
    @{
        Name = "tur.traineddata"
        Url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/$TessdataTag/tur.traineddata"
        Sha256 = "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7"
    },
    @{
        Name = "fra.traineddata"
        Url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/$TessdataTag/fra.traineddata"
        Sha256 = "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"
    }
)

function Verify-Sha256([string]$Path, [string]$Expected) {
    $actual = (Get-FileHash -Algorithm SHA256 -Path $Path).Hash.ToLowerInvariant()
    if ($actual -ne $Expected.ToLowerInvariant()) {
        throw "SHA-256 mismatch for $(Split-Path -Leaf $Path): expected $Expected, got $actual"
    }
    Write-Output "Verified SHA-256: $(Split-Path -Leaf $Path)"
}

function Download-IfMissing([string]$Url, [string]$Dest, [string]$ExpectedSha) {
    if ((Test-Path $Dest) -and ((Get-Item $Dest).Length -gt 0)) {
        Verify-Sha256 $Dest $ExpectedSha
        return
    }
    Write-Output "Downloading $(Split-Path -Leaf $Dest)..."
    $tmp = "$Dest.tmp"
    curl.exe -fSL --retry 3 -o $tmp $Url
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -Force -ErrorAction SilentlyContinue $tmp
        throw "curl failed downloading $Url"
    }
    Verify-Sha256 $tmp $ExpectedSha
    Move-Item -Force $tmp $Dest
}

function Extract-TarGz([string]$Archive, [string]$TargetDir) {
    if (Test-Path $TargetDir) {
        return
    }
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    tar.exe -xzf $Archive -C $TargetDir --strip-components=1
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $TargetDir
        throw "tar extraction failed for $Archive"
    }
}

$DlDir = Join-Path $WorkDir "downloads"
$SrcDir = Join-Path $WorkDir "src"
$StageDir = Join-Path $WorkDir "stage"
$BuildDir = Join-Path $WorkDir "build"
New-Item -ItemType Directory -Force -Path $DlDir, $SrcDir, $StageDir, $BuildDir, (Join-Path $OutDir "bin"), (Join-Path $OutDir "tessdata") | Out-Null

foreach ($item in $Downloads) {
    Download-IfMissing $item.Url (Join-Path $DlDir $item.Name) $item.Sha256
}

if ($VerifyOnly) {
    Write-Output "All download checksums verified."
    exit 0
}

# Ensure portable WinLibs MinGW-w64 (gcc, g++, cmake, ninja, objdump) is present.
$MingwBin = Join-Path $ToolsDir "mingw64\bin"
if (-not (Test-Path (Join-Path $MingwBin "g++.exe"))) {
    New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
    $winlibsZip = Join-Path $ToolsDir "winlibs.zip"
    Download-IfMissing $WinLibsUrl $winlibsZip $WinLibsSha256
    Write-Output "Extracting portable WinLibs MinGW-w64 to $ToolsDir..."
    tar.exe -xf $winlibsZip -C $ToolsDir
    if ($LASTEXITCODE -ne 0) { throw "Failed to extract WinLibs" }
    Remove-Item -Force $winlibsZip
}

$env:PATH = "$MingwBin;$env:SystemRoot\System32;$env:SystemRoot"
$Cmake = Join-Path $MingwBin "cmake.exe"
$Ninja = Join-Path $MingwBin "ninja.exe"
$Gcc = Join-Path $MingwBin "gcc.exe"
$Gxx = Join-Path $MingwBin "g++.exe"
$Objdump = Join-Path $MingwBin "objdump.exe"
$Jobs = [Math]::Max(2, [Environment]::ProcessorCount)

Extract-TarGz (Join-Path $DlDir "zlib-$ZlibVer.tar.gz") (Join-Path $SrcDir "zlib")
Extract-TarGz (Join-Path $DlDir "libpng-$LibpngVer.tar.gz") (Join-Path $SrcDir "libpng")
Extract-TarGz (Join-Path $DlDir "leptonica-$LeptVer.tar.gz") (Join-Path $SrcDir "leptonica")
Extract-TarGz (Join-Path $DlDir "tesseract-$TessVer.tar.gz") (Join-Path $SrcDir "tesseract")

$StageFwd = $StageDir -replace '\\', '/'
$NinjaFwd = $Ninja -replace '\\', '/'
$GccFwd = $Gcc -replace '\\', '/'
$GxxFwd = $Gxx -replace '\\', '/'

$CommonArgs = @(
    "-G", "Ninja",
    "-DCMAKE_MAKE_PROGRAM=$NinjaFwd",
    "-DCMAKE_C_COMPILER=$GccFwd",
    "-DCMAKE_CXX_COMPILER=$GxxFwd",
    "-DCMAKE_BUILD_TYPE=Release",
    "-DCMAKE_INSTALL_PREFIX=$StageFwd",
    "-DCMAKE_PREFIX_PATH=$StageFwd",
    "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
    "-DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=TRUE",
    "-DPKG_CONFIG_EXECUTABLE=FALSE",
    "-DBUILD_SHARED_LIBS=OFF"
)

Write-Output "=== Building zlib $ZlibVer ==="
& $Cmake -S (Join-Path $SrcDir "zlib") -B (Join-Path $BuildDir "zlib") @CommonArgs -DZLIB_BUILD_EXAMPLES=OFF
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed for zlib" }
& $Cmake --build (Join-Path $BuildDir "zlib") --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "build failed for zlib" }
& $Cmake --install (Join-Path $BuildDir "zlib")
if ($LASTEXITCODE -ne 0) { throw "install failed for zlib" }
Get-ChildItem (Join-Path $StageDir "lib") -Filter "*z*.dll*" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem (Join-Path $StageDir "bin") -Filter "*z*.dll" -ErrorAction SilentlyContinue | Remove-Item -Force

$ZlibLib = @(
    (Join-Path $StageDir "lib\libzlibstatic.a"),
    (Join-Path $StageDir "lib\libzs.a"),
    (Join-Path $StageDir "lib\libz.a")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $ZlibLib) { throw "Static zlib archive not found in $StageDir\lib" }
$ZlibLibFwd = $ZlibLib -replace '\\', '/'
Write-Output "Using zlib static lib: $ZlibLibFwd"

Write-Output "=== Building libpng $LibpngVer ==="
& $Cmake -S (Join-Path $SrcDir "libpng") -B (Join-Path $BuildDir "libpng") @CommonArgs `
    -DPNG_SHARED=OFF -DPNG_STATIC=ON -DPNG_TESTS=OFF -DPNG_TOOLS=OFF `
    "-DZLIB_ROOT=$StageFwd" "-DZLIB_INCLUDE_DIR=$StageFwd/include" "-DZLIB_LIBRARY=$ZlibLibFwd"
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed for libpng" }
& $Cmake --build (Join-Path $BuildDir "libpng") --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "build failed for libpng" }
& $Cmake --install (Join-Path $BuildDir "libpng")
if ($LASTEXITCODE -ne 0) { throw "install failed for libpng" }
Get-ChildItem (Join-Path $StageDir "lib") -Filter "*png*.dll*" -ErrorAction SilentlyContinue | Remove-Item -Force
Get-ChildItem (Join-Path $StageDir "bin") -Filter "*png*.dll" -ErrorAction SilentlyContinue | Remove-Item -Force

$PngLib = @(
    (Join-Path $StageDir "lib\libpng16.a"),
    (Join-Path $StageDir "lib\libpng.a")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $PngLib) { throw "Static libpng archive not found in $StageDir\lib" }
$PngLibFwd = $PngLib -replace '\\', '/'
Write-Output "Using libpng static lib: $PngLibFwd"

Write-Output "=== Building leptonica $LeptVer ==="
& $Cmake -S (Join-Path $SrcDir "leptonica") -B (Join-Path $BuildDir "leptonica") @CommonArgs `
    -DBUILD_PROG=OFF -DSW_BUILD=OFF `
    -DENABLE_ZLIB=ON -DENABLE_PNG=ON -DENABLE_GIF=OFF -DENABLE_JPEG=OFF `
    -DENABLE_TIFF=OFF -DENABLE_WEBP=OFF -DENABLE_OPENJPEG=OFF `
    "-DZLIB_INCLUDE_DIR=$StageFwd/include" "-DZLIB_LIBRARY=$ZlibLibFwd" `
    "-DPNG_PNG_INCLUDE_DIR=$StageFwd/include" "-DPNG_LIBRARY=$PngLibFwd"
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed for leptonica" }
& $Cmake --build (Join-Path $BuildDir "leptonica") --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "build failed for leptonica" }
& $Cmake --install (Join-Path $BuildDir "leptonica")
if ($LASTEXITCODE -ne 0) { throw "install failed for leptonica" }
Get-ChildItem (Join-Path $StageDir "lib") -Filter "*lept*.dll*" -ErrorAction SilentlyContinue | Remove-Item -Force

$LeptDir = if (Test-Path (Join-Path $StageDir "lib\cmake\leptonica")) {
    "$StageFwd/lib/cmake/leptonica"
} else {
    "$StageFwd/cmake"
}

Write-Output "=== Building tesseract $TessVer (static) ==="
& $Cmake -S (Join-Path $SrcDir "tesseract") -B (Join-Path $BuildDir "tesseract") @CommonArgs `
    -DBUILD_TRAINING_TOOLS=OFF -DBUILD_TESTS=OFF -DSW_BUILD=OFF -DOPENMP_BUILD=OFF `
    -DDISABLE_CURL=ON -DDISABLE_ARCHIVE=ON -DDISABLE_TIFF=ON `
    -DLEPT_TIFF_RESULT=1 -DLEPT_TIFF_RESULT__TRYRUN_OUTPUT="" `
    -DGRAPHICS_DISABLED=ON -DDISABLED_LEGACY_ENGINE=ON `
    -DENABLE_LTO=OFF -DENABLE_NATIVE=OFF `
    -DCMAKE_DISABLE_FIND_PACKAGE_ICU=TRUE `
    -DCMAKE_DISABLE_FIND_PACKAGE_LibArchive=TRUE `
    -DCMAKE_DISABLE_FIND_PACKAGE_CURL=TRUE `
    -DCMAKE_DISABLE_FIND_PACKAGE_TIFF=TRUE `
    -DCMAKE_DISABLE_FIND_PACKAGE_OpenCL=TRUE `
    "-DCMAKE_EXE_LINKER_FLAGS=-static -static-libgcc -static-libstdc++" `
    "-DLeptonica_DIR=$LeptDir" `
    "-DZLIB_INCLUDE_DIR=$StageFwd/include" "-DZLIB_LIBRARY=$ZlibLibFwd" `
    "-DPNG_PNG_INCLUDE_DIR=$StageFwd/include" "-DPNG_LIBRARY=$PngLibFwd"
if ($LASTEXITCODE -ne 0) { throw "cmake configure failed for tesseract" }
& $Cmake --build (Join-Path $BuildDir "tesseract") --parallel $Jobs
if ($LASTEXITCODE -ne 0) { throw "build failed for tesseract" }
& $Cmake --install (Join-Path $BuildDir "tesseract")
if ($LASTEXITCODE -ne 0) { throw "install failed for tesseract" }

$TessExe = Join-Path $StageDir "bin\tesseract.exe"
if (-not (Test-Path $TessExe)) { throw "tesseract.exe missing after build" }

# Audit imported DLLs: must only depend on standard Windows OS DLLs.
$dllLines = & $Objdump -p $TessExe | Select-String "DLL Name:" | ForEach-Object { ($_ -replace '.*DLL Name:\s*', '').Trim() }
Write-Output "Imported DLLs:"
$dllLines | ForEach-Object { Write-Output "  $_" }
$badDlls = $dllLines | Where-Object {
    $_ -notmatch '^(KERNEL32|USER32|ADVAPI32|WS2_32|GDI32|SHELL32|OLE32|RPCRT4|BCRYPT|CRYPT32|NTDLL|MSVCRT|UCRTBASE|api-ms-win-crt-.*)\.dll$'
}
if ($badDlls) {
    throw "Non-system DLL dependencies found in tesseract.exe: $($badDlls -join ', ')"
}

Copy-Item -Force $TessExe (Join-Path $OutDir "bin\tesseract.exe")
Copy-Item -Force (Join-Path $DlDir "eng.traineddata") (Join-Path $OutDir "tessdata\eng.traineddata")
Copy-Item -Force (Join-Path $DlDir "tur.traineddata") (Join-Path $OutDir "tessdata\tur.traineddata")
Copy-Item -Force (Join-Path $DlDir "fra.traineddata") (Join-Path $OutDir "tessdata\fra.traineddata")
$ConfigsSrc = Join-Path $StageDir "share\tessdata\configs"
if (Test-Path $ConfigsSrc) {
    $ConfigsDst = Join-Path $OutDir "tessdata\configs"
    New-Item -ItemType Directory -Force -Path $ConfigsDst | Out-Null
    Copy-Item -Recurse -Force "$ConfigsSrc\*" $ConfigsDst
}

if ($StageIntoApp) {
    $BinDstDir = Join-Path $RootDir "src-tauri\binaries"
    $DataDstDir = Join-Path $RootDir "src-tauri\resources\tesseract\tessdata"
    New-Item -ItemType Directory -Force -Path $BinDstDir, $DataDstDir | Out-Null
    Copy-Item -Force (Join-Path $OutDir "bin\tesseract.exe") (Join-Path $BinDstDir "tesseract-x86_64-pc-windows-gnu.exe")
    Copy-Item -Force (Join-Path $OutDir "tessdata\eng.traineddata") (Join-Path $DataDstDir "eng.traineddata")
    Copy-Item -Force (Join-Path $OutDir "tessdata\tur.traineddata") (Join-Path $DataDstDir "tur.traineddata")
    Copy-Item -Force (Join-Path $OutDir "tessdata\fra.traineddata") (Join-Path $DataDstDir "fra.traineddata")
    if (Test-Path (Join-Path $OutDir "tessdata\configs")) {
        Copy-Item -Recurse -Force (Join-Path $OutDir "tessdata\configs") $DataDstDir
    }
    Write-Output "Staged tesseract-x86_64-pc-windows-gnu.exe and tessdata into src-tauri/."
}

Write-Output "Built static Windows Tesseract: $(Join-Path $OutDir 'bin\tesseract.exe')"
& (Join-Path $OutDir "bin\tesseract.exe") --version | Select-Object -First 3
