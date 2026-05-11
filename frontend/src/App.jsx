import { useState, useEffect, useRef, useCallback } from "react";

// ============================================================
// BACKEND INTEGRATION HELPERS
// ============================================================

function generateId() {
  return Math.random().toString(36).substring(2, 10).toUpperCase();
}

function inferPacketType(packet) {
  if (!packet) return "unknown";
  if (packet.type) return packet.type;
  if (packet.log_level || packet.log_message) return "log";
  if (packet.cache_key) return "cache";
  if (packet.session_id || packet.session_ttl != null) return "session";
  if (packet.route_ttl != null || packet.route_metric != null) return "route";
  return "unknown";
}

function normalizePacketResult(packet, result, timestamp) {
  const layer = result?.layer || packet?.layer || "application";
  return {
    id: packet?.id || generateId(),
    result_id: generateId(),
    layer,
    type: inferPacketType(packet),
    action: result?.action || "KEPT",
    reason: result?.reason || "No reason provided",
    policy: result?.policy || "Policy: N/A",
    processed_at: timestamp || new Date().toISOString(),
    ...(packet || {})
  };
}

function normalizeStoredEntry(entry) {
  return normalizePacketResult(entry?.packet || {}, entry?.result || {}, entry?.timestamp);
}

function buildByLayer(packets) {
  const byLayer = {
    application: { p: 0, k: 0, c: 0 },
    transport: { p: 0, k: 0, c: 0 },
    network: { p: 0, k: 0, c: 0 }
  };

  for (const packet of packets) {
    const layer = packet.layer;
    if (!byLayer[layer]) continue;
    byLayer[layer].p += 1;
    if (packet.action === "KEPT") byLayer[layer].k += 1;
    else byLayer[layer].c += 1;
  }

  return byLayer;
}

function toUiStats(apiStats, packets) {
  const byLayer = buildByLayer(packets);
  const total = apiStats?.total_packets ?? packets.length;
  const cleaned = apiStats
    ? (apiStats.application_cleaned || 0) + (apiStats.transport_cleaned || 0) + (apiStats.network_cleaned || 0)
    : packets.filter((p) => p.action === "CLEANED").length;
  const kept = Math.max(0, total - cleaned);

  return {
    total,
    kept,
    cleaned,
    byLayer,
    savedBytes: cleaned * 256
  };
}

// ============================================================
// CONSTANTS & HELPERS
// ============================================================

const LAYER_COLORS = {
  application: { bg: "#00D4FF", dark: "#0099BB", glow: "0 0 20px #00D4FF44", text: "#00D4FF" },
  transport:   { bg: "#FF6B35", dark: "#CC4A1A", glow: "0 0 20px #FF6B3544", text: "#FF6B35" },
  network:     { bg: "#7BFF6B", dark: "#4ACC3A", glow: "0 0 20px #7BFF6B44", text: "#7BFF6B" },
};

