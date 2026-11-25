import type { ScanResult } from "@/types";

const LAST_SCAN_KEY = "finpilot:last-scan";

export function saveLastScan(result: ScanResult): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(LAST_SCAN_KEY, JSON.stringify(result));
  } catch {
    // Session storage can be unavailable in private mode; the flow still works.
  }
}

export function readLastScan(): ScanResult | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(LAST_SCAN_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ScanResult;
    return parsed?.product ? parsed : null;
  } catch {
    return null;
  }
}

export function clearLastScan(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(LAST_SCAN_KEY);
}
