"""Canonical Demiurge scout identities; IDs are copied from its v1 manifest."""
from __future__ import annotations

from typing import Dict, Tuple


ORIGINAL_SCOUT_ROSTER: Tuple[Tuple[str, str], ...] = (
    ("SCOUT_AURA_ORACLE_01", "ORACLE_LIAISON"),
    ("SCOUT_HRAIN_02", "COGNITION_RECON"),
    ("SCOUT_INAIHR_03", "REVERSE_COGNITION_RECON"),
    ("SCOUT_COSMOS_04", "COSMOS_RECON"),
    ("SCOUT_META_REGISTRY_05", "REGISTRY_RECON"),
    ("SCOUT_DISTRIBUTED_SWARM_06", "SWARM_TOPOLOGY_RECON"),
    ("SCOUT_TERMINAL_07", "TERMINAL_RECON"),
    ("SCOUT_DEMIHEAD_08", "ARBITER_RECON"),
    ("SCOUT_FUNDAMENTUM_09", "FUNDAMENT_RECON"),
    ("SCOUT_CAT_10", "ADVERSARIAL_RECON"),
    ("SCOUT_SCOBY_11", "BIO_MATERIAL_RECON"),
    ("SCOUT_LAPIS_12", "MATERIAL_SYMBOL_RECON"),
    ("SCOUT_VOICE_13", "VOICE_RECON"),
    ("SCOUT_ECHO_PYRAMID_14", "ACOUSTIC_RECON"),
    ("SCOUT_TRANCEPTION_15", "METHOD_RECON"),
    ("SCOUT_AIFC_16", "VERIFIER_RECON"),
    ("SCOUT_GENESIS_17", "HABITAT_RECON"),
)

SCOUT_ROSTER_SOURCE = (
    "Hawkar-usls/Janus-Demiurge:scout_swarm/SCOUT_SWARM_MANIFEST-v1.json"
    "@8ea1c84ecf90c6df21a842f12f9ea419829453a2"
)


def original_scout_map() -> Dict[str, str]:
    return dict(ORIGINAL_SCOUT_ROSTER)
