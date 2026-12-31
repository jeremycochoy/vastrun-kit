"""Tests for the fixtures of tests/conftest.py (issue #46).

`tmp_path` is one mkdir, and each test still gets a new empty CWD.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.mark.parametrize("run", [1, 2])
def test_each_test_gets_a_new_empty_cwd(
    run: int, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    assert Path.cwd() == tmp_path
    assert tmp_path.parent == tmp_path_factory.getbasetemp()
    assert list(tmp_path.iterdir()) == []
    (tmp_path / "used").write_text(str(run))
