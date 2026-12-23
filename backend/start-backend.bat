@echo off
REM Double-click to start the Mail2Ledger backend API (address = BACKEND_URL in backend\.env).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python check_env.py
if errorlevel 1 (
  echo Fix backend\.env first. Tip: python check_env.py --add
  pause
  exit /b 1
)
set "BACKEND_URL="
for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="BACKEND_URL" set "BACKEND_URL=%%b"
set "BACKEND_ADDRESS=%BACKEND_URL:http://=%"
set "BACKEND_ADDRESS=%BACKEND_ADDRESS:/=%"
python manage.py migrate
python manage.py runserver %BACKEND_ADDRESS%
pause
