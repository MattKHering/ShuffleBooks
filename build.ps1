$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
py -3.12 -m venv .build-venv
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
$python = Join-Path $PSScriptRoot '.build-venv\Scripts\python.exe'
& $python -m pip install 'pyinstaller==6.11.1' 'tkinterdnd2==0.4.3'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
# Chocolatey command paths can be tiny shims rather than portable binaries.
$ffmpeg = (Get-Command ffmpeg.exe -ErrorAction Stop).Source
if ($env:ChocolateyInstall) {
    $tools = Join-Path $env:ChocolateyInstall 'lib\ffmpeg\tools'
    if (Test-Path $tools) {
        $real = Get-ChildItem $tools -Recurse -File -Filter ffmpeg.exe | Sort-Object Length -Descending | Select-Object -First 1
        if ($real) { $ffmpeg = $real.FullName }
    }
}
$ffprobe = Join-Path (Split-Path $ffmpeg) 'ffprobe.exe'
foreach ($binary in @($ffmpeg,$ffprobe)) {
    if (!(Test-Path $binary) -or (Get-Item $binary).Length -lt 1MB) { throw "Missing standalone audio binary: $binary" }
    & $binary -version
    if ($LASTEXITCODE -ne 0) { throw "Audio binary failed: $binary" }
}
& $python -m PyInstaller --noconfirm --clean --onefile --windowed --name ShuffleBooks --add-binary "$ffmpeg;." --add-binary "$ffprobe;." --collect-all tkinterdnd2 --runtime-hook packaging_runtime.py app.py
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }
Get-FileHash dist\ShuffleBooks.exe -Algorithm SHA256
