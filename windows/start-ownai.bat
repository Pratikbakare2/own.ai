@echo off
setlocal
cd /d "%~dp0"
echo Starting own.ai Windows setup...
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or 3.12 is required. Install it from https://www.python.org/downloads/windows/ and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist .venv (
  py -3.11 -m venv .venv 2>nul || py -3.12 -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check the error above.
  pause
  exit /b 1
)
start "own.ai server" /min cmd /c "call .venv\Scripts\activate.bat ^& python app.py"
timeout /t 3 >nul
start http://127.0.0.1:7860
echo own.ai is running locally. Keep the server window open.
pause
