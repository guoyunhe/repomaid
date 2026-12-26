<#
.SYNOPSIS
    Build a Windows package of Repo Maid with Nuitka.

.DESCRIPTION
    Prepares Breeze assets, compiles gettext .po catalogs into .mo files using
    repomaid.i18n.compile_po_to_mo, renders data/me.guoyunhe.repomaid.svg into a
    multi-resolution Windows .ico icon using PySide6.QtSvg, runs Nuitka, copies
    the artifact into dist/, and runs an offscreen --version smoke test.
#>
[CmdletBinding()]
param(
    [ValidateSet("standalone", "onefile")]
    [string]$Mode = "standalone",

    [string]$Python = "",

    [switch]$Console,

    [switch]$Zip,

    [switch]$SkipSmokeTest,

    [switch]$NoFetchBreeze,

    [string[]]$ExtraNuitkaArgs = @()
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Info {
    param([string]$Message)
    Write-Host "==> $Message"
}

function Fail {
    param([string]$Message)
    Write-Error $Message -ErrorAction Stop
}

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$AppId = "me.guoyunhe.repomaid"
$BuildDir = Join-Path $RootDir "build\windows"
$StageDir = Join-Path $BuildDir "stage"
$NuitkaOutDir = Join-Path $BuildDir "nuitka"
$DistDir = Join-Path $RootDir "dist"

# Read version from pyproject.toml
$PyprojectPath = Join-Path $RootDir "pyproject.toml"
if (-not (Test-Path -LiteralPath $PyprojectPath)) {
    Fail "pyproject.toml not found at $PyprojectPath"
}
$PyprojectText = Get-Content -LiteralPath $PyprojectPath -Raw -Encoding UTF8
$VersionMatch = [regex]::Match($PyprojectText, '(?m)^version\s*=\s*"([^"]+)"')
if (-not $VersionMatch.Success) {
    Fail "Cannot determine version from pyproject.toml"
}
$Version = $VersionMatch.Groups[1].Value

# Convert version to 4-part numeric version (X.Y.Z.0) for Windows PE resources
$NumericParts = [regex]::Matches($Version, '\d+') | ForEach-Object { $_.Value }
while ($NumericParts.Count -lt 4) {
    $NumericParts += "0"
}
$WinVersion = ($NumericParts[0..3]) -join "."

# Detect target architecture
$RawArch = $env:PROCESSOR_ARCHITECTURE
$Arch = switch ($RawArch.ToUpperInvariant()) {
    "AMD64" { "x64" }
    "X86_64" { "x64" }
    "ARM64" { "arm64" }
    "X86" { "x86" }
    default {
        if ($RawArch) { $RawArch.ToLowerInvariant() } else { "x64" }
    }
}

# Resolve Python interpreter
if ([string]::IsNullOrWhiteSpace($Python)) {
    $VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $VenvPython) {
        $Python = $VenvPython
    }
    else {
        $PythonCmd = Get-Command python -ErrorAction SilentlyContinue
        if ($null -eq $PythonCmd) {
            Fail "Python not found. Create .venv or pass -Python <path>."
        }
        $Python = $PythonCmd.Source
    }
}
elseif (-not (Test-Path -LiteralPath $Python)) {
    $ResolvedCmd = Get-Command $Python -ErrorAction SilentlyContinue
    if ($null -eq $ResolvedCmd) {
        Fail "Python executable not found: $Python"
    }
    $Python = $ResolvedCmd.Source
}

Write-Info "Using Python: $Python"
Write-Info "Repo Maid $Version ($WinVersion) | Mode: $Mode | Arch: $Arch"

# Preflight: check PySide6
& $Python -c "import PySide6" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail "PySide6 is not installed in '$Python'. Install project dependencies first (e.g. 'uv sync' or 'pip install -e .')."
}

# Preflight: check Nuitka
& $Python -c "import nuitka" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail "Nuitka is not installed in '$Python'. Install it with:`n  uv pip install nuitka`n  or:`n  pip install nuitka"
}

# Stage directories
if (Test-Path -LiteralPath $StageDir) {
    Remove-Item -LiteralPath $StageDir -Recurse -Force
}
New-Item -ItemType Directory -Path $StageDir -Force | Out-Null
New-Item -ItemType Directory -Path $NuitkaOutDir -Force | Out-Null
New-Item -ItemType Directory -Path $DistDir -Force | Out-Null

# 1. Breeze assets
$BreezeDir = Join-Path $RootDir "repomaid\_breeze"
$BreezeIconsDir = Join-Path $BreezeDir "icons"
if (-not $NoFetchBreeze) {
    if (-not (Test-Path -LiteralPath $BreezeIconsDir)) {
        Write-Info "Fetching Breeze icons"
        & $Python (Join-Path $RootDir "scripts\fetch-breeze-assets.py")
        if ($LASTEXITCODE -ne 0) {
            Fail "Failed to fetch Breeze icons."
        }
    }
}
if (-not (Test-Path -LiteralPath $BreezeIconsDir)) {
    Fail "Breeze icons are missing in '$BreezeDir'. Run '$Python scripts/fetch-breeze-assets.py' first."
}

