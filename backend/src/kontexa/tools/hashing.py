"""Cryptographic immutable plan hashing for tool execution approval binding.

Computes a deterministic SHA-256 digest binding:
- workspace_id
- project_id
- tool_name
- canonical JSON representation of action arguments
"""

import hashlib
import json
import uuid
from typing import Any


def compute_plan_hash(
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    tool_name: str,
    action_payload: dict[str, Any],
) -> str:
    """Produce a deterministic, immutable SHA-256 hash of tool execution parameters.

    Dictionary keys in action_payload are sorted and serialized with zero whitespace
    to ensure exact bitwise consistency across platforms and invocations.
    """
    canonical_payload_json = json.dumps(
        action_payload, sort_keys=True, separators=(",", ":"), default=str
    )
    t_name = tool_name.strip().lower()
    raw_preimage = f"{str(workspace_id)}:{str(project_id)}:{t_name}:{canonical_payload_json}"
    return hashlib.sha256(raw_preimage.encode("utf-8")).hexdigest()
