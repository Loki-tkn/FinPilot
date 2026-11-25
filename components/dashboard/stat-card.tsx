import type { LucideIcon } from "lucide-react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { cn } from "@/lib/utils";

const ACCENTS = {
  brand: "bg-brand-50 text-brand-600",
  emerald: "bg-emerald-50 text-emerald-600",
  rose: "bg-rose-50 text-rose-600",
  violet: "bg-violet-50 text-violet-600",
} as const;

interface StatCardProps {
  label: string;
  value: string;
  icon: LucideIcon;
  hint?: string;
  trend?: number;
  trendLabel?: string;
  accent?: keyof typeof ACCENTS;
  emphasis?: boolean;
}

export function StatCard({
  label,
  value,
  icon: Icon,
  hint,
  trend,
  trendLabel,
  accent = "brand",
  emphasis = false,
}: StatCardProps) {
  const positive = (trend ?? 0) >= 0;

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-2xl border border-border/70 bg-white p-5 shadow-card transition-shadow hover:shadow-float/40",
        emphasis && "bg-navy-900 text-white",
      )}
    >
      {emphasis && (
        <div className="grid-pattern pointer-events-none absolute inset-0 opacity-30" aria-hidden />
      )}
      <div className="relative flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className={cn("text-xs font-medium", emphasis ? "text-white/60" : "text-muted-foreground")}>
            {label}
          </p>
          <p className="num mt-2 truncate text-[22px] font-semibold tracking-tight sm:text-2xl">
            {value}
          </p>
        </div>
        <span
          className={cn(
            "grid h-10 w-10 shrink-0 place-items-center rounded-xl",
            emphasis ? "bg-white/10 text-brand-200" : ACCENTS[accent],
          )}
        >
          <Icon className="h-5 w-5" />
        </span>
      </div>

      <div className="relative mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
        {typeof trend === "number" && (
          <span
            className={cn(
              "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 font-medium",
              emphasis
                ? "bg-white/10 text-white/80"
                : positive
                  ? "bg-emerald-50 text-emerald-700"
                  : "bg-rose-50 text-rose-700",
            )}
          >
            {positive ? <ArrowUpRight className="h-3 w-3" /> : <ArrowDownRight className="h-3 w-3" />}
            {Math.abs(trend).toFixed(1).replace(".", ",")}%
          </span>
        )}
        {(trendLabel || hint) && (
          <span className={cn("truncate", emphasis ? "text-white/45" : "text-muted-foreground")}>
            {trendLabel ?? hint}
          </span>
        )}
      </div>
    </div>
  );
}
