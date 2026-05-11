import os
import asyncio
import sys

# Load environment variables at the very beginning
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("[INIT] Environment variables loaded from .env")
except ImportError:
    pass

from typing import List, Optional
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from datetime import datetime
from pathlib import Path
import json


sys.path.insert(0, os.path.dirname(__file__))

from models.packet import Packet, CleaningResult
from layer_identifier import identify_and_clean
import layer_identifier
from data_generator import generate_batch, generate_application_packet, generate_transport_packet, generate_network_packet
from database import store
from packet_sniffer import sniffer

app = FastAPI(
    title="Layered Data Hygiene System",
    description="OSI-Inspired Layer-Aware Data Cleaning Engine",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# WebSocket connection manager for live updates
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
    
    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
    
    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except:
                pass

manager = ConnectionManager()

# Background task to clear old data every minute
async def cleanup_task():
    while True:
        await asyncio.sleep(60)  # Run every minute
        store.clear_old_data(3)

# we'll capture the main event loop when the app starts so that other threads
# (e.g. scapy sniffing worker) can schedule coroutines safely.
main_loop = None

@app.on_event("startup")
async def startup_event():
    global main_loop
    main_loop = asyncio.get_running_loop()
    asyncio.create_task(cleanup_task())

# Set up packet sniffer callback to broadcast updates
def on_packet_capture(packet: Packet):
    """Callback when a packet is captured from the network."""
    result = identify_and_clean(packet)
    store.store_result(result.model_dump(), packet.model_dump())
    
    # Broadcast to all connected WebSocket clients; the sniffer runs in a separate
    # thread so we cannot assume there's an asyncio event loop running here.
    # Use run_coroutine_threadsafe against whatever loop FastAPI is using.
    import asyncio
    message = {
        "type": "packet_captured",
        "result": result.model_dump(),
        "timestamp": __import__('datetime').datetime.now().isoformat()
    }

    try:
        if main_loop and main_loop.is_running():
            asyncio.run_coroutine_threadsafe(manager.broadcast(message), main_loop)
        else:
            # if for some reason the loop isn't ready yet we'll just drop it
            pass
    except Exception as e:
        # explicit error so developer can know why broadcasts fail
        print(f"Failed to schedule broadcast: {e}")

sniffer.on_packet_callback = on_packet_capture


@app.get("/", response_class=HTMLResponse)
def root():
    """Serve the interactive dashboard."""
    with open(os.path.join(os.path.dirname(__file__), "templates", "dashboard.html"), "r", encoding="utf-8") as f:
        return f.read()


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    """Serve the interactive dashboard."""
    with open(os.path.join(os.path.dirname(__file__), "templates", "dashboard.html"), "r", encoding="utf-8") as f:
        return f.read()


@app.post("/packet", response_model=CleaningResult)
async def process_packet(packet: Packet):
    """Process a single packet through the OSI-layer cleaning pipeline."""
    result = identify_and_clean(packet)
    store.store_result(result.model_dump(), packet.model_dump())
    
    # Broadcast update
    await manager.broadcast({
        "type": "packet_captured",
        "result": {"result": result.model_dump(), "packet": packet.model_dump()},
        "timestamp": datetime.now().isoformat()
    })
    
    return result


@app.get("/simulate")
async def simulate(count: int = 20):
    """Generate and process a batch of simulated network packets."""
    packets = generate_batch(count)
    results = []
    for packet in packets:
        result = identify_and_clean(packet)
        store.store_result(result.model_dump(), packet.model_dump())
        results.append(result.model_dump())
        
        # Broadcast each one
        await manager.broadcast({
            "type": "packet_captured",
            "result": {"result": result.model_dump(), "packet": packet.model_dump()},
            "timestamp": datetime.now().isoformat()
        })
        # tiny sleep to prevent flooding and allow animation
        await asyncio.sleep(0.05)
    
    kept = sum(1 for r in results if r["action"] == "KEPT")
    cleaned = sum(1 for r in results if r["action"] == "CLEANED")
    
    return {
        "processed": len(results),
        "kept": kept,
        "cleaned": cleaned,
        "efficiency": round((cleaned / len(results)) * 100, 1) if results else 0,
        "results": results
    }


@app.get("/stats")
def get_stats():
    """Get system-wide statistics."""
    return store.get_stats()


@app.get("/results")
def get_results(limit: int = 50):
    """Get recent cleaning results."""
    return store.get_recent_results(limit)


@app.get("/storage/logs")
def get_logs():
    """View stored application logs.

    If a MongoDB URI is provided in the environment the results are
    fetched from the ``stores`` collection; otherwise the in‑memory JSON
    store is filtered.
    """
    return {"collection": "stores", "data": store.get_logs()}


@app.get("/storage/routes")
def get_routes():
    """View stored routing tables.

    When MongoDB is enabled the endpoint queries the ``stores`` collection.
    Otherwise it filters the JSON-backed results list.
    """
    return {"collection": "stores", "data": store.get_routes()}


@app.get("/storage/sessions")
def get_sessions():
    """View active sessions (Redis simulation)."""
    return {"store": "redis:sessions", "data": store.get_sessions()}


@app.get("/storage/cache")
def get_cache():
    """View cached entries (Redis simulation)."""
    return {"store": "redis:cache", "data": store.get_cache()}


@app.delete("/reset")
def reset():
    """Reset all storage and statistics."""
    store.reset_all()
    return {"message": "System reset complete"}


@app.get("/health")
def health_check():
    """Health check endpoint — reports storage mode and ML status."""
    from ml_classifier import packet_classifier, get_ml_info, ML_DEPS_AVAILABLE
    db_health = store.get_health()
    ml_info = get_ml_info()
    return {
        "status": "ok",
        "storage": db_health,
        "ml": {
            "ml_deps_available": ml_info["ml_deps_available"],
            "xgboost_available": ml_info["xgboost_available"],
            "ml_enabled": layer_identifier.USE_ML_CLASSIFIER,
            "model_trained": packet_classifier.is_trained,
            "current_algorithm": packet_classifier.algorithm,
            "ml_dep_error": ml_info.get("ml_dep_error"),
        },
    }

@app.get("/packet/application")
async def process_application():
    """Generate and process a sample application layer packet."""
    packet = generate_application_packet()
    result = identify_and_clean(packet)
    store.store_result(result.model_dump(), packet.model_dump())
    await manager.broadcast({
        "type": "packet_captured",
        "result": {"result": result.model_dump(), "packet": packet.model_dump()},
        "timestamp": datetime.now().isoformat()
    })
    return {"packet": packet.model_dump(), "result": result.model_dump()}


@app.get("/packet/transport")
async def process_transport():
    """Generate and process a sample transport layer packet."""
    packet = generate_transport_packet()
    result = identify_and_clean(packet)
    store.store_result(result.model_dump(), packet.model_dump())
    await manager.broadcast({
        "type": "packet_captured",
        "result": {"result": result.model_dump(), "packet": packet.model_dump()},
        "timestamp": datetime.now().isoformat()
    })
    return {"packet": packet.model_dump(), "result": result.model_dump()}


@app.get("/packet/network")
async def process_network():
    """Generate and process a sample network layer packet."""
    packet = generate_network_packet()
    result = identify_and_clean(packet)
    store.store_result(result.model_dump(), packet.model_dump())
    await manager.broadcast({
        "type": "packet_captured",
        "result": {"result": result.model_dump(), "packet": packet.model_dump()},
        "timestamp": datetime.now().isoformat()
    })
    return {"packet": packet.model_dump(), "result": result.model_dump()}


@app.post("/capture/start")
def start_packet_capture(interface: str = None):
    """Start real-time packet capture from network interface."""
    if sniffer.is_running:
        raise HTTPException(status_code=400, detail="Packet capture already running")
    
    success = sniffer.start_sniffing(interface=interface)
    if success:
        return {
            "status": "started",
            "message": f"Packet capture started on interface: {interface or 'all'}",
            "interface": interface
        }
    else:
        raise HTTPException(status_code=500, detail="Failed to start packet capture. Check if you have admin privileges.")


@app.post("/capture/stop")
def stop_packet_capture():
    """Stop packet capture."""
    success = sniffer.stop_sniffing()
    if success:
        return {
            "status": "stopped",
            "packets_captured": sniffer.packets_captured,
            "message": "Packet capture stopped"
        }
    else:
        raise HTTPException(status_code=400, detail="Packet capture is not running")


@app.get("/capture/status")
def capture_status():
    """Get packet capture status."""
    return sniffer.get_status()


@app.get("/capture/interfaces")
def list_interfaces():
    """List available network interfaces."""
    try:
        from scapy.all import get_if_list
        interfaces = get_if_list()
        return {"interfaces": interfaces}
    except:
        return {"interfaces": [], "error": "Could not retrieve interface list"}


# ===== MACHINE LEARNING ENDPOINTS =====

@app.post("/ml/train")
def train_ml_model(algorithm: str = "random_forest"):
    """Train the ML model using stored packet data with specified algorithm."""
    from ml_classifier import packet_classifier
    packet_classifier.set_algorithm(algorithm)
    from layer_identifier import train_ml_model
    success = train_ml_model()
    if success:
        return {"status": "success", "message": f"ML model trained successfully with {algorithm}", "algorithm": algorithm}
    else:
        return {"status": "failed", "message": f"ML model training failed with {algorithm}"}


@app.get("/ml/status")
def get_ml_status():
    """Get ML model status and information."""
    from ml_classifier import packet_classifier
    from layer_identifier import USE_ML_CLASSIFIER

    status = {
        "ml_enabled": USE_ML_CLASSIFIER,
        "model_trained": packet_classifier.is_trained,
        "model_path": packet_classifier.model_path,
        "model_exists": os.path.exists(packet_classifier.model_path),
        "current_algorithm": packet_classifier.algorithm,
        "available_algorithms": packet_classifier.get_available_algorithms()
    }

    if packet_classifier.is_trained:
        status["feature_importance"] = packet_classifier.get_feature_importance()

    return status


@app.post("/ml/algorithm")
def set_ml_algorithm(algorithm: str):
    """Set the ML algorithm to use."""
    from ml_classifier import packet_classifier
    success = packet_classifier.set_algorithm(algorithm)
    if success:
        return {"status": "success", "algorithm": algorithm, "name": packet_classifier.AVAILABLE_ALGORITHMS[algorithm]}
    else:
        return {"status": "error", "message": f"Unknown algorithm: {algorithm}"}


@app.post("/ml/toggle")
def toggle_ml_mode(enabled: bool = True):
    """Enable or disable ML-based classification."""
    # Must set the attribute on the module object directly — a local assignment
    # would not affect the module-level variable.
    layer_identifier.USE_ML_CLASSIFIER = enabled
    return {"status": "success", "ml_enabled": layer_identifier.USE_ML_CLASSIFIER}


@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for live data updates."""
    await manager.connect(websocket)
    try:
        while True:
            # Keep connection alive and receive messages
            data = await websocket.receive_text()
            # Echo back received data
            await websocket.send_text(f"Server received: {data}")
    except WebSocketDisconnect:
        manager.disconnect(websocket)
