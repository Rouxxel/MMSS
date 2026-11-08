"""
#############################################################################
### OpenAPI exporter
###
### @file export_openapi.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Writes the FastAPI OpenAPI schema to contracts/openapi.json at the repo root.
The frontend generates its TypeScript types from that file. Output is sorted and
stable so diffs show only real contract changes.

Run from backend/:  python scripts/export_openapi.py
"""

#Native imports
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

#Other files imports
from main import app  # noqa: E402  pylint: disable=wrong-import-position

OUTPUT_PATH = BACKEND_DIR.parent / "contracts" / "openapi.json"


def render_schema() -> str:
    """The OpenAPI schema as stable JSON text."""
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    """Write the schema file."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_schema(), encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT_PATH}")  # CLI script output, not application logging


if __name__ == "__main__":
    main()