# 2. Compile gettext .po files into .mo files under stage/locale
Write-Info "Compiling translations"
$StageLocaleDir = Join-Path $StageDir "locale"
$CompileMoScript = @'
import sys
from pathlib import Path

root = Path(sys.argv[1])
stage_locale = Path(sys.argv[2])
app_id = sys.argv[3]

sys.path.insert(0, str(root))
from repomaid.i18n import compile_po_to_mo

po_files = sorted((root / "po").glob(f"*/LC_MESSAGES/{app_id}.po"))
if not po_files:
    raise SystemExit("No .po translation catalogs found under po/")

for po_path in po_files:
    lang = po_path.parents[1].name
    mo_path = stage_locale / lang / "LC_MESSAGES" / f"{app_id}.mo"
    compile_po_to_mo(po_path, mo_path)
    print(f"Compiled {po_path.relative_to(root)} -> {mo_path}")
'@
$CompileMoScript | & $Python - $RootDir $StageLocaleDir $AppId
if ($LASTEXITCODE -ne 0) {
    Fail "Failed to compile translation catalogs."
}

$CompiledMoFiles = @(Get-ChildItem -LiteralPath $StageLocaleDir -Recurse -Filter "*.mo" -File)
if ($CompiledMoFiles.Count -eq 0) {
    Fail "No compiled .mo files found in '$StageLocaleDir'."
}

# Stage Qt base translations (for QMessageBox, QFileDialog, QCommandLineParser, etc.)
$StageQtLocaleDir = Join-Path $StageLocaleDir "qt"
$CopyQtTranslationsScript = @'
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo

stage_qt_dir = Path(sys.argv[1])
qt_trans_dir = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
stage_qt_dir.mkdir(parents=True, exist_ok=True)

copied = 0
for name in ("qtbase_zh_CN.qm", "qtbase_zh_TW.qm"):
    src = qt_trans_dir / name
    if src.is_file():
        shutil.copy2(src, stage_qt_dir / name)
        print(f"Staged Qt translation: {src} -> {stage_qt_dir / name}")
        copied += 1

if copied == 0:
    raise SystemExit(f"No qtbase_zh_*.qm translations found in {qt_trans_dir}")
'@
$CopyQtTranslationsScript | & $Python - $StageQtLocaleDir
if ($LASTEXITCODE -ne 0) {
    Fail "Failed to stage Qt base translations."
}

# 3. Render SVG icon to multi-resolution Windows .ico (PNG-in-ICO, no Pillow required)
Write-Info "Generating Windows icon (.ico)"
$SvgIconPath = Join-Path $RootDir "data\$AppId.svg"
$IcoIconPath = Join-Path $StageDir "$AppId.ico"
if (-not (Test-Path -LiteralPath $SvgIconPath)) {
    Fail "SVG icon not found: $SvgIconPath"
}
$GenerateIcoScript = @'
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

svg_path = Path(sys.argv[1])
ico_path = Path(sys.argv[2])
sizes = (16, 24, 32, 48, 64, 128, 256)

renderer = QSvgRenderer(str(svg_path))
if not renderer.isValid():
    raise SystemExit(f"Invalid SVG icon: {svg_path}")

images = []
for size in sizes:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()

    buf = QBuffer()
    if not buf.open(QIODevice.OpenModeFlag.WriteOnly):
        raise SystemExit("Failed to open QBuffer for ICO encoding")
    if not image.save(buf, "PNG"):
        raise SystemExit(f"Failed to encode {size}x{size} icon as PNG")
    data = bytes(buf.data())
    buf.close()
    images.append((size, data))

header = struct.pack("<HHH", 0, 1, len(images))
entries = bytearray()
payload = bytearray()
offset = 6 + 16 * len(images)

for size, data in images:
    dim = 0 if size >= 256 else size
    entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
    payload.extend(data)
    offset += len(data)

ico_path.parent.mkdir(parents=True, exist_ok=True)
ico_path.write_bytes(header + bytes(entries) + bytes(payload))
print(f"Wrote {ico_path} ({len(images)} sizes)")
'@
$GenerateIcoScript | & $Python - $SvgIconPath $IcoIconPath
if ($LASTEXITCODE -ne 0) {
    Fail "Failed to generate Windows .ico icon."
}

# 4. Run Nuitka
Write-Info "Building with Nuitka ($Mode)"
$ConsoleMode = if ($Console) { "force" } else { "disable" }
$ModeFlag = if ($Mode -eq "onefile") { "--onefile" } else { "--standalone" }

