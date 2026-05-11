# Implementation Plan — Layered Data Hygiene System Fixes & Docs

## Background

The system is a FastAPI-based OSI-layer-aware data cleaning engine. Several critical issues were identified:

1. **MongoDB architecture is reversed** — JSON is effectively primary, MongoDB is a secondary "bonus" write.
2. **Startup data loss** — Only JSON is read on boot; MongoDB data is ignored.
3. **No retry/reconnect** for MongoDB failures.
4. **[clear_old_data()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#134-140)** only clears in-memory array, not MongoDB.
5. **[get_logs()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/main.py#153-162) / [get_routes()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#104-112)** query wrong Mongo collections ([logs](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/main.py#153-162)/[routes](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#104-112)) but all data is stored in `stores`.
6. **ML dependency failures** are too silent.
7. **`/ml/toggle`** endpoint has a scoping bug (assigning to a module-level variable in local scope has no effect).
8. **No `/health` endpoint**.
9. **Documentation is minimal/missing** — no idea.md, todo.md, currentstatus.md, issues.md.

---

## Proposed Changes

### Documentation (New Files)

#### [NEW] docs/idea.md
Project concept, motivation, OSI layer mapping, architecture overview.

#### [NEW] docs/todo.md
Developer-facing prioritised todo list.

#### [NEW] docs/currentstatus.md
Current feature status, what works, what doesn't.

#### [NEW] docs/issues.md
Issue tracker with priority, description, and fix status.

#### [MODIFY] README.md
Full rewrite with setup, MongoDB config, API reference, architecture diagram, and troubleshooting.

---

### Core Fix — database.py

#### [MODIFY] database.py

1. **MongoDB becomes PRIMARY**: [store_result()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#43-78) writes to Mongo first. JSON write only happens when Mongo is unavailable.
2. **Startup loads from MongoDB**: [__init__](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/ml_classifier.py#44-52) calls `load_from_mongo()` first; falls back to [load_from_file()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#152-162) if Mongo unavailable.
3. **Connection retry**: Added `_connect_mongo()` helper with retry (3 attempts, 2s delay).
4. **[clear_old_data()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#134-140)**: Also clears matching documents from MongoDB.
5. **[get_logs()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/main.py#153-162) / [get_routes()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#104-112) / [get_sessions()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/main.py#174-178)**: All query the `stores` collection (where data actually lives) with a `packet.layer` filter on MongoDB. Removed wrong [logs](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/main.py#153-162)/[routes](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#104-112) sub-collection references.
6. **`/health` helper**: Added `get_health()` method returning DB connection status.
7. **Stats sync**: Stats are recalculated from MongoDB on startup for accuracy.

---

### Fix — ml_classifier.py

#### [MODIFY] ml_classifier.py

1. **Verbose failure logging**: Print the full exception when ML deps fail, not just a short message.
2. **Expose `ML_DEPS_AVAILABLE`** cleanly via a function for the API to call.

---

### Fix — layer_identifier.py

#### [MODIFY] layer_identifier.py

1. **[train_ml_model()](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/layer_identifier.py#84-108)** loads training data from the [store](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/database.py#43-78) object (which handles Mongo/JSON automatically) instead of reading [storage.json](file:///C:/Users/swana/Desktop/Swananada/BTech/Sixth_Sem/NoSql/files/storage.json) directly.

---

### Fix — main.py

#### [MODIFY] main.py

1. **Add `/health` endpoint** that returns DB type, connection status, and ML status.
2. **Fix `/ml/toggle`** — Use `layer_identifier` module attribute assignment properly.

---

## Verification Plan

### Manual Testing (No Automated Test Suite Found)

**1. Without MongoDB (JSON-only mode)**
```bash
# Start without MONGO_URI
uvicorn main:app --reload --port 8000

# Simulate some packets
curl http://localhost:8000/simulate?count=20

# Check stats
curl http://localhost:8000/stats

# Check health
curl http://localhost:8000/health

# Restart server — data should reload from storage.json
curl http://localhost:8000/stats
```

**2. With MongoDB (Primary mode)**
```bash
# Start with MONGO_URI set
set MONGO_URI=mongodb://localhost:27017
set MONGO_DB=ldhs_test
uvicorn main:app --reload --port 8000

# Simulate packets
curl http://localhost:8000/simulate?count=30

# Check health — should show mongo connected
curl http://localhost:8000/health

# Check logs endpoint
curl http://localhost:8000/storage/logs

# Restart — stats should reload from MongoDB
curl http://localhost:8000/stats
```

**3. ML Toggle Fix**
```bash
curl -X POST "http://localhost:8000/ml/toggle?enabled=false"
curl http://localhost:8000/ml/status  # ml_enabled should be false
curl -X POST "http://localhost:8000/ml/toggle?enabled=true"
curl http://localhost:8000/ml/status  # ml_enabled should be true
```
