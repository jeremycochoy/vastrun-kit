"""`vastrun-exec` — run a one-off command on an instance, streaming output.

The command is wrapped in base64 by `ssh.ssh_exec`; we delegate transport,
retry SSH transport failures (rc==255) once after a 3s sleep, then once on the
direct port (the Vast.ai proxy can refuse every connection), and propagate
the user's command exit code. `--timeout` limits each SSH session. At the
limit we exit 124, the exit code of GNU `timeout`, with no retry: the command
can still be running on the instance. After the run we attempt a best-effort
"spent so far" footer on stderr — silent on any failure so a flaky API
never overrides the command's own exit code.
"""

from __future__ import annotations

import subprocess
import sys
import time

import typer

from .. import client_config, config, errors, instances, ssh

app = typer.Typer(add_completion=False, help="Run a one-off command on an instance over SSH.")

_SSH_TRANSPORT_RC = 255
_SSH_RETRY_SLEEP_SECONDS = 3
_TIMEOUT_RC = 124  # the exit code of GNU `timeout`


def _print_spent_footer(inst_id: int) -> None:
    """Best-effort cost-so-far line on stderr; silent on any exception.

    `start_date` is a Unix epoch float in `vastai show instances` payloads.
    """
    try:
        inst = instances.find_instance(inst_id)
        if not inst:
            return
        dph, start = inst.get("dph_total"), inst.get("start_date")
        if dph is None or start is None:
            return
        spent = max(0.0, time.time() - float(start)) / 3600.0 * float(dph)
        print(f"Instance {inst_id}: ${spent:.2f} spent so far", file=sys.stderr)
    except Exception:
        return


def _print_timeout_error(inst_id: int, timeout: int) -> None:
    """Name the limit, the possible state of the command, and how to give it more time."""
    print(
        f"Error: the command did not end in {timeout} s (--timeout). "
        "vastrun-exec stopped its SSH session.\n"
        f"The command can still be running on instance {inst_id}.\n"
        f'Before you run it again, make sure that it stopped: vastrun-exec {inst_id} "ps -ef"\n'
        "To give a command more time, use --timeout SECONDS (0 = no limit).",
        file=sys.stderr,
    )


def _run_with_retry(
    inst_id: int, endpoint: tuple[str, int], command: str, timeout: int | None
) -> int:
    """ssh_exec. After an SSH transport failure (rc 255): one retry, then one attempt
    on the direct port, because the Vast.ai proxy can refuse every connection."""
    rc, _, _ = ssh.ssh_exec(*endpoint, command, timeout=timeout, stream=True)
    if rc == _SSH_TRANSPORT_RC:
        time.sleep(_SSH_RETRY_SLEEP_SECONDS)
        rc, _, _ = ssh.ssh_exec(*endpoint, command, timeout=timeout, stream=True)
    if rc == _SSH_TRANSPORT_RC:
        direct = ssh.fallback_endpoint(inst_id, endpoint)
        if direct is not None:
            rc, _, _ = ssh.ssh_exec(*direct, command, timeout=timeout, stream=True)
    return rc


@app.command()
def main(
    instance_id: int,
    command: str,
    timeout: int = typer.Option(
        config.EXEC_TIMEOUT_SECONDS,
        "--timeout",
        min=0,
        metavar="SECONDS",
        help="Stop the SSH session after SECONDS and exit 124. 0 = no limit.",
    ),
) -> None:
    """Run COMMAND on INSTANCE_ID via SSH and stream output."""
    try:
        client_config.load_api_key()
    except errors.MissingCredentialError as e:
        print(f"Error: {e}", file=sys.stderr)
        raise typer.Exit(code=1)

    endpoint = ssh.resolve_ssh_endpoint(instance_id)
    if endpoint is None:
        print(
            f"Error: instance {instance_id} not found or SSH endpoint unavailable.",
            file=sys.stderr,
        )
        raise typer.Exit(code=1)

    try:
        rc = _run_with_retry(instance_id, endpoint, command, timeout or None)  # 0 = no limit
    except subprocess.TimeoutExpired:
        _print_timeout_error(instance_id, timeout)
        rc = _TIMEOUT_RC

    _print_spent_footer(instance_id)
    raise typer.Exit(code=rc)
