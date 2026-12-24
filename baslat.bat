@echo off
chcp 65001 >nul
title ConvertAnything
cd /d "%~dp0"
set "PY=%USERPROFILE%\.convertanything\venv\Scripts\python.exe"
if not exist "%USERPROFILE%\.convertanything\ready" (
  echo Ilk kurulum yapiliyor, birkac dakika surebilir...
  python -m venv "%USERPROFILE%\.convertanything\venv" || goto :fail
  "%PY%" -m pip install --disable-pip-version-check -r requirements.txt || goto :fail
  echo ok> "%USERPROFILE%\.convertanything\ready"
)
"%PY%" -m convertanything
if errorlevel 1 goto :fail
exit /b 0
:fail
echo.
echo Bir sorun olustu. Yukaridaki mesaja bak.
pause
