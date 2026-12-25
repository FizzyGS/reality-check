@echo off
rem One-time setup: installs what the engine needs and downloads the models (several GB).
cd /d "%~dp0"
py -3.12 -m venv engine\.venv || goto failed
engine\.venv\Scripts\python.exe -m pip install torch==2.14.1 torchvision==0.29.1 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu126 || goto failed
engine\.venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
engine\.venv\Scripts\python.exe tools\get_models.py || goto failed
echo.
echo Done. Start the engine with start-engine.bat
pause
exit /b 0
:failed
echo.
echo Setup stopped. Read the message above, then run setup.bat again.
pause
exit /b 1
