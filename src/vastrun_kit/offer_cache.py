"""The offer rows that `vastrun-search` lists, saved for `vastrun-provision`.

Vast.ai returns a different slice of offers on each search (docs/vastai-cli-quirks.md),
so a new search in vastrun-provision can miss the offer that vastrun-search listed
seconds before. vastrun-search saves each row that it lists, and vastrun-provision
reads the row of its offer. One file per offer: concurrent searches keep their rows.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from . import config


def cache_dir() -> Path:
    """`$XDG_CACHE_HOME/vastrun-kit/offers`, by default `~/.cache/vastrun-kit/offers`."""
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "vastrun-kit" / "offers"


def save_offers(rows: list[dict]) -> None:
    """Write each row to `<id>.json`, and delete the files older than the TTL.
    On a disk error, print a warning: vastrun-provision then searches Vast.ai again."""
    d = cache_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        _delete_old_files(d)
        for row in (r for r in rows if isinstance(r.get("id"), int)):
            tmp = d / f".{row['id']}.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(row))
            os.replace(tmp, d / f"{row['id']}.json")
    except OSError as e:
        print(f"Warning: cannot save the offers for vastrun-provision ({e}).", file=sys.stderr)


def load_offer(offer_id: int) -> dict | None:
    """The row of `offer_id` that vastrun-search saved less than the TTL ago, else None."""
    p = cache_dir() / f"{offer_id}.json"
    try:
        if time.time() - p.stat().st_mtime > config.OFFER_CACHE_TTL_SECONDS:
            return None
        row = json.loads(p.read_text())
    except (OSError, ValueError):
        return None
    return row if isinstance(row, dict) and row.get("id") == offer_id else None


def _delete_old_files(d: Path) -> None:
    oldest = time.time() - config.OFFER_CACHE_TTL_SECONDS
    for p in d.iterdir():
        try:
            if p.stat().st_mtime < oldest:
                p.unlink()
        except FileNotFoundError:  # another vastrun-search deleted it first
            pass
