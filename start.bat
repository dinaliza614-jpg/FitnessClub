@echo off
chcp 65001 >nul
cd /d "%~dp0"
title FitnessClub

echo ========================================
echo           ЗАПУСК FITNESSCLUB
echo ========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 run_app.py
    goto finish
)

where python >nul 2>nul
if %errorlevel%==0 (
    python run_app.py
    goto finish
)

echo Python не найден.
echo Установите Python 3.10 или новее и включите пункт "Add Python to PATH".
echo Затем снова запустите start.bat.
pause
exit /b 1

:finish
if not %errorlevel%==0 (
    echo.
    echo Приложение завершилось с ошибкой. Скопируйте текст выше.
)
pause
