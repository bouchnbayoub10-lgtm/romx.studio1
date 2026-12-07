$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ROMX Studio - Build ROMX.exe + update.exe + ROMX_Setup.exe" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

function Find-RealPython {
    $candidates = @(
        "$env:LocalAppData\Programs\Python\Python312\python.exe",
        "$env:LocalAppData\Programs\Python\Python311\python.exe",
        "$env:ProgramFiles\Python312\python.exe",
        "$env:ProgramFiles\Python311\python.exe"
    )
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { return $cmd.Source }
    return $null
}

$py = Find-RealPython
if (-not $py) {
    Write-Host "[!] Installing Python 3.12.8..." -ForegroundColor Yellow
    $installer = Join-Path $env:TEMP "python-3.12.8-amd64.exe"
    Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" -OutFile $installer
    Start-Process -FilePath $installer -ArgumentList "/passive InstallAllUsers=0 PrependPath=1 Include_pip=1" -Wait
    Remove-Item $installer -Force -ErrorAction SilentlyContinue
    $py = Find-RealPython
}

if (-not $py) { Write-Host "[ERROR] Python not found." -ForegroundColor Red; return }

& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt pyinstaller

Write-Host "[1/3] Building ROMX.exe (No CMD)..." -ForegroundColor Cyan
& $py -m PyInstaller --noconfirm --onefile --noconsole --icon "icon.ico" --name "ROMX" `
  --add-data "index.html;." --add-data "manifest.json;." --add-data "sw.js;." `
  --add-data "icon-192.png;." --add-data "icon-512.png;." --add-data "icon.ico;." --add-data "assets;assets" `
  launcher.py

Write-Host "[2/3] Building update.exe (No CMD)..." -ForegroundColor Cyan
& $py -m PyInstaller --noconfirm --onefile --noconsole --icon "icon.ico" --name "update" update.py

Write-Host "[3/3] Building ROMX_Setup.exe (Next-Next-Finish Installer)..." -ForegroundColor Cyan
& $py -m PyInstaller --noconfirm --onefile --noconsole --icon "icon.ico" --name "ROMX_Setup" `
  --add-data "dist\ROMX.exe;." --add-data "dist\update.exe;." --add-data "icon.ico;." --add-data "assets;assets" `
  --add-data "chrome_extension;chrome_extension" `
  installer_gui.py

$setupExe = Join-Path $PSScriptRoot "dist\ROMX_Setup.exe"
if (Test-Path $setupExe) {
    Copy-Item -Path $setupExe -Destination (Join-Path $PSScriptRoot "ROMX_Setup.exe") -Force
    Write-Host "[SUCCESS] ROMX_Setup.exe is ready! Launching Installer..." -ForegroundColor Green
    Start-Process -FilePath (Join-Path $PSScriptRoot "ROMX_Setup.exe")
}
