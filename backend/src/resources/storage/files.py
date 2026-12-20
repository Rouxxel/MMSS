"""
#############################################################################
### File storage
###
### @file files.py
### @author Sebastian Russo
### @date 2026
#############################################################################

Path layout under DATA_DIR and a confined streaming writer. Paths are built only
from server-generated IDs. Every path is resolved and checked against the allowed
root (see secure_file_io.set_allowed_root).
"""

#Native imports
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import BinaryIO

#Other files imports
from src.core_specs.configuration.settings import get_settings
from src.utils.secure_file_io import PathSecurityError, get_allowed_root

_SAFE_ID = re.compile(r"^[a-z]{3}_[0-9A-HJKMNP-TV-Z]{26}$")


class UploadTooLarge(Exception):
    """Raised by stream_to_file when the byte cap is exceeded."""


def data_root() -> Path:
    """Resolved DATA_DIR."""
    return Path(get_settings().data_dir).resolve()


def _confined(path: Path) -> Path:
    """Resolve ``path`` and make sure it is inside DATA_DIR (and the allowed root when set)."""
    resolved = path.resolve()
    root = data_root()
    if root != resolved and root not in resolved.parents:
        raise PathSecurityError(f"path escapes the data directory: {path}")
    allowed = get_allowed_root()
    if allowed is not None and allowed != resolved and allowed.resolve() not in resolved.parents:
        raise PathSecurityError(f"path escapes the allowed root: {path}")
    return resolved


def require_safe_id(value: str) -> str:
    """Only server-generated IDs may become path parts."""
    if not _SAFE_ID.match(value):
        raise PathSecurityError("unsafe identifier for a path")
    return value


def session_dir(session_id: str) -> Path:
    """sessions/{session_id}/"""
    return _confined(data_root() / "sessions" / require_safe_id(session_id))


def video_path(session_id: str) -> Path:
    """sessions/{session_id}/video/redacted.webm, the stored (redacted WebM/VP8) video."""
    return _confined(session_dir(session_id) / "video" / "redacted.webm")


def original_upload_path(session_id: str) -> Path:
    """sessions/{session_id}/video/original.upload, the raw upload kept only until it is prepared."""
    return _confined(session_dir(session_id) / "video" / "original.upload")


def discard_upload(session_id: str) -> None:
    """Delete the raw upload and the stored video path (preparation failed or went stale)."""
    original_upload_path(session_id).unlink(missing_ok=True)
    video_path(session_id).unlink(missing_ok=True)


def delete_run_files(session_id: str, run_id: str) -> None:
    """Remove the files of one run (retention sweep). Missing directory is fine."""
    target = _confined(session_dir(session_id) / "runs" / require_safe_id(run_id))
    if target.exists():
        shutil.rmtree(target)


def stream_to_file(dest: Path, source: BinaryIO, max_bytes: int, chunk_size: int = 1024 * 1024) -> int:
    """
    Copy ``source`` to ``dest`` in chunks, never exceeding ``max_bytes``.

    Writes to a temp file in the same directory and renames it into place, so a
    failed or oversized upload leaves nothing behind. Returns the byte count.
    """
    dest = _confined(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), suffix=".part")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = source.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLarge()
                out.write(chunk)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return total


def delete_session_files(session_id: str) -> None:
    """Remove the whole session directory. Missing directory is fine."""
    target = session_dir(session_id)
    if target.exists():
        shutil.rmtree(target)
