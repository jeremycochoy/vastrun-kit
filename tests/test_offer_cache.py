"""Tests for the offer rows that vastrun-search saves for vastrun-provision (#30)."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from vastrun_kit import config, offer_cache

ROW = {"id": 8765432, "gpu_name": "RTX 4090", "dph_total": 0.43, "min_bid": 0.20}


def _age(offer_id: int, seconds: float) -> None:
    p = offer_cache.cache_dir() / f"{offer_id}.json"
    t = time.time() - seconds
    os.utime(p, (t, t))


def test_load_offer_gives_the_row_that_save_offers_wrote() -> None:
    offer_cache.save_offers([ROW, {**ROW, "id": 1}])
    assert offer_cache.load_offer(8765432) == ROW


def test_load_offer_is_none_for_an_offer_that_no_search_listed() -> None:
    offer_cache.save_offers([ROW])
    assert offer_cache.load_offer(1) is None


def test_load_offer_is_none_after_the_ttl() -> None:
    offer_cache.save_offers([ROW])
    _age(8765432, config.OFFER_CACHE_TTL_SECONDS + 1)
    assert offer_cache.load_offer(8765432) is None


def test_save_offers_deletes_the_rows_older_than_the_ttl() -> None:
    offer_cache.save_offers([ROW])
    _age(8765432, config.OFFER_CACHE_TTL_SECONDS + 1)
    offer_cache.save_offers([{**ROW, "id": 1}])
    assert not (offer_cache.cache_dir() / "8765432.json").exists()


def test_cache_dir_is_under_xdg_cache_home(tmp_path: Path) -> None:
    assert offer_cache.cache_dir() == tmp_path / "xdg_cache" / "vastrun-kit" / "offers"


def test_save_offers_warns_when_it_cannot_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    blocker = tmp_path / "a_file"
    blocker.write_text("")
    monkeypatch.setenv("XDG_CACHE_HOME", str(blocker))
    offer_cache.save_offers([ROW])
    assert "Warning" in capsys.readouterr().err
    assert offer_cache.load_offer(8765432) is None
