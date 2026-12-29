@echo off
REM Launch_Factory_V205.bat — Launch unmodified DSO2512G factory V2.0.5-III in Emulator GUI
REM Configure paths via arguments, environment variables, or local\paths.bat (gitignored):
REM   Launch_Factory_V205.bat "<path-to-stock-body.bin>" ["<optional-4MiB-nor.bin>"]
cd /d "%~dp0"

set "STOCK_SHA=34ea72acf71454fb8a9170666cfd148e84dbccf53305fc79a118c25b59f6be9a"
set "NOR_SHA=e06b6928e7ec8e44493140ef13087ac76fdf079bf1660c778f61a9c15b234efb"

if exist "%~dp0local\paths.bat" call "%~dp0local\paths.bat"
if not "%~1"=="" set "STOCK_BIN=%~1"
if not "%~2"=="" set "NOR_BIN=%~2"

if "%STOCK_BIN%"=="" (
    echo ERROR: No stock binary configured.
    echo Usage: Launch_Factory_V205.bat "C:\path\to\DSO2512G_stock_v2.0.5-III_body.bin" ["C:\path\to\nor_4MiB.bin"]
    echo        Or set STOCK_BIN (and optionally NOR_BIN) in local\paths.bat.
    exit /b 1
)
if not exist "%STOCK_BIN%" (
    echo ERROR: Stock binary not found: %STOCK_BIN%
    exit /b 1
)

set "NOR_ARG="
if not "%NOR_BIN%"=="" (
    if not exist "%NOR_BIN%" (
        echo ERROR: NOR image not found: %NOR_BIN%
        exit /b 1
    )
    echo Verifying NOR image SHA-256...
    powershell -NoProfile -Command "$h=(Get-FileHash -Algorithm SHA256 '%NOR_BIN%').Hash.ToLower(); if ($h -ne '%NOR_SHA%') { Write-Host 'NOR SHA-256 NOTE (differs from R1 reference):' $h }"
    set "NOR_ARG=--nor-flash "%NOR_BIN%""
)

set "PYTHONPATH=%~dp0src"
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found at %~dp0.venv\Scripts\python.exe
    exit /b 1
)
".venv\Scripts\python.exe" -m dso_emu "%STOCK_BIN%" --sha256 "%STOCK_SHA%" %NOR_ARG% --permissive-mmio --trace-level uart-only --signal sine --gui
