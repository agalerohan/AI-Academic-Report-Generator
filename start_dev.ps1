# Start AI Academic Report Generator (Local Development)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting FastAPI Backend on http://localhost:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; & '.\.venv\Scripts\alembic.exe' upgrade head; & '.\.venv\Scripts\uvicorn.exe' app.main:app --reload --host 0.0.0.0 --port 8000"

Write-Host "Starting React Vite Frontend on http://localhost:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host "Platform launching! Open http://localhost:5173 in your browser." -ForegroundColor Yellow
