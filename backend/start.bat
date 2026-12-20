@echo off
REM MMSS backend - local development setup and start (Windows).
REM Docker Compose is the recommended way to run the whole stack;
REM this script is for working on the backend code directly.
REM
REM   start.bat               set up, then choose what to start
REM   start.bat --setup-only  set up and exit (venv, dependencies, weights, test database, migrations)
REM
REM Every step is skipped when it is already done, so running it again is quick.

setlocal EnableExtensions
cd /d "%~dp0"

set "SETUP_ONLY=0"
if /i "%~1"=="--setup-only" set "SETUP_ONLY=1"

echo MMSS backend - local development
echo ================================

REM --- Python: prefer the launcher with 3.12, fall back to python on PATH ---
set "PYTHON="
py -3.12 --version >nul 2>&1
if not errorlevel 1 set "PYTHON=py -3.12"
if not defined PYTHON (
    python --version >nul 2>&1
    if not errorlevel 1 set "PYTHON=python"
)
if not defined PYTHON (
    echo Python is not installed. MMSS needs Python 3.12.
    goto fail
)
%PYTHON% --version

REM --- Virtual environment ---
set "VENV_PY=venv\Scripts\python.exe"
if exist "%VENV_PY%" (
    echo Virtual environment already present: venv
) else (
    echo Creating virtual environment in venv...
    %PYTHON% -m venv venv
    if errorlevel 1 goto fail
)

REM --- Dependencies: reinstall only when requirements*.txt changed ---
set "REQ_MARKER=venv\.requirements.sha"
"%VENV_PY%" -c "import hashlib,pathlib;print(hashlib.sha256(b''.join(pathlib.Path(p).read_bytes().replace(b'\r\n',b'\n') for p in ('requirements.txt','requirements-dev.txt'))).hexdigest())" > "venv\.requirements.new"
if errorlevel 1 goto fail
set "REQ_NEW="
set "REQ_OLD="
set /p REQ_NEW=<"venv\.requirements.new"
if exist "%REQ_MARKER%" set /p REQ_OLD=<"%REQ_MARKER%"
if "%REQ_NEW%"=="%REQ_OLD%" (
    echo Dependencies already present, requirements unchanged.
    del "venv\.requirements.new" >nul 2>&1
    goto deps_done
)
echo Installing dependencies - CPU-only PyTorch, the first run downloads 1-2 GB and takes a while...
"%VENV_PY%" -m pip install -r requirements-dev.txt
if errorlevel 1 goto fail
REM rfdetr pulls in the GUI build of OpenCV; keep only the headless build, as the Dockerfile and CI do.
"%VENV_PY%" -m pip uninstall -y opencv-python
if errorlevel 1 goto fail
"%VENV_PY%" -m pip install --force-reinstall --no-deps opencv-python-headless==5.0.0.93
if errorlevel 1 goto fail
move /y "venv\.requirements.new" "%REQ_MARKER%" >nul
:deps_done
call venv\Scripts\activate.bat

REM --- Settings ---
if exist ".env" (
    echo .env already present, left unchanged.
) else (
    echo Creating .env from .env.example - review the values before running.
    copy .env.example .env >nul
)

if not exist "logs" mkdir logs
if not exist "data" mkdir data
if not exist "models" mkdir models

REM --- Model weights ---
if exist "models\yunet.onnx" (
    echo Face model already present: models\yunet.onnx
) else (
    echo Downloading the face model used for redaction...
    "%VENV_PY%" scripts\download_weights.py --dest models
    if errorlevel 1 goto fail
)
if exist "models\rf-detr-nano.pth" (
    echo Person detector already present: models\rf-detr-nano.pth
) else (
    echo Downloading the person detector, about 370 MB...
    "%VENV_PY%" scripts\download_weights.py --dest models --detector
    if errorlevel 1 goto fail
)

REM --- Test database: docker compose --profile test, from the repository root ---
docker info >nul 2>&1
if errorlevel 1 (
    echo Docker is not running. Start Docker Desktop, then run this script again.
    echo The test database is the db-test service: docker compose --profile test up -d db-test
    goto fail
)
pushd ..
docker compose --profile test up -d db-test
if errorlevel 1 (
    popd
    goto fail
)
echo Waiting for the test database...
set /a "DB_TRIES=0"
:wait_db
docker compose --profile test exec -T db-test pg_isready -U mmss -d mmss_test >nul 2>&1
if not errorlevel 1 goto db_ready
set /a "DB_TRIES+=1"
if %DB_TRIES% geq 30 (
    popd
    echo The test database did not become ready within 30 seconds.
    goto fail
)
REM ping waits about one second and works even when stdin is redirected (timeout does not).
ping -n 2 127.0.0.1 >nul
goto wait_db
:db_ready
popd
echo Test database ready on 127.0.0.1:55432

REM --- Migrations ---
"%VENV_PY%" -m alembic upgrade head
if errorlevel 1 goto fail

echo.
echo Setup complete.
if "%SETUP_ONLY%"=="1" exit /b 0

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
exit /b 0

:fail
echo.
echo Setup failed - see the messages above.
if "%SETUP_ONLY%"=="0" pause
exit /b 1