const LAYER_ICONS = { application: "◈", transport: "⬡", network: "◎" };

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes/1024).toFixed(1)} KB`;
  return `${(bytes/1048576).toFixed(2)} MB`;
}

// ============================================================
// MAIN APP
// ============================================================

export default function App() {
  const [packets, setPackets] = useState([]);
  const [stats, setStats] = useState({ total: 0, kept: 0, cleaned: 0, byLayer: { application: {p:0,k:0,c:0}, transport: {p:0,k:0,c:0}, network: {p:0,k:0,c:0} }, savedBytes: 0 });
  const [activeTab, setActiveTab] = useState("dashboard");
  const [isSimulating, setIsSimulating] = useState(false);
  const [streamLog, setStreamLog] = useState([]);
  const [selectedPacket, setSelectedPacket] = useState(null);
  const [filterLayer, setFilterLayer] = useState("all");
  const [filterAction, setFilterAction] = useState("all");
  const [pipeline, setPipeline] = useState(null);
  const wsRef = useRef(null);
  const simIntervalRef = useRef(null);

  const MAX_LOG = 200;

  const showPipeline = useCallback((packet) => {
    setPipeline({ packet, step: 0 });
    setTimeout(() => setPipeline((p) => (p ? { ...p, step: 1 } : null)), 250);
    setTimeout(() => setPipeline((p) => (p ? { ...p, step: 2 } : null)), 500);
    setTimeout(() => setPipeline((p) => (p ? { ...p, step: 3 } : null)), 750);
    setTimeout(() => setPipeline(null), 1400);
  }, []);

  const ingestRealtimePacket = useCallback((packet) => {
    setPackets((prev) => [packet, ...prev].slice(0, MAX_LOG));
    setStreamLog((prev) => [packet, ...prev].slice(0, 30));
    showPipeline(packet);

    setStats((prev) => {
      const layer = packet.layer;
      if (!prev.byLayer[layer]) return prev;

      const isKept = packet.action === "KEPT";
      return {
        total: prev.total + 1,
        kept: prev.kept + (isKept ? 1 : 0),
        cleaned: prev.cleaned + (isKept ? 0 : 1),
        savedBytes: prev.savedBytes + (isKept ? 0 : 256),
        byLayer: {
          ...prev.byLayer,
          [layer]: {
            p: prev.byLayer[layer].p + 1,
            k: prev.byLayer[layer].k + (isKept ? 1 : 0),
            c: prev.byLayer[layer].c + (isKept ? 0 : 1)
          }
        }
      };
    });
  }, []);

  const refreshFromBackend = useCallback(async () => {
    try {
      const [resultsRes, statsRes] = await Promise.all([
        fetch(`/results?limit=${MAX_LOG}`),
        fetch("/stats")
      ]);

      const resultsData = resultsRes.ok ? await resultsRes.json() : [];
      const statsData = statsRes.ok ? await statsRes.json() : null;

      const normalized = Array.isArray(resultsData)
        ? resultsData.map(normalizeStoredEntry).reverse()
        : [];

      setPackets(normalized);
      setStreamLog(normalized.slice(0, 30));
      setStats(toUiStats(statsData, normalized));
    } catch (error) {
      console.error("Failed to refresh dashboard data", error);
    }
  }, []);

  const processLayerPacket = useCallback(async (layer) => {
    try {
      const response = await fetch(`/packet/${layer}`);
      if (!response.ok) return;

      // Prefer websocket for live updates; fallback here only if ws is unavailable.
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
        const data = await response.json();
        const normalized = normalizePacketResult(data.packet, data.result);
        ingestRealtimePacket(normalized);
      }
    } catch (error) {
      console.error(`Failed to process ${layer} packet`, error);
    }
  }, [ingestRealtimePacket]);

  const startSimulation = () => {
    setIsSimulating(true);
    simIntervalRef.current = setInterval(() => {
      const layer = ["application", "transport", "network"][Math.floor(Math.random() * 3)];
      processLayerPacket(layer);
    }, 700);
  };

  const stopSimulation = () => {
    setIsSimulating(false);
    clearInterval(simIntervalRef.current);
  };

  const runBatch = async () => {
    try {
      await fetch("/simulate?count=30");
      await refreshFromBackend();
    } catch (error) {
      console.error("Failed to run batch simulation", error);
    }
  };

  const reset = async () => {
    stopSimulation();

    try {
      await fetch("/reset", { method: "DELETE" });
    } catch (error) {
      console.error("Failed to reset backend state", error);
    }

    setPackets([]);
    setStreamLog([]);
    setStats({ total: 0, kept: 0, cleaned: 0, byLayer: { application: {p:0,k:0,c:0}, transport: {p:0,k:0,c:0}, network: {p:0,k:0,c:0} }, savedBytes: 0 });
    setSelectedPacket(null);
    await refreshFromBackend();
  };

  useEffect(() => {
    refreshFromBackend();

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/live`);
    wsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type !== "packet_captured") return;

        const nested = payload.result?.result && payload.result?.packet ? payload.result : null;
        const result = nested ? nested.result : payload.result;
        const packet = nested ? nested.packet : payload.packet;

        if (!result || !result.layer) return;
        ingestRealtimePacket(normalizePacketResult(packet || {}, result, payload.timestamp));
      } catch (error) {
        console.error("Invalid websocket payload", error);
      }
    };

    ws.onerror = (error) => {
      console.error("Websocket error", error);
    };

    return () => {
      clearInterval(simIntervalRef.current);
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.close();
      }
    };
  }, [ingestRealtimePacket, refreshFromBackend]);

  const filteredPackets = packets.filter(p => {
    if (filterLayer !== "all" && p.layer !== filterLayer) return false;
    if (filterAction !== "all" && p.action !== filterAction) return false;
    return true;
  });

  const efficiency = stats.total > 0 ? Math.round((stats.cleaned / stats.total) * 100) : 0;

  return (
    <div style={{ background: "#080C14", minHeight: "100vh", color: "#E8F0F8", fontFamily: "'Courier New', 'Lucida Console', monospace", overflow: "hidden" }}>
      {/* Top Nav */}
      <nav style={{ background: "#0A0F1E", borderBottom: "1px solid #1A2540", padding: "0 24px", display: "flex", alignItems: "center", justifyContent: "space-between", height: 56, position: "sticky", top: 0, zIndex: 100 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 32, height: 32, background: "linear-gradient(135deg, #00D4FF, #7BFF6B)", borderRadius: 6, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, fontWeight: 900 }}>⬡</div>
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, letterSpacing: 2, color: "#E8F0F8" }}>LDHS</div>
            <div style={{ fontSize: 9, color: "#4A6080", letterSpacing: 1 }}>LAYERED DATA HYGIENE SYSTEM</div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 4 }}>
          {["dashboard","pipeline","packets","storage"].map(tab => (
            <button key={tab} onClick={() => setActiveTab(tab)} style={{ background: activeTab === tab ? "#1A2540" : "transparent", border: activeTab === tab ? "1px solid #2A3F60" : "1px solid transparent", color: activeTab === tab ? "#00D4FF" : "#4A6080", padding: "5px 14px", borderRadius: 4, cursor: "pointer", fontSize: 11, letterSpacing: 1, textTransform: "uppercase" }}>
              {tab}
            </button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <div style={{ width: 8, height: 8, borderRadius: "50%", background: isSimulating ? "#7BFF6B" : "#2A3F60", boxShadow: isSimulating ? "0 0 8px #7BFF6B" : "none", transition: "all 0.3s" }} />
          <span style={{ fontSize: 10, color: isSimulating ? "#7BFF6B" : "#4A6080", letterSpacing: 1 }}>{isSimulating ? "LIVE" : "IDLE"}</span>
        </div>
      </nav>

      <div style={{ display: "flex", height: "calc(100vh - 56px)" }}>
        {/* Left Sidebar */}
        <aside style={{ width: 240, background: "#0A0F1E", borderRight: "1px solid #1A2540", padding: 16, display: "flex", flexDirection: "column", gap: 12, overflowY: "auto" }}>
          <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 4 }}>CONTROLS</div>
          
          <button onClick={isSimulating ? stopSimulation : startSimulation} style={{ background: isSimulating ? "#1A0A0A" : "#0A1A0A", border: `1px solid ${isSimulating ? "#FF4444" : "#7BFF6B"}`, color: isSimulating ? "#FF4444" : "#7BFF6B", padding: "10px 0", borderRadius: 6, cursor: "pointer", fontSize: 11, letterSpacing: 1, fontFamily: "inherit", transition: "all 0.2s", boxShadow: isSimulating ? "0 0 12px #FF444433" : "0 0 12px #7BFF6B33" }}>
            {isSimulating ? "⬛ STOP STREAM" : "▶ START STREAM"}
          </button>
          
          <button onClick={runBatch} style={{ background: "#0A0F20", border: "1px solid #00D4FF", color: "#00D4FF", padding: "10px 0", borderRadius: 6, cursor: "pointer", fontSize: 11, letterSpacing: 1, fontFamily: "inherit", boxShadow: "0 0 8px #00D4FF22" }}>
            ⚡ RUN BATCH (30)
          </button>

          <div style={{ display: "flex", gap: 6 }}>
            {["application","transport","network"].map(l => (
              <button key={l} onClick={() => processLayerPacket(l)} style={{ flex: 1, background: "#0A0F20", border: `1px solid ${LAYER_COLORS[l].text}`, color: LAYER_COLORS[l].text, padding: "6px 0", borderRadius: 4, cursor: "pointer", fontSize: 9, fontFamily: "inherit" }}>
                {LAYER_ICONS[l]}
              </button>
            ))}
          </div>

          <button onClick={reset} style={{ background: "transparent", border: "1px solid #2A3F60", color: "#4A6080", padding: "8px 0", borderRadius: 6, cursor: "pointer", fontSize: 11, letterSpacing: 1, fontFamily: "inherit" }}>
            ↺ RESET
          </button>

          <div style={{ borderTop: "1px solid #1A2540", paddingTop: 12, marginTop: 4 }}>
            <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 10 }}>QUICK STATS</div>
            <StatRow label="Processed" value={stats.total} color="#E8F0F8" />
            <StatRow label="Kept" value={stats.kept} color="#7BFF6B" />
            <StatRow label="Cleaned" value={stats.cleaned} color="#FF6B35" />
            <StatRow label="Efficiency" value={`${efficiency}%`} color="#00D4FF" />
            <StatRow label="Saved" value={formatBytes(stats.savedBytes)} color="#FFD700" />
          </div>

          <div style={{ borderTop: "1px solid #1A2540", paddingTop: 12 }}>
            <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 10 }}>BY LAYER</div>
            {["application","transport","network"].map(l => (
              <div key={l} style={{ marginBottom: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                  <span style={{ fontSize: 10, color: LAYER_COLORS[l].text }}>{LAYER_ICONS[l]} {l.slice(0,3).toUpperCase()}</span>
                  <span style={{ fontSize: 10, color: "#4A6080" }}>{stats.byLayer[l].p}</span>
                </div>
                <div style={{ height: 3, background: "#1A2540", borderRadius: 2 }}>
                  <div style={{ height: "100%", borderRadius: 2, background: LAYER_COLORS[l].bg, width: `${stats.byLayer[l].p > 0 ? (stats.byLayer[l].k / stats.byLayer[l].p) * 100 : 0}%`, transition: "width 0.3s" }} />
                </div>
              </div>
            ))}
          </div>
        </aside>

        {/* Main Content */}
        <main style={{ flex: 1, overflowY: "auto", padding: 20, position: "relative" }}>
          {pipeline && <PipelineOverlay pipeline={pipeline} />}

          {activeTab === "dashboard" && <DashboardView stats={stats} streamLog={streamLog} onSelectPacket={setSelectedPacket} efficiency={efficiency} />}
          {activeTab === "pipeline" && <PipelineView />}
          {activeTab === "packets" && <PacketsView packets={filteredPackets} filterLayer={filterLayer} filterAction={filterAction} setFilterLayer={setFilterLayer} setFilterAction={setFilterAction} onSelect={setSelectedPacket} />}
          {activeTab === "storage" && <StorageView packets={packets} />}
        </main>
      </div>

      {selectedPacket && <PacketModal packet={selectedPacket} onClose={() => setSelectedPacket(null)} />}
    </div>
  );
}

