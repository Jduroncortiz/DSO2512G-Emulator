@echo off
REM Simple Windows launcher for DSO2512G-Emulator (EMU-03)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Running setup_windows.ps1 first...
    powershell -ExecutionPolicy Bypass -File setup_windows.ps1
)
set PYTHONPATH=%~dp0src
".venv\Scripts\python.exe" -m dso_emu --gui %*
