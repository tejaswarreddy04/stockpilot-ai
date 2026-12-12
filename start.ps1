# StockPilot AI - single start command (Windows PowerShell)
# Usage: .\start.ps1        Stop: .\stop.ps1   (or Ctrl+C in each server window)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
Write-Host "StockPilot AI - LOW RESOURCE mode (single workers, scheduled scans only)"
if (-not (Test-Path "backend\.venv")) { Write-Host "Creating backend venv..."; python -m venv backend\.venv }
& backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
if (-not (Test-Path "frontend\node_modules")) { Write-Host "Installing frontend deps..."; Push-Location frontend; npm.cmd install; Pop-Location }
Write-Host "Backend  -> http://127.0.0.1:8000/api/health"
Write-Host "Frontend -> http://127.0.0.1:5173"
Write-Host "First run: open the frontend and create the owner account (or: cd backend; .\.venv\Scripts\python.exe -m app.manage create-owner)"
$be = Start-Process -FilePath "backend\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000","--workers","1" -WorkingDirectory "$PSScriptRoot\backend" -PassThru
Push-Location frontend; npm.cmd run dev; Pop-Location
Stop-Process -Id $be.Id -ErrorAction SilentlyContinue
