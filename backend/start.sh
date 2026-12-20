#!/bin/bash
# MMSS backend - local development setup and start (macOS and Linux).
# Docker Compose is the recommended way to run the whole stack;
# this script is for working on the backend code directly.
#
#   ./start.sh               set up, then choose what to start
#   ./start.sh --setup-only  set up and exit (venv, dependencies, weights, test database, migrations)
#
# Every step is skipped when it is already done, so running it again is quick.
set -e
cd "$(dirname "$0")"

SETUP_ONLY=0
if [ "${1:-}" = "--setup-only" ]; then
    SETUP_ONLY=1
fi

echo "MMSS backend - local development"
echo "================================"

# --- Python: prefer python3.12, fall back to python3 ---
if command -v python3.12 &> /dev/null; then
    PYTHON=python3.12
elif command -v python3 &> /dev/null; then
    PYTHON=python3
else
    echo "Python 3 is not installed. MMSS needs Python 3.12."
    exit 1
fi
echo "Python found: $($PYTHON --version)"

# --- Virtual environment (venv/bin on macOS and Linux, venv/Scripts under Git Bash on Windows) ---
venv_python() {
    if [ -x venv/bin/python ]; then
        echo venv/bin/python
    elif [ -x venv/Scripts/python.exe ]; then
        echo venv/Scripts/python.exe
    fi
}
if [ -n "$(venv_python)" ]; then
    echo "Virtual environment already present: venv"
else
    echo "Creating virtual environment in venv..."
    "$PYTHON" -m venv venv
fi
VENV_PY="$(venv_python)"
if [ -z "$VENV_PY" ]; then
    echo "Could not find the Python interpreter inside venv."
    exit 1
fi

# --- Dependencies: reinstall only when requirements*.txt changed ---
REQ_MARKER=venv/.requirements.sha
REQ_NEW="$("$VENV_PY" -c "import hashlib,pathlib;print(hashlib.sha256(b''.join(pathlib.Path(p).read_bytes().replace(b'\r\n',b'\n') for p in ('requirements.txt','requirements-dev.txt'))).hexdigest())" | tr -d '\r')"
REQ_OLD=""
if [ -f "$REQ_MARKER" ]; then
    REQ_OLD="$(tr -d '\r\n' < "$REQ_MARKER")"
fi
if [ "$REQ_NEW" = "$REQ_OLD" ]; then
    echo "Dependencies already present, requirements unchanged."
else
    echo "Installing dependencies (CPU-only PyTorch, the first run downloads 1-2 GB and takes a while)..."
    "$VENV_PY" -m pip install -r requirements-dev.txt
    # rfdetr pulls in the GUI build of OpenCV; keep only the headless build, as the Dockerfile and CI do.
    "$VENV_PY" -m pip uninstall -y opencv-python
    "$VENV_PY" -m pip install --force-reinstall --no-deps opencv-python-headless==5.0.0.93
    echo "$REQ_NEW" > "$REQ_MARKER"
fi

# --- Settings ---
if [ -f ".env" ]; then
    echo ".env already present, left unchanged."
else
    echo "Creating .env from .env.example - review the values before running."
    cp .env.example .env
fi

mkdir -p logs data models

# --- Model weights ---
if [ -f "models/yunet.onnx" ]; then
    echo "Face model already present: models/yunet.onnx"
else
    echo "Downloading the face model used for redaction..."
    "$VENV_PY" scripts/download_weights.py --dest models
fi
if [ -f "models/rf-detr-nano.pth" ]; then
    echo "Person detector already present: models/rf-detr-nano.pth"
else
    echo "Downloading the person detector (about 370 MB)..."
    "$VENV_PY" scripts/download_weights.py --dest models --detector
fi

# --- Test database: docker compose --profile test, from the repository root ---
if ! docker info > /dev/null 2>&1; then
    echo "Docker is not running. Start Docker, then run this script again."
    echo "The test database is the db-test service: docker compose --profile test up -d db-test"
    exit 1
fi
(cd .. && docker compose --profile test up -d db-test)
echo "Waiting for the test database..."
tries=0
until (cd .. && docker compose --profile test exec -T db-test pg_isready -U mmss -d mmss_test) > /dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 30 ]; then
        echo "The test database did not become ready within 30 seconds."
        exit 1
    fi
    sleep 1
done
echo "Test database ready on 127.0.0.1:55432"

# --- Migrations ---
"$VENV_PY" -m alembic upgrade head

echo ""
echo "Setup complete."
if [ "$SETUP_ONLY" = "1" ]; then
    exit 0
fi

echo ""
echo "What do you want to start?"
echo "1. API (python main.py)"
echo "2. Worker (python worker.py)"
echo "3. Tests (pytest)"
echo "4. Whole stack with Docker Compose (from the repository root)"
read -p "Enter choice (1-4): " choice

case $choice in
    1) "$VENV_PY" main.py ;;
    2) "$VENV_PY" worker.py ;;
    3) "$VENV_PY" -m pytest -q ;;
    4) (cd .. && docker compose up --build db api worker) ;;
    *) echo "Invalid choice."; exit 1 ;;
esac
