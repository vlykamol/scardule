@echo off
REM Batch script to run all tests for Activity Intelligence

echo ============================================================
echo  Activity Intelligence - Running Tests
echo ============================================================
echo.

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Run pytest with verbose output
echo Running all tests...
pytest tests/ -v

REM Check if tests passed
if %ERRORLEVEL% EQU 0 (
    echo.
    echo ============================================================
    echo  All tests passed successfully! ✓
    echo ============================================================
) else (
    echo.
    echo ============================================================
    echo  Some tests failed! Please check the output above.
    echo ============================================================
)

echo.
pause
