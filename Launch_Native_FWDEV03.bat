@echo off
REM Launch_Native_FWDEV03.bat — Launch verified FW-DEV-03-R1+DEFECT-05 native firmware in Emulator GUI
cd /d "%~dp0"

set "NATIVE_BIN=C:\GitHub\DSO2512G-SDK\local\artifacts\published\fw-dev-03-r1-defect05\v10_app.bin"
set "NATIVE_SHA=c7b2f30f07db2781157dce573e17eef23d367eb7b11ee9abf521a78679544264"

if exist "%~dp0local\paths.bat" call "%~dp0local\paths.bat"

if not exist "%NATIVE_BIN%" (
    echo ERROR: Native firmware not found: %NATIVE_BIN%
    pause
    exit /b 1
)

set "PYTHONPATH=%~dp0src"
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Virtual environment not found at %~dp0.venv\Scripts\python.exe
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m dso_emu "%NATIVE_BIN%" --sha256 "%NATIVE_SHA%" --trace-level uart-only --signal sine --gui
