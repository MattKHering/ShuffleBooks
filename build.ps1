$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
py -3.12 -m venv .build-venv
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
$python = Join-Path $PSScriptRoot '.build-venv\Scripts\python.exe'
& $python -m pip install 'pyinstaller==6.11.1' 'tkinterdnd2==0.4.3'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
$ffmpeg = (Get-Command ffmpeg.exe -ErrorAction Stop).Source
$ffprobe = (Get-Command ffprobe.exe -ErrorAction Stop).Source
& $python -m PyInstaller --noconfirm --clean --onefile --windowed --name ShuffleBooks --add-binary "$ffmpeg;." --add-binary "$ffprobe;." --collect-all tkinterdnd2 --runtime-hook packaging_runtime.py app.py
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }
Get-FileHash dist\ShuffleBooks.exe -Algorithm SHA256
