# Moka Studio — Full installer build script
# Usage: powershell -File scripts/build_installer.ps1
#
# Prerequisites:
#   - Python 3.11 venv activated or python.exe on PATH
#   - NSIS 3.x installed (makensis on PATH)
#   - All external engines in place (external/, models/, etc.)
#
# Output: installer_output/MokaStudio_Setup.exe

param(
    [switch]$SkipPyInstaller,
    [switch]$SkipRuntime,
    [switch]$SkipNSIS
)

$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$VENV_PYTHON = "$ROOT\runtime\python-3.11\python.exe"
$VENV_PIP = "$ROOT\runtime\python-3.11\Scripts\pip.exe"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Moka Studio Installer Builder" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ── Step 1: PyInstaller ──
if (-not $SkipPyInstaller) {
    Write-Host "[1/3] Building MokaStudio.exe with PyInstaller..." -ForegroundColor Yellow

    $specPath = Join-Path $ROOT "scripts\MokaStudio.spec"
    & $VENV_PYTHON -m PyInstaller $specPath --distpath "$ROOT\dist" --workpath "$ROOT\build" --clean

    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed"
    }

    # Verify output
    $exePath = Join-Path $ROOT "dist\MokaStudio\MokaStudio.exe"
    if (-not (Test-Path $exePath)) {
        throw "MokaStudio.exe not found at $exePath"
    }
    Write-Host "  MokaStudio.exe built: $exePath" -ForegroundColor Green
} else {
    Write-Host "[1/3] Skipping PyInstaller..." -ForegroundColor DarkGray
}

# ── Step 2: Prepare Python runtime ──
if (-not $SkipRuntime) {
    Write-Host "[2/3] Preparing embedded Python runtime..." -ForegroundColor Yellow

    $runtimeDir = Join-Path $ROOT "runtime\python-3.11"
    $runtimePython = Join-Path $runtimeDir "python.exe"

    if (-not (Test-Path $runtimePython)) {
        Write-Host "  Downloading Python 3.11 embeddable package..."
        $embedZip = "$env:TEMP\python-3.11-embed.zip"
        $pythonVersion = "3.11.9"
        $url = "https://www.python.org/ftp/python/$pythonVersion/python-$pythonVersion-embed-amd64.zip"

        Invoke-WebRequest -Uri $url -OutFile $embedZip
        Expand-Archive -Path $embedZip -DestinationPath $runtimeDir -Force
        Remove-Item $embedZip

        # Enable pip in embedded Python
        $pthFile = Join-Path $runtimeDir "python311._pth"
        $content = Get-Content $pthFile
        # Uncomment 'import site' line
        $content = $content -replace "^#import site", "import site"
        Set-Content $pthFile $content

        Write-Host "  Installing pip..."
        & $runtimePython -m ensurepip
        & $runtimePython -m pip install --upgrade pip -q

        Write-Host "  Installing training dependencies (this may take a while)..."
        & $runtimePython -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu121 -q
        & $runtimePython -m pip install fairseq librosa soundfile scipy -q
        & $runtimePython -m pip install transformers sentencepiece onnxruntime -q

        Write-Host "  Runtime ready: $runtimeDir" -ForegroundColor Green
    } else {
        Write-Host "  Runtime already exists: $runtimeDir" -ForegroundColor Green
    }
} else {
    Write-Host "[2/3] Skipping runtime preparation..." -ForegroundColor DarkGray
}

# ── Step 3: NSIS installer ──
if (-not $SkipNSIS) {
    Write-Host "[3/3] Building NSIS installer..." -ForegroundColor Yellow

    # Check NSIS
    $nsis = Get-Command makensis -ErrorAction SilentlyContinue
    if (-not $nsis) {
        throw "makensis not found. Install NSIS from https://nsis.sourceforge.io/"
    }

    $nsiPath = Join-Path $ROOT "scripts\setup.nsi"
    $installerDir = Join-Path $ROOT "installer_output"
    New-Item -ItemType Directory -Force -Path $installerDir | Out-Null

    & makensis $nsiPath
    if ($LASTEXITCODE -ne 0) {
        throw "NSIS build failed"
    }

    $installer = Join-Path $installerDir "MokaStudio_Setup.exe"
    if (Test-Path $installer) {
        $size = [math]::Round((Get-Item $installer).Length / 1GB, 1)
        Write-Host "  Installer built: $installer" -ForegroundColor Green
        Write-Host "  Size: ${size} GB" -ForegroundColor Green
    }
} else {
    Write-Host "[3/3] Skipping NSIS..." -ForegroundColor DarkGray
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Build complete!" -ForegroundColor Cyan
Write-Host "  Output: installer_output\MokaStudio_Setup.exe" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
