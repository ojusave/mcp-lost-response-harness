# Recovering Mutating MCP Tool Calls After Lost Responses

## Problem

The Model Context Protocol defines `tools/call` but does not specify what happens when:

- A mutating tool has already committed its external effect, and
- The response is lost (network failure, client timeout, process crash) before the client receives it.

In this situation a client that simply retries the same call has no protocol-level way to know whether the effect already occurred. The result is either:

- a duplicate effect, or
- an inability to recover the original outcome.

This case is currently underspecified.

## Minimal mechanism that closes the gap

Two additions are sufficient:

1. A stable operation identity `K` that the client supplies (or that the server derives and returns) and that is unique for the logical operation.
2. A durable result store on the server, keyed by `K`, that records the committed outcome and a digest of the payload.

With those two pieces the recovery procedure is:

1. Client issues `tools/call` with `K`.
2. Server checks the result store. If an entry for `K` exists, return the stored payload and do not re-execute.
3. Otherwise execute, commit the effect, store the payload and digest under `K`, and return the payload.
4. If the response is lost, the client re-issues the call with the same `K` (or issues an explicit recovery request carrying only `K`). The server returns the original outcome.

The digest lets the client (or an independent observer) prove that the recovered payload is identical to the one that was committed, rather than a re-execution.

## What the harness demonstrates

The companion file `lost_response_harness.py` implements the pattern in a self-contained simulation:

- One ledger entry (external effect) is created per logical operation.
- After the response is dropped, recovery by `K` alone returns the original payload.
- An identical retry under the same `K` does not create a second effect.
- Digest equality holds between the committed and recovered payloads.
- OpenTelemetry spans make the lost-response path, the recovery span, and the replay span visible.

It is not a conformance test and does not claim to be part of the protocol. It is a concrete, runnable illustration of the recovery behavior that is currently missing from the specification.

## Relation to existing discussion

The same class of problem has been raised in public MCP discussions (for example around exactly-once or idempotent semantics for mutating tools). This note and harness provide a minimal, observable reference implementation of one way to close that gap without requiring changes to the existing request/response shape beyond the addition of a stable operation identity.
