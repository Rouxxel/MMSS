"""
#############################################################################
### Import boundary tests
###
### @file test_import_boundaries.py
### @author Sebastian Russo
### @date 2026
#############################################################################

The pure packages (zones, events, incidents, investigation) do no I/O and never import the LLM,
database, web framework, OpenCV, file storage or services. This keeps deterministic
rules independent of probabilistic code (see SAFETY_AND_PRIVACY section 7).
"""

#Native imports
import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
PURE_PACKAGES = ["zones", "events", "incidents", "investigation", "alerts"]
FORBIDDEN_PREFIXES = (
    "src.llm", "src.agents", "src.orchestration", "src.resources", "src.services", "src.api_endpoints",
    "src.jobs", "src.pipeline", "src.video", "src.perception", "src.redaction",  #Except ALLOWED_PURE below
    "cv2", "sqlalchemy", "fastapi", "starlette", "requests", "httpx", "psycopg", "torch", "rfdetr", "openai",
    "socket", "subprocess",
)


#Pure modules that live in perception/ (plan B5.2, B5.7) but may be used by the pure packages
ALLOWED_PURE = {"src.perception.confirmation", "src.perception.association"}
PURE_PERCEPTION_MODULES = ["confirmation.py", "association.py"]


@pytest.mark.parametrize("module", PURE_PERCEPTION_MODULES)
def test_pure_perception_modules_import_only_pure_code(module):
    """confirmation.py and association.py do no I/O and import no models, OpenCV or framework code."""
    names = imported_modules(SRC / "perception" / module)
    assert not {n for n in names if n.startswith(FORBIDDEN_PREFIXES) and n not in ALLOWED_PURE
                and n != "src.redaction.types"}, names  #PixelBox is a plain dataclass


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("package", PURE_PACKAGES)
def test_pure_packages_have_no_forbidden_imports(package):
    offenders = []
    for path in (SRC / package).rglob("*.py"):
        for name in imported_modules(path):
            if name in ALLOWED_PURE:
                continue
            if name.startswith(FORBIDDEN_PREFIXES):
                offenders.append(f"{path.relative_to(SRC)} imports {name}")
    assert offenders == []


@pytest.mark.parametrize("package", PURE_PACKAGES)
def test_pure_packages_do_not_open_files(package):
    offenders = []
    for path in (SRC / package).rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "open(" in text or "Path(" in text or "read_text(" in text:
            offenders.append(str(path.relative_to(SRC)))
    assert offenders == []
