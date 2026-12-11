@echo off
setlocal
cd /d "%~dp0"
title He Thong Dong Bo Thuy Van Dai Ninh

REM 1. Uu tien dung pythonw de khoi chay ma khong mo cua so console den
where pythonw >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" pythonw "%~dp0gui.py"
    exit /b 0
)

REM 2. Thu dung pyw (Python Launcher che do khong console)
where pyw >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" pyw "%~dp0gui.py"
    exit /b 0
)

REM 3. Neu khong co pythonw/pyw, khoi chay bang python (ma nguon se tu dong an console)
where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" python "%~dp0gui.py"
    exit /b 0
)

where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" py "%~dp0gui.py"
    exit /b 0
)

echo.
echo ======================================================================
echo   [LOI] Khong tim thay Python tren may tinh cua ban!
echo   Vui long cai dat Python tai https://www.python.org/downloads/
echo   va nho tich vao o "Add Python to PATH".
echo ======================================================================
echo.
pause
exit /b 1