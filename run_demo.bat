@echo off
setlocal
cd /d "%~dp0"

if not exist "data\demo_sandbox\demo_school.db" (
    echo Seeding isolated Fuleswari EduPortal demo sandbox...
    python scripts\seed_demo_sandbox.py
    if errorlevel 1 (
        echo Failed to seed demo sandbox.
        pause
        exit /b 1
    )
)

set "TT_DB=data\demo_sandbox\demo_school.db"
set "PORT=8001"
echo Starting isolated Fuleswari EduPortal Demo Sandbox on http://127.0.0.1:%PORT%/
echo (Production school.db is untouched; demo credentials password: DemoPass@2026)
python app.py
