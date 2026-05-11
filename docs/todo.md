# 📋 To-Do List — Layered Data Hygiene System

Last updated: 2026-03-11

---

## ✅ Completed

- [x] ISSUE-001: Make MongoDB PRIMARY storage, JSON as FALLBACK
- [x] ISSUE-002: Load from MongoDB on startup; fall back to JSON
- [x] ISSUE-003: Remove always-parallel JSON write when Mongo is available
- [x] ISSUE-004: Add MongoDB connection retry (3 attempts, 2s delay)
- [x] ISSUE-005: `clear_old_data()` — also purge matching documents from MongoDB
- [x] ISSUE-006: Fix `get_logs()` / `get_routes()` to query `stores` collection with layer filter
- [x] ISSUE-007: ML dependency failures now log full exception with clear warning
- [x] ISSUE-008: `train_ml_model()` reads from `store.get_results()` (Mongo-aware)
- [x] ISSUE-009: `/ml/toggle` — fix Python scoping bug for `USE_ML_CLASSIFIER`
- [x] ISSUE-010: Add `GET /health` endpoint (DB + ML status)
- [x] Create `docs/idea.md`
- [x] Create `docs/todo.md`
- [x] Create `docs/issues.md`
- [x] Create `docs/currentstatus.md`
- [x] Rewrite `README.md` with full API reference, MongoDB setup, architecture
- [x] Add `frontend/` React dashboard with Vite (Done)
- [x] Add `.env.example` to document all supported environment variables (Done)
- [x] Integrate REST API and WebSockets for live feed in React (Done)
- [x] Add MongoDB / JSON fallback status widget to UI (Done)
- [x] Broaden backend WebSocket broadcasting to include simulation events (Done)

---

## 🔄 In Progress / Backlog

### Backend Improvements
- [ ] **ISSUE-011** Remove hardcoded 1000-result in-memory cap; rely on MongoDB pagination for high throughput
- [ ] **ISSUE-012** Improve WebSocket broadcast — remove dead connections on send failure
- [ ] Add MongoDB indexes on `timestamp` and `packet.layer` fields for query performance
- [ ] Add `GET /health/db` endpoint with MongoDB ping latency & connection pool stats
- [ ] Add per-request logging middleware (request ID, duration, status)
- [ ] Add `GET /storage/stats/mongo` — show document counts per collection

### ML Improvements
- [ ] Periodic auto-retrain: trigger `train_ml_model()` when new sample count exceeds threshold
- [ ] Add confusion matrix endpoint (`GET /ml/metrics`) after training
- [ ] Persist `ML_DEPS_AVAILABLE` status in `/ml/status` response (already done partially)
- [ ] XGBoost availability check exposed in `/ml/status`

### Data & Storage
- [ ] Add MongoDB TTL index on `timestamp` field as an alternative to `clear_old_data()`
- [ ] Add `GET /export` endpoint — download all results as CSV
- [ ] Add data import endpoint — seed MongoDB from uploaded JSON

### Infrastructure
- [ ] Add `docker-compose.yml` for one-command startup with MongoDB + application
- [ ] Add `.env.example` to document all supported environment variables
- [ ] Add basic auth or API key middleware for production use
- [ ] Write automated pytest test suite (unit + integration)

### Dashboard / Frontend
- [ ] Add a "ML Model Status" card with accuracy/importance chart
- [ ] Add export button to download results from dashboard
- [ ] Add "Live Sniffer Control" toggle (Start/Stop) integrated with scapy
