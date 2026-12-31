"""Shared test fixtures."""

from __future__ import annotations

import gc
import os
import tempfile
from pathlib import Path

import pytest


def pytest_collection_finish(session: pytest.Session) -> None:
    """Freeze the objects of the collection. pytest forces 5 full GC collections
    after the last test, and these collections then scan only the objects of the tests."""
    gc.freeze()


@pytest.fixture
def tmp_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A new empty directory in the base directory of pytest, made by one mkdir.
    The tmp_path of pytest lists all the directories of the earlier tests for each test."""
    return Path(tempfile.mkdtemp(dir=tmp_path_factory.getbasetemp()))


@pytest.fixture(autouse=True)
def _stub_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """All tests get a deterministic API key + isolated CWD so dotenv reads don't leak."""
    monkeypatch.setenv("VASTAI_API_TOKEN", "test-token-123")
    monkeypatch.delenv("VASTRUN_REGISTRY_USERNAME", raising=False)
    monkeypatch.delenv("VASTRUN_REGISTRY_TOKEN", raising=False)
    monkeypatch.setattr("vastrun_kit.client_config.PACKAGE_ENV", tmp_path / "_no_pkg.env")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg_cache"))
