# PowerShell script to run all tests for Activity Intelligence

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Activity Intelligence - Running Tests" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Activate virtual environment
& ".\venv\Scripts\Activate.ps1"

# Run pytest with verbose output
Write-Host "Running all tests..." -ForegroundColor Yellow
pytest tests/ -v

# Check if tests passed
if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host " All tests passed successfully!" -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Red
    Write-Host " Some tests failed! Please check the output above." -ForegroundColor Red
    Write-Host "============================================================" -ForegroundColor Red
}

Write-Host ""
Read-Host "Press Enter to continue"
