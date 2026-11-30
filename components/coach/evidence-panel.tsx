"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileSearch,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { ConfidenceLevel, Evidence, SourceRef, VerificationSummary } from "@/types";
import { Badge } from "@/components/ui/badge";
import { formatCurrency, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

const CONFIDENCE_META: Record<
  ConfidenceLevel,
  { label: string; className: string }
> = {
  high: { label: "Tin cậy cao", className: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  medium: { label: "Tin cậy trung bình", className: "bg-amber-50 text-amber-700 border-amber-200" },
  low: { label: "Tin cậy thấp", className: "bg-rose-50 text-rose-700 border-rose-200" },
};

function formatEvidenceValue(ev: Evidence): string {
  if (typeof ev.value === "number") {
    if (ev.unit === "VND") return formatCurrency(ev.value);
    if (ev.unit === "percent") return formatPercent(ev.value, Number.isInteger(ev.value) ? 0 : 1);
    if (ev.unit === "month") return `${ev.value} tháng`;
    return String(ev.value);
  }
  if (ev.unit === "month") return `${ev.value} tháng`;
  return String(ev.value);
}

function sourceHref(source: SourceRef): string | null {
  if (source.type === "transaction") return `/dashboard/transactions?highlight=${encodeURIComponent(source.id)}`;
  if (source.type === "goal") return `/dashboard/goals?highlight=${encodeURIComponent(source.id)}`;
  if (source.type === "profile") return "/dashboard/settings";
  return null;
}

export function EvidencePanel({
  evidence,
  caveats,
  verification,
  mode,
}: {
  evidence?: Evidence[];
  caveats?: string[];
  verification?: VerificationSummary | null;
  mode?: "gemini" | "fallback" | null;
}) {
  const [open, setOpen] = useState(false);
  const [focusedId, setFocusedId] = useState<string | null>(null);

  const items = evidence ?? [];
  const caveatList = caveats ?? [];
  const hasAny = items.length > 0 || caveatList.length > 0 || verification;
  if (!hasAny) return null;

  const isBlocked = verification?.status === "blocked";
  const isRepaired = verification?.status === "repaired";

  return (
    <div className="mt-2 space-y-2 text-left">
      <div className="flex flex-wrap items-center gap-1.5 px-1">
        {mode && (
          <Badge
            variant="outline"
            className={cn(
              "gap-1 text-[10px] font-medium",
              mode === "gemini"
                ? "border-brand-200 bg-brand-50 text-brand-700"
                : "border-slate-200 bg-slate-50 text-slate-600",
            )}
          >
            <Sparkles className="h-2.5 w-2.5" />
            {mode === "gemini" ? "Gemini" : "Fallback"}
          </Badge>
        )}

        {isBlocked ? (
          <Badge
            variant="outline"
            className="gap-1 border-rose-200 bg-rose-50 text-[10px] font-medium text-rose-700"
          >
            <ShieldAlert className="h-2.5 w-2.5" />
            Đã chặn số không có căn cứ
          </Badge>
        ) : (
          verification && (
            <Badge
              variant="outline"
              className={cn(
                "gap-1 text-[10px] font-medium",
                isRepaired
                  ? "border-amber-200 bg-amber-50 text-amber-700"
                  : "border-emerald-200 bg-emerald-50 text-emerald-700",
              )}
            >
              <ShieldCheck className="h-2.5 w-2.5" />
              {isRepaired ? "Đã kiểm tra & lược slot lạ" : "Đã xác thực số liệu"}
            </Badge>
          )
        )}

        {items.length > 0 && (
          <button
            type="button"
            onClick={() => setOpen((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-full border border-border bg-white px-2.5 py-0.5 text-[11px] font-medium text-navy-700 transition-colors hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
          >
            <FileSearch className="h-3 w-3" />
            Xem căn cứ ({items.length})
            {open ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
          </button>
        )}
      </div>

      {caveatList.length > 0 && (
        <div className="rounded-xl border border-amber-200/80 bg-amber-50/70 px-3 py-2 text-[11px] text-amber-900">
          <p className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
            Lưu ý về dữ liệu & giả định
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 text-amber-800">
            {caveatList.map((note, idx) => (
              <li key={idx}>{note}</li>
            ))}
          </ul>
        </div>
      )}

      {open && items.length > 0 && (
        <div className="space-y-2.5 rounded-2xl border border-border bg-slate-50/90 p-3 text-xs">
          <div className="flex items-center justify-between gap-2 border-b border-border/60 pb-2">
            <span className="font-semibold text-navy-900">
              Căn cứ tính toán ({items.length} mục)
            </span>
            <Link
              href="/dashboard/methodology"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-brand-600 hover:underline"
            >
              Xem phương pháp
              <ExternalLink className="h-3 w-3" />
            </Link>
          </div>

          <div className="space-y-2">
            {items.map((ev) => {
              const conf = CONFIDENCE_META[ev.confidence] ?? CONFIDENCE_META.medium;
              const isFocused = focusedId === ev.id;
              return (
                <div
                  key={ev.id}
                  onClick={() => setFocusedId(isFocused ? null : ev.id)}
                  className={cn(
                    "cursor-pointer rounded-xl border bg-white p-3 transition-colors",
                    isFocused ? "border-brand-400 ring-1 ring-brand-200" : "border-border/80 hover:border-brand-200",
                  )}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium text-navy-900">{ev.label}</p>
                      <p className="num mt-0.5 text-sm font-semibold text-brand-700">
                        {formatEvidenceValue(ev)}
                      </p>
                    </div>
                    <Badge variant="outline" className={cn("text-[10px]", conf.className)}>
                      {conf.label}
                    </Badge>
                  </div>

                  <div className="mt-2 space-y-1 text-[11px] text-muted-foreground">
                    <p>
                      <span className="font-medium text-navy-700">Công thức:</span>{" "}
                      <code className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-navy-800">
                        {ev.formula}
                      </code>
                    </p>
                    {Object.keys(ev.inputs).length > 0 && (
                      <p>
                        <span className="font-medium text-navy-700">Đầu vào:</span>{" "}
                        {Object.entries(ev.inputs)
                          .map(([k, v]) => `${k}=${v}`)
                          .join(", ")}
                      </p>
                    )}
                    <p>
                      <span className="font-medium text-navy-700">Thời điểm:</span> {ev.asOf} ·{" "}
                      <span className="font-medium text-navy-700">Phiên bản:</span> {ev.methodVersion}
                    </p>
                    {ev.assumptions.length > 0 && (
                      <p>
                        <span className="font-medium text-navy-700">Giả định:</span>{" "}
                        {ev.assumptions.join(" ")}
                      </p>
                    )}
                  </div>

                  {ev.sources.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {ev.sources.slice(0, 6).map((src, sIdx) => {
                        const href = sourceHref(src);
                        const label = src.label || `${src.type}:${src.id.slice(0, 8)}`;
                        if (!href) {
                          return (
                            <span
                              key={`${src.id}-${sIdx}`}
                              className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] text-navy-700"
                            >
                              {label}
                            </span>
                          );
                        }
                        return (
                          <Link
                            key={`${src.id}-${sIdx}`}
                            href={href}
                            onClick={(e) => e.stopPropagation()}
                            className="inline-flex items-center gap-1 rounded-md border border-brand-200/70 bg-brand-50/70 px-2 py-0.5 text-[10px] font-medium text-brand-700 hover:bg-brand-100"
                          >
                            {label}
                            <ExternalLink className="h-2.5 w-2.5" />
                          </Link>
                        );
                      })}
                      {ev.sources.length > 6 && (
                        <span className="px-1 text-[10px] text-muted-foreground">
                          +{ev.sources.length - 6} nguồn khác
                        </span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
