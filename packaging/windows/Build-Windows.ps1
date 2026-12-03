$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$buildEnvironment = Join-Path $PSScriptRoot ".build-venv"

if (-not (Get-Command ISCC.exe -ErrorAction SilentlyContinue)) {
    $knownCompilers = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe")
    )
    $knownCompiler = $knownCompilers | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $knownCompiler) {
        throw "Inno Setup 6 is required to build the installer. Install it with: winget install --id JRSoftware.InnoSetup --exact"
    }
    $innoCompiler = $knownCompiler
} else {
    $innoCompiler = (Get-Command ISCC.exe).Source
}

if (-not (Test-Path $python)) {
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw "Install Python 3.12 (64-bit) before building the Windows application."
    }
    $python = $pythonCommand.Source
}

$buildPython = $python
if (-not (Test-Path $buildPython)) {
    $buildPython = Join-Path $buildEnvironment "Scripts\python.exe"
}
if (-not (Test-Path $buildPython)) {
    & $python -m venv $buildEnvironment
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create an isolated build environment."
    }
    $buildPython = Join-Path $buildEnvironment "Scripts\python.exe"
}
& $buildPython -m pip install --disable-pip-version-check `
    -r (Join-Path $projectRoot "requirements.txt") `
    -r (Join-Path $PSScriptRoot "build-requirements.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Could not install the application/build dependencies."
}

$distributionDirectory = Join-Path $PSScriptRoot "dist"
$buildDirectory = Join-Path $PSScriptRoot "build"
New-Item -ItemType Directory -Force $distributionDirectory | Out-Null
New-Item -ItemType Directory -Force $buildDirectory | Out-Null
$bundleDirectory = Join-Path $distributionDirectory "PDFToPodcast"
if (Test-Path $bundleDirectory) {
    Remove-Item -LiteralPath $bundleDirectory -Recurse -Force
}

& $buildPython -m PyInstaller `
    --noconfirm `
    --clean `
    --distpath $distributionDirectory `
    --workpath $buildDirectory `
    (Join-Path $PSScriptRoot "PDFToPodcast.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed to build the application."
}

& $innoCompiler (Join-Path $PSScriptRoot "PDFToPodcast.iss")
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed to build the installer."
}

Write-Host ""
Write-Host "Application: $distributionDirectory\PDFToPodcast\PDFToPodcast.exe"
Write-Host "Installer:   $PSScriptRoot\installer\PDFToPodcastSetup.exe"
