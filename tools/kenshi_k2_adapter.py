#!/usr/bin/env python3
"""Authenticated-ingress adapter for K2 v1 and the original Kenshi runtime."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Dict, Iterable, Optional

from kenshi_k2_codec import decode_k2
from kenshi_scout_roster import original_scout_map
from kenshi_swarm_runtime import KenshiSpiralSwarmRuntime


INTERFACE_VERSION = "janus.kenshi.k2_ingress.v1"
CURSOR_SCHEMA_VERSION = 1


class K2AdmissionError(ValueError):
    """A K2 ingress record failed identity, session, or replay admission."""


@dataclass(frozen=True)
class K2Provision:
    transport_identity: str
    agent_id: str
    lineage_id: str
    expected_node_id: str
    worker_id: int
    sector_count: int
    session_id: str
    session_generation: int


class KenshiK2IngressAdapter:
    """Accept only packets bound to explicit trusted ingress provisioning.

    ``transport_identity`` and provisioning must come from an authenticated
    ingress layer; packet nodeId is only checked as a provisioned alias.
    """

    def __init__(
        self,
        runtime: KenshiSpiralSwarmRuntime,
        cursor_path: str | Path,
        provisions: Iterable[K2Provision],
        *,
        initialize_cursor_store: bool = False,
    ):
        self.runtime = runtime
        self.cursor_path = Path(cursor_path)
        self._poisoned = False
        if str(cursor_path) == ":memory:":
            raise ValueError("cursor_path must be a durable filesystem path")
        self.provisions: Dict[str, K2Provision] = {}
        provisioned_agents = set()
        roster = original_scout_map()
        for provision in provisions:
            if not isinstance(provision, K2Provision):
                raise ValueError("provisions must contain K2Provision records")
            if (
                not isinstance(provision.transport_identity, str)
                or not provision.transport_identity.strip()
                or not isinstance(provision.agent_id, str)
                or not isinstance(provision.session_id, str)
                or not provision.session_id.strip()
                or provision.agent_id not in roster
                or not isinstance(provision.lineage_id, str)
                or provision.lineage_id != provision.agent_id
                or not isinstance(provision.expected_node_id, str)
                or not provision.expected_node_id
                or not isinstance(provision.worker_id, int)
                or isinstance(provision.worker_id, bool)
                or not 0 <= provision.worker_id <= 0xFFFF
                or not isinstance(provision.sector_count, int)
                or isinstance(provision.sector_count, bool)
                or not 1 <= provision.sector_count <= 0x100
                or not isinstance(provision.session_generation, int)
                or isinstance(provision.session_generation, bool)
                or not 0 <= provision.session_generation < 0x7FFFFFFFFFFFFFFF
                or provision.transport_identity in self.provisions
                or provision.agent_id in provisioned_agents
            ):
                raise ValueError("invalid or duplicate K2 provisioning")
            self.provisions[provision.transport_identity] = provision
            provisioned_agents.add(provision.agent_id)
        if not self.provisions:
            raise ValueError("at least one explicit K2 provision is required")
        if not self.cursor_path.exists() and not initialize_cursor_store:
            raise K2AdmissionError("cursor store missing; explicit initialization required")
        created_new = not self.cursor_path.exists()
        if created_new:
            self.cursor_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_cursor_store(created_new=created_new)
        self.runtime.register_original_scout_roster()
        self._drain_outbox()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.cursor_path, timeout=30, isolation_level=None)
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize_cursor_store(self, *, created_new: bool) -> None:
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
                if integrity != "ok":
                    raise K2AdmissionError("cursor store integrity check failed")
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, CURSOR_SCHEMA_VERSION):
                    raise K2AdmissionError("unsupported cursor store version")
                if version == 0:
                    if not created_new:
                        raise K2AdmissionError("existing cursor store has no recognized schema")
                    connection.execute(
                        """
                        CREATE TABLE k2_cursor (
                            transport_identity TEXT PRIMARY KEY,
                            agent_id TEXT NOT NULL,
                            lineage_id TEXT NOT NULL,
                            worker_id INTEGER NOT NULL,
                            session_id TEXT NOT NULL,
                            session_generation INTEGER NOT NULL,
                            seq INTEGER NOT NULL,
                            raw_sha256 TEXT NOT NULL
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE k2_outbox (
                            event_key TEXT PRIMARY KEY,
                            payload_json TEXT NOT NULL,
                            delivered INTEGER NOT NULL DEFAULT 0
                        )
                        """
                    )
                    connection.execute(
                        """
                        CREATE TABLE k2_provision_history (
                            transport_identity TEXT NOT NULL,
                            agent_id TEXT NOT NULL,
                            lineage_id TEXT NOT NULL,
                            expected_node_id TEXT NOT NULL,
                            worker_id INTEGER NOT NULL,
                            sector_count INTEGER NOT NULL,
                            session_id TEXT NOT NULL,
                            session_generation INTEGER NOT NULL,
                            PRIMARY KEY (transport_identity, session_generation),
                            UNIQUE (transport_identity, session_id)
                        )
                        """
                    )
                    connection.execute(f"PRAGMA user_version = {CURSOR_SCHEMA_VERSION}")
                connection.commit()
        except sqlite3.Error as exc:
            raise K2AdmissionError("cursor store unavailable or corrupt") from exc

    @staticmethod
    def _same_identity(row: tuple, provision: K2Provision) -> bool:
        return row[:3] == (
            provision.agent_id,
            provision.lineage_id,
            provision.worker_id,
        )

    def admit(
        self,
        raw_packet: bytes,
        *,
        transport_identity: str,
        session_id: str,
        session_generation: int,
    ):
        if self._poisoned:
            raise K2AdmissionError("adapter disabled after cursor transaction failure")
        if (
            not isinstance(transport_identity, str)
            or not isinstance(session_id, str)
            or not isinstance(session_generation, int)
            or isinstance(session_generation, bool)
        ):
            raise K2AdmissionError("invalid authenticated ingress context")
        provision = self.provisions.get(transport_identity)
        if provision is None:
            raise K2AdmissionError("unprovisioned transport identity")
        if (
            session_id != provision.session_id
            or session_generation != provision.session_generation
        ):
            raise K2AdmissionError("session does not match trusted provisioning")
        try:
            packet = decode_k2(raw_packet)
        except (TypeError, ValueError) as exc:
            raise K2AdmissionError("malformed K2 packet") from exc
        if (
            packet.node_id != provision.expected_node_id
            or packet.worker_id != provision.worker_id
            or packet.sector >= provision.sector_count
            or packet.predicted_sector >= provision.sector_count
        ):
            raise K2AdmissionError("packet fields conflict with trusted provisioning")

        raw_sha256 = hashlib.sha256(raw_packet).hexdigest()
        event_key = hashlib.sha256(
            f"{transport_identity}\0{session_id}\0{session_generation}\0{packet.seq}".encode("utf-8")
        ).hexdigest()
        telemetry = asdict(packet)
        telemetry["node_id_raw_hex"] = telemetry.pop("node_id_raw").hex()
        payload = {
            "protocol": INTERFACE_VERSION,
            "telemetry": telemetry,
            "reported_node_id": packet.node_id,
            "transport_identity": transport_identity,
            "session_id": session_id,
            "session_generation": session_generation,
            "provisioned_agent_id": provision.agent_id,
            "provisioned_lineage_id": provision.lineage_id,
            "sector_count": provision.sector_count,
            "raw_sha256": raw_sha256,
            "source_bound": False,
            "confidence_authority": False,
            "adapter_event_key": event_key,
        }
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute(
                    """
                    SELECT agent_id, lineage_id, worker_id, session_id,
                           session_generation, seq
                    FROM k2_cursor WHERE transport_identity = ?
                    """,
                    (transport_identity,),
                ).fetchone()
                history = connection.execute(
                    """
                    SELECT agent_id, lineage_id, expected_node_id, worker_id,
                           sector_count, session_id
                    FROM k2_provision_history
                    WHERE transport_identity = ? AND session_generation = ?
                    """,
                    (transport_identity, session_generation),
                ).fetchone()
                if row is not None:
                    if not self._same_identity(row, provision):
                        raise K2AdmissionError("persisted identity conflicts with provisioning")
                    stored_session, stored_generation, stored_seq = row[3:]
                    if session_generation < stored_generation:
                        raise K2AdmissionError("session rollback rejected")
                    if session_generation == stored_generation:
                        if session_id != stored_session:
                            raise K2AdmissionError("session conflict rejected")
                        if packet.seq <= stored_seq:
                            raise K2AdmissionError("replayed or out-of-order K2 packet")
                    elif session_id == stored_session:
                        raise K2AdmissionError("new session generation requires a new session ID")
                elif connection.execute(
                    "SELECT 1 FROM k2_provision_history WHERE transport_identity = ? LIMIT 1",
                    (transport_identity,),
                ).fetchone():
                    raise K2AdmissionError("cursor missing for provisioned identity history")

                if history is not None:
                    if history != (
                        provision.agent_id,
                        provision.lineage_id,
                        provision.expected_node_id,
                        provision.worker_id,
                        provision.sector_count,
                        session_id,
                    ):
                        raise K2AdmissionError("session provisioning conflicts with history")
                else:
                    previous_provision = connection.execute(
                        """
                        SELECT agent_id, lineage_id, expected_node_id, worker_id
                        FROM k2_provision_history
                        WHERE transport_identity = ?
                        ORDER BY session_generation LIMIT 1
                        """,
                        (transport_identity,),
                    ).fetchone()
                    if previous_provision and previous_provision != (
                        provision.agent_id,
                        provision.lineage_id,
                        provision.expected_node_id,
                        provision.worker_id,
                    ):
                        raise K2AdmissionError("transport identity cannot be remapped")
                    if connection.execute(
                        """
                        SELECT 1 FROM k2_provision_history
                        WHERE transport_identity = ? AND session_id = ? LIMIT 1
                        """,
                        (transport_identity, session_id),
                    ).fetchone():
                        raise K2AdmissionError("session ID reuse rejected")
                    connection.execute(
                        """
                        INSERT INTO k2_provision_history (
                            transport_identity, agent_id, lineage_id,
                            expected_node_id, worker_id, sector_count, session_id,
                            session_generation
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            transport_identity,
                            provision.agent_id,
                            provision.lineage_id,
                            provision.expected_node_id,
                            provision.worker_id,
                            provision.sector_count,
                            session_id,
                            session_generation,
                        ),
                    )

                connection.execute(
                    """
                    INSERT INTO k2_outbox (event_key, payload_json, delivered)
                    VALUES (?, ?, 0)
                    """,
                    (
                        event_key,
                        json.dumps(
                            payload,
                            ensure_ascii=False,
                            sort_keys=True,
                            separators=(",", ":"),
                        ),
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO k2_cursor (
                        transport_identity, agent_id, lineage_id, worker_id,
                        session_id, session_generation, seq, raw_sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(transport_identity) DO UPDATE SET
                        agent_id=excluded.agent_id,
                        lineage_id=excluded.lineage_id,
                        worker_id=excluded.worker_id,
                        session_id=excluded.session_id,
                        session_generation=excluded.session_generation,
                        seq=excluded.seq,
                        raw_sha256=excluded.raw_sha256
                    """,
                    (
                        transport_identity,
                        provision.agent_id,
                        provision.lineage_id,
                        provision.worker_id,
                        session_id,
                        session_generation,
                        packet.seq,
                        raw_sha256,
                    ),
                )
                connection.commit()
        except sqlite3.Error as exc:
            self._poisoned = True
            raise K2AdmissionError("cursor transaction failed") from exc
        emitted = self._drain_outbox(event_key)
        if emitted is None:
            raise K2AdmissionError("admitted packet remains pending in durable outbox")
        return emitted

    def _drain_outbox(self, target_event_key: Optional[str] = None):
        target_event = None
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                pending = connection.execute(
                    "SELECT event_key, payload_json FROM k2_outbox ORDER BY rowid"
                ).fetchall()
                for event_key, payload_json in pending:
                    payload = json.loads(payload_json)
                    transport_identity = payload.get("transport_identity")
                    session_id = payload.get("session_id")
                    session_generation = payload.get("session_generation")
                    agent_id = payload.get("provisioned_agent_id")
                    provision = self.provisions.get(transport_identity)
                    telemetry = payload.get("telemetry")
                    if not isinstance(telemetry, dict):
                        raise K2AdmissionError("invalid pending K2 telemetry")
                    reported_node_id = payload.get("reported_node_id")
                    worker_id = telemetry.get("worker_id")
                    sequence = telemetry.get("seq")
                    expected_event_key = hashlib.sha256(
                        f"{transport_identity}\0{session_id}\0{session_generation}\0{sequence}".encode(
                            "utf-8"
                        )
                    ).hexdigest()
                    if (
                        provision is None
                        or not isinstance(session_id, str)
                        or not isinstance(session_generation, int)
                        or isinstance(session_generation, bool)
                        or not isinstance(sequence, int)
                        or isinstance(sequence, bool)
                        or not 0 <= sequence <= 0xFFFFFFFF
                        or not isinstance(payload.get("raw_sha256"), str)
                        or len(payload["raw_sha256"]) != 64
                        or event_key != expected_event_key
                        or agent_id not in original_scout_map()
                        or payload.get("provisioned_lineage_id") != agent_id
                        or payload.get("protocol") != INTERFACE_VERSION
                        or payload.get("source_bound") is not False
                        or payload.get("confidence_authority") is not False
                        or provision.agent_id != agent_id
                        or provision.lineage_id != payload.get("provisioned_lineage_id")
                        or provision.expected_node_id != reported_node_id
                        or provision.worker_id != worker_id
                        or not isinstance(payload.get("sector_count"), int)
                        or isinstance(payload.get("sector_count"), bool)
                        or not 1 <= payload["sector_count"] <= 0x100
                        or telemetry.get("sector") >= payload["sector_count"]
                        or telemetry.get("predicted_sector") >= payload["sector_count"]
                    ):
                        raise K2AdmissionError("invalid pending K2 outbox record")
                    history = connection.execute(
                        """
                        SELECT agent_id, lineage_id, expected_node_id, worker_id,
                               sector_count
                        FROM k2_provision_history
                        WHERE transport_identity = ? AND session_id = ?
                          AND session_generation = ?
                        """,
                        (transport_identity, session_id, session_generation),
                    ).fetchone()
                    cursor = connection.execute(
                        """
                        SELECT agent_id, lineage_id, worker_id, session_id,
                               session_generation, seq, raw_sha256
                        FROM k2_cursor WHERE transport_identity = ?
                        """,
                        (transport_identity,),
                    ).fetchone()
                    if (
                        history
                        != (
                            agent_id,
                            payload.get("provisioned_lineage_id"),
                            reported_node_id,
                            worker_id,
                            payload["sector_count"],
                        )
                        or cursor is None
                        or cursor[:3] != (agent_id, payload.get("provisioned_lineage_id"), worker_id)
                        or cursor[4] < session_generation
                        or provision.session_generation < cursor[4]
                        or (
                            provision.session_generation == cursor[4]
                            and provision.session_id != cursor[3]
                        )
                        or (
                            session_generation == cursor[4]
                            and provision.session_generation == cursor[4]
                            and provision.sector_count != payload["sector_count"]
                        )
                        or (
                            cursor[4] == session_generation
                            and (
                                sequence > cursor[5]
                                or (
                                    sequence == cursor[5]
                                    and payload["raw_sha256"] != cursor[6]
                                )
                            )
                        )
                    ):
                        raise K2AdmissionError("pending K2 record conflicts with provisioning history")
                    event = next(
                        (
                            item
                            for item in self.runtime.blackboard.events
                            if isinstance(item.payload, dict)
                            and item.payload.get("adapter_event_key") == event_key
                        ),
                        None,
                    )
                    if event is None:
                        event = self.runtime.emit(
                            agent_id,
                            "STATE_DELTA",
                            payload,
                            source_bound=False,
                            event_id=f"K2::{event_key}",
                        )
                    connection.execute(
                        "UPDATE k2_outbox SET delivered = 1 WHERE event_key = ?",
                        (event_key,),
                    )
                    if event_key == target_event_key:
                        target_event = event
                connection.commit()
        except sqlite3.Error as exc:
            self._poisoned = True
            raise K2AdmissionError("outbox transaction failed") from exc
        except Exception as exc:
            self._poisoned = True
            if isinstance(exc, K2AdmissionError):
                raise
            raise K2AdmissionError("outbox delivery failed") from exc
        return target_event

    def cursor(self, transport_identity: str) -> Optional[dict]:
        if not isinstance(transport_identity, str):
            raise K2AdmissionError("invalid transport identity")
        if transport_identity not in self.provisions:
            raise K2AdmissionError("unprovisioned transport identity")
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT agent_id, lineage_id, worker_id, session_id,
                           session_generation, seq, raw_sha256
                    FROM k2_cursor WHERE transport_identity = ?
                    """,
                    (transport_identity,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise K2AdmissionError("cursor store unavailable or corrupt") from exc
        if row is None:
            return None
        keys = (
            "agent_id",
            "lineage_id",
            "worker_id",
            "session_id",
            "session_generation",
            "seq",
            "raw_sha256",
        )
        return dict(zip(keys, row))
