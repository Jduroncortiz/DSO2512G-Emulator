@echo off
REM Launch_Factory_V205.bat — Launch unmodified DSO2512G factory V2.0.5-III in Emulator GUI
REM Local paths are kept outside tracked source (override via local\paths.bat if present).
cd /d "%~dp0"

set "STOCK_BIN=C:\Projects\2026_06_Home_lab_electronics\data\native-tests\files_dso\development\preservation\SNAPSHOT_20261222T140846\stock_authoritative\DSO2512G_stock_v2.0.5-III_body.bin"
set "STOCK_SHA=34ea72acf71454fb8a9170666cfd148e84dbccf53305fc79a118c25b59f6be9a"
set "NOR_BIN=C:\Projects\2026_06_Home_lab_electronics\data\native-tests\files_dso\development\recovery\R1\DSO2512G_V10.1.1-III_V2.0.5-III_RECOVERY_CANDIDATE_R1.bin"
set "NOR_SHA=e06b6928e7ec8e44493140ef13087ac76fdf079bf1660c778f61a9c15b234efb"

if exist "%~dp0local\paths.bat" call "%~dp0local\paths.bat"

if not exist "%STOCK_BIN%" (
    echo ERROR: Stock binary not found: %STOCK_BIN%
    pause
    exit /b 1
)
if not exist "%NOR_BIN%" (
    echo ERROR: NOR image not found: %NOR_BIN%
    pause
    exit /b 1
)

echo Verifying NOR image SHA-256...
powershell -NoProfile -Command "$h=(Get-FileHash -Algorithm SHA256 '%NOR_BIN%').Hash.ToLower(); if ($h -ne '%NOR_SHA%') { Write-Host 'NOR SHA-256 MISMATCH:' $h; exit 1 } else { Write-Host 'NOR SHA-256 OK' }"
if errorlevel 1 ( pause & exit /b 1 )

set "PYTHONPATH=%~dp0src"
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found at %~dp0.venv\Scripts\python.exe
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m dso_emu "%STOCK_BIN%" --sha256 "%STOCK_SHA%" --nor-flash "%NOR_BIN%" --permissive-mmio --trace-level uart-only --signal sine --gui
