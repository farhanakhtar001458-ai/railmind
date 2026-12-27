"use client";

import React, { useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  Compass,
  Gauge,
  Layers,
  MapPin,
  Minus,
  Plus,
  RotateCcw,
  TrainFront,
  Users,
  X,
} from "lucide-react";
import {
  Badge,
  TrainCategoryTag,
  TrainStatusBadge,
  trainCategoryHex,
} from "@/components/StatusBadge";
import { formatMinutesAsClock, formatNum, msToKmh } from "@/lib/format";
import type {
  BlockSection,
  SimulationDetail,
  Station,
  TrackCircuit,
  TrackSection,
  TrainState,
} from "@/types/railmind";

const SVG_W = 1120;
const SVG_H = 440;
const PAD_X = 76;
const PAD_Y = 66;

type Selection =
  | { kind: "station"; id: string }
  | { kind: "train"; id: string }
  | null;

interface Point2D {
  x: number;
  y: number;
}

function projectStations(stations: Station[]): {
  coords: Map<string, Point2D>;
  latLines: Array<{ lat: number; y: number }>;
  lonLines: Array<{ lon: number; x: number }>;
} {
  const coords = new Map<string, Point2D>();
  if (stations.length === 0) return { coords, latLines: [], lonLines: [] };

  let minLat = Infinity;
  let maxLat = -Infinity;
  let minLon = Infinity;
  let maxLon = -Infinity;
  for (const s of stations) {
    if (s.lat < minLat) minLat = s.lat;
    if (s.lat > maxLat) maxLat = s.lat;
    if (s.lon < minLon) minLon = s.lon;
    if (s.lon > maxLon) maxLon = s.lon;
  }

  const midLatRad = (((minLat + maxLat) / 2) * Math.PI) / 180;
  const cosLat = Math.max(0.2, Math.cos(midLatRad));

  const spanX = Math.max(0.1, (maxLon - minLon) * cosLat);
  const spanY = Math.max(0.1, maxLat - minLat);

  const usableW = SVG_W - PAD_X * 2;
  const usableH = SVG_H - PAD_Y * 2;
  const scale = Math.min(usableW / spanX, usableH / spanY);

  const projW = spanX * scale;
  const projH = spanY * scale;
  const offX = PAD_X + (usableW - projW) / 2;
  const offY = PAD_Y + (usableH - projH) / 2;

  const toXY = (lat: number, lon: number): Point2D => ({
    x: Number((offX + (lon - minLon) * cosLat * scale).toFixed(1)),
    y: Number((offY + (maxLat - lat) * scale).toFixed(1)),
  });

  // Sort by chainage to gently spread ultra-tight station pairs for readability while preserving geo layout
  const byChainage = [...stations].sort((a, b) => a.chainage_km - b.chainage_km);
  for (const s of byChainage) {
    coords.set(s.id, toXY(s.lat, s.lon));
  }

  // Gentle minimum visual spacing (26px) only if stations visually collide (e.g., BPL/RKMP or MML/JBP)
  const sortedIds = byChainage.map((s) => s.id);
  for (let pass = 0; pass < 3; pass++) {
    for (let i = 1; i < sortedIds.length; i++) {
      const p0 = coords.get(sortedIds[i - 1])!;
      const p1 = coords.get(sortedIds[i])!;
      const dx = p1.x - p0.x;
      const dy = p1.y - p0.y;
      const dist = Math.hypot(dx, dy);
      if (dist < 24 && dist > 0.01) {
        const push = (24 - dist) * 0.5;
        const ux = dx / dist;
        const uy = dy / dist;
        coords.set(sortedIds[i - 1], {
          x: Number((p0.x - ux * push).toFixed(1)),
          y: Number((p0.y - uy * push).toFixed(1)),
        });
        coords.set(sortedIds[i], {
          x: Number((p1.x + ux * push).toFixed(1)),
          y: Number((p1.y + uy * push).toFixed(1)),
        });
      }
    }
  }

  const latLines: Array<{ lat: number; y: number }> = [];
  for (let lat = Math.floor(minLat * 4) / 4; lat <= maxLat + 0.05; lat += 0.25) {
    const pt = toXY(lat, minLon);
    if (pt.y >= 16 && pt.y <= SVG_H - 16) {
      latLines.push({ lat: Number(lat.toFixed(2)), y: pt.y });
    }
  }

  const lonLines: Array<{ lon: number; x: number }> = [];
  for (let lon = Math.floor(minLon * 2) / 2; lon <= maxLon + 0.1; lon += 0.5) {
    const pt = toXY(minLat, lon);
    if (pt.x >= 20 && pt.x <= SVG_W - 20) {
      lonLines.push({ lon: Number(lon.toFixed(2)), x: pt.x });
    }
  }

  return { coords, latLines, lonLines };
}

