@echo off
REM Dwuklik: uruchamia Battery Tool (lokalny serwer + przegladarka). Wymaga Pythona 3.8+.
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
  echo Nie znaleziono Pythona. Zainstaluj go z https://www.python.org/downloads/ ^(zaznacz "Add python.exe to PATH"^) i uruchom ponownie.
  pause & exit /b 1
)
%PY% -c "import serial" >nul 2>nul
if errorlevel 1 (
  echo Instaluje pyserial z folderu wheels...
  %PY% -m pip install --no-index --find-links wheels pyserial || %PY% -m pip install pyserial
)
%PY% battery_server.py
pause
