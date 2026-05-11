# 🐛 Issues Tracker — Layered Data Hygiene System

Last updated: 2026-03-11

---

## Critical 🔴

### ISSUE-001 — MongoDB Not Used as Primary Storage
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: MongoDB was configured as a secondary write — `store_result()` always persisted to JSON first. MongoDB was only written to as a bonus when available. This meant JSON was the effective primary store.
**Fix**: Rewrote `store_result()` to write to MongoDB first. JSON write only occurs when MongoDB is unavailable.

---

### ISSUE-002 — Startup Loads Only from JSON; MongoDB Data Lost on Restart
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: `load_from_file()` was the only startup data loader. Any data in MongoDB was invisible after a restart if `storage.json` was empty or stale.
**Fix**: Added `load_from_mongo()` which is called first during `__init__`. Falls back to `load_from_file()` only when MongoDB is unreachable.

---

### ISSUE-003 — MongoDB Connection Always Parallel-Writes JSON
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: Even when MongoDB was connected, `save_to_file()` was called on every write, creating unnecessary I/O and giving JSON false primacy.
**Fix**: JSON save now only occurs when MongoDB is unavailable (true fallback pattern).

---

### ISSUE-004 — No MongoDB Connection Retry
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: MongoDB was connected exactly once at startup. If it failed, no retry was attempted; system silently continued in JSON-only mode with no reconnection logic.
**Fix**: Added `_connect_mongo()` with 3 retry attempts and 2-second delays. Also added `get_health()` for live status reporting.

---

## High Priority 🟡

### ISSUE-005 — `clear_old_data()` Only Clears Memory, Not MongoDB
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: The cleanup task ran every minute and cleared in-memory results older than 3 minutes, but never deleted the corresponding documents from MongoDB. Stale data accumulated indefinitely in Mongo.
**Fix**: `clear_old_data()` now also issues a `delete_many()` on MongoDB with the same time-based filter.

---

### ISSUE-006 — `get_logs()` / `get_routes()` Query Wrong Mongo Collections
**File**: `database.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: `get_logs()` was querying `mongo_db.logs` and `get_routes()` was querying `mongo_db.routes` — but all data is stored in `mongo_db.stores`. These endpoints always returned empty arrays when MongoDB was connected.
**Fix**: Updated all read methods to query `stores` with a `packet.layer` filter.

---

### ISSUE-007 — ML Dependency Failures Are Silent
**File**: `ml_classifier.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: When ML dependencies (scikit-learn, pandas, etc.) failed to import, the error was swallowed almost silently. `ML_DEPS_AVAILABLE` was set to `False` but the reason was not logged clearly, making it hard to diagnose on first run.
**Fix**: Full exception message is now printed with a prominent warning. Added `get_ml_info()` function for API exposure.

---

### ISSUE-008 — `train_ml_model()` Reads Only from `storage.json`
**File**: `layer_identifier.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: Training data was loaded directly from `storage.json` regardless of whether MongoDB was the primary store. When MongoDB was in use, training data could be missing or stale.
**Fix**: `train_ml_model()` now reads from `store.get_results()` which transparently handles both Mongo and JSON backends.

---

### ISSUE-009 — `/ml/toggle` Has a Python Scoping Bug
**File**: `main.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: The endpoint assigned `USE_ML_CLASSIFIER = enabled` inside the function scope — this assigned to a new local variable and had zero effect on the module-level variable in `layer_identifier`.
**Fix**: Now calls `layer_identifier.USE_ML_CLASSIFIER = enabled` using the module reference directly.

---

## Low Priority 🟢

### ISSUE-010 — No Health Check Endpoint
**File**: `main.py`
**Status**: ✅ Fixed (2026-03-11)
**Description**: No API endpoint existed to check the health of the system (DB connectivity, ML status).
**Fix**: Added `GET /health` endpoint.

---

### ISSUE-011 — In-memory Capped at 1000 Results (Hardcoded)
**File**: `database.py`
**Status**: 📋 Tracked (not blocking)
**Description**: In-memory `results` list is capped at 1000. For high-throughput scenarios this may drop data before it reaches MongoDB.
**Recommendation**: For production, remove in-memory cap and rely solely on MongoDB pagination.

---

### ISSUE-012 — WebSocket Broadcast Exception Silently Dropped
**File**: `main.py`
**Status**: 📋 Tracked (not blocking)
**Description**: `manager.broadcast()` wraps individual sends with `except: pass` — failed sends to disconnected clients are silently ignored without cleanup.
**Recommendation**: On send failure, remove the dead connection from `active_connections`.