function sectionGeometry(
  p1: Point2D,
  p2: Point2D,
  section: TrackSection
): { d: string; mid: Point2D; ux: number; uy: number; nx: number; ny: number } {
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const len = Math.max(1, Math.hypot(dx, dy));
  const ux = dx / len;
  const uy = dy / len;
  const nx = -uy;
  const ny = ux;

  let offset = 0;
  if (section.line_type === "RELIEF" || section.line_type === "LOOP") {
    const curveOffset = section.line_type === "RELIEF" ? -26 : 22;
    const mx = (p1.x + p2.x) / 2 + nx * curveOffset;
    const my = (p1.y + p2.y) / 2 + ny * curveOffset;
    return {
      d: `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`,
      mid: { x: mx, y: my },
      ux,
      uy,
      nx,
      ny,
    };
  }

  if (section.direction === "UP") offset = -4.5;
  else if (section.direction === "DN") offset = 4.5;

  const x1 = p1.x + nx * offset;
  const y1 = p1.y + ny * offset;
  const x2 = p2.x + nx * offset;
  const y2 = p2.y + ny * offset;
  return {
    d: `M ${x1.toFixed(1)} ${y1.toFixed(1)} L ${x2.toFixed(1)} ${y2.toFixed(1)}`,
    mid: { x: (x1 + x2) / 2, y: (y1 + y2) / 2 },
    ux,
    uy,
    nx,
    ny,
  };
}

function pointAlongSection(
  p1: Point2D,
  p2: Point2D,
  section: TrackSection,
  t: number
): { x: number; y: number; angleDeg: number } {
  const clamped = Math.max(0, Math.min(1, t));
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const len = Math.max(1, Math.hypot(dx, dy));
  const nx = -dy / len;
  const ny = dx / len;
  const angleDeg = (Math.atan2(dy, dx) * 180) / Math.PI;

  if (section.line_type === "RELIEF" || section.line_type === "LOOP") {
    const curveOffset = section.line_type === "RELIEF" ? -26 : 22;
    const cx = (p1.x + p2.x) / 2 + nx * curveOffset;
    const cy = (p1.y + p2.y) / 2 + ny * curveOffset;
    const inv = 1 - clamped;
    return {
      x: inv * inv * p1.x + 2 * inv * clamped * cx + clamped * clamped * p2.x,
      y: inv * inv * p1.y + 2 * inv * clamped * cy + clamped * clamped * p2.y,
      angleDeg,
    };
  }

  const offset = section.direction === "UP" ? -4.5 : section.direction === "DN" ? 4.5 : 0;
  return {
    x: p1.x + nx * offset + dx * clamped,
    y: p1.y + ny * offset + dy * clamped,
    angleDeg,
  };
}

// Alternate label placement cleanly so adjacent stations never overlap
function stationLabelOffset(station: Station, index: number): { dy: number; dx: number; anchor: "middle" | "start" | "end" } {
  if (station.code === "BPL") return { dx: -8, dy: -16, anchor: "end" };
  if (station.code === "RKMP") return { dx: 12, dy: 4, anchor: "start" };
  if (station.code === "MSO") return { dx: -12, dy: 4, anchor: "end" };
  if (station.code === "MDDP") return { dx: 12, dy: 4, anchor: "start" };
  if (station.code === "ODG") return { dx: -12, dy: 4, anchor: "end" };
  if (station.code === "BKA") return { dx: -12, dy: -10, anchor: "end" };
  if (station.code === "MDG") return { dx: 14, dy: -2, anchor: "start" };
  if (station.code === "BNI") return { dx: -12, dy: 14, anchor: "end" };
  if (station.code === "NDPM") return { dx: 12, dy: 14, anchor: "start" };
  if (station.code === "PRKD") return { dx: -12, dy: -12, anchor: "end" };
  if (station.code === "ET") return { dx: 0, dy: 24, anchor: "middle" };
  if (station.code === "MML") return { dx: -8, dy: 22, anchor: "end" };
  if (station.code === "JBP") return { dx: 8, dy: -15, anchor: "start" };
  return index % 2 === 0
    ? { dx: 0, dy: -16, anchor: "middle" }
    : { dx: 0, dy: 22, anchor: "middle" };
}

