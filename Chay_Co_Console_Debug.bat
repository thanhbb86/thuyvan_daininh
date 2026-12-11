@echo off
setlocal
cd /d "%~dp0"
title Debug - He Thong Dong Bo Thuy Van Dai Ninh
echo ======================================================================
echo   DANG CHAY CHE DO DEBUG (HIEN CONSOLE XEM LOG CHI TIET)
echo ======================================================================
python gui.py --show-console
pause