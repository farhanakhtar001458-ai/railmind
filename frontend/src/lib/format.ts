export function formatSimClock(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(Number.isFinite(totalSeconds) ? totalSeconds : 0));
  const hh = Math.floor(safe / 3600);
  const mm = Math.floor((safe % 3600) / 60);
  const ss = safe % 60;
  return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")}`;
}

export function formatMinutesAsClock(totalMinutes: number): string {
  if (!Number.isFinite(totalMinutes)) return "—";
  const clamped = Math.max(0, totalMinutes);
  const hh = Math.floor(clamped / 60);
  const mm = Math.floor(clamped % 60);
  return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
}

export function formatDurationSec(seconds: number): string {
  if (!Number.isFinite(seconds)) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = seconds / 60;
  if (mins < 60) return `${mins.toFixed(mins % 1 === 0 ? 0 : 1)}m`;
  const hrs = mins / 60;
  return `${hrs.toFixed(1)}h`;
}

export function msToKmh(ms: number): number {
  if (!Number.isFinite(ms)) return 0;
  return ms * 3.6;
}

export function formatNum(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "—";
  return val.toFixed(digits);
}

export function formatInt(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "—";
  const rounded = Math.round(val);
  return rounded.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

export function formatPct(val: number | null | undefined, digits = 1, signed = false): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "—";
  const prefix = signed && val > 0 ? "+" : "";
  return `${prefix}${val.toFixed(digits)}%`;
}

export function formatIsoTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const match = iso.match(/T(\d{2}:\d{2}:\d{2})/);
  if (match) return `${match[1]}Z`;
  return iso.slice(0, 19);
}

export function formatIsoShort(iso: string | null | undefined): string {
  if (!iso) return "—";
  const match = iso.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
  if (match) return `${match[1]} ${match[2]}Z`;
  return iso.slice(0, 16);
}

export function safeRecordNumber(
  obj: Record<string, unknown> | undefined | null,
  keys: string[]
): number | null {
  if (!obj) return null;
  for (const key of keys) {
    const v = obj[key];
    if (typeof v === "number" && Number.isFinite(v)) return v;
  }
  return null;
}

export function safeRecordString(
  obj: Record<string, unknown> | undefined | null,
  keys: string[]
): string | null {
  if (!obj) return null;
  for (const key of keys) {
    const v = obj[key];
    if (typeof v === "string" && v.length > 0) return v;
  }
  return null;
}

export function truncateId(id: string, maxLen = 18): string {
  if (id.length <= maxLen) return id;
  return `${id.slice(0, maxLen - 3)}…`;
}
