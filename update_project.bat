@echo off
setlocal
title ROMX Studio - Smart Updater
set "TARGET=%USERPROFILE%\Desktop\romforge_studio"

echo ============================================================
echo   ROMX Studio - Updating files on Desktop (ROM_Data is safe!)
echo ============================================================
if not exist "%TARGET%" (
    echo [!] Folder not found at %TARGET%, creating it...
    mkdir "%TARGET%"
)

for %%F in (index.html server.py launcher.py manifest.json sw.js icon-192.png icon-512.png icon.ico) do (
    if exist "%~dp0%%F" (
        copy /Y "%~dp0%%F" "%TARGET%\%%F" >nul
        echo [OK] Updated %%F
    )
)

echo.
echo [DONE] Updated successfully! Your ROM_Data folder was NOT touched.
if exist "%TARGET%\ROMX.exe" (
    echo [*] Launching ROMX.exe...
    start "" "%TARGET%\ROMX.exe"
)
pause
