@echo off
REM Double-click to start the Mail2Ledger worker (reads documents in the background).
REM Keep this window open while you use the app.
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
  echo Could not find .venv in %cd%
  echo Create it first: see README.md, "Start the backend".
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
python manage.py worker_check
echo.
python manage.py run_worker
echo.
echo The worker stopped. Copy the lines above if you need help.
pause
