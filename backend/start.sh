#!/bin/bash
# MMSS backend - local development setup and start (Linux and macOS).
# Run from backend/. Docker Compose is the recommended way to run the whole stack;
# this script is for working on the backend code directly.
set -e

echo "MMSS backend - local development"
echo "================================"

if ! command -v python3 &> /dev/null; then
    echo "Python 3 is not installed. MMSS needs Python 3.12."
    exit 1
fi
echo "Python found: $(python3 --version)"

if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi
source venv/bin/activate

echo "Installing dependencies (CPU-only PyTorch, this can take a while)..."
pip install -r requirements-dev.txt

if [ ! -f ".env" ]; then
    echo "Creating .env from .env.example - review the values before running."
    cp .env.example .env
fi

mkdir -p logs data models

if [ ! -f "models/yunet.onnx" ]; then
    echo "Downloading the face model used for redaction..."
    python scripts/download_weights.py --dest models
fi
if [ ! -f "models/rf-detr-nano.pth" ]; then
    echo "Downloading the person detector (about 370 MB)..."
    python scripts/download_weights.py --dest models --detector
fi

echo ""
echo "What do you want to start?"
echo "1. API (python main.py)"
echo "2. Worker (python worker.py)"
echo "3. Tests (pytest)"
echo "4. Whole stack with Docker Compose (from the repository root)"
read -p "Enter choice (1-4): " choice

case $choice in
    1) python main.py ;;
    2) python worker.py ;;
    3) python -m pytest -q ;;
    4) (cd .. && docker compose up --build db api worker) ;;
    *) echo "Invalid choice."; exit 1 ;;
esac
