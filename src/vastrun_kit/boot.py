"""Boot wait + early-failure detection for newly-created instances.

`wait_for_boot` polls until the instance is running, or fails fast on DOA /
preemption / terminal states / lookup miss / timeout. The CLI rendering layer
turns the BootFailure.reason token into the user-facing message.
"""

from __future__ import annotations

import re
import time

from . import config, errors
from .instances import find_instance

_TERMINAL_STATES = frozenset({"exited", "offline", "destroyed", "expired"})
# A status_msg line that starts with the word "error", after an optional BuildKit
# step prefix ("#7 " or "#7 22.84 ") or "docker: ". Vast.ai puts the image pull and
# build log in status_msg, and package names such as liberror-perl hold "error"
# inside a line: a substring match declared healthy boots DOA.
_DOA_LINE = re.compile(r"\s*(?:#\d+\s+(?:[\d.]+\s+)?)?(?:docker:\s*)?error\b", re.IGNORECASE)


class BootFailure(errors.VastrunError):
    """wait_for_boot detected DOA, preemption, terminal state, lookup miss, or timeout."""

    def __init__(self, inst_id: int, reason: str) -> None:
        super().__init__(f"boot failed for instance {inst_id}: {reason}")
        self.inst_id = inst_id
        self.reason = reason


def wait_for_boot(inst_id: int) -> dict:
    """Poll find_instance up to BOOT_TIMEOUT_ITERATIONS × BOOT_POLL_SECONDS seconds.

    Returns the instance dict once `actual_status == 'running'`. Raises BootFailure
    with one of: 'doa', 'preempted', 'terminal', 'not_found', 'timeout'.
    """
    for i in range(config.BOOT_TIMEOUT_ITERATIONS):
        inst = find_instance(inst_id)
        if inst is None:
            if i == 0:
                raise BootFailure(inst_id, "not_found")
        else:
            if inst.get("actual_status") == "running":
                return inst
            if _is_doa(inst.get("status_msg") or ""):
                raise BootFailure(inst_id, "doa")
            if inst.get("intended_status") == "stopped":
                raise BootFailure(inst_id, "preempted")
            if inst.get("actual_status") in _TERMINAL_STATES:
                raise BootFailure(inst_id, "terminal")
        time.sleep(config.BOOT_POLL_SECONDS)
    raise BootFailure(inst_id, "timeout")


def _is_doa(status_msg: str) -> bool:
    """True when a line of status_msg reports a Docker or build error (see _DOA_LINE)."""
    return any(_DOA_LINE.match(line) for line in status_msg.splitlines())