// ============================================================
// COMPONENTS
// ============================================================

function StatRow({ label, value, color }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
      <span style={{ fontSize: 10, color: "#4A6080" }}>{label}</span>
      <span style={{ fontSize: 11, color, fontWeight: 700 }}>{value}</span>
    </div>
  );
}

function PipelineOverlay({ pipeline }) {
  const { packet, step } = pipeline;
  const steps = ["INCOMING DATA", "LAYER DETECT", "CLEAN ENGINE", "STORAGE"];
  const color = LAYER_COLORS[packet.layer]?.text || "#fff";
  return (
    <div style={{ position: "fixed", top: 70, right: 20, zIndex: 200, background: "#0A0F1E", border: `1px solid ${color}`, borderRadius: 8, padding: 16, width: 260, boxShadow: `0 0 30px ${color}33` }}>
      <div style={{ fontSize: 9, color, letterSpacing: 2, marginBottom: 10 }}>PROCESSING PACKET #{packet.id}</div>
      <div style={{ display: "flex", gap: 6, marginBottom: 12 }}>
        {steps.map((s, i) => (
          <div key={i} style={{ flex: 1, textAlign: "center" }}>
            <div style={{ width: "100%", height: 3, borderRadius: 2, background: i <= step ? color : "#1A2540", transition: "background 0.25s", marginBottom: 4 }} />
            <div style={{ fontSize: 7, color: i <= step ? color : "#2A4060", letterSpacing: 0.5 }}>{s}</div>
          </div>
        ))}
      </div>
      <div style={{ fontSize: 10, padding: "6px 10px", borderRadius: 4, background: packet.action === "KEPT" ? "#0A1A0A" : "#1A0A0A", border: `1px solid ${packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35"}`, color: packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35" }}>
        {packet.action === "KEPT" ? "✓ STORED" : "✗ CLEANED"}
      </div>
    </div>
  );
}

function DashboardView({ stats, streamLog, onSelectPacket, efficiency }) {
  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h1 style={{ fontSize: 20, fontWeight: 700, letterSpacing: 3, margin: "0 0 4px", color: "#E8F0F8" }}>SYSTEM DASHBOARD</h1>
        <p style={{ fontSize: 11, color: "#4A6080", margin: 0, letterSpacing: 1 }}>OSI-INSPIRED LAYER-AWARE DATA HYGIENE ENGINE</p>
      </div>

      {/* Big stat cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12, marginBottom: 20 }}>
        {[
          { label: "TOTAL PROCESSED", value: stats.total, color: "#E8F0F8", icon: "◈" },
          { label: "PACKETS KEPT", value: stats.kept, color: "#7BFF6B", icon: "✓" },
          { label: "PACKETS CLEANED", value: stats.cleaned, color: "#FF6B35", icon: "✗" },
          { label: "EFFICIENCY", value: `${efficiency}%`, color: "#00D4FF", icon: "⚡" },
        ].map(c => (
          <div key={c.label} style={{ background: "#0A0F1E", border: "1px solid #1A2540", borderRadius: 8, padding: 16 }}>
            <div style={{ fontSize: 9, color: "#2A4060", letterSpacing: 2, marginBottom: 8 }}>{c.label}</div>
            <div style={{ fontSize: 28, fontWeight: 900, color: c.color, lineHeight: 1 }}>{c.value}</div>
            <div style={{ fontSize: 16, marginTop: 6, color: c.color + "66" }}>{c.icon}</div>
          </div>
        ))}
      </div>

      {/* Layer breakdown */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12, marginBottom: 20 }}>
        {["application","transport","network"].map(layer => {
          const d = stats.byLayer[layer];
          const pct = d.p > 0 ? Math.round((d.c / d.p) * 100) : 0;
          const c = LAYER_COLORS[layer];
          return (
            <div key={layer} style={{ background: "#0A0F1E", border: `1px solid ${c.text}22`, borderRadius: 8, padding: 16, position: "relative", overflow: "hidden" }}>
              <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 2, background: c.bg }} />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 12 }}>
                <div>
                  <div style={{ fontSize: 9, color: "#2A4060", letterSpacing: 2, marginBottom: 4 }}>LAYER {["7","4","3"][["application","transport","network"].indexOf(layer)]}</div>
                  <div style={{ fontSize: 13, fontWeight: 700, color: c.text, letterSpacing: 1 }}>{layer.toUpperCase()}</div>
                </div>
                <div style={{ fontSize: 28, color: c.text + "44" }}>{LAYER_ICONS[layer]}</div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginBottom: 10 }}>
                {[["PKT",d.p,"#4A6080"],["KEPT",d.k,"#7BFF6B"],["DEL",d.c,"#FF6B35"]].map(([l,v,col]) => (
                  <div key={l} style={{ textAlign: "center" }}>
                    <div style={{ fontSize: 16, fontWeight: 700, color: col }}>{v}</div>
                    <div style={{ fontSize: 8, color: "#2A4060", letterSpacing: 1 }}>{l}</div>
                  </div>
                ))}
              </div>
              <div style={{ height: 4, background: "#1A2540", borderRadius: 2 }}>
                <div style={{ height: "100%", borderRadius: 2, background: c.bg, width: `${pct}%`, transition: "width 0.5s", boxShadow: `0 0 8px ${c.bg}88` }} />
              </div>
              <div style={{ fontSize: 9, color: "#2A4060", marginTop: 4, textAlign: "right" }}>{pct}% cleaned</div>
            </div>
          );
        })}
      </div>

      {/* Live stream */}
      <div style={{ background: "#0A0F1E", border: "1px solid #1A2540", borderRadius: 8, overflow: "hidden" }}>
        <div style={{ padding: "10px 16px", borderBottom: "1px solid #1A2540", display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ width: 6, height: 6, borderRadius: "50%", background: "#7BFF6B", boxShadow: "0 0 6px #7BFF6B", animation: "pulse 1.5s infinite" }} />
          <span style={{ fontSize: 10, color: "#4A6080", letterSpacing: 2 }}>LIVE EVENT STREAM</span>
          <span style={{ fontSize: 9, color: "#2A4060", marginLeft: "auto" }}>{streamLog.length} recent events</span>
        </div>
        <div style={{ maxHeight: 280, overflowY: "auto" }}>
          {streamLog.length === 0 ? (
            <div style={{ padding: 24, textAlign: "center", color: "#2A4060", fontSize: 11 }}>No events yet. Start the stream or run a batch.</div>
          ) : streamLog.map((p, i) => (
            <StreamRow key={p.result_id} packet={p} idx={i} onClick={() => onSelectPacket(p)} />
          ))}
        </div>
      </div>
    </div>
  );
}

