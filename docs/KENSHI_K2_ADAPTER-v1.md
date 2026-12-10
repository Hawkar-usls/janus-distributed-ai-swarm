# Kenshi K2 ingress adapter v1

The exported integration surface is `tools/kenshi_k2_adapter.py`:

```python
K2Provision(
    transport_identity: str,
    agent_id: str,
    lineage_id: str,
    expected_node_id: str,
    worker_id: int,
    sector_count: int,
    session_id: str,
    session_generation: int,
)

KenshiK2IngressAdapter(
    runtime: KenshiSpiralSwarmRuntime,
    cursor_path: str | Path,
    provisions: Iterable[K2Provision],
    *,
    initialize_cursor_store: bool = False,
)

adapter.admit(
    raw_packet: bytes,
    *,
    transport_identity: str,
    session_id: str,
    session_generation: int,
) -> BlackboardEvent
adapter.cursor(transport_identity: str) -> dict | None
```

`transport_identity` is supplied by the caller's authenticated ingress, never
derived from packet `nodeId`. The host must provision transport identity,
session, generation, node alias, worker ID, scout ID, and lineage from a
trusted source. `nodeId` and `worker_id` are checked against that mapping but
do not authenticate it. The adapter has no default trusted transports.
`sector_count` is an explicit device-profile value, in the range 1–256; both
sector fields must be below it. The firmware sources do not share one sector
width (for example, Core2Home computes 16 sectors while the Yaks/Beacon/Zim
paths use 8), so the adapter does not impose a universal sector bound.

The original 17-scout IDs and roles come from the pinned
[Demiurge manifest](https://github.com/Hawkar-usls/Janus-Demiurge/blob/9797ecfbaeab202d62fbeb5738b54152bfc12d78/scout_swarm/SCOUT_SWARM_MANIFEST-v1.json)
(blob `8ea1c84ecf90c6df21a842f12f9ea419829453a2`). Its state records use
`agent_id` and declare identity persistence, but do not define a separate
lineage ID. This adapter therefore keeps each canonical scout ID unchanged as
both `agent_id` and `lineage_id`; it does not invent replacement scout names.

Admission rejects malformed packets, unprovisioned transport identities,
identity/worker/alias mismatches, session rollback, session conflicts, and
duplicate or out-of-order sequences. Sequence wrap and device reboot require
trusted provisioning of a different session ID and a strictly higher
`session_generation`. The versioned SQLite cursor, provisioning history, and durable K2 event journal
are recorded together under `BEGIN IMMEDIATE` with full synchronization.
Journal records are revalidated against their provisioning history, current
transport mapping, cursor, and stable event key, then reconstructed into the
original runtime on startup. Event keys make delivery idempotent within an
in-memory runtime, and `K2::<event_key>` keeps each packet's event ID stable
across runtime reconstruction. A missing cursor store requires the explicit
one-time `initialize_cursor_store=True` option; existing empty, corrupt, or
unsupported state fails closed. Do not use the initialization option during
normal restart. SQLite serializes competing writers. Non-K2 blackboard history
remains in-memory and is not restored by this adapter. Events retain the raw
packet SHA-256 and sender/session metadata, set `source_bound=false`, and do
not claim a lease or treat packet confidence as evidence or authority.

This is a transport conformance surface only. No live telemetry mapping,
forecast utility, autonomous scout cycle, or learning outcome is implied.
