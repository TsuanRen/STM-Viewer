@echo off
setlocal
set "STM_GUI_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%STM_GUI_PYTHON%" (
    echo Missing .venv. Run py -3.14 -m venv .venv in the project directory.
    pause
    exit /b 1
)
"%STM_GUI_PYTHON%" "%~dp0stm_gui.py"
if errorlevel 1 (
    pause
    exit /b 1
)
