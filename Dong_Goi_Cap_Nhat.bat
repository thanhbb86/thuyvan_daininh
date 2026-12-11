@echo off
setlocal
cd /d "%~dp0"
title Dong Goi Ban Cap Nhat & Bo Cai Dat - Thuy Van Dai Ninh

echo ======================================================================
echo   DANG DONG GOI PHIEN BAN MOI (EXE + UPDATE.ZIP + VERSION.JSON)
echo   Sau khi xong, chi can bam nut "Cap Nhat" trong ung dung tren o C:\
echo ======================================================================
echo.

python installer/build_installer.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [LOI] Qua trinh dong goi gap su co. Vui long kiem tra log o tren.
    pause
    exit /b 1
)

echo.
echo [HOAN TAT] Ban cap nhat moi da san sang trong thu muc dist_installer\
echo Bay gio ban chi can bam nut "Cap Nhat" tren ung dung C:\ThuyVanDaiNinh!
echo.
pause
