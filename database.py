"""
database.py — Storage backend for the Layered Data Hygiene System

Storage priority:
  PRIMARY  → MongoDB  (when MONGO_URI is set in .env and the server is reachable)
  FALLBACK → JSON file (storage.json, configurable via STORAGE_FILE in .env)

Environment variables (loaded from .env automatically):
  MONGO_URI              MongoDB connection URI  (unset → JSON-only mode)
  MONGO_DB               MongoDB database name   (default: "ldhs")
  STORAGE_FILE           Path to JSON fallback   (default: "storage.json")
"""

import json
import os
import time
from typing import Dict, Any, List
from datetime import datetime, timedelta
from pathlib import Path

# MongoDB client import (optional dependency)
try:
    from pymongo import MongoClient
    from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
except ImportError:
    MongoClient = None
    ConnectionFailure = None
    ServerSelectionTimeoutError = None
    print("[DB] pymongo not installed — MongoDB support disabled.")


class Store:
    """
    Unified storage backend.

    Write path:
        store_result() → [MongoDB] → success? done : [JSON fallback]

    Startup path:
        __init__() → _load_from_mongo() → success? done : _load_from_file()

    Cleanup path:
        clear_old_data() → MongoDB delete_many() + in-memory trim + JSON save
    """

    MAX_MEMORY = 1000  # in-memory cap (safety valve, not primary store)

    def __init__(self, persist_file: str = None):
        # Allow persist_file override; respect STORAGE_FILE env var
        _default = os.getenv("STORAGE_FILE", "storage.json")
        self.persist_file = Path(persist_file or _default)

        self.results: List[Dict[str, Any]] = []
        self.packets: List[Dict[str, Any]] = []
        self.stats: Dict[str, int] = {
            "total_packets": 0,
            "total_cleaned": 0,
            "application_cleaned": 0,
            "transport_cleaned": 0,
            "network_cleaned": 0,
        }

        # MongoDB config from env
        self.mongo_client = None
        self.mongo_db = None
        self._mongo_uri = os.getenv("MONGO_URI")
        self._mongo_db_name = os.getenv("MONGO_DB", "ldhs")

        # Print chosen mode so it's obvious on startup
        if self._mongo_uri:
            print(f"[DB] MongoDB URI detected: {self._mongo_uri} (db={self._mongo_db_name})")
            print("[DB] Mode: MongoDB PRIMARY → JSON FALLBACK")
            self._connect_mongo()
        else:
            print("[DB] No MONGO_URI set → running in JSON-only mode.")
            print(f"[DB] Set MONGO_URI in .env to enable MongoDB as primary storage.")

        # Load initial data — prefer MongoDB, fall back to JSON
        if self.mongo_db is not None:
            self._load_from_mongo()
        else:
            self._load_from_file()

    # ------------------------------------------------------------------
    # MongoDB connection helpers
    # ------------------------------------------------------------------

    def _connect_mongo(self, retries: int = 3, delay: float = 2.0) -> bool:
        """Try to connect to MongoDB with retry.  Returns True on success."""
        if not MongoClient:
            print("[DB] pymongo is not installed — cannot connect to MongoDB.")
            print("[DB]   Install with: .venv312\\Scripts\\pip.exe install pymongo")
            return False

        for attempt in range(1, retries + 1):
            try:
                client = MongoClient(
                    self._mongo_uri,
                    serverSelectionTimeoutMS=5000,
                    connectTimeoutMS=5000,
                    socketTimeoutMS=10000,
                )
                client.server_info()  # force actual connection check
                self.mongo_client = client
                self.mongo_db = client[self._mongo_db_name]
                print(
                    f"[DB] ✅ Connected to MongoDB "
                    f"(attempt {attempt}/{retries}) — db={self._mongo_db_name}"
                )
                return True
            except Exception as e:
                print(f"[DB] ❌ MongoDB connection attempt {attempt}/{retries} failed: {e}")
                if attempt < retries:
                    print(f"[DB]    Retrying in {delay}s …")
                    time.sleep(delay)

        print("[DB] ⚠️  All MongoDB connection attempts failed.")
        print("[DB]    Check that MongoDB is running and MONGO_URI in .env is correct.")
        print("[DB]    Falling back to JSON storage.")
        return False

    def _ping_mongo(self) -> bool:
        """Return True if the existing Mongo connection is still alive."""
        if self.mongo_db is None:
            return False
        try:
            self.mongo_client.server_info()
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Startup data loading
    # ------------------------------------------------------------------

    def _load_from_mongo(self):
        """Load recent results from MongoDB `stores` collection."""
        try:
            docs = list(
                self.mongo_db.stores
                .find({}, {"_id": False})
                .sort("timestamp", -1)
                .limit(self.MAX_MEMORY)
            )
            self.results = list(reversed(docs))
            self._rebuild_stats()
            print(f"[DB] Loaded {len(self.results)} results from MongoDB ({self._mongo_db_name}.stores).")
        except Exception as e:
            print(f"[DB] Could not load from MongoDB: {e}")
            print("[DB] Falling back to JSON file …")
            self._load_from_file()

    def _load_from_file(self):
        """Load persisted results from the JSON fallback file."""
        try:
            if self.persist_file.exists():
                with open(self.persist_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.results = data.get("results", [])
                    self.stats = data.get("stats", self.stats)
                print(f"[DB] Loaded {len(self.results)} results from {self.persist_file}.")
            else:
                print(f"[DB] No data file at {self.persist_file} — starting fresh.")
        except Exception as e:
            print(f"[DB] Warning: Could not load from {self.persist_file}: {e}")

    def _rebuild_stats(self):
        """Recalculate stats from in-memory results (used after Mongo load)."""
        self.stats = {
            "total_packets": 0,
            "total_cleaned": 0,
            "application_cleaned": 0,
            "transport_cleaned": 0,
            "network_cleaned": 0,
        }
        for entry in self.results:
            result = entry.get("result", {})
            self.stats["total_packets"] += 1
            if result.get("action") == "CLEANED":
                self.stats["total_cleaned"] += 1
                layer = result.get("layer", "unknown")
                key = f"{layer}_cleaned"
                if key in self.stats:
                    self.stats[key] += 1

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def store_result(self, result: Dict[str, Any], packet: Dict[str, Any]):
        """
        Persist a cleaning result.

        1. Writes to MongoDB first (if connected).
        2. Only writes to JSON when MongoDB is unavailable.

        In-memory list is always updated for fast local reads.
        """
        entry = {
            "timestamp": datetime.now().isoformat(),
            "packet": packet,
            "result": result,
        }

        # Update in-memory store
        self.results.append(entry)
        self.packets.append(packet)

        # Update stats
        self.stats["total_packets"] += 1
        if result.get("action") == "CLEANED":
            self.stats["total_cleaned"] += 1
            layer = result.get("layer", "unknown")
            key = f"{layer}_cleaned"
            if key in self.stats:
                self.stats[key] += 1

        # Enforce memory cap
        if len(self.results) > self.MAX_MEMORY:
            self.results = self.results[-self.MAX_MEMORY:]

        # ── PRIMARY: MongoDB ─────────────────────────────────────────────
        if self.mongo_db is not None:
            try:
                self.mongo_db.stores.insert_one({**entry})
                return  # Done — no JSON write needed
            except Exception as e:
                print(f"[DB] ⚠️  MongoDB write failed ({e}) — writing to JSON fallback.")

        # ── FALLBACK: JSON file ──────────────────────────────────────────
        self._save_to_file()

    # ------------------------------------------------------------------
    # Read operations  (MongoDB first, in-memory fallback)
    # ------------------------------------------------------------------

    def _mongo_find(self, query: dict, limit: int = 500) -> List[Dict[str, Any]] | None:
        """Helper: query MongoDB stores collection. Returns None on error."""
        if self.mongo_db is None:
            return None
        try:
            return list(
                self.mongo_db.stores
                .find(query, {"_id": False})
                .sort("timestamp", -1)
                .limit(limit)
            )
        except Exception as e:
            print(f"[DB] MongoDB read failed: {e} — using in-memory fallback.")
            return None

    def get_results(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return most recent results."""
        return self.results[-limit:]

    def get_recent_results(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Alias for get_results."""
        return self.get_results(limit)

    def get_stats(self) -> Dict[str, int]:
        """Return cumulative statistics."""
        return self.stats

    def get_logs(self) -> List[Dict[str, Any]]:
        """Return application-layer entries (logs + cache)."""
        result = self._mongo_find({"packet.layer": "application"})
        if result is not None:
            return result
        return [r for r in self.results if r.get("packet", {}).get("layer") == "application"]

    def get_routes(self) -> List[Dict[str, Any]]:
        """Return network-layer entries (routing tables)."""
        result = self._mongo_find({"packet.layer": "network"})
        if result is not None:
            return result
        return [r for r in self.results if r.get("packet", {}).get("layer") == "network"]

    def get_sessions(self) -> List[Dict[str, Any]]:
        """Return transport-layer entries (sessions)."""
        result = self._mongo_find({"packet.layer": "transport"})
        if result is not None:
            return result
        return [r for r in self.results if r.get("packet", {}).get("layer") == "transport"]

    def get_cache(self) -> List[Dict[str, Any]]:
        """Return entries that carry a cache_key."""
        result = self._mongo_find(
            {"packet.cache_key": {"$exists": True, "$ne": None}}
        )
        if result is not None:
            return result
        return [r for r in self.results if r.get("packet", {}).get("cache_key")]

    # ------------------------------------------------------------------
    # Maintenance / cleanup
    # ------------------------------------------------------------------

    def clear_old_data(self, minutes: int = 3):
        """
        Remove data older than `minutes` minutes.

        Cleans:
          - In-memory results list
          - MongoDB `stores` collection (when connected)
          - JSON fallback file (rewritten with trimmed list)
        """
        cutoff = datetime.now() - timedelta(minutes=minutes)
        cutoff_iso = cutoff.isoformat()

        # Trim memory
        self.results = [
            r for r in self.results if r.get("timestamp", "") > cutoff_iso
        ]

        # Purge MongoDB
        if self.mongo_db is not None:
            try:
                deleted = self.mongo_db.stores.delete_many(
                    {"timestamp": {"$lt": cutoff_iso}}
                )
                if deleted.deleted_count:
                    print(f"[DB] Cleared {deleted.deleted_count} old documents from MongoDB.")
            except Exception as e:
                print(f"[DB] Warning: Could not purge old data from MongoDB: {e}")

        # Sync JSON fallback
        self._save_to_file()

    def reset(self):
        """Reset all storage — memory, MongoDB collection, and JSON file."""
        self.results.clear()
        self.packets.clear()
        self.stats = {
            "total_packets": 0,
            "total_cleaned": 0,
            "application_cleaned": 0,
            "transport_cleaned": 0,
            "network_cleaned": 0,
        }

        if self.mongo_db is not None:
            try:
                self.mongo_db.stores.drop()
                print("[DB] MongoDB `stores` collection dropped (reset).")
            except Exception as e:
                print(f"[DB] Warning: Could not drop MongoDB collection: {e}")

        self._save_to_file()

    def reset_all(self):
        """Alias for reset() — used by the /reset endpoint."""
        return self.reset()

    # ------------------------------------------------------------------
    # Health & diagnostics
    # ------------------------------------------------------------------

    def get_health(self) -> Dict[str, Any]:
        """Return storage health info consumed by GET /health."""
        mongo_up = self._ping_mongo()
        return {
            "storage_mode": "mongodb" if mongo_up else "json_fallback",
            "mongodb_configured": bool(self._mongo_uri),
            "mongodb_connected": mongo_up,
            "mongodb_uri": self._mongo_uri or "not set  ← add MONGO_URI to .env",
            "mongodb_db": self._mongo_db_name if mongo_up else None,
            "json_fallback_file": str(self.persist_file),
            "results_in_memory": len(self.results),
        }

    # ------------------------------------------------------------------
    # JSON persistence helpers
    # ------------------------------------------------------------------

    def _save_to_file(self):
        """Persist in-memory results to the JSON fallback file."""
        try:
            with open(self.persist_file, "w", encoding="utf-8") as f:
                json.dump({"results": self.results, "stats": self.stats}, f, indent=2)
        except Exception as e:
            print(f"[DB] Warning: Could not save to {self.persist_file}: {e}")

    # Public aliases kept for any legacy calls
    def save_to_file(self):
        self._save_to_file()

    def load_from_file(self):
        self._load_from_file()


# ---------------------------------------------------------------------------
# Global store instance — imported by main.py and layer_identifier.py
# ---------------------------------------------------------------------------
store = Store()
