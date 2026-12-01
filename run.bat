@echo off
REM Starts backend + built dashboard on http://127.0.0.1:8000
cd /d "%~dp0"
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:8000
python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000
pause
