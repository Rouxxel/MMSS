@echo off
REM MMSS backend - local development setup and start (Windows).
REM Run from backend\. Docker Compose is the recommended way to run the whole stack;
REM this script is for working on the backend code directly.

echo MMSS backend - local development
echo ================================

python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed. MMSS needs Python 3.12.
    pause
    exit /b 1
)
python --version

if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)
call venv\Scripts\activate.bat

echo Installing dependencies (CPU-only PyTorch, this can take a while)...
pip install -r requirements-dev.txt

if not exist ".env" (
    echo Creating .env from .env.example - review the values before running.
    copy .env.example .env
)

if not exist "logs" mkdir logs
if not exist "data" mkdir data
if not exist "models" mkdir models

if not exist "models\yunet.onnx" (
    echo Downloading the face model used for redaction...
    python scripts\download_weights.py --dest models
)
if not exist "models\rf-detr-nano.pth" (
    echo Downloading the person detector, about 370 MB...
    python scripts\download_weights.py --dest models --detector
)

echo.
echo What do you want to start?
echo 1. API (python main.py)
echo 2. Worker (python worker.py)
echo 3. Tests (pytest)
echo 4. Whole stack with Docker Compose (from the repository root)
set /p choice="Enter choice (1-4): "

if "%choice%"=="1" (
    python main.py
) else if "%choice%"=="2" (
    python worker.py
) else if "%choice%"=="3" (
    python -m pytest -q
) else if "%choice%"=="4" (
    pushd ..
    docker compose up --build db api worker
    popd
) else (
    echo Invalid choice.
)
pause
