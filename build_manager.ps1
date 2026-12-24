$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
python -m pip install pyinstaller==6.11.1 tkinterdnd2==0.4.3 tinytag==2.1.2
if ($LASTEXITCODE) { throw "Dependency installation failed" }
python -m PyInstaller --onefile --windowed --noconfirm --collect-all tkinterdnd2 --hidden-import app --name ShuffleBooks --distpath ../Upload manager_entry.py
if ($LASTEXITCODE) { throw "Build failed" }
