@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo NVIDIA GPU kurulumu. Dilce aciksa once sunucu penceresini kapatin.
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 bootstrap.py --accelerator cuda
) else (
  python bootstrap.py --accelerator cuda
)
pause
