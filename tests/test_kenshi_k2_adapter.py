from __future__ import annotations

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from kenshi_k2_adapter import (  # noqa: E402
    INTERFACE_VERSION,
    K2AdmissionError,
    K2Provision,
    KenshiK2IngressAdapter,
)
from kenshi_k2_codec import decode_k2, encode_k2  # noqa: E402
from kenshi_scout_roster import ORIGINAL_SCOUT_ROSTER  # noqa: E402
from kenshi_swarm_runtime import KenshiSpiralSwarmRuntime  # noqa: E402


GOLDEN = bytes.fromhex(
    "4b3201a5"
    "53434f55542d310000000000000000000000000000000000"
    "785634124523403020100203efcdab8904050306d6"
    "0000803f00000040000080bf000000000000003f000000bf"
    "000080400000004100008041"
)

SCOUT_A = "SCOUT_AURA_ORACLE_01"
SCOUT_B = "SCOUT_HRAIN_02"


def provision(
    transport_identity: str = "radio:principal-a",
    agent_id: str = SCOUT_A,
    session_id: str = "boot-session-1",
    session_generation: int = 0,
    expected_node_id: str = "SCOUT-1",
    sector_count: int = 8,
) -> K2Provision:
    return K2Provision(
        transport_identity=transport_identity,
        agent_id=agent_id,
        lineage_id=agent_id,
        expected_node_id=expected_node_id,
        worker_id=0x2345,
        sector_count=sector_count,
        session_id=session_id,
        session_generation=session_generation,
    )


