#!/usr/bin/env python3
"""Kenshi K2 v1 wire codec; decoding alone does not authenticate a sender."""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Tuple


_PACKET = struct.Struct("<2sBB24sIHI2BI4Bb9f")


@dataclass(frozen=True)
class KenshiK2Packet:
    flags: int
    node_id_raw: bytes
    seq: int
    worker_id: int
    uptime_ms: int
    active_bubble_nodes: int
    virtual_nodes: int
    world_flags: int
    sector: int
    predicted_sector: int
    job_state: int
    priority: int
    rssi: int
    entropy: float
    activity: float
    confidence: float
    values: Tuple[float, float, float, float, float, float]

    @property
    def node_id(self) -> str:
        return self.node_id_raw.split(b"\0", 1)[0].decode("ascii")


def decode_k2(raw: bytes) -> KenshiK2Packet:
    if not isinstance(raw, bytes) or len(raw) != _PACKET.size:
        raise ValueError("K2 packet must be exactly 85 bytes")
    magic, version, flags, node_id, *fields = _PACKET.unpack(raw)
    if magic != b"K2" or version != 1:
        raise ValueError("invalid K2 magic or version")
    name, separator, _ = node_id.partition(b"\0")
    if not separator or not name or any(c < 33 or c > 126 for c in name):
        raise ValueError("invalid K2 node ID")
    if fields[8] > 5:
        raise ValueError("invalid K2 job state")
    if not all(math.isfinite(value) for value in fields[11:]):
        raise ValueError("nonfinite K2 float")
    return KenshiK2Packet(
        flags,
        node_id,
        *fields[:14],
        tuple(fields[14:]),
    )


def encode_k2(packet: KenshiK2Packet) -> bytes:
    if not isinstance(packet, KenshiK2Packet):
        raise ValueError("packet must be a KenshiK2Packet")
    try:
        if not isinstance(packet.node_id_raw, bytes) or len(packet.node_id_raw) != 24:
            raise ValueError("node_id_raw must be exactly 24 bytes")
        if len(packet.values) != 6:
            raise ValueError("K2 requires six values")
        raw = _PACKET.pack(
            b"K2", 1, packet.flags, packet.node_id_raw, packet.seq,
            packet.worker_id, packet.uptime_ms, packet.active_bubble_nodes,
            packet.virtual_nodes, packet.world_flags, packet.sector,
            packet.predicted_sector, packet.job_state, packet.priority,
            packet.rssi, packet.entropy, packet.activity, packet.confidence,
            *packet.values,
        )
    except (struct.error, OverflowError, TypeError) as exc:
        raise ValueError("invalid K2 fields") from exc
    decode_k2(raw)
    return raw
