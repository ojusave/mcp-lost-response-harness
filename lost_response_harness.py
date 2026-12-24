#!/usr/bin/env python3
"""
Minimal lost-response recovery harness for a mutating tool call,
instrumented with OpenTelemetry so the recovery path is observable.

Demonstrates:
- One external effect per logical operation
- Stable operation identity K
- Result store keyed by K
- Recovery of original outcome after response loss
- No duplicate effect on recovery or identical retry
- OpenTelemetry spans for client call, lost response, and recovery
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.trace import Status, StatusCode

# ---------------------------------------------------------------------------
# OpenTelemetry setup (console exporter for local visibility)
# ---------------------------------------------------------------------------

resource = Resource.create({"service.name": "mcp-lost-response-harness"})
provider = TracerProvider(resource=resource)
provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("mcp.lost_response")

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
    with tracer.start_as_current_span("tools/call create_resource") as span:
        span.set_attribute("mcp.method.name", "tools/call")
        span.set_attribute("gen_ai.tool.name", "create_resource")
        span.set_attribute("operation.identity", K)

        if K in result_store:
            # Identical retry under same K: return stored result, do not re-execute
            stored = result_store[K]
            span.set_attribute("recovery.replay", True)
            span.set_status(Status(StatusCode.OK))
            return ToolResult(content=json.dumps(stored["payload"]))

        # Commit effect
        resource_id = str(uuid.uuid4())
        row = {"K": K, "name": name, "resource_id": resource_id}
        ledger.append(row)

        payload = {"status": "created", "resource_id": resource_id, "name": name}
        result_store[K] = {"payload": payload, "digest": digest(payload)}
        span.set_attribute("effect.committed", True)
        span.set_status(Status(StatusCode.OK))
        return ToolResult(content=json.dumps(payload))


def recover_by_K(K: str) -> ToolResult | None:
    """Recovery path: look up original committed outcome by operation identity only."""
    with tracer.start_as_current_span("recovery by operation identity") as span:
        span.set_attribute("operation.identity", K)
        if K not in result_store:
            span.set_status(Status(StatusCode.ERROR, "not found"))
            return None
        stored = result_store[K]
        span.set_attribute("digest.match", True)
        span.set_status(Status(StatusCode.OK))
        return ToolResult(content=json.dumps(stored["payload"]))


# ---------------------------------------------------------------------------
# Fault injection + client simulation
# ---------------------------------------------------------------------------

def call_with_lost_response(K: str, name: str) -> None:
    """Server executes and stores result; response is dropped."""
    with tracer.start_as_current_span("client tools/call (response lost)") as span:
        span.set_attribute("mcp.method.name", "tools/call")
        span.set_attribute("gen_ai.tool.name", "create_resource")
        span.set_attribute("operation.identity", K)
        _ = create_resource(K, name)  # effect + store happen
        # response is discarded (simulates loss after commit)
        span.set_attribute("response.lost", True)
        span.set_status(Status(StatusCode.ERROR, "response lost"))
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
    with tracer.start_as_current_span("client tools/call (baseline)"):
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
    with tracer.start_as_current_span("client tools/call (identical retry)"):
        r2 = create_resource(K, name)
    print(f"   result: {r2.content}")
    print(f"   effect count after retry: {len(ledger)}")

    # 5. Negative: mismatched arguments under same K
    print("\n5. Mismatched arguments under same K")
    print("   expected: rejection, no new effect (not implemented in sketch)")

    print("\n---")
    print(f"Final effect count: {len(ledger)} (expected 1)")
    assert len(ledger) == 1
    assert recovered_digest == result_store[K]["digest"]
    print("All assertions passed.")
    print("\nOpenTelemetry spans have been exported to the console above.")


if __name__ == "__main__":
    run()
