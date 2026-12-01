import { useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, TileLayer, Marker, Popup, Circle, Polygon, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const STORAGE_KEY = "hajar-surveyor.review-state.v2";

// Fix for default Leaflet icons
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
});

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
    bbox_lnglat: [
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1]
    ]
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
    bbox_lnglat: [
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1]
    ]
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
    status: "confirmed",
    review_notes: "Confirmed as falaj system based on alignment with known water sources.",
    reviewed_at: "2026-03-15T10:30:00Z",
    reviewer_decision_reason: "matches_known_pattern",
    bbox_lnglat: [
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3]
    ]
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
    status: "flagged",
    review_notes: "Need field verification to distinguish from natural rock formations.",
    reviewed_at: "2026-03-16T14:20:00Z",
    reviewer_decision_reason: "requires_field_check",
    bbox_lnglat: [
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3],
      [56.2, 25.3]
    ]
  },
  {
    id: "DET-0005",
    chip_id: "chip_000005",
    lat: 25.2,
    lng: 56.2,
    confidence: 0.88,
    category: "watchtower",
    label: "Defensive Structure / Watchtower",
    region: "RAK Highlands",
    elevation_m: 920,
    area_sq_m: 2500,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [140, 160, 220, 240],
    cluster_id: 5,
    notes: "Square stone structure on prominent ridge with clear lines of sight. Likely defensive/watchtower.",
    status: "pending",
    review_notes: "",
    reviewed_at: null,
    reviewer_decision_reason: "",
    bbox_lnglat: [
      [56.2, 25.2],
      [56.2, 25.2],
      [56.2, 25.2],
      [56.2, 25.2],
      [56.2, 25.2]
    ]
  },
  {
    id: "DET-0006",
    chip_id: "chip_000006",
    lat: 25.1,
    lng: 56.1,
    confidence: 0.71,
    category: "rock_art_site",
    label: "Potential Rock Art Area",
    region: "Wadi Helo",
    elevation_m: 580,
    area_sq_m: 1800,
    imagery_date: "2025-11-14",
    thumbnail: null,
    annotated_chip_url: null,
    raw_chip_url: null,
    bbox_pixels: [90, 110, 190, 210],
    cluster_id: 6,
    notes: "Smooth rock faces in sheltered location. Previous surveys reported petroglyphs in this area.",
    status: "dismissed",
    review_notes: "No clear petroglyph patterns visible in current imagery. May be natural weathering.",
    reviewed_at: "2026-03-14T09:15:00Z",
    reviewer_decision_reason: "natural_feature",
    bbox_lnglat: [
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1],
      [56.1, 25.1]
    ]
  }
];

const CATEGORY_CONFIG = {
  stone_settlement: { label: "Stone Settlement", color: "#E8A838", icon: "🏘️" },
  terraced_field: { label: "Terraced Field", color: "#6BBF59", icon: "🌾" },
  falaj_channel: { label: "Falaj Channel", color: "#4A9BD9", icon: "💧" },
  burial_cairn: { label: "Burial Cairn", color: "#B07AA1", icon: "⚰️" },
  watchtower: { label: "Watchtower", color: "#FF6B6B", icon: "🏰" },
  rock_art_site: { label: "Rock Art Site", color: "#FFD93D", icon: "🎨" },
  unknown: { label: "Unknown", color: "#A1A1AA", icon: "❓" },
};

const STATUS_CONFIG = {
  pending: { label: "PENDING", color: "#FFB547", bg: "rgba(255,181,71,0.1)" },
  confirmed: { label: "CONFIRMED", color: "#4ADE80", bg: "rgba(74,222,128,0.1)" },
  dismissed: { label: "DISMISSED", color: "#F87171", bg: "rgba(248,113,113,0.1)" },
  flagged: { label: "FLAGGED", color: "#A78BFA", bg: "rgba(167,139,250,0.1)" },
};

const DECISION_REASON_OPTIONS = {
  confirmed: ["matches_known_pattern", "clear_archaeological_feature", "field_verified", "expert_opinion"],
  dismissed: ["natural_feature", "modern_construction", "image_artifact", "insufficient_evidence"],
  flagged: ["requires_field_check", "needs_expert_review", "ambiguous_feature", "potential_significance"],
};

const PANEL = {
  list: "list",
  map: "map",
  imagery: "imagery",
};

