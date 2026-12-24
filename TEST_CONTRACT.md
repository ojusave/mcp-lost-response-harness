# Test Contract: Recovery After Lost MCP Response

## Scope

Recovery of the original outcome of a mutating `tools/call` after the response has been lost, using only a stable operation identity.

## Preconditions

- Server maintains a durable result store keyed by operation identity `K`.
- Client can supply or retain `K` across the loss of a response.
- The tool under test has a single, observable external effect (recorded in a ledger or equivalent).

## Procedure

1. Client generates a fresh `K` and issues `tools/call` with that `K`.
2. Server executes the tool, commits the effect, stores the payload and its digest under `K`, then returns the payload. (In the lost-response variant the return is discarded.)
3. Client observes that no response arrived.
4. Client issues a recovery request (or a repeated `tools/call`) that carries only `K`.
5. Server looks up `K` in the result store and returns the stored payload without re-executing.
6. Client optionally issues one more identical call under the same `K`.

## Expected results

- Exactly one external effect is recorded for the logical operation.
- The payload returned on recovery is identical to the payload that was stored at commit time (digest match).
- A subsequent identical call under the same `K` produces no additional effect and returns the same payload.
- A call that re-uses `K` but supplies mismatched arguments is rejected and produces no new effect (not implemented in the minimal harness).

## Actual results (harness)

Running `lost_response_harness.py` produces:

- Final effect count = 1
- Digest match on recovery = true
- OpenTelemetry spans showing the lost-response path, the recovery span, and the replay span

## Non-goals

- This contract does not define normative MCP protocol text.
- It does not address partial failures that occur before the effect is committed.
- It does not specify the wire encoding of `K`.
