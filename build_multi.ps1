$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --onefile --windowed --noconfirm --exclude-module tkinterdnd2 --hidden-import app --name ShuffleBooks --add-data "../Alpha.m4b;." --distpath ../ThreeBooks multi_entry.py
if ($LASTEXITCODE) { throw "Build failed" }
