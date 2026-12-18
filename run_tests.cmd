@echo off
rem Tests auf Windows laufen lassen — ohne Netz, ohne Abhängigkeiten.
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
  exit /b 2
)

%PY% -m unittest discover -s alphecca/tests -t . -v
if errorlevel 1 (
  echo TESTS ROT
  exit /b 1
)
echo.
echo Doctor gegen das Standard-Backend:
%PY% -m alphecca.doctor
endlocal
