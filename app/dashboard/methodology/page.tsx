"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Repeat,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import type { FinanceInsights, Methodology } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { insightsService } from "@/services/insights.service";
import { formatCurrency, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

const TYPE_LABELS: Record<string, { label: string; className: string }> = {
  heuristic: { label: "Heuristic", className: "bg-amber-50 text-amber-700 border-amber-200" },
  policy: { label: "Policy", className: "bg-brand-50 text-brand-700 border-brand-200" },
  user_setting: { label: "Cài đặt người dùng", className: "bg-emerald-50 text-emerald-700 border-emerald-200" },
};

export default function MethodologyPage() {
  const { snapshot } = useFinance();
  const [methodology, setMethodology] = useState<Methodology | null>(null);
  const [insights, setInsights] = useState<FinanceInsights | null>(null);

  useEffect(() => {
    void insightsService.getMethodology().then(setMethodology).catch(() => {});
  }, []);

  useEffect(() => {
    if (!snapshot) return;
    void insightsService.getInsights(snapshot).then(setInsights).catch(() => {});
  }, [snapshot]);

  if (!snapshot) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Minh bạch & Kiểm chứng"
        title="Phương pháp & Độ tin cậy dữ liệu"
        description="Toàn bộ ngưỡng tính toán, điểm chất lượng dữ liệu, phát hiện bất thường và kịch bản dự báo của FinPilot."
      />

      {insights && (
        <>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ShieldCheck className="h-4 w-4 text-brand-600" />
                    Chất lượng dữ liệu đầu vào
                  </CardTitle>
                  <Badge
                    variant="outline"
                    className={cn(
                      insights.dataQuality.confidence === "high"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                        : insights.dataQuality.confidence === "medium"
                          ? "border-amber-200 bg-amber-50 text-amber-700"
                          : "border-rose-200 bg-rose-50 text-rose-700",
                    )}
                  >
                    {insights.dataQuality.score}/100 · {insights.dataQuality.confidence.toUpperCase()}
                  </Badge>
                </div>
                <CardDescription>
                  Điểm chất lượng quyết định độ tin cậy gắn trên mọi Evidence của AI Coach.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Progress value={insights.dataQuality.score} className="h-2.5" />
                <div className="space-y-2.5">
                  {insights.dataQuality.components.map((comp) => (
                    <div key={comp.key} className="rounded-xl border border-border/70 bg-slate-50/70 p-3 text-xs">
                      <div className="flex items-center justify-between font-medium text-navy-900">
                        <span>{comp.label}</span>
                        <span className="num">
                          {comp.score}/{comp.maxScore}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-muted-foreground">{comp.detail}</p>
                    </div>
                  ))}
                </div>
                {insights.dataQuality.todoList.length > 0 ? (
                  <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
                    <p className="font-semibold">Việc nên làm để tăng độ tin cậy:</p>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4">
                      {insights.dataQuality.todoList.map((todo, idx) => (
                        <li key={idx}>{todo}</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="flex items-center gap-1.5 text-xs text-emerald-700">
                    <CheckCircle2 className="h-4 w-4" />
                    Dữ liệu đạt ngưỡng tin cậy tốt.
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <TrendingUp className="h-4 w-4 text-brand-600" />
                  3 Kịch bản & Khoảng Bootstrap (P10 / P50 / P90)
                </CardTitle>
                <CardDescription>
                  Dòng tiền cá nhân biến động nên kết quả dự báo luôn trình bày theo khoảng xác suất.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  {insights.scenarios.map((sc) => (
                    <div
                      key={sc.scenario}
                      className="flex items-center justify-between gap-3 rounded-xl border border-border/70 px-3 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-navy-900">{sc.label}</p>
                        <p className="text-[11px] text-muted-foreground">
                          Ròng/tháng: {formatCurrency(sc.monthlyNet)}
                        </p>
                      </div>
                      <div className="text-right">
                        <p className="num font-semibold text-navy-900">6T: {formatCurrency(sc.balance6m)}</p>
                        <p className="num text-[11px] text-muted-foreground">
                          12T: {formatCurrency(sc.balance12m)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>

                {insights.bootstrap6m.sufficient ? (
                  <div className="rounded-xl border border-brand-200/70 bg-brand-50/50 p-3.5 text-xs">
                    <p className="font-semibold text-navy-900">
                      Mô phỏng Bootstrap 6 tháng ({insights.bootstrap6m.simulations} lượt · seed{" "}
                      <code>{insights.bootstrap6m.seedKey}</code>)
                    </p>
                    <div className="mt-2 grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-lg bg-white p-2">
                        <p className="text-[10px] text-muted-foreground">Thận trọng (P10)</p>
                        <p className="num font-semibold text-rose-700">
                          {formatCurrency(insights.bootstrap6m.p10EndBalance)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-white p-2">
                        <p className="text-[10px] text-muted-foreground">Trung vị (P50)</p>
                        <p className="num font-semibold text-brand-700">
                          {formatCurrency(insights.bootstrap6m.p50EndBalance)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-white p-2">
                        <p className="text-[10px] text-muted-foreground">Tích cực (P90)</p>
                        <p className="num font-semibold text-emerald-700">
                          {formatCurrency(insights.bootstrap6m.p90EndBalance)}
                        </p>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs text-amber-900">
                    {insights.bootstrap6m.assumptions[0]}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <AlertTriangle className="h-4 w-4 text-amber-600" />
                  Giao dịch chi tiêu bất thường ({insights.anomalies.length})
                </CardTitle>
              </CardHeader>
              <CardContent>
                {insights.anomalies.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Chưa phát hiện khoản chi nào lệch mạnh so với trung vị danh mục.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {insights.anomalies.slice(0, 6).map((a) => (
                      <Link
                        key={a.transactionId}
                        href={`/dashboard/transactions?highlight=${encodeURIComponent(a.transactionId)}`}
                        className="flex items-center justify-between gap-2 rounded-xl border border-border/70 px-3 py-2 text-xs hover:border-brand-300 hover:bg-brand-50/40"
                      >
                        <div>
                          <p className="font-medium text-navy-900">{a.title}</p>
                          <p className="text-[11px] text-muted-foreground">
                            {a.date} · {a.reason}
                          </p>
                        </div>
                        <span className="num font-semibold text-rose-600">
                          {formatCurrency(a.amount)}
                        </span>
                      </Link>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Repeat className="h-4 w-4 text-brand-600" />
                  Khoản chi định kỳ phát hiện ({insights.recurring.length})
                </CardTitle>
              </CardHeader>
              <CardContent>
                {insights.recurring.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Chưa nhận diện được khoản chi định kỳ theo chu kỳ 25–35 ngày.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {insights.recurring.slice(0, 6).map((r) => (
                      <div
                        key={r.merchantKey}
                        className="flex items-center justify-between gap-2 rounded-xl border border-border/70 px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-medium text-navy-900">{r.title}</p>
                          <p className="text-[11px] text-muted-foreground">
                            {r.occurrences} lần · chu kỳ ~{r.avgIntervalDays} ngày
                          </p>
                        </div>
                        <span className="num font-semibold text-navy-900">
                          {formatCurrency(r.averageAmount)}/tháng
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {methodology && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2 text-base">
                <BookOpen className="h-4 w-4 text-brand-600" />
                Bảng tham số phương pháp ({methodology.version})
              </CardTitle>
              <Badge variant="outline">{methodology.params.length} tham số</Badge>
            </div>
            <CardDescription>{methodology.disclaimer}</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-2.5">
              {methodology.params.map((p) => {
                const badge = TYPE_LABELS[p.type] ?? TYPE_LABELS.heuristic;
                const valStr =
                  p.unit === "percent"
                    ? formatPercent(Number(p.value))
                    : p.unit === "VND"
                      ? formatCurrency(Number(p.value))
                      : `${p.value} ${p.unit}`;
                return (
                  <div
                    key={p.name}
                    className="flex flex-col gap-1.5 rounded-xl border border-border/70 p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-0.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-navy-900">{p.label}</span>
                        <Badge variant="outline" className={cn("text-[10px]", badge.className)}>
                          {badge.label}
                        </Badge>
                      </div>
                      <p className="text-[11px] text-muted-foreground">{p.rationale}</p>
                    </div>
                    <span className="num shrink-0 font-semibold text-brand-700">{valStr}</span>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
