@echo off
rem Starts the laptop engine (if it is not running yet) and the fake Android phone, connected to each other.
cd /d "%~dp0"
set ANDROID_HOME=%~dp0tools\sdk
set ANDROID_AVD_HOME=%~dp0tools\avd
curl -s -m 2 http://127.0.0.1:8756/health >nul 2>&1 || start "Reality Check engine" "%~dp0start-engine.bat"
"%ANDROID_HOME%\platform-tools\adb.exe" devices | "%SystemRoot%\System32\find.exe" "emulator-" >nul || start "Fake phone" /min "%ANDROID_HOME%\emulator\emulator.exe" -avd rc -no-boot-anim -gpu host -cores 6 -memory 4096
echo Waiting for the fake phone to start. This takes about a minute.
"%ANDROID_HOME%\platform-tools\adb.exe" wait-for-device
:wait
"%ANDROID_HOME%\platform-tools\adb.exe" shell getprop sys.boot_completed 2>nul | "%SystemRoot%\System32\find.exe" "1" >nul
if errorlevel 1 (ping -n 3 127.0.0.1 >nul & goto wait)
"%ANDROID_HOME%\platform-tools\adb.exe" reverse tcp:8756 tcp:8756
echo.
echo Ready. Keep the engine window open while you use the phone.
pause
