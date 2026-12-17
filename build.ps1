# Rebuild N-Glow7.exe from source.
# Requires: Python 3.12 x64 with pywebview, pyinstaller, Pillow (only for icon regeneration).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# Regenerate the app icon (optional; icon.ico is committed).
if (Test-Path ".\make_icon.py") {
    python .\make_icon.py
}

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name N-Glow7 --icon "icon.ico" `
    --add-data "ui;ui" `
    --collect-all webview --collect-all pythonnet --collect-all clr_loader `
    --exclude-module tkinter --exclude-module PIL --exclude-module numpy `
    --exclude-module unittest --exclude-module pydoc --exclude-module test `
    main.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

$exe = Get-Item ".\dist\N-Glow7.exe"
Write-Host ""
Write-Host ("Built {0} ({1:N1} MB)" -f $exe.FullName, ($exe.Length / 1MB))
