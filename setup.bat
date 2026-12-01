@echo off
REM AI Rescue Vision - one-time setup for Windows 10/11 (needs Python 3.11 and Node.js 18+)
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3.11 -m venv .venv) else (python -m venv .venv)
if not exist .venv\Scripts\activate.bat (echo Could not create the virtual environment. Install Python 3.11 from python.org and tick "Add to PATH". & pause & exit /b 1)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo pip install failed & pause & exit /b 1)
if not exist .env copy .env.example .env
if not exist models\yolov8n.pt echo WARNING: copy yolov8n.pt into the models\ folder before starting detection.
where npm >nul 2>nul || (echo Node.js not found - install from nodejs.org then re-run setup.bat & pause & exit /b 1)
cd frontend
call npm install
call npm run build
cd ..
echo.
echo Setup complete. Run run.bat to start the application.
pause
