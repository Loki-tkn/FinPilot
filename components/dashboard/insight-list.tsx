import Link from "next/link";
import { ArrowRight, CheckCircle2, Info, TriangleAlert } from "lucide-react";
import type { FinanceInsight } from "@/lib/insights";
import { cn } from "@/lib/utils";

const TONES = {
  success: {
    icon: CheckCircle2,
    wrap: "bg-emerald-50 text-emerald-600",
    label: "Tích cực",
  },
  warning: {
    icon: TriangleAlert,
    wrap: "bg-amber-50 text-amber-600",
    label: "Cần chú ý",
  },
  info: {
    icon: Info,
    wrap: "bg-brand-50 text-brand-600",
    label: "Thông tin",
  },
} as const;

export function InsightList({ insights }: { insights: FinanceInsight[] }) {
  return (
    <div className="space-y-3">
      {insights.map((insight) => {
        const tone = TONES[insight.tone];
        const Icon = tone.icon;
        return (
          <div
            key={insight.id}
            className="group rounded-xl border border-border/70 bg-white p-3.5 transition-colors hover:border-brand-200"
          >
            <div className="flex items-start gap-3">
              <span className={cn("grid h-8 w-8 shrink-0 place-items-center rounded-lg", tone.wrap)}>
                <Icon className="h-4 w-4" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-sm font-medium text-navy-900">{insight.title}</p>
                  <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                    {tone.label}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                  {insight.description}
                </p>
                <Link
                  href={insight.href}
                  className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
                >
                  {insight.cta}
                  <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </Link>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
