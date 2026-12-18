@echo off
rem alphecca Dashboard im Browser — Windows 11. Doppelklick, fertig.
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [FEHLER] Python 3.11+ nicht gefunden.
  echo Installieren: https://www.python.org/downloads/windows/  ^(Haken bei "Add to PATH"^)
  pause
  exit /b 2
)

%PY% -m alphecca serve --offen %*
if errorlevel 1 (
  echo.
  echo Der Server wurde beendet. Nochmal starten: Dashboard.cmd
  pause
)
endlocal
