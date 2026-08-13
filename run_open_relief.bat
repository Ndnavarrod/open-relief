@echo off
setlocal

cd /d "%~dp0"

if not exist "output" mkdir "output"

echo.
echo ========================================
echo OPEN RELIEF - PROCESAMIENTO LOCAL
echo ========================================
echo Inicio: %date% %time%
echo.

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: No se encontro el entorno virtual .venv
    echo.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" process_sheet.py

set EXIT_CODE=%ERRORLEVEL%

echo.
echo Fin: %date% %time%

if not "%EXIT_CODE%"=="0" (
    echo.
    echo ERROR: Open Relief termino con codigo %EXIT_CODE%
)

echo ========================================
echo.

pause

exit /b %EXIT_CODE%