@echo off
REM Batch script to run Activity Intelligence app

echo ============================================================
echo  Activity Intelligence - Push-up Tracker
echo ============================================================
echo.
echo Starting the app with camera...
echo.
echo Controls:
echo   - Press 'q' to quit and see session summary
echo   - Press 'r' to reset rep counter
echo   - Press 'ESC' to close window
echo.
echo ============================================================
echo.

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Run the app with default settings (you can modify --weight value)
python -m activity_intelligence.app.cli --camera --weight 58

echo.
echo ============================================================
echo  Session ended. Thank you for using Activity Intelligence!
echo ============================================================
echo.
pause
