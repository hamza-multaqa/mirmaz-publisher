@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   MultaqaPublisher - build the EXE
echo ============================================
echo.
where py >nul 2>nul
if errorlevel 1 (set PYEXE=python) else (set PYEXE=py -3)

if exist .venv goto :build
echo [1/3] creating venv...
%PYEXE% -m venv .venv
if errorlevel 1 goto :err

:build
call .venv\Scripts\activate.bat
echo [2/3] installing packages (needs internet the first time)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 goto :err

echo [3/3] building the exe...
python -m PyInstaller --noconfirm --clean mirmaz_publisher.spec
if errorlevel 1 goto :err

echo.
echo DONE:  dist\MultaqaPublisher.exe
echo.
pause
exit /b 0

:err
echo.
echo BUILD FAILED - read the message above.
pause
exit /b 1