function StreamRow({ packet, idx, onClick }) {
  const c = LAYER_COLORS[packet.layer];
  return (
    <div onClick={onClick} style={{ display: "grid", gridTemplateColumns: "80px 100px 1fr 80px", gap: 12, padding: "8px 16px", borderBottom: "1px solid #0D1525", cursor: "pointer", transition: "background 0.15s", alignItems: "center", background: idx === 0 ? "#0D1525" : "transparent" }}
      onMouseEnter={e => e.currentTarget.style.background = "#0D1525"}
      onMouseLeave={e => e.currentTarget.style.background = idx === 0 ? "#0D1525" : "transparent"}
    >
      <span style={{ fontSize: 9, color: "#2A4060" }}>#{packet.id}</span>
      <span style={{ fontSize: 9, color: c.text, letterSpacing: 1 }}>{LAYER_ICONS[packet.layer]} {packet.layer.slice(0,3).toUpperCase()}</span>
      <span style={{ fontSize: 10, color: "#4A6080", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{packet.reason}</span>
      <span style={{ fontSize: 9, fontWeight: 700, textAlign: "right", color: packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35" }}>{packet.action}</span>
    </div>
  );
}

function PipelineView() {
  const steps = [
    { icon: "⬇", label: "INCOMING DATA", desc: "Raw packets enter from network endpoints, application logs, and transport sessions", color: "#4A6080" },
    { icon: "◎", label: "OSI LAYER IDENTIFIER", desc: "Examines packet metadata to determine which OSI layer generated it (Layer 3/4/7)", color: "#00D4FF" },
    { icon: "◈", label: "LAYER-SPECIFIC CLEANER", desc: "Routes to the appropriate cleaning module based on layer assignment", color: "#FF6B35" },
    { icon: "⬡", label: "CLEANING LOGIC", desc: "Applies layer-aware rules: Log Level Filter / Session TTL / Route TTL / Metric Threshold", color: "#7BFF6B" },
    { icon: "▣", label: "NOSQL STORAGE", desc: "Valid packets stored in MongoDB (logs, routes) or Redis (sessions, cache)", color: "#FFD700" },
  ];

  const cleaners = [
    { layer: "Application (L7)", icon: "◈", color: "#00D4FF", rules: ["Remove DEBUG/INFO logs","Discard stale cache > 300s","Retain WARNING/ERROR/CRITICAL"] },
    { layer: "Transport (L4)", icon: "⬡", color: "#FF6B35", rules: ["Remove sessions with TTL ≤ 0","Discard sessions with null TTL","Keep active sessions"] },
    { layer: "Network (L3)", icon: "◎", color: "#7BFF6B", rules: ["Remove routes with TTL ≤ 0","Discard metric > 100 routes","Retain valid routing entries"] },
  ];

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h1 style={{ fontSize: 20, fontWeight: 700, letterSpacing: 3, margin: "0 0 4px" }}>PROCESSING PIPELINE</h1>
        <p style={{ fontSize: 11, color: "#4A6080", margin: 0, letterSpacing: 1 }}>OSI-LAYER AWARE DATA FLOW ARCHITECTURE</p>
      </div>

      <div style={{ position: "relative", marginBottom: 32 }}>
        {steps.map((s, i) => (
          <div key={i} style={{ display: "flex", alignItems: "flex-start", gap: 16, marginBottom: 0 }}>
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", width: 40, flexShrink: 0 }}>
              <div style={{ width: 40, height: 40, borderRadius: "50%", background: "#0A0F1E", border: `2px solid ${s.color}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 16, color: s.color, boxShadow: `0 0 16px ${s.color}44`, zIndex: 1 }}>{s.icon}</div>
              {i < steps.length - 1 && <div style={{ width: 2, height: 32, background: `linear-gradient(${s.color}, ${steps[i+1].color})`, opacity: 0.4 }} />}
            </div>
            <div style={{ background: "#0A0F1E", border: `1px solid ${s.color}33`, borderRadius: 8, padding: "12px 16px", marginBottom: i < steps.length - 1 ? 0 : 0, flex: 1 }}>
              <div style={{ fontSize: 11, fontWeight: 700, color: s.color, letterSpacing: 2, marginBottom: 4 }}>{s.label}</div>
              <div style={{ fontSize: 11, color: "#4A6080" }}>{s.desc}</div>
            </div>
          </div>
        ))}
      </div>

      <div style={{ marginBottom: 20 }}>
        <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 12 }}>LAYER CLEANING POLICIES</div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12 }}>
          {cleaners.map(cl => (
            <div key={cl.layer} style={{ background: "#0A0F1E", border: `1px solid ${cl.color}33`, borderRadius: 8, padding: 16 }}>
              <div style={{ fontSize: 10, color: cl.color, letterSpacing: 2, marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 18 }}>{cl.icon}</span> {cl.layer}
              </div>
              {cl.rules.map((r, i) => (
                <div key={i} style={{ display: "flex", alignItems: "flex-start", gap: 8, marginBottom: 6 }}>
                  <span style={{ color: cl.color, fontSize: 10, marginTop: 1 }}>›</span>
                  <span style={{ fontSize: 10, color: "#4A6080" }}>{r}</span>
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>

      <div style={{ background: "#0A0F1E", border: "1px solid #1A2540", borderRadius: 8, padding: 16 }}>
        <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 12 }}>NOSQL STORAGE STRATEGY</div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
          <div style={{ border: "1px solid #00D4FF33", borderRadius: 6, padding: 12 }}>
            <div style={{ fontSize: 11, color: "#00D4FF", marginBottom: 8, letterSpacing: 1 }}>◈ MONGODB</div>
            <div style={{ fontSize: 10, color: "#4A6080" }}>Application logs, Network routing tables, Metadata</div>
            <div style={{ fontSize: 9, color: "#2A4060", marginTop: 6 }}>Flexible schema · Scalable · Rich queries</div>
          </div>
          <div style={{ border: "1px solid #FF6B3533", borderRadius: 6, padding: 12 }}>
            <div style={{ fontSize: 11, color: "#FF6B35", marginBottom: 8, letterSpacing: 1 }}>⬡ REDIS</div>
            <div style={{ fontSize: 10, color: "#4A6080" }}>Transport sessions, Application cache</div>
            <div style={{ fontSize: 9, color: "#2A4060", marginTop: 6 }}>Sub-ms latency · Built-in TTL · Key-value store</div>
          </div>
        </div>
      </div>
    </div>
  );
}

function PacketsView({ packets, filterLayer, filterAction, setFilterLayer, setFilterAction, onSelect }) {
  return (
    <div>
      <div style={{ marginBottom: 16, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 700, letterSpacing: 3, margin: "0 0 4px" }}>PACKET LOG</h1>
          <p style={{ fontSize: 11, color: "#4A6080", margin: 0, letterSpacing: 1 }}>{packets.length} ENTRIES</p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <Select value={filterLayer} onChange={setFilterLayer} options={[["all","ALL LAYERS"],["application","APPLICATION"],["transport","TRANSPORT"],["network","NETWORK"]]} />
          <Select value={filterAction} onChange={setFilterAction} options={[["all","ALL ACTIONS"],["KEPT","KEPT"],["CLEANED","CLEANED"]]} />
        </div>
      </div>
      <div style={{ background: "#0A0F1E", border: "1px solid #1A2540", borderRadius: 8, overflow: "hidden" }}>
        <div style={{ display: "grid", gridTemplateColumns: "70px 100px 80px 1fr 80px", gap: 12, padding: "8px 16px", borderBottom: "1px solid #1A2540", fontSize: 9, color: "#2A4060", letterSpacing: 1 }}>
          <span>ID</span><span>LAYER</span><span>TYPE</span><span>REASON</span><span>ACTION</span>
        </div>
        <div style={{ maxHeight: "calc(100vh - 260px)", overflowY: "auto" }}>
          {packets.length === 0 ? (
            <div style={{ padding: 32, textAlign: "center", color: "#2A4060", fontSize: 11 }}>No packets. Run a simulation to see data.</div>
          ) : packets.map(p => (
            <PacketRow key={p.result_id} packet={p} onClick={() => onSelect(p)} />
          ))}
        </div>
      </div>
    </div>
  );
}

function PacketRow({ packet, onClick }) {
  const c = LAYER_COLORS[packet.layer];
  const typeLabel = packet.type === "log" ? `LOG/${packet.log_level}` : packet.type === "cache" ? "CACHE" : packet.type === "session" ? "SESSION" : "ROUTE";
  return (
    <div onClick={onClick} style={{ display: "grid", gridTemplateColumns: "70px 100px 80px 1fr 80px", gap: 12, padding: "8px 16px", borderBottom: "1px solid #0D1525", cursor: "pointer", alignItems: "center" }}
      onMouseEnter={e => e.currentTarget.style.background = "#0D1525"}
      onMouseLeave={e => e.currentTarget.style.background = "transparent"}
    >
      <span style={{ fontSize: 9, color: "#2A4060", fontFamily: "monospace" }}>#{packet.id}</span>
      <span style={{ fontSize: 9, color: c.text }}>{LAYER_ICONS[packet.layer]} {packet.layer.toUpperCase().slice(0,3)}</span>
      <span style={{ fontSize: 9, color: "#4A6080" }}>{typeLabel}</span>
      <span style={{ fontSize: 10, color: "#4A6080", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{packet.reason}</span>
      <span style={{ fontSize: 9, fontWeight: 700, color: packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35", textAlign: "right" }}>{packet.action}</span>
    </div>
  );
}

function StorageView({ packets }) {
  const logs = packets.filter(p => p.layer === "application" && p.type === "log" && p.action === "KEPT");
  const cache = packets.filter(p => p.layer === "application" && p.type === "cache" && p.action === "KEPT");
  const sessions = packets.filter(p => p.layer === "transport" && p.action === "KEPT");
  const routes = packets.filter(p => p.layer === "network" && p.action === "KEPT");

  return (
    <div>
      <div style={{ marginBottom: 20 }}>
        <h1 style={{ fontSize: 20, fontWeight: 700, letterSpacing: 3, margin: "0 0 4px" }}>STORAGE STATE</h1>
        <p style={{ fontSize: 11, color: "#4A6080", margin: 0, letterSpacing: 1 }}>MONGODB + REDIS SIMULATION</p>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <StorageCollection title="MongoDB · logs" icon="◈" color="#00D4FF" items={logs.slice(0,20)} renderItem={p => (
          <span>{p.log_level} — {p.log_message}</span>
        )} />
        <StorageCollection title="MongoDB · routes" icon="◈" color="#00D4FF" items={routes.slice(0,20)} renderItem={p => (
          <span>{p.route_destination} → {p.route_next_hop} (ttl:{p.route_ttl})</span>
        )} />
        <StorageCollection title="Redis · sessions" icon="⬡" color="#FF6B35" items={sessions.slice(0,20)} renderItem={p => (
          <span>{p.session_id} ttl:{p.session_ttl}s</span>
        )} />
        <StorageCollection title="Redis · cache" icon="⬡" color="#FF6B35" items={cache.slice(0,20)} renderItem={p => (
          <span>{p.cache_key} age:{p.cache_age_seconds}s</span>
        )} />
      </div>
    </div>
  );
}

function StorageCollection({ title, icon, color, items, renderItem }) {
  return (
    <div style={{ background: "#0A0F1E", border: `1px solid ${color}22`, borderRadius: 8, overflow: "hidden" }}>
      <div style={{ padding: "10px 16px", borderBottom: `1px solid ${color}22`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontSize: 10, color, letterSpacing: 1 }}>{icon} {title}</span>
        <span style={{ fontSize: 9, color: "#2A4060", background: "#1A2540", padding: "2px 8px", borderRadius: 10 }}>{items.length} docs</span>
      </div>
      <div style={{ maxHeight: 220, overflowY: "auto" }}>
        {items.length === 0 ? (
          <div style={{ padding: 20, textAlign: "center", color: "#2A4060", fontSize: 10 }}>Empty collection</div>
        ) : items.map((item, i) => (
          <div key={item.result_id || i} style={{ padding: "6px 16px", borderBottom: "1px solid #0D1525", fontSize: 10, color: "#4A6080", fontFamily: "monospace", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
            <span style={{ color: "#2A4060", marginRight: 8 }}>#{item.id}</span>{renderItem(item)}
          </div>
        ))}
      </div>
    </div>
  );
}

function Select({ value, onChange, options }) {
  return (
    <select value={value} onChange={e => onChange(e.target.value)} style={{ background: "#0A0F1E", border: "1px solid #1A2540", color: "#4A6080", padding: "6px 10px", borderRadius: 4, fontSize: 10, fontFamily: "inherit", cursor: "pointer" }}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );
}

function PacketModal({ packet, onClose }) {
  const c = LAYER_COLORS[packet.layer];
  const fields = Object.entries(packet).filter(([k]) => !["result_id","processed_at","action","reason","policy"].includes(k));
  return (
    <div style={{ position: "fixed", inset: 0, background: "#000000CC", zIndex: 300, display: "flex", alignItems: "center", justifyContent: "center" }} onClick={onClose}>
      <div style={{ background: "#0A0F1E", border: `1px solid ${c.text}`, borderRadius: 10, width: 500, maxHeight: "80vh", overflow: "auto", boxShadow: `0 0 60px ${c.text}33` }} onClick={e => e.stopPropagation()}>
        <div style={{ padding: "14px 20px", borderBottom: `1px solid ${c.text}33`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 9, color: "#2A4060", letterSpacing: 2 }}>PACKET #{packet.id}</div>
            <div style={{ fontSize: 13, color: c.text, fontWeight: 700, letterSpacing: 2 }}>{packet.layer.toUpperCase()} LAYER</div>
          </div>
          <button onClick={onClose} style={{ background: "transparent", border: "none", color: "#4A6080", cursor: "pointer", fontSize: 18 }}>✕</button>
        </div>
        <div style={{ padding: 20 }}>
          <div style={{ background: packet.action === "KEPT" ? "#0A1A0A" : "#1A0A0A", border: `1px solid ${packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35"}`, borderRadius: 6, padding: 12, marginBottom: 16 }}>
            <div style={{ fontSize: 10, color: packet.action === "KEPT" ? "#7BFF6B" : "#FF6B35", fontWeight: 700, marginBottom: 4 }}>
              {packet.action === "KEPT" ? "✓ PACKET RETAINED" : "✗ PACKET CLEANED"}
            </div>
            <div style={{ fontSize: 11, color: "#4A6080" }}>{packet.reason}</div>
            <div style={{ fontSize: 9, color: "#2A4060", marginTop: 4 }}>{packet.policy}</div>
          </div>
          <div style={{ fontSize: 10, color: "#2A4060", letterSpacing: 2, marginBottom: 8 }}>PACKET DATA</div>
          {fields.map(([k, v]) => v != null && (
            <div key={k} style={{ display: "flex", justifyContent: "space-between", padding: "5px 0", borderBottom: "1px solid #0D1525" }}>
              <span style={{ fontSize: 10, color: "#4A6080" }}>{k}</span>
              <span style={{ fontSize: 10, color: "#E8F0F8", fontFamily: "monospace", maxWidth: 280, textAlign: "right", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {typeof v === "object" ? JSON.stringify(v) : String(v)}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
