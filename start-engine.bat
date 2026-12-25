@echo off
cd /d "%~dp0"
rem Forward the engine to a phone connected by USB, if there is one.
if exist tools\sdk\platform-tools\adb.exe tools\sdk\platform-tools\adb.exe reverse tcp:8756 tcp:8756 >nul 2>&1
curl -s -m 3 http://127.0.0.1:8756/health >nul 2>&1
if not errorlevel 1 (
  echo Reality Check is already running in another window. You can close this one.
  pause
  exit /b
)
echo Reality Check engine is starting, about one minute. Leave this window open.
engine\.venv\Scripts\python.exe engine\server.py %*
pause
