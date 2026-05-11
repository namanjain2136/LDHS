# 📊 Current Status — Layered Data Hygiene System

Last updated: 2026-03-11

---

## System Overview

| Component | Status | Note |
|---|---|---|
| **FastAPI Backend** | ✅ Operational | Running on 8000 |
| OSI rule-based classification | ✅ Working | Application / Transport / Network layers all handled |
| **ML Classification** | ⚠️ Fallback active | Rule-based (deps missing) |
| **MongoDB Integration** | ✅ Primary Storage | Connected via `.env` |
| **JSON Fallback** | ✅ Active | Used if Mongo connection fails |
| Packet sniffer (Scapy) | ✅ Working | Requires admin/root privileges |
| WebSocket live updates | ✅ Working | Broadcasts packet events to all connected clients |
| `/health` endpoint | ✅ Added | Returns DB type, connection state, ML status |
| **React Frontend** | ✅ Operational | Running on 3000 (Vite), primary input dashboard |
| Dashboard (HTML) | ✅ Working | Legacy page served at `/` and `/dashboard` |

---

## Storage Architecture (Post-Fix)

```
Write path:
  store_result() → [MongoDB] → success? done : [JSON fallback]

Read/startup path:
  __init__() → load_from_mongo() → success? done : load_from_file()

Cleanup path:
  clear_old_data() → delete from [MongoDB] + trim in-memory list + save_to_file()
```

## API Endpoints Status

| Endpoint | Method | Status |
|---|---|---|
| `/` | GET | ✅ Legacy dashboard |
| `/dashboard` | GET | ✅ Legacy dashboard |
| `/packet` | POST | ✅ Process single packet |
| `/simulate` | GET | ✅ Batch test |
| `/stats` | GET | ✅ System stats |
| `/results` | GET | ✅ Recent results |
| `/storage/logs` | GET | ✅ Fixed (queries `stores` with layer filter) |
| `/storage/routes` | GET | ✅ Fixed (queries `stores` with layer filter) |
| `/storage/sessions` | GET | ✅ Working |
| `/storage/cache` | GET | ✅ Working |
| `/reset` | DELETE | ✅ Working |
| `/health` | GET | ✅ **New** |
| `/packet/application` | GET | ✅ Working |
| `/packet/transport` | GET | ✅ Working |
| `/packet/network` | GET | ✅ Working |
| `/capture/start` | POST | ✅ Working (requires admin) |
| `/capture/stop` | POST | ✅ Working |
| `/capture/status` | GET | ✅ Working |
| `/capture/interfaces` | GET | ✅ Working |
| `/ml/train` | POST | ✅ Fixed (reads from store, not raw JSON) |
| `/ml/status` | GET | ✅ Working |
| `/ml/algorithm` | POST | ✅ Working |
| `/ml/toggle` | POST | ✅ Fixed (scoping bug resolved) |
| `/ws/live` | WS | ✅ Working |

---

## Known Limitations

| Limitation | Impact | Tracking |
|---|---|---|
| In-memory capped at 1000 results | Data loss possible at very high throughput before Mongo write | ISSUE-011 |
| WebSocket dead connection not auto-cleaned | Memory leak on mass disconnect | ISSUE-012 |
| No MongoDB indexes created automatically | Slow queries on large datasets | Backlog |
| No authentication/authorization | Open API in current state | Backlog |
| No automated test suite | Regressions difficult to catch | Backlog |

---

## Environment Requirements

| Variable | Default | Purpose |
|---|---|---|
| `MONGO_URI` | *(unset)* | MongoDB connection string. If unset, JSON-only mode. |
| `MONGO_DB` | `ldhs` | Database name in MongoDB |

## Dependencies

```
fastapi, uvicorn        — web server
pydantic                — data validation
scapy                   — packet capture
pymongo                 — MongoDB client (optional but recommended)
pandas, scikit-learn    — ML features (optional)
joblib                  — model persistence (optional)
xgboost                 — XGBoost algorithm (optional)
```
