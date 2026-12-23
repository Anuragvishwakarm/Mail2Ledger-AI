@echo off
REM Double-click to start the Mail2Ledger website (address = FRONTEND_URL in backend\.env).
cd /d "%~dp0"
call npm run dev
pause
