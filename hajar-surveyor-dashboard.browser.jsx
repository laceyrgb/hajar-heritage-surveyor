const { useEffect, useMemo, useRef, useState } = React;

const STORAGE_KEY = "hajar-surveyor.review-state.v1";

const MOCK_DETECTIONS = [
  {
    id: "DET-0001",
    chip_id: "chip_000001",
    lat: 25.1,
    lng: 56.1,
    confidence: 0.92,
    category: "stone_settlement",
    label: "Probable Stone Settlement",
    region: "Wadi Shaam",
    elevation_m: 820,
    area_sq_m: 3400,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [118, 95, 236, 244],
    cluster_id: 1,
    notes: "Rectangular stone foundations visible. Possible 3-5 structures clustered on ridgeline.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
  {
    id: "DET-0002",
    chip_id: "chip_000002",
    lat: 25.1,
    lng: 56.1,
    confidence: 0.78,
    category: "terraced_field",
    label: "Ancient Terraced Agriculture",
    region: "Wadi Helo",
    elevation_m: 640,
    area_sq_m: 12000,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [72, 88, 284, 232],
    cluster_id: 2,
    notes: "Stepped terrain with consistent spacing. Likely hand-built agricultural terraces.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
  {
    id: "DET-0003",
    chip_id: "chip_000003",
    lat: 25.3,
    lng: 56.2,
    confidence: 0.65,
    category: "falaj_channel",
    label: "Possible Falaj System",
    region: "Masafi Corridor",
    elevation_m: 450,
    area_sq_m: 800,
    imagery_date: "2025-10-28",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [180, 120, 308, 168],
    cluster_id: 3,
    notes: "Linear subsurface feature consistent with aflaj irrigation channel. Review alignment and shaft pattern.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
  {
    id: "DET-0004",
    chip_id: "chip_000004",
    lat: 25.3,
    lng: 56.2,
    confidence: 0.54,
    category: "burial_cairn",
    label: "Possible Burial Cairns",
    region: "Dibba Foothills",
    elevation_m: 380,
    area_sq_m: 600,
    imagery_date: "2025-10-28",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [205, 164, 262, 221],
    cluster_id: 4,
    notes: "Clustered circular stone mounds. Could be natural geology — flagged for review.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
  {
    id: "DET-0005",
    chip_id: "chip_000005",
    lat: 25.3,
    lng: 56.2,
    confidence: 0.81,
    category: "watchtower",
    label: "Defensive Structure / Watchtower",
    region: "RAK Highlands",
    elevation_m: 990,
    area_sq_m: 340,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [199, 180, 238, 226],
    cluster_id: 5,
    notes: "Isolated elevated structure with strong shadow signature. Check line-of-sight to nearby ridges.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
  {
    id: "DET-0006",
    chip_id: "chip_000006",
    lat: 25.1,
    lng: 56.1,
    confidence: 0.49,
    category: "rock_art_site",
    label: "Potential Rock Art Area",
    region: "Wadi Al Helo",
    elevation_m: 710,
    area_sq_m: 1200,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [90, 60, 282, 250],
    cluster_id: 6,
    notes: "Candidate overhang / cliff-face zone. Cannot confirm rock art from imagery — survey candidate only.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
  },
];

const CATEGORY_CONFIG = {
  stone_settlement: { icon: "🏛", color: "#E8A838", bg: "rgba(232,168,56,0.12)", label: "Stone Settlement" },
  terraced_field: { icon: "🌾", color: "#6BBF59", bg: "rgba(107,191,89,0.12)", label: "Terraced Field" },
  falaj_channel: { icon: "💧", color: "#4A9BD9", bg: "rgba(74,155,217,0.12)", label: "Falaj Channel" },
  burial_cairn: { icon: "⬤", color: "#B07AA1", bg: "rgba(176,122,161,0.12)", label: "Burial Cairn" },
  watchtower: { icon: "🛡️", color: "#FF6B6B", bg: "rgba(255,107,107,0.12)", label: "Watchtower" },
  rock_art_site: { icon: "🪨", color: "#FFD93D", bg: "rgba(255,217,61,0.14)", label: "Rock Art Area" },
  unknown: { icon: "❓", color: "#8A8A8A", bg: "rgba(138,138,138,0.12)", label: "Unknown" },
};

const STATUS_CONFIG = {
  pending: { label: "PENDING", color: "#FFB547", bg: "rgba(255,181,71,0.1)" },
  confirmed: { label: "CONFIRMED", color: "#4ADE80", bg: "rgba(74,222,128,0.1)" },
  dismissed: { label: "FALSE POSITIVE", color: "#F87171", bg: "rgba(248,113,113,0.1)" },
  flagged: { label: "FLAG FOR SURVEY", color: "#A78BFA", bg: "rgba(167,139,250,0.1)" },
};

const DECISION_REASON_OPTIONS = {
  confirmed: ["clear structural pattern", "matches known site morphology", "strong context + geometry"],
  dismissed: ["natural geology", "modern disturbance", "low-confidence artifact", "duplicate/overlap"],
  flagged: ["needs field verification", "possible high-value site", "insufficient imagery clarity"],
};

const PANEL = {
  background: "rgba(255,255,255,0.02)",
  border: "1px solid rgba(255,255,255,0.06)",
  borderRadius: 10,
};

function normalizeDetection(d) {
  return {
    ...d,
    chip_id: d.chip_id || "",
    bbox_pixels: Array.isArray(d.bbox_pixels) ? d.bbox_pixels : [],
    review_notes: d.review_notes || "",
    reviewed_at: d.reviewed_at || null,
    reviewer_decision_reason: d.reviewer_decision_reason || "",
    status: d.status || "pending",
    thumbnail: d.thumbnail || d.annotated_chip_url || null,
    annotated_chip_url: d.annotated_chip_url || d.thumbnail || null,
    raw_chip_url: d.raw_chip_url || null,
  };
}

function mergeReviewState(base, saved) {
  const savedById = new Map((saved || []).map((d) => [d.id, d]));
  return base.map((d) => {
    const prior = savedById.get(d.id);
    if (!prior) return d;
    return normalizeDetection({ ...d, ...prior });
  });
}

function downloadText(filename, content, mime = "application/json") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function exportCsv(rows) {
  const headers = [
    "id",
    "chip_id",
    "label",
    "category",
    "status",
    "confidence",
    "region",
    "lat",
    "lng",
    "reviewer_decision_reason",
    "review_notes",
    "reviewed_at",
  ];
  const escape = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  return [headers.join(","), ...rows.map((row) => headers.map((h) => escape(row[h])).join(","))].join("\n");
}

function getDecisionCompleteness(detection) {
  if (!detection || detection.status === "pending") {
    return { complete: false, missingReason: false, missingNotes: false, needsAttention: false, label: "Pending review" };
  }
  const missingReason = !String(detection.reviewer_decision_reason || "").trim();
  const missingNotes = !String(detection.review_notes || "").trim();
  const complete = !missingReason && !missingNotes;
  return {
    complete,
    missingReason,
    missingNotes,
    needsAttention: !complete,
    label: complete ? "Review complete" : missingReason && missingNotes ? "Needs rationale + notes" : missingReason ? "Needs rationale" : "Needs notes",
  };
}

function formatReviewTime(value) {
  if (!value) return "not yet reviewed";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function getStatusDot(status) {
  return STATUS_CONFIG[status] || STATUS_CONFIG.pending;
}

function BBoxOverlay({ bbox, chipSize = 512, color = "#E8A838", label = "bbox", visible = true }) {
  if (!visible || !Array.isArray(bbox) || bbox.length !== 4) return null;
  const [x1, y1, x2, y2] = bbox;
  const left = `${(x1 / chipSize) * 100}%`;
  const top = `${(y1 / chipSize) * 100}%`;
  const width = `${((x2 - x1) / chipSize) * 100}%`;
  const height = `${((y2 - y1) / chipSize) * 100}%`;

  return (
    <>
      <div style={{ position: "absolute", left, top, width, height, border: `2px solid ${color}`, boxShadow: `0 0 0 1px rgba(0,0,0,0.5), 0 0 18px ${color}66`, background: `${color}1A`, pointerEvents: "none", boxSizing: "border-box" }} />
      <div style={{ position: "absolute", left, top: `calc(${top} - 22px)`, background: "rgba(10,14,23,0.88)", border: `1px solid ${color}66`, color, fontSize: 10, fontFamily: "monospace", padding: "2px 6px", borderRadius: 5, pointerEvents: "none", whiteSpace: "nowrap" }}>
        {label} {bbox.join(", ")}
      </div>
    </>
  );
}

function ChipOverlayLegend({ selected, showBBox, showCenter }) {
  const status = getStatusDot(selected.status);
  const completeness = getDecisionCompleteness(selected);
  return (
    <div style={{ position: "absolute", left: 10, right: 10, bottom: 10, display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 8, pointerEvents: "none" }}>
      <div style={{ background: "rgba(10,14,23,0.82)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 8, padding: "8px 10px", fontSize: 10, color: "#A1A1AA", fontFamily: "monospace", maxWidth: "70%" }}>
        <div style={{ color: "#F5F5F5", marginBottom: 4 }}>{selected.id} · {selected.chip_id || "no-chip-id"}</div>
        <div>status <span style={{ color: status.color }}>{status.label.toLowerCase()}</span></div>
        <div>overlay {showBBox ? "bbox" : "—"}{showCenter ? " + center" : ""}</div>
        <div>{completeness.label}</div>
      </div>
      <div style={{ background: "rgba(10,14,23,0.82)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 999, padding: "6px 10px", fontSize: 10, color: "#D4D4D8", fontFamily: "monospace" }}>
        {Math.round(selected.confidence * 100)}% model confidence
      </div>
    </div>
  );
}

function GeoReviewPanel({ detections, selectedId, onSelect }) {
  if (!detections.length) {
    return <div style={{ color: "#52525B", fontSize: 12, padding: 16 }}>No detections in current filter.</div>;
  }

  const lats = detections.map((d) => d.lat);
  const lngs = detections.map((d) => d.lng);
  const minLat = Math.min(...lats);
  const maxLat = Math.max(...lats);
  const minLng = Math.min(...lngs);
  const maxLng = Math.max(...lngs);
  const latSpan = Math.max(maxLat - minLat, 0.001);
  const lngSpan = Math.max(maxLng - minLng, 0.001);

  return (
    <svg viewBox="0 0 1000 280" style={{ width: "100%", height: "100%", display: "block" }}>
      <defs>
        <linearGradient id="bgGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#121826" />
          <stop offset="100%" stopColor="#0A0E17" />
        </linearGradient>
      </defs>
      <rect x="0" y="0" width="1000" height="280" fill="url(#bgGrad)" />
      {Array.from({ length: 9 }).map((_, i) => (
        <g key={i} opacity="0.18">
          <line x1={i * 125} y1="0" x2={i * 125} y2="280" stroke="#334155" strokeWidth="1" />
          <line x1="0" y1={i * 35} x2="1000" y2={i * 35} stroke="#334155" strokeWidth="1" />
        </g>
      ))}
      {detections.map((d) => {
        const x = 40 + ((d.lng - minLng) / lngSpan) * 920;
        const y = 240 - ((d.lat - minLat) / latSpan) * 200;
        const cat = CATEGORY_CONFIG[d.category] || CATEGORY_CONFIG.unknown;
        const selected = d.id === selectedId;
        const status = getStatusDot(d.status);
        const completeness = getDecisionCompleteness(d);
        const opacity = d.status === "pending" ? 0.95 : 0.72;
        return (
          <g key={d.id} onClick={() => onSelect(d.id)} style={{ cursor: "pointer" }}>
            {selected && <circle cx={x} cy={y} r="16" fill="none" stroke="#F5F5F5" strokeWidth="2" opacity="0.9" />}
            <circle cx={x} cy={y} r={selected ? "8" : "6"} fill={cat.color} opacity={opacity} />
            <circle cx={x} cy={y + 12} r="3" fill={status.color} opacity="0.95" />
            {completeness.needsAttention && d.status !== "pending" ? <circle cx={x + 9} cy={y - 9} r="4" fill="#FACC15" opacity="0.95" /> : null}
          </g>
        );
      })}
      <text x="24" y="24" fill="#A1A1AA" fontSize="11" fontFamily="monospace">Spatial review panel · relative detection positions</text>
      <text x="24" y="260" fill="#52525B" fontSize="10" fontFamily="monospace">{minLat.toFixed(4)}–{maxLat.toFixed(4)}N</text>
      <text x="840" y="260" fill="#52525B" fontSize="10" fontFamily="monospace">{minLng.toFixed(4)}–{maxLng.toFixed(4)}E</text>
    </svg>
  );
}

function StatCard({ label, value, color, subtitle }) {
  return (
    <div style={{ flex: 1, padding: "12px 16px", textAlign: "center" }}>
      <div style={{ fontSize: 22, fontWeight: 700, color, fontFamily: "monospace" }}>{value}</div>
      <div style={{ fontSize: 9, color: "#71717A", letterSpacing: "0.1em", marginTop: 2 }}>{label}</div>
      {subtitle ? <div style={{ fontSize: 10, color: "#52525B", marginTop: 4 }}>{subtitle}</div> : null}
    </div>
  );
}

function ReviewQueueCard({ title, count, color, subtitle, onClick, disabled }) {
  return (
    <button onClick={onClick} disabled={disabled} style={{ flex: 1, textAlign: "left", padding: "12px 14px", borderRadius: 8, border: `1px solid ${disabled ? "rgba(255,255,255,0.06)" : `${color}33`}` , background: disabled ? "rgba(255,255,255,0.02)" : `${color}10`, color: disabled ? "#52525B" : "#E4E4E7", cursor: disabled ? "default" : "pointer" }}>
      <div style={{ fontSize: 11, color: disabled ? "#52525B" : color, letterSpacing: "0.08em", fontWeight: 700 }}>{title}</div>
      <div style={{ fontSize: 24, fontWeight: 700, fontFamily: "monospace", marginTop: 4 }}>{count}</div>
      <div style={{ fontSize: 11, color: "#71717A", marginTop: 4 }}>{subtitle}</div>
    </button>
  );
}

function HajarSurveyorDashboard() {
  const [detections, setDetections] = useState(MOCK_DETECTIONS.map(normalizeDetection));
  const [selectedId, setSelectedId] = useState(MOCK_DETECTIONS[0]?.id ?? null);
  const [filterCategory, setFilterCategory] = useState("all");
  const [filterStatus, setFilterStatus] = useState("all");
  const [sortBy, setSortBy] = useState("confidence");
  const [showExport, setShowExport] = useState(false);
  const [dataSource, setDataSource] = useState("mock");
  const [query, setQuery] = useState("");
  const [showOnlyUnreviewed, setShowOnlyUnreviewed] = useState(false);
  const [autosaveState, setAutosaveState] = useState("idle");
  const [showImport, setShowImport] = useState(false);
  const [showAnnotated, setShowAnnotated] = useState(true);
  const [banner, setBanner] = useState("");
  const [showBBox, setShowBBox] = useState(true);
  const [showCenter, setShowCenter] = useState(true);
  const fileInputRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    async function loadData() {
      const candidates = [
        "./dashboard_data.json",
        "./data/detections/dashboard_data.json",
        "/dashboard_data.json",
      ];
      for (const url of candidates) {
        try {
          const res = await fetch(url);
          if (!res.ok) continue;
          const json = await res.json();
          if (!cancelled && Array.isArray(json) && json.length) {
            const normalized = json.map(normalizeDetection);
            const saved = localStorage.getItem(STORAGE_KEY);
            const savedDetections = saved ? JSON.parse(saved)?.detections : null;
            const merged = mergeReviewState(normalized, savedDetections);
            setDetections(merged);
            setSelectedId(merged[0]?.id ?? null);
            setDataSource(url);
            return;
          }
        } catch {
          // ignore and try next candidate
        }
      }

      const saved = localStorage.getItem(STORAGE_KEY);
      if (!cancelled && saved) {
        try {
          const payload = JSON.parse(saved);
          if (Array.isArray(payload?.detections) && payload.detections.length) {
            const restored = payload.detections.map(normalizeDetection);
            setDetections(restored);
            setSelectedId(restored[0]?.id ?? null);
            setDataSource("localStorage");
            return;
          }
        } catch {
          // ignore corrupt local storage
        }
      }
    }
    loadData();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      try {
        setAutosaveState("saving");
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({
            saved_at: new Date().toISOString(),
            detections,
          })
        );
        setAutosaveState("saved");
      } catch {
        setAutosaveState("error");
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [detections]);

  useEffect(() => {
    if (!banner) return;
    const timer = setTimeout(() => setBanner(""), 2500);
    return () => clearTimeout(timer);
  }, [banner]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return [...detections]
      .filter((d) => filterCategory === "all" || d.category === filterCategory)
      .filter((d) => filterStatus === "all" || d.status === filterStatus)
      .filter((d) => !showOnlyUnreviewed || d.status === "pending")
      .filter((d) => {
        if (!q) return true;
        return [d.id, d.label, d.region, d.category, d.review_notes, d.notes, d.chip_id]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(q));
      })
      .sort((a, b) => {
        if (sortBy === "region") return a.region.localeCompare(b.region);
        if (sortBy === "reviewed") return (b.reviewed_at || "").localeCompare(a.reviewed_at || "");
        if (sortBy === "area") return b.area_sq_m - a.area_sq_m;
        if (sortBy === "attention") return Number(getDecisionCompleteness(b).needsAttention) - Number(getDecisionCompleteness(a).needsAttention);
        return b.confidence - a.confidence;
      });
  }, [detections, filterCategory, filterStatus, sortBy, query, showOnlyUnreviewed]);

  const selected = detections.find((d) => d.id === selectedId) || filtered[0] || null;

  useEffect(() => {
    if (!selected && filtered[0]) setSelectedId(filtered[0].id);
  }, [selected, filtered]);

  const stats = useMemo(() => {
    const pending = detections.filter((d) => d.status === "pending").length;
    const confirmed = detections.filter((d) => d.status === "confirmed").length;
    const dismissed = detections.filter((d) => d.status === "dismissed").length;
    const flagged = detections.filter((d) => d.status === "flagged").length;
    const reviewed = confirmed + dismissed + flagged;
    const completionPct = detections.length ? Math.round((reviewed / detections.length) * 100) : 0;
    const needsAttention = detections.filter((d) => getDecisionCompleteness(d).needsAttention).length;
    const withImagery = detections.filter((d) => d.annotated_chip_url || d.raw_chip_url || d.thumbnail).length;
    return { total: detections.length, pending, confirmed, dismissed, flagged, reviewed, completionPct, needsAttention, withImagery };
  }, [detections]);

  const nextPending = useMemo(() => filtered.find((d) => d.status === "pending") || null, [filtered]);
  const attentionQueue = useMemo(() => filtered.filter((d) => getDecisionCompleteness(d).needsAttention), [filtered]);

  const updateDetection = (id, patch) => {
    setDetections((prev) => prev.map((d) => (d.id === id ? { ...d, ...patch } : d)));
  };

  const updateStatus = (id, status) => {
    const decisionOptions = DECISION_REASON_OPTIONS[status] || [];
    const current = detections.find((d) => d.id === id);
    updateDetection(id, {
      status,
      reviewed_at: new Date().toISOString(),
      reviewer_decision_reason: status === "pending" ? "" : current?.reviewer_decision_reason || decisionOptions[0] || "",
    });
    const currentIndex = filtered.findIndex((d) => d.id === id);
    const next = filtered[currentIndex + 1] || filtered.find((d) => d.id !== id && d.status === "pending");
    if (next) setSelectedId(next.id);
  };

  const resetLocalReviews = () => {
    localStorage.removeItem(STORAGE_KEY);
    setDetections((prev) => prev.map((d) => normalizeDetection({ ...d, status: "pending", review_notes: "", reviewed_at: null, reviewer_decision_reason: "" })));
    setBanner("Local review state cleared");
  };

  const currentIndex = selected ? filtered.findIndex((d) => d.id === selected.id) : -1;
  const currentPreview = showAnnotated ? (selected?.annotated_chip_url || selected?.raw_chip_url || null) : (selected?.raw_chip_url || selected?.annotated_chip_url || null);
  const selectedCompleteness = getDecisionCompleteness(selected);

  useEffect(() => {
    const onKey = (e) => {
      if (!selected) return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (e.key === "c" || e.key === "C") updateStatus(selected.id, "confirmed");
      if (e.key === "f" || e.key === "F") updateStatus(selected.id, "flagged");
      if (e.key === "x" || e.key === "X") updateStatus(selected.id, "dismissed");
      if (e.key === "n" || e.key === "N") {
        if (nextPending) setSelectedId(nextPending.id);
      }
      if (e.key === "ArrowDown") {
        if (currentIndex >= 0 && filtered[currentIndex + 1]) setSelectedId(filtered[currentIndex + 1].id);
      }
      if (e.key === "ArrowUp") {
        if (currentIndex > 0) setSelectedId(filtered[currentIndex - 1].id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [filtered, selected, currentIndex, nextPending]);

  const reviewedManifestObject = useMemo(() => ({
    exported_at: new Date().toISOString(),
    data_source: dataSource,
    total: detections.length,
    summary: stats,
    detections,
  }), [detections, dataSource, stats]);

  const reviewedManifest = useMemo(() => JSON.stringify(reviewedManifestObject, null, 2), [reviewedManifestObject]);

  const confirmedGeoJSON = useMemo(() => JSON.stringify({
    type: "FeatureCollection",
    features: detections.filter((d) => d.status === "confirmed").map((d) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [d.lng, d.lat] },
      properties: {
        id: d.id,
        chip_id: d.chip_id,
        label: d.label,
        category: d.category,
        confidence: d.confidence,
        region: d.region,
        elevation_m: d.elevation_m,
        area_sq_m: d.area_sq_m,
        bbox_pixels: d.bbox_pixels,
        cluster_id: d.cluster_id,
        review_notes: d.review_notes || "",
        reviewed_at: d.reviewed_at,
        reviewer_decision_reason: d.reviewer_decision_reason || "",
      },
    })),
  }, null, 2), [detections]);

  const flaggedGeoJSON = useMemo(() => JSON.stringify({
    type: "FeatureCollection",
    features: detections.filter((d) => d.status === "flagged").map((d) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [d.lng, d.lat] },
      properties: {
        id: d.id,
        chip_id: d.chip_id,
        label: d.label,
        category: d.category,
        confidence: d.confidence,
        region: d.region,
        review_notes: d.review_notes || "",
        reviewed_at: d.reviewed_at,
        reviewer_decision_reason: d.reviewer_decision_reason || "",
      },
    })),
  }, null, 2), [detections]);

  const csvExport = useMemo(() => exportCsv(detections), [detections]);

  const handleImportFile = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const incoming = Array.isArray(parsed) ? parsed : parsed.detections;
      if (!Array.isArray(incoming) || !incoming.length) throw new Error("No detections array found");
      const merged = mergeReviewState(detections.map(normalizeDetection), incoming.map(normalizeDetection));
      setDetections(merged);
      setSelectedId(merged[0]?.id ?? null);
      setShowImport(false);
      setBanner(`Imported review state from ${file.name}`);
    } catch {
      setBanner("Import failed — expected reviewed JSON");
    } finally {
      event.target.value = "";
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "#0A0E17", color: "#D4D4D8", fontFamily: "'DM Sans', 'Segoe UI', system-ui, sans-serif" }}>
      <div style={{ background: "linear-gradient(180deg, #111827 0%, #0A0E17 100%)", borderBottom: "1px solid rgba(255,255,255,0.06)", padding: "14px 24px", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ width: 36, height: 36, borderRadius: 8, background: "linear-gradient(135deg, #E8A838 0%, #D97706 100%)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 18 }}>🏔</div>
          <div>
            <div style={{ fontSize: 16, fontWeight: 700, color: "#F5F5F5", letterSpacing: "-0.01em" }}>HAJAR HERITAGE SURVEYOR</div>
            <div style={{ fontSize: 11, color: "#71717A", letterSpacing: "0.05em" }}>ANALYST REVIEW UI · DATA SOURCE: {dataSource} · AUTOSAVE: {autosaveState.toUpperCase()}</div>
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <div style={{ fontSize: 11, color: "#71717A", background: "rgba(255,255,255,0.04)", padding: "6px 12px", borderRadius: 6, border: "1px solid rgba(255,255,255,0.06)" }}>Keys: C confirm · F flag · X dismiss · N next pending · ↑/↓ navigate</div>
          <button onClick={() => nextPending && setSelectedId(nextPending.id)} style={{ padding: "7px 12px", background: "rgba(255,255,255,0.05)", color: nextPending ? "#F5F5F5" : "#52525B", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 6, fontSize: 12, cursor: nextPending ? "pointer" : "default" }}>NEXT PENDING</button>
          <button onClick={() => attentionQueue[0] && setSelectedId(attentionQueue[0].id)} style={{ padding: "7px 12px", background: "rgba(250,204,21,0.08)", color: attentionQueue.length ? "#FACC15" : "#52525B", border: "1px solid rgba(250,204,21,0.15)", borderRadius: 6, fontSize: 12, cursor: attentionQueue.length ? "pointer" : "default" }}>NEEDS ATTENTION</button>
          <button onClick={() => setShowImport(true)} style={{ padding: "7px 12px", background: "rgba(255,255,255,0.05)", color: "#A1A1AA", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>IMPORT</button>
          <button onClick={() => setShowExport(!showExport)} style={{ padding: "7px 16px", background: "#E8A838", color: "#0A0E17", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" }}>EXPORT REVIEWED →</button>
        </div>
      </div>

      {banner ? <div style={{ padding: "10px 24px", background: "rgba(232,168,56,0.08)", color: "#E8A838", borderBottom: "1px solid rgba(232,168,56,0.12)", fontSize: 12 }}>{banner}</div> : null}

      <div style={{ display: "flex", gap: 1, padding: "0 24px", background: "rgba(255,255,255,0.02)", borderBottom: "1px solid rgba(255,255,255,0.04)" }}>
        <StatCard label="TOTAL" value={stats.total} color="#A1A1AA" />
        <StatCard label="PENDING" value={stats.pending} color="#FFB547" />
        <StatCard label="CONFIRMED" value={stats.confirmed} color="#4ADE80" />
        <StatCard label="DISMISSED" value={stats.dismissed} color="#F87171" />
        <StatCard label="FLAGGED" value={stats.flagged} color="#A78BFA" />
        <StatCard label="ATTN" value={stats.needsAttention} color="#FACC15" subtitle="reviewed, but incomplete" />
        <StatCard label="PROGRESS" value={`${stats.completionPct}%`} color="#60A5FA" subtitle={`${stats.reviewed}/${stats.total} reviewed`} />
      </div>

      <div style={{ display: "flex", height: "calc(100vh - 130px)" }}>
        <div style={{ width: 430, borderRight: "1px solid rgba(255,255,255,0.06)", display: "flex", flexDirection: "column" }}>
          <div style={{ padding: "12px 16px", borderBottom: "1px solid rgba(255,255,255,0.04)", display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", gap: 8 }}>
              <ReviewQueueCard title="NEXT PENDING" count={stats.pending} color="#FFB547" subtitle={nextPending ? `Jump to ${nextPending.id}` : "Queue is clear"} onClick={() => nextPending && setSelectedId(nextPending.id)} disabled={!nextPending} />
              <ReviewQueueCard title="INCOMPLETE REVIEWS" count={stats.needsAttention} color="#FACC15" subtitle={attentionQueue[0] ? `Start with ${attentionQueue[0].id}` : "No rationale gaps"} onClick={() => attentionQueue[0] && setSelectedId(attentionQueue[0].id)} disabled={!attentionQueue.length} />
            </div>
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search id, region, label, notes..." style={{ width: "100%", background: "rgba(255,255,255,0.04)", color: "#E4E4E7", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 5, padding: "8px 10px", fontSize: 12, boxSizing: "border-box" }} />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <select value={filterCategory} onChange={(e) => setFilterCategory(e.target.value)} style={{ background: "rgba(255,255,255,0.04)", color: "#A1A1AA", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 5, padding: "6px 10px", fontSize: 11, flex: 1 }}>
                <option value="all">All Types</option>
                {Object.entries(CATEGORY_CONFIG).filter(([key]) => key !== "unknown").map(([key, cfg]) => <option key={key} value={key}>{cfg.label}</option>)}
                <option value="unknown">Unknown</option>
              </select>
              <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)} style={{ background: "rgba(255,255,255,0.04)", color: "#A1A1AA", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 5, padding: "6px 10px", fontSize: 11, flex: 1 }}>
                <option value="all">All Status</option>
                <option value="pending">Pending</option>
                <option value="confirmed">Confirmed</option>
                <option value="dismissed">Dismissed</option>
                <option value="flagged">Flagged</option>
              </select>
              <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} style={{ background: "rgba(255,255,255,0.04)", color: "#A1A1AA", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 5, padding: "6px 10px", fontSize: 11 }}>
                <option value="confidence">Confidence ↓</option>
                <option value="attention">Needs attention ↓</option>
                <option value="region">Region A-Z</option>
                <option value="reviewed">Recently Reviewed</option>
                <option value="area">Area ↓</option>
              </select>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11, color: "#A1A1AA" }}>
                <input type="checkbox" checked={showOnlyUnreviewed} onChange={(e) => setShowOnlyUnreviewed(e.target.checked)} />
                only pending
              </label>
            </div>
          </div>

          <div style={{ padding: "8px 16px", borderBottom: "1px solid rgba(255,255,255,0.04)", fontSize: 11, color: "#71717A", display: "flex", justifyContent: "space-between", gap: 10 }}>
            <span>Showing {filtered.length} of {detections.length} detections{selected ? ` · ${currentIndex + 1}/${filtered.length} selected` : ""}</span>
            <span>{stats.withImagery}/{stats.total} with imagery</span>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: 8 }}>
            {filtered.map((d) => {
              const cat = CATEGORY_CONFIG[d.category] || CATEGORY_CONFIG.unknown;
              const st = STATUS_CONFIG[d.status] || STATUS_CONFIG.pending;
              const completeness = getDecisionCompleteness(d);
              const isSelected = selected?.id === d.id;
              const pct = Math.round(d.confidence * 100);
              return (
                <div key={d.id} onClick={() => setSelectedId(d.id)} style={{ padding: 14, marginBottom: 4, borderRadius: 8, cursor: "pointer", background: isSelected ? "rgba(232,168,56,0.08)" : "rgba(255,255,255,0.02)", border: isSelected ? "1px solid rgba(232,168,56,0.3)" : "1px solid transparent" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 6 }}>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <span style={{ fontSize: 16 }}>{cat.icon}</span>
                      <div>
                        <div style={{ fontSize: 13, fontWeight: 600, color: "#E5E5E5" }}>{d.label}</div>
                        <div style={{ fontSize: 11, color: "#71717A", marginTop: 1 }}>{d.region} · {d.elevation_m}m</div>
                      </div>
                    </div>
                    <span style={{ fontSize: 9, fontWeight: 600, color: st.color, background: st.bg, padding: "2px 8px", borderRadius: 4, letterSpacing: "0.05em" }}>{st.label}</span>
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 10, color: "#52525B", fontFamily: "monospace" }}>{d.id} · {d.lat.toFixed(4)}N {d.lng.toFixed(4)}E</span>
                    <span style={{ fontSize: 11, color: pct > 80 ? "#4ADE80" : pct > 60 ? "#FACC15" : "#F87171", fontFamily: "monospace" }}>{pct}%</span>
                  </div>
                  <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {d.annotated_chip_url || d.raw_chip_url ? <span style={{ fontSize: 10, color: "#60A5FA", background: "rgba(96,165,250,0.1)", padding: "2px 6px", borderRadius: 999 }}>imagery</span> : <span style={{ fontSize: 10, color: "#52525B", background: "rgba(255,255,255,0.04)", padding: "2px 6px", borderRadius: 999 }}>no imagery</span>}
                    {completeness.needsAttention ? <span style={{ fontSize: 10, color: "#FACC15", background: "rgba(250,204,21,0.1)", padding: "2px 6px", borderRadius: 999 }}>{completeness.label}</span> : d.status !== "pending" ? <span style={{ fontSize: 10, color: "#4ADE80", background: "rgba(74,222,128,0.1)", padding: "2px 6px", borderRadius: 999 }}>review complete</span> : null}
                  </div>
                  {d.review_notes ? <div style={{ marginTop: 8, fontSize: 11, color: "#A1A1AA", lineHeight: 1.4 }}>{d.review_notes.slice(0, 90)}{d.review_notes.length > 90 ? "…" : ""}</div> : null}
                </div>
              );
            })}
          </div>
        </div>

        <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
          {selected ? (
            <>
              <div style={{ height: 280, borderBottom: "1px solid rgba(255,255,255,0.06)", overflow: "hidden", position: "relative" }}>
                <GeoReviewPanel detections={filtered} selectedId={selected.id} onSelect={setSelectedId} />
                <div style={{ position: "absolute", right: 16, top: 16, background: "rgba(10,14,23,0.8)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 8, padding: "8px 10px", fontSize: 11, color: "#A1A1AA", fontFamily: "monospace" }}>
                  {selected.lat.toFixed(6)}N, {selected.lng.toFixed(6)}E<br />chip {selected.chip_id || "—"}<br />cluster {selected.cluster_id ?? "—"}
                </div>
                <div style={{ position: "absolute", left: 16, bottom: 16, display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {Object.entries(STATUS_CONFIG).map(([key, cfg]) => <span key={key} style={{ fontSize: 10, color: cfg.color, background: "rgba(10,14,23,0.8)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 999, padding: "5px 8px" }}>{cfg.label}</span>)}
                  <span style={{ fontSize: 10, color: "#FACC15", background: "rgba(10,14,23,0.8)", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 999, padding: "5px 8px" }}>● incomplete rationale</span>
                </div>
              </div>

              <div style={{ flex: 1, overflowY: "auto", padding: 24 }}>
                <div style={{ display: "grid", gridTemplateColumns: "1.3fr 1fr", gap: 16, marginBottom: 16 }}>
                  <div style={{ ...PANEL, padding: 18 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 16 }}>
                      <div>
                        <div style={{ fontSize: 20, fontWeight: 700, color: "#F5F5F5" }}>{selected.label}</div>
                        <div style={{ fontSize: 13, color: "#71717A", marginTop: 4 }}>{selected.region} · {(CATEGORY_CONFIG[selected.category] || CATEGORY_CONFIG.unknown).label}</div>
                      </div>
                      <span style={{ fontSize: 10, fontWeight: 600, color: STATUS_CONFIG[selected.status].color, background: STATUS_CONFIG[selected.status].bg, padding: "4px 12px", borderRadius: 5, letterSpacing: "0.05em" }}>{STATUS_CONFIG[selected.status].label}</span>
                    </div>

                    <div style={{ marginBottom: 14, padding: "12px 14px", borderRadius: 8, background: selectedCompleteness.needsAttention ? "rgba(250,204,21,0.08)" : selected.status === "pending" ? "rgba(255,181,71,0.08)" : "rgba(74,222,128,0.08)", border: `1px solid ${selectedCompleteness.needsAttention ? "rgba(250,204,21,0.18)" : selected.status === "pending" ? "rgba(255,181,71,0.16)" : "rgba(74,222,128,0.16)"}` }}>
                      <div style={{ fontSize: 11, letterSpacing: "0.08em", fontWeight: 700, color: selectedCompleteness.needsAttention ? "#FACC15" : selected.status === "pending" ? "#FFB547" : "#4ADE80" }}>REVIEW STATE</div>
                      <div style={{ fontSize: 13, color: "#E4E4E7", marginTop: 6 }}>{selected.status === "pending" ? "Awaiting analyst decision." : selectedCompleteness.complete ? "Decision has rationale and notes, ready for export or handoff." : `Decision saved, but ${selectedCompleteness.label.toLowerCase()} before final handoff.`}</div>
                    </div>

                    <div style={{ fontSize: 10, color: "#71717A", letterSpacing: "0.1em", marginBottom: 10, fontWeight: 600 }}>ML ANALYSIS</div>
                    <div style={{ fontSize: 13, color: "#D4D4D8", lineHeight: 1.6 }}>{selected.notes}</div>
                    <div style={{ marginTop: 12, display: "flex", flexWrap: "wrap", gap: 16, fontSize: 11, color: "#A1A1AA" }}>
                      <span>Confidence: <strong style={{ color: "#F5F5F5" }}>{Math.round(selected.confidence * 100)}%</strong></span>
                      <span>Area: <strong style={{ color: "#F5F5F5" }}>{selected.area_sq_m.toLocaleString()}m²</strong></span>
                      <span>Elevation: <strong style={{ color: "#F5F5F5" }}>{selected.elevation_m}m</strong></span>
                      <span>Imagery: <strong style={{ color: "#F5F5F5" }}>{selected.imagery_date}</strong></span>
                    </div>
                    <div style={{ marginTop: 12, fontSize: 11, color: "#71717A", fontFamily: "monospace" }}>BBox pixels: {selected.bbox_pixels?.length ? selected.bbox_pixels.join(", ") : "—"}</div>
                  </div>

                  <div style={{ ...PANEL, padding: 12, display: "flex", flexDirection: "column" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                      <div style={{ fontSize: 10, color: "#71717A", letterSpacing: "0.1em", fontWeight: 600 }}>CHIP PREVIEW</div>
                      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                        <button onClick={() => setShowAnnotated(true)} style={{ padding: "4px 8px", borderRadius: 5, border: "1px solid rgba(255,255,255,0.08)", background: showAnnotated ? "rgba(232,168,56,0.15)" : "rgba(255,255,255,0.04)", color: showAnnotated ? "#E8A838" : "#A1A1AA", fontSize: 10, cursor: "pointer" }}>annotated</button>
                        <button onClick={() => setShowAnnotated(false)} style={{ padding: "4px 8px", borderRadius: 5, border: "1px solid rgba(255,255,255,0.08)", background: !showAnnotated ? "rgba(232,168,56,0.15)" : "rgba(255,255,255,0.04)", color: !showAnnotated ? "#E8A838" : "#A1A1AA", fontSize: 10, cursor: "pointer" }}>raw</button>
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
                      <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10, color: "#A1A1AA" }}><input type="checkbox" checked={showBBox} onChange={(e) => setShowBBox(e.target.checked)} /> bbox</label>
                      <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10, color: "#A1A1AA" }}><input type="checkbox" checked={showCenter} onChange={(e) => setShowCenter(e.target.checked)} /> center</label>
                    </div>
                    {currentPreview ? (
                      <div style={{ position: "relative", width: "100%", aspectRatio: "1 / 1", borderRadius: 8, overflow: "hidden", border: "1px solid rgba(255,255,255,0.08)", background: "#111827" }}>
                        <img src={currentPreview} alt={selected.label} style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} onError={(e) => { e.currentTarget.style.display = "none"; }} />
                        <BBoxOverlay bbox={selected.bbox_pixels} color={(CATEGORY_CONFIG[selected.category] || CATEGORY_CONFIG.unknown).color} label={showAnnotated ? "bbox" : "candidate"} visible={showBBox} />
                        {showCenter && selected.bbox_pixels?.length === 4 ? <div style={{ position: "absolute", left: `${((selected.bbox_pixels[0] + selected.bbox_pixels[2]) / 2 / 512) * 100}%`, top: `${((selected.bbox_pixels[1] + selected.bbox_pixels[3]) / 2 / 512) * 100}%`, width: 16, height: 16, transform: "translate(-50%, -50%)", borderRadius: "50%", border: "2px solid white", boxShadow: "0 0 0 2px rgba(0,0,0,0.5)", pointerEvents: "none" }} /> : null}
                        <ChipOverlayLegend selected={selected} showBBox={showBBox} showCenter={showCenter} />
                      </div>
                    ) : (
                      <div style={{ flex: 1, minHeight: 260, display: "flex", alignItems: "center", justifyContent: "center", background: "rgba(255,255,255,0.03)", borderRadius: 8, color: "#52525B", textAlign: "center", padding: 16 }}>No chip image found yet.<br />Serve dashboard_data.json beside visualizations/ and chips/images/ for analyst preview.</div>
                    )}
                    <div style={{ marginTop: 10, display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                      {selected.annotated_chip_url && <a href={selected.annotated_chip_url} target="_blank" rel="noreferrer" style={{ color: "#E8A838", fontSize: 12 }}>Open annotated chip</a>}
                      {selected.raw_chip_url && <a href={selected.raw_chip_url} target="_blank" rel="noreferrer" style={{ color: "#A1A1AA", fontSize: 12 }}>Open raw chip</a>}
                      {!selected.annotated_chip_url && !selected.raw_chip_url ? <span style={{ color: "#52525B", fontSize: 11 }}>No analyst imagery linked</span> : null}
                    </div>
                  </div>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 18 }}>
                  <div style={{ ...PANEL, padding: 18 }}>
                    <div style={{ fontSize: 10, color: "#71717A", letterSpacing: "0.1em", marginBottom: 10, fontWeight: 600 }}>REVIEW DECISION</div>
                    <select value={selected.reviewer_decision_reason || ""} onChange={(e) => updateDetection(selected.id, { reviewer_decision_reason: e.target.value })} style={{ width: "100%", background: "rgba(255,255,255,0.04)", color: "#E4E4E7", border: `1px solid ${selectedCompleteness.missingReason && selected.status !== "pending" ? "rgba(250,204,21,0.35)" : "rgba(255,255,255,0.08)"}`, borderRadius: 6, padding: "8px 10px", fontSize: 12 }}>
                      <option value="">Select reason...</option>
                      {[...(DECISION_REASON_OPTIONS[selected.status] || []), "custom"].map((reason) => <option key={reason} value={reason}>{reason}</option>)}
                    </select>
                    <div style={{ marginTop: 10, display: "flex", gap: 8, flexWrap: "wrap" }}>
                      {(DECISION_REASON_OPTIONS[selected.status] || []).map((reason) => (
                        <button key={reason} onClick={() => updateDetection(selected.id, { reviewer_decision_reason: reason })} style={{ padding: "5px 8px", borderRadius: 999, border: "1px solid rgba(255,255,255,0.08)", background: selected.reviewer_decision_reason === reason ? "rgba(232,168,56,0.15)" : "rgba(255,255,255,0.04)", color: selected.reviewer_decision_reason === reason ? "#E8A838" : "#A1A1AA", fontSize: 10, cursor: "pointer" }}>{reason}</button>
                      ))}
                    </div>
                    <div style={{ marginTop: 12, fontSize: 11, color: "#71717A" }}>Reviewed at: {formatReviewTime(selected.reviewed_at)}</div>
                    <div style={{ marginTop: 6, fontSize: 11, color: "#71717A" }}>Queue position: {currentIndex >= 0 ? `${currentIndex + 1}/${filtered.length}` : "—"}</div>
                    <div style={{ marginTop: 6, fontSize: 11, color: selectedCompleteness.needsAttention ? "#FACC15" : "#71717A" }}>Decision quality: {selectedCompleteness.label}</div>
                  </div>

                  <div style={{ ...PANEL, padding: 18 }}>
                    <div style={{ fontSize: 10, color: "#71717A", letterSpacing: "0.1em", marginBottom: 10, fontWeight: 600 }}>REVIEWER NOTES</div>
                    <textarea value={selected.review_notes || ""} onChange={(e) => updateDetection(selected.id, { review_notes: e.target.value })} placeholder="Add ground-truth notes, known-site comparison, survey recommendation, or reasons for dismissal..." style={{ width: "100%", minHeight: 110, background: "rgba(0,0,0,0.3)", border: `1px solid ${selectedCompleteness.missingNotes && selected.status !== "pending" ? "rgba(250,204,21,0.35)" : "rgba(255,255,255,0.06)"}`, borderRadius: 6, color: "#D4D4D8", padding: 12, fontSize: 12, lineHeight: 1.5, resize: "vertical", fontFamily: "inherit", boxSizing: "border-box" }} />
                    <div style={{ marginTop: 8, fontSize: 11, color: "#71717A" }}>{selected.review_notes?.trim() ? `${selected.review_notes.trim().length} chars captured` : "Notes recommended before handoff"}</div>
                  </div>
                </div>

                <div style={{ display: "flex", gap: 10 }}>
                  <button onClick={() => updateStatus(selected.id, "confirmed")} style={{ flex: 1, padding: "12px 0", background: selected.status === "confirmed" ? "#166534" : "rgba(74,222,128,0.08)", color: "#4ADE80", border: "1px solid rgba(74,222,128,0.2)", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>✓ CONFIRM SITE</button>
                  <button onClick={() => updateStatus(selected.id, "flagged")} style={{ flex: 1, padding: "12px 0", background: selected.status === "flagged" ? "#4C1D95" : "rgba(167,139,250,0.08)", color: "#A78BFA", border: "1px solid rgba(167,139,250,0.2)", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>⚑ FLAG FOR SURVEY</button>
                  <button onClick={() => updateStatus(selected.id, "dismissed")} style={{ flex: 1, padding: "12px 0", background: selected.status === "dismissed" ? "#7F1D1D" : "rgba(248,113,113,0.08)", color: "#F87171", border: "1px solid rgba(248,113,113,0.2)", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>✕ FALSE POSITIVE</button>
                  {selected.status !== "pending" && <button onClick={() => updateStatus(selected.id, "pending")} style={{ padding: "12px 16px", background: "rgba(255,255,255,0.04)", color: "#71717A", border: "1px solid rgba(255,255,255,0.08)", borderRadius: 8, fontSize: 12, cursor: "pointer" }}>↺</button>}
                </div>
              </div>
            </>
          ) : (
            <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", color: "#3F3F46" }}>
              <div style={{ fontSize: 48, marginBottom: 16, opacity: 0.5 }}>🏔</div>
              <div style={{ fontSize: 14, fontWeight: 500 }}>Select a detection to review</div>
              <div style={{ fontSize: 12, marginTop: 6, maxWidth: 300, textAlign: "center" }}>{stats.pending} sites awaiting human verification across the UAE Hajar range</div>
            </div>
          )}
        </div>
      </div>

      {showExport && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.7)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100 }} onClick={() => setShowExport(false)}>
          <div onClick={(e) => e.stopPropagation()} style={{ background: "#1A1F2E", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, padding: 24, width: 820, maxHeight: "80vh", overflow: "auto" }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: "#F5F5F5", marginBottom: 4 }}>Export Reviewed Analyst Outputs</div>
            <div style={{ fontSize: 12, color: "#71717A", marginBottom: 16 }}>Full reviewed manifest + GIS exports + CSV handoff for confirmed and flagged detections.</div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 16 }}>
              <button onClick={() => downloadText("reviewed_detections.json", reviewedManifest)} style={{ padding: "8px 14px", background: "#E8A838", color: "#0A0E17", border: "none", borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: "pointer" }}>Download reviewed JSON</button>
              <button onClick={() => downloadText("confirmed_sites.geojson", confirmedGeoJSON, "application/geo+json")} style={{ padding: "8px 14px", background: "rgba(74,222,128,0.14)", color: "#4ADE80", border: "1px solid rgba(74,222,128,0.2)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>Download confirmed GeoJSON</button>
              <button onClick={() => downloadText("survey_queue.geojson", flaggedGeoJSON, "application/geo+json")} style={{ padding: "8px 14px", background: "rgba(167,139,250,0.14)", color: "#A78BFA", border: "1px solid rgba(167,139,250,0.2)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>Download survey queue</button>
              <button onClick={() => downloadText("reviewed_detections.csv", csvExport, "text/csv") } style={{ padding: "8px 14px", background: "rgba(96,165,250,0.14)", color: "#60A5FA", border: "1px solid rgba(96,165,250,0.2)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>Download CSV</button>
              <button onClick={resetLocalReviews} style={{ padding: "8px 14px", background: "rgba(248,113,113,0.14)", color: "#F87171", border: "1px solid rgba(248,113,113,0.2)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>Clear local review state</button>
            </div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
              <span style={{ fontSize: 11, color: "#A1A1AA" }}>Reviewed: {stats.reviewed}/{stats.total}</span>
              <span style={{ fontSize: 11, color: stats.needsAttention ? "#FACC15" : "#71717A" }}>Incomplete rationale: {stats.needsAttention}</span>
              <span style={{ fontSize: 11, color: "#71717A" }}>Imagery linked: {stats.withImagery}</span>
            </div>
            <pre style={{ background: "rgba(0,0,0,0.4)", padding: 16, borderRadius: 8, fontSize: 11, color: "#A1A1AA", overflow: "auto", maxHeight: 400, fontFamily: "monospace", lineHeight: 1.5, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{reviewedManifest}</pre>
          </div>
        </div>
      )}

      {showImport && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.7)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 101 }} onClick={() => setShowImport(false)}>
          <div onClick={(e) => e.stopPropagation()} style={{ background: "#1A1F2E", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 12, padding: 24, width: 520 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: "#F5F5F5", marginBottom: 8 }}>Import reviewed state</div>
            <div style={{ fontSize: 12, color: "#71717A", marginBottom: 16 }}>Load a previously exported reviewed JSON file and merge statuses/notes back into the current detection list.</div>
            <input ref={fileInputRef} type="file" accept="application/json,.json" onChange={handleImportFile} style={{ width: "100%", marginBottom: 16, color: "#A1A1AA" }} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 10 }}>
              <button onClick={() => setShowImport(false)} style={{ padding: "8px 16px", background: "rgba(255,255,255,0.06)", color: "#A1A1AA", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 6, fontSize: 12, cursor: "pointer" }}>Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}


const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(<HajarSurveyorDashboard />);
