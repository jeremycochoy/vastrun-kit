# Vast.ai CLI quirks

Empirically verified against `vastai==1.0.8`. Each item documents a behaviour
of the upstream CLI that vastrun-kit had to work around. Keep this file
updated as the upstream evolves; if you find an item no longer applies,
remove the workaround in the linked code and delete the entry.

## `vastai search offers id=<X>` is a no-op

The `id` field in the search query language refers to *instance* ids
(rentals), not offer / contract ids. `vastai search offers id=N --raw`
always returns `[]`, even for offer ids that exist and are rentable.
SPEC.md's "Provision flow" step 2 was written assuming the filter worked.

Workaround: `vastrun-search` saves each row that it lists (`offer_cache`),
and `vastrun-provision` reads the row of its offer ID. Without a saved row,
`provision.resolve_offer` replays the package's safety-floor
query (the same one `vastrun-search` emits) and finds the offer with a
client-side scan of the result rows. The query reuses
`offers.OfferFilters()` + `build_offer_query`, so there is no duplication
between search and provision.

The cost is one extra `--limit 10000` call per provision. Acceptable for
a one-shot operation.

## A blank `vastai search offers --limit 10000` returns a scored slice

The upstream CLI does not page through the full marketplace when given a
high limit. Empirically the response caps around ~1000–4000 rows even
with `--limit 10000`, and the rows are an internally-ranked subset.
Specific offers shown by `vastrun-search` moments earlier are routinely
absent from a blank-query result.

The slice also changes between 2 identical calls. On 2026-12-17, 2
consecutive calls with the same query returned different rows, and 20 to
28 of the 64 rows of a call without `--limit` were absent from the same
query with `--limit 10000`. The scan of `resolve_offer` missed 6 of 6
offers that `vastrun-search` had listed seconds before. Thus the rows that
`vastrun-search` saves are the main path, and the scan is the fallback.

Workaround: target searches with the package's safety-floor constraints
(reliability, disk, inet, num_gpus, total_flops). `provision.resolve_offer`
queries TWO scored slices — datacenter first, then non-datacenter —
because the two slices are mostly disjoint and either may contain the
offer the user picked. The `id` filter on the client side guarantees we
return that specific offer or fail; we never substitute a different
machine.

There is no user-facing flag for this on `vastrun-provision`: the offer
id is unique, so its datacenter classification is purely an internal
search-routing detail and irrelevant to the user.

## `vastai destroy instance <id>` prompts for confirmation by default

Without `-y`, the upstream CLI prints
`Are you sure you want to destroy instance <id>? ... [y/N]`
and aborts when stdin is non-interactive (`Aborted.`). Both call sites in
`destroy.py` (single-instance and the `verify_destroyed` second-attempt)
pass `-y`. Tests assert the `-y` is in the argv.

## `vastai attach ssh` returns `'success': False` for the success state

When the host pre-attaches the user's key during boot, a subsequent
`vastai attach ssh <id> <pubkey>` call returns:
```json
{"success": false, "msg": "SSH key already associated with instance."}
```
The post-condition we want — the key is on the instance — is already
met, but the message never clears on retry. The original retry loop
exhausted on this and exited 1 on a working instance.

Workaround: `ssh.attach_ssh_key` treats any stdout containing
`already associated` (case-insensitive) as success — no retry, no raise.
A regression test covers this in `test_ssh.py`.

## `vastai show instances` answers HTTP 410: use `show instances-v1`

From 2026-12-07, `vastai show instances --raw` (vastai 1.0.8) exits 0 with an
empty stdout. Its stderr holds a deprecation line and
`{"error": true, "status_code": 410, "msg": "/api/v0/instances/ is deprecated.
Use /api/v1/instances/ instead."}`. Every kit command that lists the
instances (status, destroy, restart, exec, bid, the provision boot wait) then
failed with "returned empty stdout".

`vastai show instances-v1 --raw` returns one page as a JSON object: the rows
are in `instances`, the next page token is in `next_token` (empty on the last
page), at most 25 rows a page (`--limit`). The rows have the same fields as
the old list. With `--all` and `--raw`, the CLI returns the first page only.

Workaround: `instances.list_instances` calls `show instances-v1 --limit 25`
and follows `next_token` with `--next-token` until it is empty. A payload
with no `instances` list, a token that comes back twice, or a token after
400 pages raises `VastaiCliError`. Regression tests are in `test_instances.py`.

## `start_date` in `vastai show instances --raw` is a Unix epoch float

Not ISO-8601. Always parse with `time.time() - float(start)`. Calling
`datetime.fromisoformat` will silently raise `ValueError` and any
"best-effort" wrapper around it stays silent forever. The `vastrun-exec`
spent-so-far footer originally got this wrong; fixed to use
`time.time()` arithmetic, with a regression test in `test_cli_exec.py`.

## `vastai show user --raw` works in 1.0.8 but failed in 1.0.3

vastai 1.0.3 returned
`Failed with error 400: owner: Extra inputs are not permitted`
on `vastai show user --raw`. `vastai>=1.0.8` returns clean JSON with
`credit` and `balance` fields. The package's dependency floor is set to
`vastai>=1.0.8` for this reason; `vastrun-balance` would not work
against older releases.
