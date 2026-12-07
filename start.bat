@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")

%PY% -m pip install -q -r requirements.txt || goto :fail

start "" http://127.0.0.1:5000
%PY% app.py
goto :eof

:fail
echo Failed to install the Python dependencies. Check that Python 3 is installed.
pause
exit /b 1
