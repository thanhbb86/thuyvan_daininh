@echo off
chcp 65001 >nul
setlocal EnableExtensions

echo ============================================================
echo   CAI DAT CHUNG CHI TIN CAY NOI BO (1 LAN DUY NHAT)
echo   Nha May Thuy Dien Dai Ninh - EVN Sync
echo ============================================================
echo.

:: Kiem tra quyen Administrator (can de cai vao LocalMachine\Root)
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] Dang yeu cau quyen Administrator de cai chung chi vao he thong...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

set "CER_FILE=%~dp0ThuyDienDaiNinh_Trust.cer"
if not exist "%CER_FILE%" (
    echo [LOI] Khong tim thay tep chung chi: "%CER_FILE%"
    echo Hay dat tep ThuyDienDaiNinh_Trust.cer cung thu muc voi file .bat nay.
    pause
    exit /b 1
)

echo [1/2] Dang them chung chi vao Trusted Root Certification Authorities...
certutil -addstore -f "Root" "%CER_FILE%"
if %errorlevel% neq 0 (
    echo [LOI] Khong the cai chung chi vao Root store!
    pause
    exit /b 1
)

echo.
echo [2/2] Dang them chung chi vao Trusted Publishers...
certutil -addstore -f "TrustedPublisher" "%CER_FILE%"
if %errorlevel% neq 0 (
    echo [LOI] Khong the cai chung chi vao TrustedPublisher store!
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   [THANH CONG] Da cai dat chung chi tin cay noi bo!
echo   Tu nay moi phien ban ThuyVanDaiNinh.exe va bo cai dat
echo   duoc ky boi nha may deu duoc Windows xac thuc hop le.
echo ============================================================
echo.
pause
exit /b 0
