<div align="center">

# JANUS Distributed AI Swarm
### ESP32 / M5Stack firmware & telemetry experiments

![Status](https://img.shields.io/badge/status-active%20engineering-2f81f7)
![Class](https://img.shields.io/badge/class-embedded%20%2F%20distributed-6e7681)
![License](https://img.shields.io/badge/license-source--available%20evaluation-orange)

`heterogeneous nodes` · `explicit protocol boundaries` · `observer-first review`

</div>

## Abstract

This repository contains the public firmware surface for a heterogeneous ESP32/M5Stack swarm: UI stations, telemetry/observer nodes, experimental workers, and ESP32-P4 bring-up code.

It is an **embedded-systems engineering project**. Node names and visual themes are project vocabulary, not claims about intelligence or physical prediction.

The maintained repository is now **source-available for evaluation, not open source**. Historical revisions were previously published under MIT; those historical grants remain valid for the material received under them. See [`LICENSE`](LICENSE) and [`LICENSE_HISTORY.md`](LICENSE_HISTORY.md).

## Current status

| Area | Public scope |
| --- | --- |
| Firmware | multiple ESP32/M5Stack sketches and compatibility snapshots |
| Protocols | ESP-NOW packet/ABI rules and recovery behavior |
| Observability | telemetry, heartbeat, stale-node and observer paths |
| Builds | selected assembled sketches compiled/static-checked in CI |
| P4 work | observer/UI/protocol bring-up; separate tracks remain separate until tested |

Machine-readable status: [`PROJECT_STATUS.json`](PROJECT_STATUS.json)

### K2 native protocol recovery — HOLD

As of 2026-12-10 23:37 Kyiv, the [frozen contract](https://github.com/Hawkar-usls/janus-meta-registry/blob/8567593a0024a396e86ad31df6afa88c8c8fe374/data/K2_R1_1_NATIVE_PROTOCOL_RECOVERY.json) is only partially implemented. The K2 codec and C++ source-layout checks are proposed, not verified. [Actions run 48653286983](https://github.com/Hawkar-usls/janus-distributed-ai-swarm/actions/runs/48653286983) for head `8dfb08c1c8d3ad40c52f27a67e017a47c110497a` requires approval: zero jobs and zero tests executed. A later head requires its own Actions result.

No telemetry is admitted by the codec. Trusted sender/session provisioning, replay-safe durable cursors, runtime and 17-scout Conductor integration, and independent review remain outstanding. The Conductor is in a separate repository. Synthetic packets are not autonomous cycles or real observations. TACHYON training and promotion remain **HOLD** pending real observations and the contract's evaluation; packet confidence is not evidence or authority.

## Core invariants

```text
MATURITY = ACTIVE_ENGINEERING
SENSOR_TRUTH != PREDICTION_OR_UI_FICTION
OBSERVER_ONLY_SUBMIT_PRESSURE = 0
SHA256_SEMANTICS = UNCHANGED
TARGET_MATH = UNCHANGED
POOL_DIFFICULTY_SEMANTICS = UNCHANGED
SUBMIT_SEMANTICS = UNCHANGED
PRIMARY_MISSION = PROTECTED
SIDE_QUEST_BUDGET = BOUNDED
IMMUTABLE_TRUTH_CORE + LEARNABLE_POLICY_AROUND_IT
```

Adaptive experiments may change scheduling choices such as nonce order, lane, stride, sector, batch pressure, safe local model weights or resource allocation. They are not permitted to reinterpret the hash function, acceptance target, sensor truth, packet ABI, identity/provenance or user-control gates.

The swarm is intentionally heterogeneous: a node is expected to preserve its own specialization while contributing bounded work and state to the collective. See [`docs/AUTONOMOUS_SPECIALIST_DOCTRINE.md`](docs/AUTONOMOUS_SPECIALIST_DOCTRINE.md).

## Boundary

This repository does **not** claim:

- artificial general intelligence;
- precognition or access to future physical information;
- mining advantage or profitability;
- production safety certification;
- autonomous authority over people or external systems.

## Reviewer path

- [`PROJECT_MAP.md`](PROJECT_MAP.md) — current components and file map.
- [`docs/current-swarm-state.md`](docs/current-swarm-state.md) — current working state.
- [`docs/swarm-critical-rules.md`](docs/swarm-critical-rules.md) — invariants and recovery rules.
- [`docs/AUTONOMOUS_SPECIALIST_DOCTRINE.md`](docs/AUTONOMOUS_SPECIALIST_DOCTRINE.md) — mandatory primary-mission / bounded-side-quest / safe-learning doctrine.
- [`docs/ADV_ELITE_ZIM_SPECIALIST_ADOPTION.md`](docs/ADV_ELITE_ZIM_SPECIALIST_ADOPTION.md) — immediate ADV_Elite architecture adoption of the generalizable Zim properties.
- [`docs/architecture.md`](docs/architecture.md) — architecture.
- [`docs/technical-boundaries.md`](docs/technical-boundaries.md) — claim/safety boundaries.
- [`M5STACK_REVIEW_GUIDE.md`](M5STACK_REVIEW_GUIDE.md) — hardware-oriented review path.
- [`IP_NOTICE.md`](IP_NOTICE.md) — provenance, HELIOS relationship and IP boundaries.
- [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) — external dependency/notice register.
- [`portfolio-visibility.json`](https://github.com/Hawkar-usls/Janus/blob/main/portfolio-visibility.json) — account-wide maturity classification.

## Repository layout

```text
firmware/          active and compatibility sketches
tools/             sketch assembly / build helpers
docs/              architecture and current notes
audits/            public review snapshots
configs/examples/  placeholder configuration
tests/static_checks/ lightweight public checks
```

Selected multi-tab sketches can be assembled with:

```bash
python tools/assemble_swarm_sketches.py
```

Use the board settings documented next to the target firmware. Keep Wi-Fi credentials, API keys, wallet-like identifiers, and private NAS endpoints in ignored local configuration.

## Commercial / HELIOS boundary

This swarm contains background engineering relevant to later JANUS systems, including generalized coordinator/worker and recovery patterns used as lineage for JANUS HELIOS.

Public access does **not** grant rights to deploy later source-available revisions commercially, white-label them, sublicense them, or treat this repository as automatically included in a HELIOS acquisition.

A commercial or acquisition transaction must state exactly which repository snapshot, code, background IP, know-how, and rights are included.

Historical MIT snapshots remain subject to the historical MIT permissions described in [`LICENSE_HISTORY.md`](LICENSE_HISTORY.md); the project does not pretend those already-granted rights can be revoked retroactively.

## Safety

Hardware, RF, power, thermal, and unattended-operation risks depend on the physical build and deployment. Public firmware and CI results are not a safety certification.

## License

Current maintained revisions: **JANUS Distributed AI Swarm Source-Available Evaluation License v1.1**.

Commercial, production, OEM, white-label, hosted, sublicensing, and acquisition rights require a separate written agreement unless a specific file states otherwise.

Historical MIT boundary: see [`LICENSE_HISTORY.md`](LICENSE_HISTORY.md).

Third-party libraries/vendor sources retain their own licenses; see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and upstream terms before redistribution or deployment.

Presentation follows the account's [public repository standard](https://github.com/Hawkar-usls/Janus/blob/main/docs/PUBLIC_REPOSITORY_PRESENTATION_STANDARD.md).