$NuitkaArgs = @(
    "-m", "nuitka",
    $ModeFlag,
    "--assume-yes-for-downloads",
    "--enable-plugin=pyside6",
    "--include-qt-plugins=iconengines,imageformats",
    "--windows-console-mode=$ConsoleMode",
    "--windows-icon-from-ico=$IcoIconPath",
    "--company-name=Guo Yunhe",
    "--product-name=Repo Maid",
    "--file-version=$WinVersion",
    "--product-version=$WinVersion",
    "--file-description=Keep local Git repositories spotless by sweeping away stale projects.",
    "--include-package=repomaid._breeze",
    "--include-data-dir=$BreezeIconsDir=repomaid/_breeze/icons",
    "--include-data-dir=$StageLocaleDir=repomaid/locale",
    "--include-data-files=$SvgIconPath=data/$AppId.svg",
    "--python-flag=-m",
    "--output-dir=$NuitkaOutDir",
    "--output-filename=repomaid.exe"
)
if ($ExtraNuitkaArgs.Count -gt 0) {
    $NuitkaArgs += $ExtraNuitkaArgs
}
$NuitkaArgs += (Join-Path $RootDir "repomaid")

Push-Location $RootDir
try {
    & $Python @NuitkaArgs
    if ($LASTEXITCODE -ne 0) {
        Fail "Nuitka build failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}

# 5. Place artifacts into dist/
$ArtifactBase = "$AppId-$Version-win-$Arch"
$SmokeExe = ""

if ($Mode -eq "standalone") {
    $SourceDist = Join-Path $NuitkaOutDir "repomaid.dist"
    if (-not (Test-Path -LiteralPath $SourceDist)) {
        $Candidates = @(Get-ChildItem -LiteralPath $NuitkaOutDir -Directory -Filter "*.dist")
        if ($Candidates.Count -eq 0) {
            Fail "Could not locate Nuitka .dist output directory in '$NuitkaOutDir'."
        }
        $SourceDist = $Candidates[0].FullName
    }

    $TargetDir = Join-Path $DistDir $ArtifactBase
    if (Test-Path -LiteralPath $TargetDir) {
        Remove-Item -LiteralPath $TargetDir -Recurse -Force
    }
    Copy-Item -LiteralPath $SourceDist -Destination $TargetDir -Recurse
    $ExpectedLocaleFiles = @(
        (Join-Path $TargetDir "repomaid\locale\zh_CN\LC_MESSAGES\$AppId.mo"),
        (Join-Path $TargetDir "repomaid\locale\zh_TW\LC_MESSAGES\$AppId.mo"),
        (Join-Path $TargetDir "repomaid\locale\qt\qtbase_zh_CN.qm"),
        (Join-Path $TargetDir "repomaid\locale\qt\qtbase_zh_TW.qm")
    )
    foreach ($ExpectedFile in $ExpectedLocaleFiles) {
        if (-not (Test-Path -LiteralPath $ExpectedFile)) {
            Fail "Missing expected locale asset in standalone output: $ExpectedFile"
        }
    }
    $SmokeExe = Join-Path $TargetDir "repomaid.exe"
    Write-Info "Standalone output created: $TargetDir"

    if ($Zip) {
        $ZipPath = Join-Path $DistDir "$ArtifactBase.zip"
        if (Test-Path -LiteralPath $ZipPath) {
            Remove-Item -LiteralPath $ZipPath -Force
        }
        Compress-Archive -Path $TargetDir -DestinationPath $ZipPath -CompressionLevel Optimal
        Write-Info "Zip archive created: $ZipPath"
    }
}
else {
    $SourceExe = Join-Path $NuitkaOutDir "repomaid.exe"
    if (-not (Test-Path -LiteralPath $SourceExe)) {
        Fail "Could not locate Nuitka onefile executable at '$SourceExe'."
    }
    $TargetExe = Join-Path $DistDir "$ArtifactBase.exe"
    Copy-Item -LiteralPath $SourceExe -Destination $TargetExe -Force
    $SmokeExe = $TargetExe
    Write-Info "Onefile executable created: $TargetExe"
}

# 6. Smoke test
if (-not $SkipSmokeTest) {
    Write-Info "Running smoke test (--version)"
    $PrevPlatform = $env:QT_QPA_PLATFORM
    $env:QT_QPA_PLATFORM = "offscreen"
    try {
        $Output = & $SmokeExe --version 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            Fail "Smoke test failed with exit code ${LASTEXITCODE}: $Output"
        }
        $Trimmed = $Output.Trim()
        if ($Trimmed -and ($Trimmed -notmatch [regex]::Escape($Version))) {
            Fail "Unexpected --version output: $Trimmed"
        }
        if ($Trimmed) {
            Write-Info "Smoke test passed: $Trimmed"
        }
        else {
            Write-Info "Smoke test passed (exit code 0, console disabled)."
        }
    }
    finally {
        if ($null -eq $PrevPlatform) {
            Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
        }
        else {
            $env:QT_QPA_PLATFORM = $PrevPlatform
        }
    }
}
