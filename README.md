# MCP Lost-Response Recovery Harness

Minimal self-contained demonstration of recovering the original outcome of a mutating tool call after the response is lost, using only a stable operation identity.

## What it shows

- One external effect per logical operation
- Stable operation identity `K`
- Durable result store keyed by `K`
- Recovery of the original committed outcome after response loss
- Identical retry under the same `K` produces no second effect
- Digest equality as proof of recovery rather than re-execution

## Run

```bash
python3 lost_response_harness.py
```

## Notes

This is an experimental demonstration of the recovery pattern. It is not an official MCP conformance test. The protocol currently defines no normative idempotency or exactly-once semantics for `tools/call`.
