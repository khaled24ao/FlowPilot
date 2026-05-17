@echo off
title OrbitAI - Launcher
echo ==========================================
echo       Launching OrbitAI Browser Agent      
echo ==========================================
echo.

:: Start FastAPI Backend
echo [1/3] Starting FastAPI Backend on http://localhost:8000...
cd backend
start "OrbitAI Backend Server" cmd /c "venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
cd ..

:: Start React Frontend
echo [2/3] Starting Vite React Frontend on http://localhost:5173...
cd frontend
start "OrbitAI Frontend Server" cmd /c "npm run dev"
cd ..

:: Open Browser
echo [3/3] Launching Web Interface...
timeout /t 5 >nul
start http://localhost:5173

echo.
echo ==========================================
echo OrbitAI is now running!
echo Backend Console: Check "OrbitAI Backend Server" window
echo Frontend Console: Check "OrbitAI Frontend Server" window
echo ==========================================
pause