export function CorridorMap({
  simulation,
  compact = false,
}: {
  simulation: SimulationDetail;
  compact?: boolean;
}) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Point2D>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragOrigin = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [showGrid, setShowGrid] = useState(true);
  const [showRelief, setShowRelief] = useState(true);
  const [showLabels, setShowLabels] = useState(true);
  const [showGhat, setShowGhat] = useState(true);
  const [showOccupancy, setShowOccupancy] = useState(true);

  const stationById = useMemo(() => {
    const m = new Map<string, Station>();
    for (const s of simulation.stations) m.set(s.id, s);
    return m;
  }, [simulation.stations]);

  const sortedStations = useMemo(
    () => [...simulation.stations].sort((a, b) => a.chainage_km - b.chainage_km),
    [simulation.stations]
  );

  const { coords, latLines, lonLines } = useMemo(
    () => projectStations(sortedStations),
    [sortedStations]
  );

  const blocksBySection = useMemo(() => {
    const m = new Map<string, BlockSection[]>();
    for (const b of simulation.block_sections) {
      const list = m.get(b.track_section_id) ?? [];
      list.push(b);
      m.set(b.track_section_id, list);
    }
    return m;
  }, [simulation.block_sections]);

  const circuitByBlock = useMemo(() => {
    const m = new Map<string, TrackCircuit>();
    for (const tc of simulation.track_circuits) m.set(tc.block_section_id, tc);
    return m;
  }, [simulation.track_circuits]);

  const sectionById = useMemo(() => {
    const m = new Map<string, TrackSection>();
    for (const sec of simulation.track_sections) m.set(sec.id, sec);
    return m;
  }, [simulation.track_sections]);

  const ghatBounds = useMemo(() => {
    const ghatSecs = simulation.track_sections.filter((s) => s.is_ghat);
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const sec of ghatSecs) {
      const p1 = coords.get(sec.start_station_id);
      const p2 = coords.get(sec.end_station_id);
      if (!p1 || !p2) continue;
      minX = Math.min(minX, p1.x, p2.x);
      maxX = Math.max(maxX, p1.x, p2.x);
      minY = Math.min(minY, p1.y, p2.y);
      maxY = Math.max(maxY, p1.y, p2.y);
    }
    if (!Number.isFinite(minX)) return null;
    return { x: minX - 28, y: minY - 24, w: maxX - minX + 56, h: maxY - minY + 48 };
  }, [simulation.track_sections, coords]);

  const trainPositions = useMemo(() => {
    const list: Array<{ train: TrainState; pos: { x: number; y: number; angleDeg: number } }> = [];
    for (const tr of simulation.trains) {
      if (tr.status === "COMPLETED" || tr.status === "CANCELLED") continue;
      if (tr.current_section_id) {
        const sec = sectionById.get(tr.current_section_id);
        if (sec) {
          const p1 = coords.get(sec.start_station_id);
          const p2 = coords.get(sec.end_station_id);
          if (p1 && p2) {
            const ratio = sec.length_km > 0 ? tr.position_km / sec.length_km : 0;
            list.push({ train: tr, pos: pointAlongSection(p1, p2, sec, ratio) });
            continue;
          }
        }
      }
      // Fallback: place at origin/next stop station if scheduled/dwelling without current section
      const stopStn =
        tr.stops[tr.next_stop_index]?.station_id ?? tr.origin_station_id;
      const p = coords.get(stopStn);
      if (p) {
        list.push({
          train: tr,
          pos: { x: p.x, y: p.y + (tr.direction === "UP" ? -10 : 10), angleDeg: 0 },
        });
      }
    }
    return list;
  }, [simulation.trains, sectionById, coords]);

  const selectedStation =
    selection?.kind === "station" ? stationById.get(selection.id) ?? null : null;
  const selectedTrain =
    selection?.kind === "train"
      ? simulation.trains.find((t) => t.id === selection.id) ?? null
      : null;

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    if ((e.target as Element).closest("[data-map-interactive='true']")) return;
    setDragging(true);
    dragOrigin.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!dragging || !dragOrigin.current) return;
    const dx = e.clientX - dragOrigin.current.x;
    const dy = e.clientY - dragOrigin.current.y;
    setPan({ x: dragOrigin.current.px + dx, y: dragOrigin.current.py + dy });
  };

  const handlePointerUp = () => {
    setDragging(false);
    dragOrigin.current = null;
  };

  const visibleSections = useMemo(
    () =>
      simulation.track_sections.filter((sec) =>
        showRelief ? true : sec.line_type === "MAIN"
      ),
    [simulation.track_sections, showRelief]
  );

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  return (
    <div className={`grid gap-3 ${!compact && selection ? "xl:grid-cols-[1fr_320px]" : "grid-cols-1"}`}>
      <div className="flex flex-col overflow-hidden rounded-md border border-[#252c38] bg-[#0f141c]">
        {/* Map toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#252c38] bg-[#141922] px-3 py-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-semibold text-[#cbd5e1]">
              <Compass className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
              BIJ Corridor · 344 km Geo-Projected
            </span>
            {!compact ? (
              <div className="flex flex-wrap items-center gap-1">
                {[
                  { label: "Grid", on: showGrid, set: setShowGrid },
                  { label: "Relief", on: showRelief, set: setShowRelief },
                  { label: "Ghat", on: showGhat, set: setShowGhat },
                  { label: "Blocks", on: showOccupancy, set: setShowOccupancy },
                  { label: "Labels", on: showLabels, set: setShowLabels },
                ].map((tog) => (
                  <button
                    key={tog.label}
                    type="button"
                    aria-pressed={tog.on}
                    onClick={() => tog.set((v) => !v)}
                    className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                      tog.on
                        ? "border-[#245478] bg-[#102536] text-[#7dd3fc]"
                        : "border-[#2e3848] bg-[#141922] text-[#9aa7b8]"
                    }`}
                  >
                    {tog.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.25).toFixed(2))))}
              aria-label="Zoom out corridor map"
              className="rounded border border-[#303a4b] bg-[#1b222e] p-1 text-[#cbd5e1] hover:bg-[#252f3f]"
            >
              <Minus className="h-3.5 w-3.5" aria-hidden={true} />
            </button>
            <span className="min-w-[44px] text-center font-mono text-[11px] tabular-nums text-[#9aa7b8]">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
              aria-label="Zoom in corridor map"
              className="rounded border border-[#303a4b] bg-[#1b222e] p-1 text-[#cbd5e1] hover:bg-[#252f3f]"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden={true} />
            </button>
            <button
              type="button"
              onClick={resetView}
              aria-label="Reset map view"
              className="rounded border border-[#303a4b] bg-[#1b222e] p-1 text-[#cbd5e1] hover:bg-[#252f3f]"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden={true} />
            </button>
            {compact ? (
              <Link
                href="/digital-twin"
                className="ms-1 inline-flex items-center gap-1 rounded border border-[#245478] bg-[#102536] px-2 py-1 text-[11px] font-semibold text-[#7dd3fc] hover:bg-[#17354d]"
              >
                Full Twin
                <ArrowUpRight className="h-3 w-3" aria-hidden={true} />
              </Link>
            ) : null}
          </div>
        </div>

        {/* SVG Viewport */}
        <div className={`relative w-full overflow-hidden ${compact ? "h-[300px] sm:h-[340px]" : "h-[460px] sm:h-[540px]"}`}>
          <svg
            role="img"
            aria-label={`Interactive geo-projected digital twin of Bhopal to Itarsi to Jabalpur corridor showing ${simulation.stations.length} stations, ${simulation.track_sections.length} track sections, and ${trainPositions.length} active trains`}
            viewBox={`0 0 ${SVG_W} ${SVG_H}`}
            className={`h-full w-full select-none ${dragging ? "cursor-grabbing" : "cursor-grab"}`}
            style={{ touchAction: "none" }}
            onPointerDown={handlePointerDown}
            onPointerMove={handlePointerMove}
            onPointerUp={handlePointerUp}
            onPointerCancel={handlePointerUp}
          >
            <title>RailMind BIJ Corridor Digital Twin</title>
            <desc>
              Double-track UP and DN geometry with Barkhera-Midghat-Budni ghat zone shading,
              relief bypass corridors, block occupancy, failed track circuits, and live trains.
            </desc>

            <defs>
              <pattern
                id="rm-ghat-hatch"
                width="10"
                height="10"
                patternTransform="rotate(45 0 0)"
                patternUnits="userSpaceOnUse"
              >
                <line x1="0" y1="0" x2="0" y2="10" stroke="#f59e0b" strokeOpacity="0.18" strokeWidth="2" />
              </pattern>
            </defs>

            <g
              transform={`translate(${pan.x.toFixed(1)}, ${pan.y.toFixed(1)}) translate(${SVG_W / 2}, ${SVG_H / 2}) scale(${zoom}) translate(${-SVG_W / 2}, ${-SVG_H / 2})`}
            >
              {/* Graticule */}
              {showGrid ? (
                <g aria-hidden="true">
                  {latLines.map((ln) => (
                    <g key={`lat-${ln.lat}`}>
                      <line
                        x1="12"
                        y1={ln.y}
                        x2={SVG_W - 12}
                        y2={ln.y}
                        stroke="#1c2432"
                        strokeWidth="1"
                        strokeDasharray="3 5"
                      />
                      <text
                        x="18"
                        y={ln.y - 4}
                        fill="#7d899b"
                        fontSize="9"
                        fontFamily="var(--font-geist-mono), monospace"
                      >
                        {ln.lat.toFixed(2)}°N
                      </text>
                    </g>
                  ))}
                  {lonLines.map((ln) => (
                    <g key={`lon-${ln.lon}`}>
                      <line
                        x1={ln.x}
                        y1="14"
                        x2={ln.x}
                        y2={SVG_H - 14}
                        stroke="#1c2432"
                        strokeWidth="1"
                        strokeDasharray="3 5"
                      />
                      <text
                        x={ln.x + 4}
                        y={SVG_H - 18}
                        fill="#7d899b"
                        fontSize="9"
                        fontFamily="var(--font-geist-mono), monospace"
                      >
                        {ln.lon.toFixed(1)}°E
                      </text>
                    </g>
                  ))}
                </g>
              ) : null}

              {/* Division header labels */}
              <text
                x="110"
                y="28"
                fill="#7d899b"
                fontSize="10"
                fontWeight="600"
                letterSpacing="1.6"
                fontFamily="var(--font-geist-mono), monospace"
              >
                BHOPAL DIVISION (BPL–ET)
              </text>
              <text
                x="630"
                y="28"
                fill="#7d899b"
                fontSize="10"
                fontWeight="600"
                letterSpacing="1.6"
                fontFamily="var(--font-geist-mono), monospace"
              >
                JABALPUR DIVISION (ET–JBP)
              </text>

              {/* Ghat section shading (Barkhera–Midghat–Budni) */}
              {showGhat && ghatBounds ? (
                <g aria-hidden="true">
                  <rect
                    x={ghatBounds.x}
                    y={ghatBounds.y}
                    width={ghatBounds.w}
                    height={ghatBounds.h}
                    rx="10"
                    fill="url(#rm-ghat-hatch)"
                    stroke="#f59e0b"
                    strokeOpacity="0.45"
                    strokeWidth="1"
                    strokeDasharray="5 3"
                  />
                  <text
                    x={ghatBounds.x + ghatBounds.w + 8}
                    y={ghatBounds.y + 14}
                    fill="#fbbf24"
                    fontSize="9.5"
                    fontWeight="600"
                    fontFamily="var(--font-geist-mono), monospace"
                  >
                    GHAT SECTION · BKA–MDG–BNI
                  </text>
                  <text
                    x={ghatBounds.x + ghatBounds.w + 8}
                    y={ghatBounds.y + 26}
                    fill="#9aa7b8"
                    fontSize="8.5"
                    fontFamily="var(--font-geist-mono), monospace"
                  >
                    Steep Vindhya-Narmada grade (1.10%)
                  </text>
                </g>
              ) : null}

              {/* Track sections */}
              <g>
                {visibleSections.map((sec) => {
                  const p1 = coords.get(sec.start_station_id);
                  const p2 = coords.get(sec.end_station_id);
                  if (!p1 || !p2) return null;
                  const geom = sectionGeometry(p1, p2, sec);
                  const blocks = blocksBySection.get(sec.id) ?? [];
                  const hasFailed =
                    !sec.available ||
                    blocks.some(
                      (b) =>
                        !b.available ||
                        circuitByBlock.get(b.id)?.status === "FAILED"
                    );
                  const hasOccupied = blocks.some(
                    (b) =>
                      b.occupied_by_train_id !== null ||
                      circuitByBlock.get(b.id)?.status === "OCCUPIED"
                  );
                  const hasSpeedCap = sec.active_speed_cap_kmh !== null;

                  let stroke =
                    sec.direction === "UP"
                      ? "#38bdf8"
                      : sec.direction === "DN"
                        ? "#64748b"
                        : "#4f647d";
                  let strokeW = sec.line_type === "MAIN" ? 3 : 2;
                  let dash: string | undefined =
                    sec.line_type === "MAIN" ? undefined : "5 4";

                  if (showOccupancy) {
                    if (hasFailed) {
                      stroke = "#ef4444";
                      strokeW = 4;
                      dash = "6 3";
                    } else if (hasOccupied) {
                      stroke = "#f59e0b";
                      strokeW = 3.6;
                    } else if (hasSpeedCap) {
                      stroke = "#fbbf24";
                      dash = "4 3";
                    }
                  }

                  return (
                    <g key={sec.id}>
                      <path
                        d={geom.d}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={strokeW}
                        strokeDasharray={dash}
                        strokeOpacity={sec.line_type === "MAIN" ? 0.92 : 0.72}
                        strokeLinecap="round"
                      >
                        <title>
                          {`${sec.id} (${sec.direction} ${sec.line_type}) · ${sec.length_km} km · Max ${sec.permitted_speed_kmh} km/h${
                            sec.active_speed_cap_kmh ? ` · TSR ${sec.active_speed_cap_kmh} km/h` : ""
                          }${hasFailed ? " · FAILED/UNAVAILABLE" : hasOccupied ? " · OCCUPIED" : " · CLEAR"}`}
                        </title>
                      </path>
                    </g>
                  );
                })}
              </g>

              {/* Stations */}
              <g>
                {sortedStations.map((stn, idx) => {
                  const p = coords.get(stn.id);
                  if (!p) return null;
                  const isSel = selection?.kind === "station" && selection.id === stn.id;
                  const lbl = stationLabelOffset(stn, idx);
                  const r = stn.is_terminal ? 7.5 : stn.is_junction ? 6.2 : 4.2;

                  return (
                    <g
                      key={stn.id}
                      data-map-interactive="true"
                      role="button"
                      tabIndex={0}
                      aria-label={`Station ${stn.name} (${stn.code}), chainage ${stn.chainage_km} km`}
                      onClick={() => setSelection({ kind: "station", id: stn.id })}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelection({ kind: "station", id: stn.id });
                        }
                      }}
                      className="cursor-pointer focus:outline-none"
                    >
                      {(stn.is_junction || stn.is_terminal || isSel) && (
                        <circle
                          cx={p.x}
                          cy={p.y}
                          r={isSel ? r + 5.5 : r + 3.5}
                          fill="none"
                          stroke={isSel ? "#38bdf8" : "#475569"}
                          strokeWidth={isSel ? 2 : 1}
                        />
                      )}
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r={r}
                        fill={
                          isSel
                            ? "#38bdf8"
                            : stn.is_terminal
                              ? "#e6edf3"
                              : stn.is_junction
                                ? "#cbd5e1"
                                : "#141922"
                        }
                        stroke={stn.is_junction || stn.is_terminal ? "#0d1117" : "#9aa7b8"}
                        strokeWidth={1.8}
                      />
                      {showLabels ? (
                        <text
                          x={p.x + lbl.dx}
                          y={p.y + lbl.dy}
                          textAnchor={lbl.anchor}
                          fill={
                            isSel
                              ? "#7dd3fc"
                              : stn.is_terminal || stn.is_junction
                                ? "#e6edf3"
                                : "#9aa7b8"
                          }
                          fontSize={stn.is_terminal || stn.is_junction ? "10.5" : "9"}
                          fontWeight={stn.is_terminal || stn.is_junction ? "700" : "500"}
                          fontFamily="var(--font-geist-mono), monospace"
                        >
                          {stn.code}
                        </text>
                      ) : null}
                    </g>
                  );
                })}
              </g>

              {/* Live Train Markers */}
              <g>
                {trainPositions.map(({ train, pos }) => {
                  const isSel = selection?.kind === "train" && selection.id === train.id;
                  const fill = trainCategoryHex(train.category);
                  const delayed = train.delay_min >= 2;
                  const held = train.status === "HELD";
                  const ringColor = isSel
                    ? "#ffffff"
                    : held
                      ? "#ef4444"
                      : delayed
                        ? "#f59e0b"
                        : "#0d1117";

                  return (
                    <g
                      key={train.id}
                      data-map-interactive="true"
                      role="button"
                      tabIndex={0}
                      aria-label={`Train ${train.service_code} ${train.name}, ${train.status}, speed ${Math.round(msToKmh(train.speed_ms))} km/h, delay ${train.delay_min.toFixed(1)} min`}
                      transform={`translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})`}
                      onClick={() => setSelection({ kind: "train", id: train.id })}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setSelection({ kind: "train", id: train.id });
                        }
                      }}
                      className="cursor-pointer focus:outline-none"
                    >
                      <rect
                        x="-9"
                        y="-7"
                        width="18"
                        height="14"
                        rx="3"
                        fill={fill}
                        stroke={ringColor}
                        strokeWidth={isSel || held || delayed ? 2.2 : 1.5}
                      />
                      <text
                        x="0"
                        y="2.8"
                        textAnchor="middle"
                        fill="#090d12"
                        fontSize="7"
                        fontWeight="800"
                        fontFamily="var(--font-geist-mono), monospace"
                      >
                        {train.category === "PASS" ? "P" : train.category}
                      </text>
                      {!compact ? (
                        <text
                          x="0"
                          y="-11"
                          textAnchor="middle"
                          fill="#e6edf3"
                          fontSize="8"
                          fontWeight="600"
                          fontFamily="var(--font-geist-mono), monospace"
                        >
                          {train.service_code}
                        </text>
                      ) : null}
                    </g>
                  );
                })}
              </g>
            </g>
          </svg>
        </div>

        {/* Accessible legend strip */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-[#252c38] bg-[#141922] px-3 py-2 text-[11px] text-[#9aa7b8]">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 bg-[#38bdf8]" aria-hidden="true" />
            UP Main
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 bg-[#64748b]" aria-hidden="true" />
            DN Main
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-[#4f647d]" aria-hidden="true" />
            Relief/Loop
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 bg-[#f59e0b]" aria-hidden="true" />
            Occupied / TSR
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 border-t-2 border-dashed border-[#ef4444]" aria-hidden="true" />
            Failed / Unavailable
          </span>
          <span className="ms-auto font-mono text-[10px] text-[#7d899b]">
            Click station or train to inspect · Drag to pan
          </span>
        </div>

        {/* Inline compact selection footer for preview mode */}
        {compact && (selectedStation || selectedTrain) ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#252c38] bg-[#1b222e] px-3 py-2 text-xs">
            {selectedStation ? (
              <div className="flex flex-wrap items-center gap-2">
                <MapPin className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                <span className="font-semibold text-[#e6edf3]">
                  {selectedStation.name} ({selectedStation.code})
                </span>
                <span className="font-mono text-[#9aa7b8]">
                  km {selectedStation.chainage_km} · {selectedStation.division} Div
                </span>
              </div>
            ) : selectedTrain ? (
              <div className="flex flex-wrap items-center gap-2">
                <TrainFront className="h-3.5 w-3.5 text-[#38bdf8]" aria-hidden={true} />
                <span className="font-semibold text-[#e6edf3]">
                  {selectedTrain.service_code} {selectedTrain.name}
                </span>
                <TrainStatusBadge status={selectedTrain.status} />
                <span className="font-mono text-[#9aa7b8]">
                  {Math.round(msToKmh(selectedTrain.speed_ms))} km/h · +{formatNum(selectedTrain.delay_min)}m
                </span>
              </div>
            ) : null}
            <button
              type="button"
              onClick={() => setSelection(null)}
              aria-label="Clear map selection"
              className="rounded p-1 text-[#9aa7b8] hover:text-white"
            >
              <X className="h-3.5 w-3.5" aria-hidden={true} />
            </button>
          </div>
        ) : null}
      </div>

      {/* Right-hand Inspector Drawer (Full Digital Twin mode) */}
      {!compact && selection ? (
        <aside
          aria-label="Corridor entity inspector"
          className="flex flex-col rounded-md border border-[#252c38] bg-[#141922]"
        >
          <div className="flex items-center justify-between border-b border-[#252c38] px-3.5 py-2.5">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold text-[#e6edf3]">
              {selection.kind === "station" ? (
                <>
                  <MapPin className="h-4 w-4 text-[#38bdf8]" aria-hidden={true} />
                  Station Inspector
                </>
              ) : (
                <>
                  <TrainFront className="h-4 w-4 text-[#38bdf8]" aria-hidden={true} />
                  Train Inspector
                </>
              )}
            </h2>
            <button
              type="button"
              onClick={() => setSelection(null)}
              aria-label="Close inspector"
              className="rounded p-1 text-[#9aa7b8] hover:bg-[#1b222e] hover:text-white"
            >
              <X className="h-4 w-4" aria-hidden={true} />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-3.5 text-xs">
            {selectedStation ? (
              <div className="space-y-3">
                <div>
                  <div className="font-mono text-[11px] font-bold text-[#7dd3fc]">
                    {selectedStation.code} · {selectedStation.id}
                  </div>
                  <div className="mt-0.5 text-base font-semibold text-[#e6edf3]">
                    {selectedStation.name}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    <Badge icon={Layers} label={`${selectedStation.division} Div`} tone="slate" />
                    {selectedStation.is_junction ? (
                      <Badge icon={Compass} label="JUNCTION" tone="cyan" />
                    ) : null}
                    {selectedStation.is_terminal ? (
                      <Badge icon={MapPin} label="TERMINAL" tone="green" />
                    ) : null}
                  </div>
                </div>

                <dl className="grid grid-cols-2 gap-2 rounded border border-[#252c38] bg-[#11161f] p-2.5 font-mono tabular-nums">
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">CHAINAGE</dt>
                    <dd className="text-[#e6edf3]">{selectedStation.chainage_km} km</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">ELEVATION</dt>
                    <dd className="text-[#e6edf3]">{selectedStation.elevation_m} m</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">LATITUDE</dt>
                    <dd className="text-[#e6edf3]">{selectedStation.lat.toFixed(4)}°N</dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">LONGITUDE</dt>
                    <dd className="text-[#e6edf3]">{selectedStation.lon.toFixed(4)}°E</dd>
                  </div>
                </dl>

                <div className="text-[11px] text-[#9aa7b8]">
                  Coord source:{" "}
                  <span className="font-mono text-[#cbd5e1]">{selectedStation.coord_source}</span>
                </div>

                <div>
                  <h3 className="mb-1.5 text-[11px] font-semibold tracking-wider text-[#9aa7b8] uppercase">
                    Platforms
                  </h3>
                  <ul className="space-y-1.5">
                    {simulation.platforms
                      .filter((pf) => pf.station_id === selectedStation.id)
                      .map((pf) => (
                        <li
                          key={pf.id}
                          className="flex items-center justify-between rounded border border-[#252c38] bg-[#11161f] px-2.5 py-1.5"
                        >
                          <span className="font-mono text-[#e6edf3]">
                            PF {pf.number}{" "}
                            <span className="text-[#7d899b]">({pf.length_m}m)</span>
                          </span>
                          <span className="font-mono text-[11px] text-[#cbd5e1]">
                            {!pf.available
                              ? "FAULT"
                              : pf.occupied_by_train_id
                                ? pf.occupied_by_train_id
                                : "FREE"}
                          </span>
                        </li>
                      ))}
                  </ul>
                </div>
              </div>
            ) : selectedTrain ? (
              <div className="space-y-3">
                <div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <TrainCategoryTag category={selectedTrain.category} />
                    <span className="font-mono text-[11px] text-[#9aa7b8]">
                      {selectedTrain.service_code} · {selectedTrain.direction}
                    </span>
                  </div>
                  <div className="mt-1 text-base font-semibold text-[#e6edf3]">
                    {selectedTrain.name}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    <TrainStatusBadge status={selectedTrain.status} />
                    {selectedTrain.rerouted ? (
                      <Badge icon={AlertTriangle} label="REROUTED" tone="amber" />
                    ) : null}
                  </div>
                </div>

                <dl className="grid grid-cols-2 gap-2 rounded border border-[#252c38] bg-[#11161f] p-2.5 font-mono tabular-nums">
                  <div>
                    <dt className="flex items-center gap-1 text-[10px] text-[#7d899b]">
                      <Gauge className="h-3 w-3" aria-hidden={true} /> SPEED
                    </dt>
                    <dd className="text-sm font-semibold text-[#e6edf3]">
                      {formatNum(msToKmh(selectedTrain.speed_ms), 1)} km/h
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">TARGET</dt>
                    <dd className="text-sm text-[#cbd5e1]">
                      {formatNum(msToKmh(selectedTrain.target_speed_ms), 0)} km/h
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">ACCEL</dt>
                    <dd className="text-[#e6edf3]">
                      {formatNum(selectedTrain.accel_ms2, 2)} m/s²
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">DELAY</dt>
                    <dd
                      className={
                        selectedTrain.delay_min >= 2 ? "font-semibold text-[#fbbf24]" : "text-[#4ade80]"
                      }
                    >
                      +{formatNum(selectedTrain.delay_min, 1)} min
                    </dd>
                  </div>
                  <div>
                    <dt className="flex items-center gap-1 text-[10px] text-[#7d899b]">
                      <Users className="h-3 w-3" aria-hidden={true} /> PAX LOAD
                    </dt>
                    <dd className="text-[#e6edf3]">
                      {selectedTrain.passenger_load}/{selectedTrain.passenger_capacity}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] text-[#7d899b]">DISTANCE</dt>
                    <dd className="text-[#e6edf3]">
                      {formatNum(selectedTrain.distance_covered_km, 1)} km
                    </dd>
                  </div>
                </dl>

                <div className="space-y-1 rounded border border-[#252c38] bg-[#11161f] p-2.5 font-mono text-[11px]">
                  <div className="flex justify-between gap-2">
                    <span className="text-[#7d899b]">Section:</span>
                    <span className="truncate text-[#e6edf3]">
                      {selectedTrain.current_section_id ?? "Station"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#7d899b]">Block:</span>
                    <span className="truncate text-[#e6edf3]">
                      {selectedTrain.current_block_id ?? "—"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#7d899b]">Platform:</span>
                    <span className="truncate text-[#e6edf3]">
                      {selectedTrain.current_platform_id ?? "—"}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[#7d899b]">Pos in sec:</span>
                    <span className="text-[#e6edf3]">
                      {formatNum(selectedTrain.position_km, 2)} km
                    </span>
                  </div>
                </div>

                <div>
                  <h3 className="mb-1.5 text-[11px] font-semibold tracking-wider text-[#9aa7b8] uppercase">
                    Scheduled Stops ({selectedTrain.stops.length})
                  </h3>
                  <ul className="max-h-56 space-y-1 overflow-y-auto pr-1">
                    {selectedTrain.stops.map((st, idx) => {
                      const stn = stationById.get(st.station_id);
                      const isNext = idx === selectedTrain.next_stop_index;
                      return (
                        <li
                          key={`${st.station_id}-${st.stop_sequence}`}
                          className={`flex items-center justify-between rounded border px-2 py-1 font-mono text-[11px] ${
                            isNext
                              ? "border-[#245478] bg-[#102536] text-[#e6edf3]"
                              : "border-[#252c38] bg-[#11161f] text-[#9aa7b8]"
                          }`}
                        >
                          <span className="font-semibold">
                            {stn?.code ?? st.station_id}
                            {isNext ? " (next)" : ""}
                          </span>
                          <span className="tabular-nums">
                            {formatMinutesAsClock(st.scheduled_arrival_min)}–
                            {formatMinutesAsClock(st.scheduled_departure_min)}
                          </span>
                        </li>
                      );
                    })}
                  </ul>
                </div>

                <Link
                  href="/trains"
                  className="inline-flex w-full items-center justify-center gap-1 rounded border border-[#245478] bg-[#102536] px-3 py-1.5 text-xs font-semibold text-[#7dd3fc] hover:bg-[#17354d]"
                >
                  Open in Train Movement Lab
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden={true} />
                </Link>
              </div>
            ) : null}
          </div>
        </aside>
      ) : null}
    </div>
  );
}
