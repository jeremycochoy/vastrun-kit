"""Tests for the test suite itself (issue #46): one command runs all the tests, fast.

The suite must end in 5 s on a loaded machine. A wall-clock limit is unstable on
such a machine, thus these tests guard the settings that remove work instead:
- pytest loads no anyio plugin. vastai needs anyio, and no test is async.
- The objects of the collection are frozen. Thus the 5 full GC collections that
  pytest forces after the last test do not scan them.
- `tmp_path` is one mkdir, and each test still gets a new empty CWD.
"""

from __future__ import annotations

import gc
import re
import tomllib
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent


def _readme_test_commands() -> list[str]:
    section = (_REPO / "README.md").read_text().split("\n## Testing\n", 1)[1].split("\n## ", 1)[0]
    block = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    assert block, "README.md: the Testing section has no bash block"
    lines = (line.split("#", 1)[0].strip() for line in block.group(1).splitlines())
    return [line for line in lines if line]


def test_readme_gives_one_command_that_runs_all_the_tests() -> None:
    assert _readme_test_commands() == ["uv run pytest tests/"]


def test_each_pytest_marker_has_a_test() -> None:
    ini = tomllib.loads((_REPO / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]
    names = [m.split(":", 1)[0].strip() for m in ini.get("markers", [])]
    tests = "".join(p.read_text() for p in (_REPO / "tests").glob("test_*.py"))
    assert [n for n in names if f"pytest.mark.{n}" not in tests] == []


def test_pytest_loads_no_anyio_plugin(pytestconfig: pytest.Config) -> None:
    assert not pytestconfig.pluginmanager.has_plugin("anyio")


def test_objects_of_the_collection_are_frozen() -> None:
    assert gc.is_tracked(_readme_test_commands)
    assert not any(o is _readme_test_commands for o in gc.get_objects())


@pytest.mark.parametrize("run", [1, 2])
def test_each_test_gets_a_new_empty_cwd(
    run: int, tmp_path: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    assert Path.cwd() == tmp_path
    assert tmp_path.parent == tmp_path_factory.getbasetemp()
    assert list(tmp_path.iterdir()) == []
    (tmp_path / "used").write_text(str(run))
