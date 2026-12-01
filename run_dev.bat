@echo off
REM Developer mode: API on :8000 (auto-reload) + Vite dev server on :5173
cd /d "%~dp0"
call .venv\Scripts\activate.bat
start "API" cmd /k python -m uvicorn backend.main:create_app --factory --reload --port 8000
cd frontend
start "UI" cmd /k npm run dev
start "" http://localhost:5173
