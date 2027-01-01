#!/usr/bin/env python3
"""Discovery-driven forward tunnel: read an endpoint file, exec a blocking ssh.

The discovery file identifies the service node and ports, for example:

    {"node": "compute.example.com", "litellm_port": 4000, "vllm_port": 8765}

The caller supplies the SSH login host as ``via``. The login host resolves
the service node on its network. Each launch rereads the discovery file, so
a supervisor can pick up an endpoint change by restarting the command.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from ._tunnel_render import Endpoint, TunnelSpec, render_argv, render_command

# Discovery-file keys that name a port. Kept as an explicit allowlist so a
# typo'd --port-field fails loudly instead of tunnelling an arbitrary field.
PORT_FIELDS = ("litellm_port", "vllm_port")

DEFAULT_LOCAL_HOST = "127.0.0.1"
DEFAULT_PORT_FIELD = "litellm_port"


class DiscoveryError(RuntimeError):
    """Raised when the discovery file is missing, unparseable, or incomplete."""


def load_discovery(discovery_path: str) -> dict:
    """Read and parse the discovery JSON file.

    Fails LOUD (raises :class:`DiscoveryError`) on a missing file or invalid
    JSON — the supervisor treats a non-zero exit as "command died" and
    relaunches, so a transient missing file self-heals once it appears.
    """
    try:
        with open(discovery_path) as fh:
            raw = fh.read()
    except OSError as exc:
        raise DiscoveryError(
            f"discovery file unreadable: {discovery_path} ({exc})"
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DiscoveryError(
            f"discovery file is not valid JSON: {discovery_path} ({exc})"
        ) from exc
    if not isinstance(data, dict):
        raise DiscoveryError(
            f"discovery file must be a JSON object, got {type(data).__name__}"
        )
    return data


def resolve_forward_spec(
    discovery_path: str,
    *,
    via: str,
    via_user: Optional[str] = None,
    via_port: Optional[int] = None,
    local_host: str = DEFAULT_LOCAL_HOST,
    local_port: Optional[int] = None,
    remote_port: Optional[int] = None,
    port_field: str = DEFAULT_PORT_FIELD,
    identity: Optional[str] = None,
) -> TunnelSpec:
    """Build a forward :class:`TunnelSpec` from the discovery file.

    ``remote_port`` (if given) wins over ``port_field``; ``local_port``
    defaults to the resolved remote port (so ``127.0.0.1:4000`` maps to the
    node's 4000 by default).
    """
    if port_field not in PORT_FIELDS:
        raise DiscoveryError(
            f"unknown port_field {port_field!r}; expected one of {PORT_FIELDS}"
        )
    data = load_discovery(discovery_path)

    node = data.get("node")
    if not node:
        raise DiscoveryError("discovery file missing required key 'node'")

    if remote_port is not None:
        rport = int(remote_port)
    else:
        if port_field not in data:
            raise DiscoveryError(
                f"discovery file missing port field {port_field!r} "
                f"(and no --remote-port given)"
            )
        try:
            rport = int(data[port_field])
        except (TypeError, ValueError, OverflowError) as exc:
            raise DiscoveryError(
                f"discovery file port field {port_field!r} must contain a port number"
            ) from exc

    lport = int(local_port) if local_port is not None else rport

    return TunnelSpec(
        direction="forward",
        listen=Endpoint(local_host, lport),
        target=Endpoint(str(node), rport),
        via=via,
        via_user=via_user,
        via_port=via_port,
        identity=identity,
    )


def exec_forward(spec: TunnelSpec) -> "None":  # pragma: no cover - replaces process
    """Replace the current process with the blocking ``ssh`` for ``spec``.

    Never returns on success (``os.execvp`` overlays the process image). This
    is what makes the command a proper foreground-blocking ``command`` for
    scitex-hpc's supervisor loop.
    """
    argv = render_argv(spec)
    os.execvp(argv[0], argv)


def forward_command(spec: TunnelSpec) -> str:
    """Return the ssh command string that :func:`exec_forward` would run
    (used by ``--dry-run`` and for putting into a supervisor profile)."""
    return render_command(spec)


# EOF
