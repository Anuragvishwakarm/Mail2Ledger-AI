@echo off
REM Double-click (or type .\start-all.bat in PowerShell) to start everything:
REM backend API, website and worker, each in its own window. Close those windows to stop.
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\activate.bat" (
  echo Could not find backend\.venv. Do the first-time setup in README.md first.
  pause
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo Could not find frontend\node_modules. Run "npm install" in the frontend folder first.
  pause
  exit /b 1
)
if not exist "backend\.env" (
  echo Could not find backend\.env. Copy backend\.env.example to backend\.env and fill it in.
  pause
  exit /b 1
)
echo Starting Mail2Ledger AI...
start "Mail2Ledger - backend" /D "%~dp0backend" cmd /k start-backend.bat
timeout /t 5 /nobreak >nul
start "Mail2Ledger - worker" /D "%~dp0backend" cmd /k start-worker.bat
start "Mail2Ledger - website" /D "%~dp0frontend" cmd /k start-frontend.bat
echo Waiting for the website to start...
timeout /t 15 /nobreak >nul
set "FRONTEND_URL="
for /f "usebackq tokens=1,* delims==" %%a in ("backend\.env") do if /i "%%a"=="FRONTEND_URL" set "FRONTEND_URL=%%b"
if defined FRONTEND_URL start "" %FRONTEND_URL%
echo.
echo Done. Three windows are open: backend, worker and website. Keep them open while you use the app.
echo To stop, close those three windows.
pause