class KenshiK2AdapterTests(unittest.TestCase):
    def test_registers_original_scout_roster_with_stable_identity(self):
        runtime = KenshiSpiralSwarmRuntime()
        runtime.register_original_scout_roster()
        self.assertEqual(len(ORIGINAL_SCOUT_ROSTER), 17)
        self.assertEqual(set(runtime.blackboard.agents), {agent for agent, _ in ORIGINAL_SCOUT_ROSTER})
        for agent_id, role in ORIGINAL_SCOUT_ROSTER:
            record = runtime.blackboard.agents[agent_id]
            self.assertEqual(record["agent_id"], agent_id)
            self.assertEqual(record["lineage_id"], agent_id)
            self.assertEqual(record["role"], role)

    def test_agent_cannot_have_duplicate_ingress_provisions(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                KenshiK2IngressAdapter(
                    KenshiSpiralSwarmRuntime(),
                    Path(temp) / "cursor.sqlite3",
                    [
                        provision(),
                        provision("radio:second-principal", SCOUT_A, "other-session"),
                    ],
                    initialize_cursor_store=True,
                )
            self.assertFalse((Path(temp) / "cursor.sqlite3").exists())

    def test_sector_profile_is_provisioned_per_device(self):
        sector_eight = encode_k2(
            replace(decode_k2(GOLDEN), sector=8, predicted_sector=15)
        )
        with tempfile.TemporaryDirectory() as temp:
            adapter = KenshiK2IngressAdapter(
                KenshiSpiralSwarmRuntime(),
                Path(temp) / "eight-sector.sqlite3",
                [provision(sector_count=8)],
                initialize_cursor_store=True,
            )
            with self.assertRaises(K2AdmissionError):
                adapter.admit(
                    sector_eight,
                    transport_identity="radio:principal-a",
                    session_id="boot-session-1",
                    session_generation=0,
                )

        with tempfile.TemporaryDirectory() as temp:
            adapter = KenshiK2IngressAdapter(
                KenshiSpiralSwarmRuntime(),
                Path(temp) / "sixteen-sector.sqlite3",
                [
                    provision(
                        expected_node_id="Core2Home",
                        sector_count=16,
                    )
                ],
                initialize_cursor_store=True,
            )
            core2_packet = encode_k2(
                replace(
                    decode_k2(GOLDEN),
                    node_id_raw=b"Core2Home".ljust(24, b"\0"),
                    sector=15,
                    predicted_sector=15,
                )
            )
            event = adapter.admit(
                core2_packet,
                transport_identity="radio:principal-a",
                session_id="boot-session-1",
                session_generation=0,
            )
            self.assertEqual(event.payload["telemetry"]["sector"], 15)

    def test_equal_packets_keep_distinct_sender_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = KenshiSpiralSwarmRuntime()
            runtime.register_original_scout_roster()
            adapter = KenshiK2IngressAdapter(
                runtime,
                Path(temp) / "cursor.sqlite3",
                [
                    provision(),
                    provision("radio:principal-b", SCOUT_B, "boot-session-b"),
                ],
                initialize_cursor_store=True,
            )
            first = adapter.admit(
                GOLDEN,
                transport_identity="radio:principal-a",
                session_id="boot-session-1",
                session_generation=0,
            )
            second = adapter.admit(
                GOLDEN,
                transport_identity="radio:principal-b",
                session_id="boot-session-b",
                session_generation=0,
            )
            self.assertNotEqual(first.event_id, second.event_id)
            self.assertEqual(first.sender_id, SCOUT_A)
            self.assertEqual(second.sender_id, SCOUT_B)
            self.assertEqual(first.payload["raw_sha256"], second.payload["raw_sha256"])
            self.assertEqual(first.payload["raw_sha256"], hashlib.sha256(GOLDEN).hexdigest())
            self.assertFalse(first.source_bound)
            self.assertFalse(second.source_bound)
            self.assertFalse(first.payload["confidence_authority"])
            self.assertFalse(second.payload["confidence_authority"])
            self.assertEqual(first.payload["protocol"], INTERFACE_VERSION)
            runtime.validate()

    def test_replay_forged_principal_and_packet_alias_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = KenshiSpiralSwarmRuntime()
            adapter = KenshiK2IngressAdapter(
                runtime,
                Path(temp) / "cursor.sqlite3",
                [provision()],
                initialize_cursor_store=True,
            )
            kwargs = {
                "transport_identity": "radio:principal-a",
                "session_id": "boot-session-1",
                "session_generation": 0,
            }
            adapter.admit(GOLDEN, **kwargs)
            with self.assertRaises(K2AdmissionError):
                adapter.admit(GOLDEN, **kwargs)
            with self.assertRaises(K2AdmissionError):
                adapter.admit(
                    GOLDEN,
                    transport_identity="radio:forged",
                    session_id="boot-session-1",
                    session_generation=0,
                )
            forged_node = encode_k2(
                replace(
                    decode_k2(GOLDEN),
                    node_id_raw=b"SCOUT-2\0" + b"\0" * 16,
                    seq=0x12345679,
                )
            )
            with self.assertRaises(K2AdmissionError):
                adapter.admit(forged_node, **kwargs)
            self.assertEqual(adapter.cursor("radio:principal-a")["seq"], 0x12345678)

    def test_restart_cursor_identity_and_lease_state_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            cursor_path = Path(temp) / "cursor.sqlite3"
            runtime = KenshiSpiralSwarmRuntime()
            runtime.register_original_scout_roster()
            runtime.blackboard.claim_lease(
                SCOUT_B, "objective", now_turn=1, ttl_turns=3
            )
            lease_before = dict(runtime.blackboard.leases)
            lease_event_count = sum(
                event.kind == "LEASE_STATE" for event in runtime.blackboard.events
            )
            adapter = KenshiK2IngressAdapter(
                runtime, cursor_path, [provision()], initialize_cursor_store=True
            )
            kwargs = {
                "transport_identity": "radio:principal-a",
                "session_id": "boot-session-1",
                "session_generation": 0,
            }
            adapter.admit(GOLDEN, **kwargs)
            saved_cursor = adapter.cursor("radio:principal-a")
            self.assertEqual(runtime.blackboard.leases, lease_before)
            self.assertEqual(
                sum(event.kind == "LEASE_STATE" for event in runtime.blackboard.events),
                lease_event_count,
            )

            restarted_runtime = KenshiSpiralSwarmRuntime()
            restarted = KenshiK2IngressAdapter(
                restarted_runtime, cursor_path, [provision()]
            )
            self.assertEqual(restarted.cursor("radio:principal-a"), saved_cursor)
            restored = [
                event for event in restarted_runtime.blackboard.events
                if event.kind == "STATE_DELTA"
                and isinstance(event.payload, dict)
                and event.payload.get("protocol") == INTERFACE_VERSION
            ]
            self.assertEqual(len(restored), 1)
            original_event = next(
                event for event in runtime.blackboard.events
                if event.kind == "STATE_DELTA"
                and isinstance(event.payload, dict)
                and event.payload.get("protocol") == INTERFACE_VERSION
            )
            self.assertEqual(restored[0].event_id, original_event.event_id)
            self.assertEqual(
                restored[0].payload["adapter_event_key"],
                original_event.payload["adapter_event_key"],
            )
            with self.assertRaises(K2AdmissionError):
                restarted.admit(GOLDEN, **kwargs)
            next_packet = encode_k2(
                replace(decode_k2(GOLDEN), seq=0x12345679)
            )
            event = restarted.admit(next_packet, **kwargs)
            self.assertEqual(event.sender_id, SCOUT_A)
            self.assertEqual(
                restarted_runtime.blackboard.agents[SCOUT_A]["lineage_id"],
                SCOUT_A,
            )

    def test_explicit_new_session_generation_allows_restart_and_rejects_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cursor.sqlite3"
            first_runtime = KenshiSpiralSwarmRuntime()
            first = KenshiK2IngressAdapter(
                first_runtime, path, [provision()], initialize_cursor_store=True
            )
            first.admit(
                GOLDEN,
                transport_identity="radio:principal-a",
                session_id="boot-session-1",
                session_generation=0,
            )

            new_provision = provision(
                session_id="boot-session-2", session_generation=1
            )
            second_runtime = KenshiSpiralSwarmRuntime()
            second = KenshiK2IngressAdapter(second_runtime, path, [new_provision])
            event = second.admit(
                encode_k2(replace(decode_k2(GOLDEN), seq=0)),
                transport_identity="radio:principal-a",
                session_id="boot-session-2",
                session_generation=1,
            )
            self.assertEqual(event.sender_id, SCOUT_A)
            with self.assertRaises(K2AdmissionError):
                stale = KenshiK2IngressAdapter(
                    KenshiSpiralSwarmRuntime(), path, [provision()]
                )
                stale.admit(
                    encode_k2(replace(decode_k2(GOLDEN), seq=1)),
                    transport_identity="radio:principal-a",
                    session_id="boot-session-1",
                    session_generation=0,
                )

    def test_concurrent_replay_has_exactly_one_admission(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime = KenshiSpiralSwarmRuntime()
            adapter = KenshiK2IngressAdapter(
                runtime,
                Path(temp) / "cursor.sqlite3",
                [provision()],
                initialize_cursor_store=True,
            )
            kwargs = {
                "transport_identity": "radio:principal-a",
                "session_id": "boot-session-1",
                "session_generation": 0,
            }

            def submit():
                try:
                    return adapter.admit(GOLDEN, **kwargs)
                except K2AdmissionError:
                    return None

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: submit(), range(2)))
            self.assertEqual(sum(event is not None for event in results), 1)
            self.assertEqual(
                sum(
                    event.kind == "STATE_DELTA"
                    and isinstance(event.payload, dict)
                    and event.payload.get("protocol") == INTERFACE_VERSION
                    for event in runtime.blackboard.events
                ),
                1,
            )

    def test_unavailable_runtime_delivery_recovers_from_durable_outbox(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cursor.sqlite3"
            runtime = KenshiSpiralSwarmRuntime()
            adapter = KenshiK2IngressAdapter(
                runtime, path, [provision()], initialize_cursor_store=True
            )

            def unavailable_emit(*args, **kwargs):
                raise RuntimeError("runtime temporarily unavailable")

            runtime.emit = unavailable_emit
            with self.assertRaises(K2AdmissionError):
                adapter.admit(
                    GOLDEN,
                    transport_identity="radio:principal-a",
                    session_id="boot-session-1",
                    session_generation=0,
                )
            self.assertEqual(adapter.cursor("radio:principal-a")["seq"], 0x12345678)

            restarted_runtime = KenshiSpiralSwarmRuntime()
            restarted = KenshiK2IngressAdapter(
                restarted_runtime, path, [provision()]
            )
            events = [
                event for event in restarted_runtime.blackboard.events
                if event.kind == "STATE_DELTA"
                and isinstance(event.payload, dict)
                and event.payload.get("protocol") == INTERFACE_VERSION
            ]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0].sender_id, SCOUT_A)
            with self.assertRaises(K2AdmissionError):
                restarted.admit(
                    GOLDEN,
                    transport_identity="radio:principal-a",
                    session_id="boot-session-1",
                    session_generation=0,
                )

    def test_corrupt_or_unsupported_cursor_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "missing.sqlite3"
            with self.assertRaises(K2AdmissionError):
                KenshiK2IngressAdapter(
                    KenshiSpiralSwarmRuntime(), missing, [provision()]
                )
            self.assertFalse(missing.exists())

            corrupt = Path(temp) / "corrupt.sqlite3"
            corrupt.write_bytes(b"not a sqlite database")
            with self.assertRaises(K2AdmissionError):
                KenshiK2IngressAdapter(
                    KenshiSpiralSwarmRuntime(), corrupt, [provision()]
                )

            unsupported = Path(temp) / "unsupported.sqlite3"
            with sqlite3.connect(unsupported) as connection:
                connection.execute("PRAGMA user_version = 2")
            with self.assertRaises(K2AdmissionError):
                KenshiK2IngressAdapter(
                    KenshiSpiralSwarmRuntime(), unsupported, [provision()]
                )


if __name__ == "__main__":
    unittest.main()