function normalizeDetection(d) {
  return {
    ...d,
    status: d.status || "pending",
    review_notes: d.review_notes || "",
    reviewed_at: d.reviewed_at || null,
    reviewer_decision_reason: d.reviewer_decision_reason || "",
    bbox_lnglat: d.bbox_lnglat || null,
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

function getDecisionCompleteness(detection) {
  if (detection.status === "pending") {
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
    label: complete ? "Review complete" : missingReason ? "Missing reason" : "Missing notes",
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

function MapView({ detections, selectedId, onSelect }) {
  const map = useMap();
  const markersRef = useRef({});

  // Center on UAE Al Hajar region
  useEffect(() => {
    if (detections.length > 0) {
      const bounds = L.latLngBounds(detections.map(d => [d.lat, d.lng]));
      map.fitBounds(bounds, { padding: [50, 50] });
    } else {
      map.setView([25.3, 56.2], 10);
    }
  }, [detections, map]);

  // Update selected marker
  useEffect(() => {
    Object.values(markersRef.current).forEach(marker => {
      if (marker) {
        const detection = marker.options.detection;
        const isSelected = detection.id === selectedId;
        const cat = CATEGORY_CONFIG[detection.category] || CATEGORY_CONFIG.unknown;
        const status = getStatusDot(detection.status);
        
        marker.setIcon(L.divIcon({
          html: `
            <div style="
              width: ${isSelected ? '32px' : '24px'};
              height: ${isSelected ? '32px' : '24px'};
              background: ${cat.color};
              border: 2px solid ${status.color};
              border-radius: 50%;
              display: flex;
              align-items: center;
              justify-content: center;
              color: white;
              font-size: ${isSelected ? '14px' : '12px'};
              font-weight: bold;
              box-shadow: 0 2px 8px rgba(0,0,0,0.3);
              transform: translate(-50%, -50%);
            ">
              ${cat.icon}
            </div>
          `,
          className: '',
          iconSize: [isSelected ? 32 : 24, isSelected ? 32 : 24],
          iconAnchor: [isSelected ? 16 : 12, isSelected ? 16 : 12],
        }));
      }
    });
  }, [selectedId]);

  return (
    <>
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
      />
      
      {/* Satellite layer (optional) */}
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        attribution="Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community"
        opacity={0.7}
      />

      {detections.map((d) => {
        const cat = CATEGORY_CONFIG[d.category] || CATEGORY_CONFIG.unknown;
        const status = getStatusDot(d.status);
        
        return (
          <Marker
            key={d.id}
            position={[d.lat, d.lng]}
            eventHandlers={{
              click: () => onSelect(d.id),
            }}
            ref={(ref) => {
              if (ref) markersRef.current[d.id] = ref;
            }}
            detection={d}
          >
            <Popup>
              <div style={{ minWidth: 200 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                  <span style={{ fontSize: 20 }}>{cat.icon}</span>
                  <div>
                    <div style={{ fontWeight: 'bold', color: '#1f2937' }}>{d.label}</div>
                    <div style={{ fontSize: 12, color: '#6b7280' }}>{d.region}</div>
                  </div>
                </div>
                <div style={{ fontSize: 12, marginBottom: 8 }}>
                  <div>Confidence: <strong>{Math.round(d.confidence * 100)}%</strong></div>
                  <div>Elevation: {d.elevation_m}m</div>
                  <div>Area: {d.area_sq_m.toLocaleString()}m²</div>
                  <div>Status: <span style={{ color: status.color }}>{status.label}</span></div>
                </div>
                <div style={{ fontSize: 11, color: '#4b5563', fontStyle: 'italic' }}>
                  {d.notes || 'No notes available.'}
                </div>
              </div>
            </Popup>
          </Marker>
        );
      })}

      {/* Draw bounding boxes for selected detection */}
      {selectedId && (() => {
        const selected = detections.find(d => d.id === selectedId);
        if (selected?.bbox_lnglat) {
          return (
            <Polygon
              positions={selected.bbox_lnglat}
              pathOptions={{
                color: '#E8A838',
                weight: 2,
                opacity: 0.8,
                fillColor: '#E8A838',
                fillOpacity: 0.1,
              }}
            />
          );
        }
        return null;
      })()}
    </>
  );
}

function DetectionListItem({ detection, isSelected, onClick }) {
  const cat = CATEGORY_CONFIG[detection.category] || CATEGORY_CONFIG.unknown;
  const status = getStatusDot(detection.status);
  const completeness = getDecisionCompleteness(detection);
  const pct = Math.round(d