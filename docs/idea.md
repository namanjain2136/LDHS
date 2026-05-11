# 💡 Project Idea — Layered Data Hygiene System (LDHS)

## Concept

The **Layered Data Hygiene System** applies the **OSI network model as a metaphor** for data classification and cleaning. Just as network traffic passes through layers of rules on its way through a network stack, data packets in LDHS are processed through layer-specific cleaning policies before being stored or forwarded.

This is particularly useful in contexts where:
- Different types of data (logs, sessions, routing tables) need different cleaning strategies.
- You want an explainable, policy-driven record of *why* data was cleaned or kept.
- You need a general-purpose data hygiene engine that is extensible by layer.

---

## Motivation

In distributed systems and microservices:
- **Application logs** accumulate DEBUG/INFO noise that wastes storage and obscures important errors.
- **Session stores** fill up with expired session tokens that are never cleaned.
- **Routing tables** grow stale with dead routes that degrade network performance.

LDHS provides a unified, API-driven interface to clean all these categories in one place, with:
- Clear audit trails (every packet records its decision and the policy that triggered it)
- ML-assisted decision-making that learns from historical data
- Real-time monitoring via WebSocket

---

## OSI Layer Mapping

| OSI Layer | LDHS Mapping | Data Type | Cleaning Strategy |
|---|---|---|---|
| Layer 7 — Application | Application Layer | Logs, Cache entries | Remove DEBUG/INFO logs; evict stale cache (>300s) |
| Layer 4 — Transport | Transport Layer | Sessions | Expire sessions with TTL ≤ 0 |
| Layer 3 — Network | Network Layer | Routes | Remove routes with TTL ≤ 0 or metric > 100 |

---

## Architecture

```
[ Client / Dashboard ]
         │
         ▼
[ FastAPI REST + WebSocket (main.py) ]
         │
    ┌────┴────┐
    │         │
    ▼         ▼
[ ML         [ Rule-Based ]
  Classifier ]  (layer_identifier.py)
    │
    └──────────────┐
                   ▼
         [ Data Store (database.py) ]
            Primary: MongoDB
            Fallback: storage.json
```

## Key Design Decisions

1. **MongoDB as primary, JSON as fallback** — Ensures data survives restarts and can be queried at scale. JSON is kept for zero-infrastructure local development.
2. **Rule-based fallback for ML** — When the ML model is not trained or confidence is below 0.7, the system falls back to deterministic rule-based cleaning. This ensures the system is always operational even without training data.
3. **WebSocket for live updates** — Packet capture events are broadcast in real-time to all connected dashboard clients.
4. **Scapy integration** — Real packets from network interfaces can be ingested, mapped to LDHS's internal Packet model, and cleaned in real time.

---

## Extension Points

- **New OSI layers**: Add cases to `rule_based_classification()` in `layer_identifier.py`.
- **New cleaning policies**: Update layer-specific branches with new threshold/rule logic.
- **New ML algorithms**: Add to `PacketClassifier.AVAILABLE_ALGORITHMS` in `ml_classifier.py`.
- **New storage backends**: Extend `Store` in `database.py` with Redis, PostgreSQL, etc.
