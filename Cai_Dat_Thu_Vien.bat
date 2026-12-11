@echo off
setlocal
cd /d "%~dp0"
title Cai Dat Thu Vien Python - Thuy Dien Dai Ninh

REM Kiem tra python co san khong
where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set PY_CMD=python
    goto INSTALL
)

where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    set PY_CMD=py
    goto INSTALL
)

echo.
echo ======================================================================
echo   [LOI] Khong tim thay Python tren he thong!
echo   Vui long cai dat Python tai https://www.python.org/downloads/
echo   va nho danh dau tich vao o "Add Python to PATH".
echo ======================================================================
echo.
pause
exit /b 1

:INSTALL
echo ======================================================================
echo   DANG KIEM TRA VA CAI DAT CAC THU VIEN PYTHON CAN THIET...
echo ======================================================================
echo.

"%PY_CMD%" -m pip install --upgrade pip
"%PY_CMD%" -m pip install -r requirements.txt

echo.
echo ======================================================================
if %ERRORLEVEL% EQU 0 (
    echo   [THANH CONG] Da cai dat day du tat ca thu vien!
    echo   Ban co the khoi dong ung dung bang file 'Chay_Bang_Python.bat'.
) else (
    echo   [CO LOI] Khong the cai dat thu vien.
    echo   Vui long kiem tra lai ket noi Internet hoac quyen Administrator.
)
echo ======================================================================
echo.
pause