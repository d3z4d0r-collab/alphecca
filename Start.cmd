@echo off
rem altair starten — Windows 11. Kein Python installiert? Dann sagt es das deutlich.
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

if "%~1"=="" (
  echo [altair] Telegram-Bridge startet. Token muss in ALTAIR_TG_TOKEN stehen.
  %PY% -m altair.telegram
) else (
  %PY% -m altair %*
)
if errorlevel 1 pause
endlocal
