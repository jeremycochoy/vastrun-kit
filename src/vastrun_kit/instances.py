"""Read-only enumeration of instances on the Vast.ai account.

Thin wrappers around `vastai show instances-v1 --raw`. The old `show instances`
endpoint (/api/v0/instances/) answers HTTP 410 since 2026-12, and the CLI then
prints nothing on stdout. `find_instance` walks the returned list; if
`list_instances` raises, the error propagates (callers like the provision CLI's
hardware-summary lookup catch and continue).
"""

from __future__ import annotations

from . import errors, vastai_cli

PAGE_LIMIT = 25  # the largest page that the API gives
MAX_PAGES = 400  # 10,000 rows; a longer chain of tokens is an API fault


def _page_rows(page: object) -> list[dict]:
    """The `instances` list of one page, or an error for any other payload."""
    if not isinstance(page, dict) or not isinstance(page.get("instances"), list):
        raise errors.VastaiCliError(
            f"`vastai show instances-v1` returned no instances list: {str(page)[:200]!r}"
        )
    return page["instances"]


def list_instances() -> list[dict]:
    """Return every instance row, page by page (may be empty).

    `--all` with `--raw` returns the first page only, so follow `next_token`.
    """
    rows: list[dict] = []
    seen_tokens: set[str] = set()
    token: str | None = None
    for _ in range(MAX_PAGES):
        args = ["show", "instances-v1", "--limit", str(PAGE_LIMIT)]
        if token:
            args += ["--next-token", token]
        page = vastai_cli.run_vastai_raw(args)
        rows.extend(_page_rows(page))
        token = page.get("next_token")
        if not token:
            return rows
        if token in seen_tokens:
            raise errors.VastaiCliError(f"`vastai show instances-v1` repeated next_token {token!r}")
        seen_tokens.add(token)
    raise errors.VastaiCliError(f"`vastai show instances-v1` gave a next_token after {MAX_PAGES} pages")


def find_instance(inst_id: int) -> dict | None:
    """Return the row whose `id == inst_id`, or None if absent. Raises propagate."""
    for row in list_instances():
        if row.get("id") == inst_id:
            return row
    return None
