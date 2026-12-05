"""Safe local file storage with path traversal protection."""

from __future__ import annotations

import os
import re
from pathlib import Path

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)


class StorageError(RuntimeError):
    """Raised for filesystem storage errors or unsafe paths."""


_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]")


class FileStorage:
    """Safe file storage rooted at a configured base directory.

    All paths are resolved and verified to remain within the storage root,
    defending against path traversal (PROMPT.md section 12).
    """

    def __init__(self, root: str | Path | None = None) -> None:
        if root is None:
            root = get_settings().storage_root
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def _sanitize_name(self, filename: str) -> str:
        """Sanitize a filename to a safe form."""
        base = os.path.basename(filename)
        base = _UNSAFE_FILENAME.sub("_", base)
        if not base or base in {".", ".."}:
            raise StorageError(f"Unsafe filename: {filename!r}")
        return base

    def _resolve_within_root(self, relative_path: str) -> Path:
        """Resolve relative_path and ensure it stays within the storage root."""
        candidate = (self._root / relative_path).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as exc:
            raise StorageError(
                f"Path escapes storage root: {relative_path!r}"
            ) from exc
        return candidate

    def write_bytes(self, relative_path: str, data: bytes) -> Path:
        """Write bytes to a path within the storage root."""
        target = self._resolve_within_root(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        logger.debug("file_written", path=str(target), size=len(data))
        return target

    def write_atomic(self, relative_path: str, data: bytes) -> Path:
        """Atomically write bytes via a temp file then os.replace."""
        import tempfile

        target = self._resolve_within_root(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(
            dir=str(target.parent), prefix=".tmp-", suffix=".part"
        )
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
        logger.debug("file_written_atomic", path=str(target), size=len(data))
        return target

    def read_bytes(self, relative_path: str) -> bytes:
        """Read bytes from a path within the storage root."""
        target = self._resolve_within_root(relative_path)
        if not target.is_file():
            raise StorageError(f"File not found: {relative_path!r}")
        return target.read_bytes()

    def exists(self, relative_path: str) -> bool:
        target = self._resolve_within_root(relative_path)
        return target.is_file()

    def delete(self, relative_path: str) -> None:
        """Delete a file within the storage root."""
        target = self._resolve_within_root(relative_path)
        if target.is_file():
            target.unlink()
            logger.debug("file_deleted", path=str(target))
