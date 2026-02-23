# PowerShell script to run Activity Intelligence app

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Activity Intelligence - Push-up Tracker" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Starting the app with camera..." -ForegroundColor Yellow
Write-Host ""
Write-Host "Controls:" -ForegroundColor Green
Write-Host "  - Press 'q' to quit and see session summary" -ForegroundColor White
Write-Host "  - Press 'r' to reset rep counter" -ForegroundColor White
Write-Host "  - Press 'ESC' to close window" -ForegroundColor White
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# Activate virtual environment
& ".\venv\Scripts\Activate.ps1"

# Run the app with default settings (you can modify --weight value)
python -m activity_intelligence.app.cli --camera --weight 58

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Session ended. Thank you for using Activity Intelligence!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Read-Host "Press Enter to exit"
