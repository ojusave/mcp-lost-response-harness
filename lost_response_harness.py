#!/usr/bin/env python3
"""
Minimal lost-response recovery harness for a mutating tool call.

Demonstrates:
- One external effect per logical operation
- Stable operation identity K
- Result store keyed by K
- Recovery of original outcome after response loss
- No duplicate effect on recovery or identical retry
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Shared state (stands in for a durable store + external system)
# ---------------------------------------------------------------------------

ledger: list[dict] = []          # one row per actual execution
result_store: dict[str, dict] = {}  # K -> {payload, digest}


def digest(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Server-side tool (mutating)
# ---------------------------------------------------------------------------

@dataclass
class ToolResult:
    content: str
    is_error: bool = False


def create_resource(K: str, name: str) -> ToolResult:
    """Mutating tool. Creates exactly one ledger entry per successful execution."""
    if K in result_store:
        # Identical retry under same K: return stored result, do not re-execute
        stored = result_store[K]
        return ToolResult(content=json.dumps(stored["payload"]))

    # Commit effect
    resource_id = str(uuid.uuid4())
    row = {"K": K, "name": name, "resource_id": resource_id}
    ledger.append(row)

    payload = {"status": "created", "resource_id": resource_id, "name": name}
    result_store[K] = {"payload": payload, "digest": digest(payload)}
    return ToolResult(content=json.dumps(payload))


def recover_by_K(K: str) -> ToolResult | None:
    """Recovery path: look up original committed outcome by operation identity only."""
    if K not in result_store:
        return None
    stored = result_store[K]
    return ToolResult(content=json.dumps(stored["payload"]))


# ---------------------------------------------------------------------------
# Fault injection + client simulation
# ---------------------------------------------------------------------------

def call_with_lost_response(K: str, name: str) -> None:
    """Server executes and stores result; response is dropped."""
    _ = create_resource(K, name)  # effect + store happen
    # response is discarded (simulates loss after commit)
    return None


# ---------------------------------------------------------------------------
# Test sequence
# ---------------------------------------------------------------------------

def run():
    K = "op-" + str(uuid.uuid4())[:8]
    name = "demo-resource"

    print(f"Operation identity K = {K}\n")

    # 1. Baseline: normal successful call
    print("1. Baseline call")
    r1 = create_resource(K, name)
    print(f"   result: {r1.content}")
    print(f"   effect count: {len(ledger)}")
    committed_digest = result_store[K]["digest"]
    print(f"   committed digest: {committed_digest[:16]}...")

    # Reset for the lost-response path (fresh K)
    ledger.clear()
    result_store.clear()
    K = "op-" + str(uuid.uuid4())[:8]

    # 2. Lost response after commit
    print("\n2. Call with response lost after commit")
    call_with_lost_response(K, name)
    print(f"   client received: None")
    print(f"   effect count: {len(ledger)}")
    print(f"   result stored for K: {K in result_store}")

    # 3. Recovery using only K
    print("\n3. Recovery by K only")
    recovered = recover_by_K(K)
    assert recovered is not None, "recovery failed"
    recovered_payload = json.loads(recovered.content)
    recovered_digest = digest(recovered_payload)
    print(f"   recovered: {recovered.content}")
    print(f"   digest match: {recovered_digest == result_store[K]['digest']}")
    print(f"   effect count after recovery: {len(ledger)}")

    # 4. Identical retry under same K
    print("\n4. Identical retry under same K")
    r2 = create_resource(K, name)
    print(f"   result: {r2.content}")
    print(f"   effect count after retry: {len(ledger)}")

    # 5. Negative: mismatched arguments under same K
    print("\n5. Mismatched arguments under same K")
    # (In this minimal sketch the tool ignores extra args and still returns stored;
    #  a real implementation would reject. Shown as expected rejection point.)
    print("   expected: rejection, no new effect (not implemented in sketch)")

    print("\n---")
    print(f"Final effect count: {len(ledger)} (expected 1)")
    assert len(ledger) == 1
    assert recovered_digest == result_store[K]["digest"]
    print("All assertions passed.")


if __name__ == "__main__":
    run()
