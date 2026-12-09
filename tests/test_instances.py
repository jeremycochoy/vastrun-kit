from __future__ import annotations

import pytest

from vastrun_kit import errors, instances


def _page(rows: list[dict], next_token: str | None = None) -> dict:
    """One page of `vastai show instances-v1 --raw`."""
    return {"success": True, "instances": rows, "next_token": next_token,
            "total_instances": len(rows)}


def test_list_instances_calls_show_instances_v1(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []
    rows = [{"id": 1}, {"id": 2}]

    def fake(args, **kwargs):  # noqa: ANN001
        seen.append(args)
        return _page(rows)

    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", fake)
    assert instances.list_instances() == rows
    assert seen == [["show", "instances-v1", "--limit", "25"]]


def test_list_instances_reads_every_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """`--all` with `--raw` returns the first page only, so the kit follows next_token."""
    seen: list[list[str]] = []
    pages = {None: _page([{"id": 1}, {"id": 2}], "tok-2"), "tok-2": _page([{"id": 3}], None)}

    def fake(args, **kwargs):  # noqa: ANN001
        seen.append(args)
        token = args[args.index("--next-token") + 1] if "--next-token" in args else None
        return pages[token]

    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", fake)
    assert [r["id"] for r in instances.list_instances()] == [1, 2, 3]
    assert seen[1] == ["show", "instances-v1", "--limit", "25", "--next-token", "tok-2"]


def test_list_instances_stops_on_a_repeated_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw",
                        lambda args, **kw: _page([{"id": 1}], "same"))
    with pytest.raises(errors.VastaiCliError, match="repeated next_token"):
        instances.list_instances()


def test_list_instances_stops_after_max_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    """A chain of new tokens with no end raises: a destroy poll must never hang."""
    calls: list[list[str]] = []

    def fake(args, **kwargs):  # noqa: ANN001
        calls.append(args)
        if len(calls) > 10:
            raise AssertionError("list_instances has no page limit")
        return _page([{"id": len(calls)}], f"tok-{len(calls)}")

    monkeypatch.setattr(instances, "MAX_PAGES", 3)
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", fake)
    with pytest.raises(errors.VastaiCliError, match="3 pages"):
        instances.list_instances()
    assert len(calls) == 3


def test_list_instances_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", lambda args, **kw: _page([]))
    assert instances.list_instances() == []


def test_list_instances_rejects_a_payload_with_no_instances_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw",
                        lambda args, **kw: {"success": False, "msg": "deprecated"})
    with pytest.raises(errors.VastaiCliError, match="instances"):
        instances.list_instances()


def test_find_instance_returns_match(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"id": 1, "label": "a"}, {"id": 2, "label": "b"}, {"id": 3, "label": "c"}]
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", lambda args, **kw: _page(rows))
    assert instances.find_instance(2) == {"id": 2, "label": "b"}


def test_find_instance_missing_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"id": 1}, {"id": 2}]
    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", lambda args, **kw: _page(rows))
    assert instances.find_instance(999) is None


def test_find_instance_propagates_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(args, **kwargs):  # noqa: ANN001
        raise errors.VastaiCliError("CLI exploded")

    monkeypatch.setattr(instances.vastai_cli, "run_vastai_raw", boom)
    with pytest.raises(errors.VastaiCliError, match="CLI exploded"):
        instances.find_instance(1)
