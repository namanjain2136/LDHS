# Layered Data Hygiene System

> **OSI-Inspired, Layer-Aware Data Cleaning Engine**
> FastAPI backend · MongoDB primary · JSON fallback · ML-assisted decisions · Real-time WebSocket

---

## What It Does

The **Layered Data Hygiene System (LDHS)** processes data "packets" and applies cleaning policies based on which OSI network layer they represent:

| OSI Layer | LDHS Layer | Data Types | Cleaning Policy |
|---|---|---|---|
| L7 — Application | `application` | Logs, Cache | Remove DEBUG/INFO logs; evict cache entries older than 300 s |
| L4 — Transport | `transport` | Sessions | Expire sessions with TTL ≤ 0 |
| L3 — Network | `network` | Routes | Remove routes with TTL ≤ 0 or routing metric > 100 |

Every packet produces a **CleaningResult** that records the decision (`KEPT` / `CLEANED`), the reason, and the policy that triggered it — giving you a full audit trail.

---

## Quick Start

### 1. Install dependencies

```bash
# Minimal (no ML features)
pip install fastapi uvicorn pydantic scapy pymongo

# Full (with ML)
pip install -r requirements.txt
```

> **Windows note**: Building `scikit-learn` requires Microsoft C++ Build Tools.
> Run `winget install Microsoft.VisualStudio.2022.BuildTools` or download from the Visual Studio website.

### 2. Start the backend

```bash
uvicorn main:app --reload --port 8000
```

### 3. Start the frontend dashboard

```bash
cd frontend
npm run dev -- --port 3000
```

Open **http://localhost:3000** for the interactive dashboard.

Legacy HTML dashboard is still available at **http://localhost:8000/dashboard**.

---

## MongoDB Setup (Recommended)

By default the system stores data in `storage.json` (local JSON file).

To use **MongoDB as primary storage**, set these environment variables before starting:

```bash
# Windows (PowerShell)
$env:MONGO_URI = "mongodb://localhost:27017"
$env:MONGO_DB  = "ldhs"         # optional, default is "ldhs"

# Linux / macOS
export MONGO_URI="mongodb://localhost:27017"
export MONGO_DB="ldhs"
```

**Storage priority (MongoDB mode)**:
- **Write**: MongoDB first → JSON fallback on failure
- **Read / startup**: MongoDB first → JSON fallback on failure
- **Cleanup**: Removes old documents from both MongoDB and JSON

---

## Architecture

```
[ Browser Dashboard / API Client ]
             │
             ▼
  [ FastAPI + WebSocket (main.py) ]
             │
     ┌───────┴────────┐
     ▼                ▼
[ ML Classifier ]  [ Rule-Based ]     ← layer_identifier.py
    │
    └──────────────┐
                   ▼
         [ Store (database.py) ]
          Primary  → MongoDB
          Fallback → storage.json
```

### Key Files

| File | Role |
|---|---|
| `main.py` | FastAPI app, REST endpoints, WebSocket, startup |
| `layer_identifier.py` | OSI classification logic (ML + rule-based) |
| `database.py` | Storage layer (MongoDB primary, JSON fallback) |
| `ml_classifier.py` | scikit-learn / XGBoost packet classifier |
| `data_generator.py` | Synthetic packet generator for testing |
| `packet_sniffer.py` | Real-time Scapy packet capture |
| `models/packet.py` | Pydantic data models |
| `docs/` | Project documentation |

---

## API Reference

### Core

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Legacy HTML dashboard |
| `GET` | `/dashboard` | Legacy HTML dashboard |
| `GET` | `/health` | System health (DB + ML status) |
| `GET` | `/stats` | Cumulative cleaning statistics |
| `GET` | `/results?limit=50` | Recent cleaning results |
| `DELETE` | `/reset` | Reset all data and statistics |

### Packet Processing

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/packet` | Process a single packet |
| `GET` | `/simulate?count=20` | Run a batch simulation |
| `GET` | `/packet/application` | Generate + process an application-layer packet |
| `GET` | `/packet/transport` | Generate + process a transport-layer packet |
| `GET` | `/packet/network` | Generate + process a network-layer packet |

### Storage Views

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/storage/logs` | Application-layer results |
| `GET` | `/storage/routes` | Network-layer results |
| `GET` | `/storage/sessions` | Transport-layer results |
| `GET` | `/storage/cache` | Results with a cache key |

### Packet Capture (requires admin/root)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/capture/start?interface=eth0` | Start real-time packet capture |
| `POST` | `/capture/stop` | Stop capture |
| `GET` | `/capture/status` | Capture status and count |
| `GET` | `/capture/interfaces` | List available network interfaces |

### Machine Learning

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/ml/status` | Model status, algorithm, feature importance |
| `POST` | `/ml/train?algorithm=random_forest` | Train model on stored data |
| `POST` | `/ml/algorithm?algorithm=gradient_boosting` | Switch algorithm |
| `POST` | `/ml/toggle?enabled=true` | Enable / disable ML classification |

Available algorithms: `random_forest`, `gradient_boosting`, `xgboost` (if installed).

### WebSocket

```
ws://localhost:8000/ws/live
```
Receives live JSON events whenever a packet is processed by the sniffer.

---

## Example Requests

### Process a single packet
```bash
curl -X POST http://localhost:8000/packet \
  -H "Content-Type: application/json" \
  -d '{"layer": "transport", "session_id": "sess_ABC123", "session_ttl": 0}'
```
```json
{
  "action": "CLEANED",
  "reason": "Session expired: TTL=0s — timeout cleanup triggered",
  "policy": "Policy: Session Timeout",
  "layer": "transport"
}
```

### Check system health
```bash
curl http://localhost:8000/health
```
```json
{
  "status": "ok",
  "storage": {
    "storage_mode": "mongodb",
    "mongodb_connected": true,
    "results_in_memory": 142
  },
  "ml": {
    "ml_deps_available": true,
    "ml_enabled": true,
    "model_trained": false,
    "current_algorithm": "random_forest"
  }
}
```

### Train the ML model
```bash
# First generate some data
curl "http://localhost:8000/simulate?count=50"

# Then train
curl -X POST "http://localhost:8000/ml/train?algorithm=random_forest"
```

---

## OSI Cleaning Policies (Rule-Based)

```
Application Layer (L7)
  ├── log_level in [DEBUG, INFO]  →  CLEANED  (Policy: Remove DEBUG/INFO Logs)
  └── cache_age_seconds > 300     →  CLEANED  (Policy: Stale Cache Cleanup)

Transport Layer (L4)
  └── session_ttl ≤ 0             →  CLEANED  (Policy: Session Timeout)

Network Layer (L3)
  ├── route_ttl ≤ 0               →  CLEANED  (Policy: Route TTL Cleanup)
  └── route_metric > 100          →  CLEANED  (Policy: Route Metric Cleanup)

All others → KEPT
```

---

## Documentation

| File | Purpose |
|---|---|
| [`docs/idea.md`](docs/idea.md) | Project concept, motivation, design decisions |
| [`docs/todo.md`](docs/todo.md) | Feature backlog and developer tasks |
| [`docs/currentstatus.md`](docs/currentstatus.md) | Current system status per component |
| [`docs/issues.md`](docs/issues.md) | Bug tracker with fix status |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MONGO_URI` | *(unset)* | MongoDB URI. If unset, JSON-only mode. |
| `MONGO_DB` | `ldhs` | MongoDB database name |
