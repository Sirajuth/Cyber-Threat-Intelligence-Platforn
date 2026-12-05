"""Safe file storage and path traversal protection tests."""

from __future__ import annotations

import pytest

from app.services.file_storage import FileStorage, StorageError


def test_write_and_read_roundtrip(tmp_path):
    storage = FileStorage(tmp_path)
    storage.write_bytes("reports/test.txt", b"hello world")
    assert storage.read_bytes("reports/test.txt") == b"hello world"
    assert storage.exists("reports/test.txt")


def test_atomic_write(tmp_path):
    storage = FileStorage(tmp_path)
    path = storage.write_atomic("reports/doc.docx", b"docx-bytes")
    assert path.exists()
    assert storage.read_bytes("reports/doc.docx") == b"docx-bytes"
    # No temp files left behind.
    assert list((tmp_path / "reports").glob(".tmp-*")) == []


def test_path_traversal_rejected(tmp_path):
    storage = FileStorage(tmp_path)
    with pytest.raises(StorageError):
        storage.write_bytes("../../etc/passwd", b"malicious")


def test_absolute_escape_rejected(tmp_path):
    storage = FileStorage(tmp_path)
    with pytest.raises(StorageError):
        storage.write_bytes("/etc/passwd", b"malicious")


def test_unsafe_filename_rejected(tmp_path):
    storage = FileStorage(tmp_path)
    with pytest.raises(StorageError):
        storage._sanitize_name("../..")


def test_read_missing_file_raises(tmp_path):
    storage = FileStorage(tmp_path)
    with pytest.raises(StorageError):
        storage.read_bytes("nonexistent.txt")
