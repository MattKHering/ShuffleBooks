$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --onefile --windowed --noconfirm --exclude-module tkinterdnd2 --hidden-import app --name ShuffleBooks alpha_entry.py
if ($LASTEXITCODE) { throw "Build failed" }
