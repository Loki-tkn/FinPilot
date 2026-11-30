"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  Info,
  Loader2,
  ScanLine,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  Target,
  Wallet,
  XCircle,
} from "lucide-react";
import { toast } from "sonner";
import type { Product, PurchaseAssessment, WhatIfResult } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ProjectionChart } from "@/components/purchase/projection-chart";
import { purchaseService } from "@/services/purchase.service";
import { insightsService } from "@/services/insights.service";
import { decisionStyle } from "@/lib/purchase-engine";
import { readLastScan } from "@/lib/scanned-product";
import { goalProgress } from "@/lib/finance";
import { formatCurrency, formatPercent } from "@/lib/format";
import { GOAL_COLOR_STYLES } from "@/lib/goal-options";

const REASON_ICONS = {
  positive: { icon: CheckCircle2, className: "text-emerald-600" },
  negative: { icon: XCircle, className: "text-rose-600" },
  neutral: { icon: Info, className: "text-brand-600" },
} as const;

export default function PurchasePage() {
  const { snapshot, refresh } = useFinance();
  const catalog = purchaseService.getCatalog();
  const [scannedProduct, setScannedProduct] = useState<Product | null>(null);
  const [productId, setProductId] = useState(catalog[0]?.id ?? "");
  const [price, setPrice] = useState(String(catalog[0]?.price ?? 0));
  const [recording, setRecording] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [assessment, setAssessment] = useState<PurchaseAssessment | null>(null);
  const [analysisId, setAnalysisId] = useState("");
  const [assessing, setAssessing] = useState(true);
  const [assessmentError, setAssessmentError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);
  const [whatIfOpen, setWhatIfOpen] = useState(false);
  const [whatIfIncome, setWhatIfIncome] = useState<number | null>(null);
  const [whatIfExpensePct, setWhatIfExpensePct] = useState(0);
  const [whatIfGoalDelta, setWhatIfGoalDelta] = useState(0);
  const [whatIfResult, setWhatIfResult] = useState<WhatIfResult | null>(null);

  useEffect(() => {
    const scan = readLastScan();
    if (scan) {
      setScannedProduct(scan.product);
      setProductId(scan.product.id);
      setPrice(String(scan.product.price));
    }
  }, []);

  const products = useMemo(() => {
    if (!scannedProduct) return catalog;
    if (catalog.some((item) => item.id === scannedProduct.id)) return catalog;
    return [scannedProduct, ...catalog];
  }, [catalog, scannedProduct]);

  const product = products.find((item) => item.id === productId) ?? products[0];
  const numericPrice = product ? Number(price.replace(/[^\d]/g, "")) || product.price : 0;

  useEffect(() => {
    if (!snapshot || !product || numericPrice <= 0) return;
    let cancelled = false;
    setAssessing(true);
    setAssessmentError(null);

    const timer = window.setTimeout(() => {
      purchaseService
        .assess(product, numericPrice, snapshot)
        .then((result) => {
          if (cancelled) return;
          setAssessment(result.assessment);
          setAnalysisId(result.analysisId);
        })
        .catch((cause) => {
          if (cancelled) return;
          setAssessmentError(
            cause instanceof Error ? cause.message : "Không đánh giá được sản phẩm.",
          );
        })
        .finally(() => {
          if (!cancelled) setAssessing(false);
        });
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [snapshot, product, numericPrice, retryToken]);

  useEffect(() => {
    if (!whatIfOpen || !snapshot || !product || numericPrice <= 0) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      insightsService
        .runWhatIf(
          snapshot,
          {
            monthlyIncome: whatIfIncome ?? snapshot.profile.monthlyIncome,
            monthlyExpenseDeltaPercent: whatIfExpensePct,
            goalContributionDelta: whatIfGoalDelta,
            price: numericPrice,
            productId: product.id,
            productName: product.name,
            intent: product.intent,
          },
          product,
        )
        .then((res) => {
          if (!cancelled) setWhatIfResult(res);
        })
        .catch(() => { });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [
    whatIfOpen,
    snapshot,
    product,
    numericPrice,
    whatIfIncome,
    whatIfExpensePct,
    whatIfGoalDelta,
  ]);

  if (!snapshot) return null;

  if (!product) return null;

  if (!assessment) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="AI Purchase Coach"
          title="Có nên mua món này?"
          description="FinPilot đang chuẩn bị phân tích khả năng chi trả của bạn."
        />
        <Card>
          <CardContent className="flex flex-col items-center justify-center gap-3 py-16 text-center">
            {assessing ? (
              <>
                <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
                <p className="text-sm text-muted-foreground">Đang đánh giá sản phẩm…</p>
              </>
            ) : (
              <>
                <CircleAlert className="h-6 w-6 text-rose-500" />
                <p className="text-sm text-muted-foreground">
                  {assessmentError ?? "Không đánh giá được sản phẩm."}
                </p>
                <Button variant="outline" onClick={() => setRetryToken((value) => value + 1)}>
                  Thử lại
                </Button>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  const style = decisionStyle(assessment.decision);
  const canRecord = numericPrice <= snapshot.balance && !assessing;

  const handleSelect = (id: string) => {
    const next = products.find((item) => item.id === id);
    if (!next) return;
    setProductId(id);
    setPrice(String(next.price));
  };

  const handleRecord = async () => {
    if (!assessment) return;
    setRecording(true);
    try {
      await purchaseService.record(analysisId, product, numericPrice);
      await refresh();
      toast.success("Đã ghi nhận giao dịch và cập nhật số dư.");
      setConfirmOpen(false);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không ghi nhận được giao dịch.");
    } finally {
      setRecording(false);
    }
  };

  const affordability = [
    { label: "Số dư hiện tại", value: formatCurrency(assessment.affordability.balance) },
    {
      label: "Sau khi mua",
      value: formatCurrency(assessment.affordability.remainingAfter),
      tone: assessment.affordability.remainingAfter < 0 ? "rose" : undefined,
    },
    { label: "Quỹ an toàn", value: formatCurrency(assessment.affordability.safetyBuffer) },
    {
      label: "Thiếu hụt quỹ",
      value: formatCurrency(assessment.affordability.shortfall),
      tone: assessment.affordability.shortfall > 0 ? "amber" : undefined,
    },
    { label: "% thu nhập tháng", value: formatPercent(assessment.affordability.percentOfIncome) },
    {
      label: "Tiết kiệm mỗi tháng",
      value: formatCurrency(assessment.affordability.monthlySavings),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="AI Purchase Coach"
        title="Có nên mua món này?"
        description="FinPilot đánh giá khả năng chi trả, tác động tới mục tiêu và mô phỏng số dư 6 tháng tới trước khi bạn quyết định."
        actions={
          <Button variant="outline" asChild>
            <Link href="/dashboard/scanner">
              <ScanLine className="h-4 w-4" />
              Scan sản phẩm
            </Link>
          </Button>
        }
      />

      <div className="grid gap-5 xl:grid-cols-[360px_1fr]">
        <div className="space-y-4 xl:sticky xl:top-24 xl:self-start">
          <Card>
            <CardHeader>
              <CardTitle>Sản phẩm cần đánh giá</CardTitle>
              <CardDescription>Chọn từ danh mục hoặc từ lần quét gần nhất.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label>Sản phẩm</Label>
                <Select value={product.id} onValueChange={handleSelect}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {products.map((item) => (
                      <SelectItem key={item.id} value={item.id}>
                        {item.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label htmlFor="purchase-price">Giá bạn định mua (₫)</Label>
                <Input
                  id="purchase-price"
                  value={new Intl.NumberFormat("vi-VN").format(numericPrice)}
                  onChange={(event) => setPrice(event.target.value.replace(/[^\d]/g, ""))}
                  inputMode="numeric"
                  className="num"
                />
              </div>

              <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                <div className="flex items-center gap-3">
                  <span className="grid h-11 w-11 place-items-center rounded-xl bg-white text-2xl shadow-sm">
                    {product.emoji}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-navy-900">{product.name}</p>
                    <p className="truncate text-xs text-muted-foreground">{product.brand}</p>
                  </div>
                </div>
                <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
                  {product.description}
                </p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  <Badge variant="secondary">{product.categoryLabel}</Badge>
                  <Badge variant={product.intent === "need" ? "warning" : "outline"}>
                    {product.intent === "need" ? "Nhu cầu" : "Mong muốn"}
                  </Badge>
                </div>
              </div>

              {scannedProduct && scannedProduct.id === product.id && (
                <p className="rounded-lg bg-brand-50 px-3 py-2 text-[11px] text-brand-700">
                  Đang dùng sản phẩm từ lần quét gần nhất.
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Cách FinPilot tính điểm</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs leading-relaxed text-muted-foreground">
              {[
                "Giữ lại quỹ an toàn đủ số tháng chi phí của bạn",
                "Giá trị món đồ so với thu nhập trung bình 3 tháng",
                "Mức độ trì hoãn các mục tiêu tiết kiệm đang chạy",
                "Đây là nhu cầu thiết yếu hay chỉ là mong muốn",
              ].map((line) => (
                <div key={line} className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                  {line}
                </div>
              ))}
              <p className="rounded-lg bg-muted/70 px-3 py-2 text-[11px]">
                Kết quả chỉ mang tính tham khảo, không phải lời khuyên đầu tư.
              </p>
            </CardContent>
          </Card>
        </div>

        <div className="space-y-5">
          <Card className="overflow-hidden">
            <div className="flex flex-col gap-4 border-b border-border/60 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
              <div className="flex items-start gap-4">
                <div className={`grid h-16 w-16 shrink-0 place-items-center rounded-2xl ring-1 ${style.ringClass}`}>
                  <span className={`text-base font-bold tracking-wide ${style.textClass}`}>
                    {style.label}
                  </span>
                </div>
                <div>
                  <Badge className={style.badgeClass}>{style.description}</Badge>
                  <h2 className="mt-2 text-xl font-semibold text-navy-900">{assessment.headline}</h2>
                  <p className="mt-1 max-w-xl text-sm leading-relaxed text-muted-foreground">
                    {assessment.summary}
                  </p>
                </div>
              </div>
              <div className="shrink-0 rounded-xl bg-muted/60 px-4 py-3 text-center">
                <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Điểm an toàn</p>
                <p className="num text-2xl font-semibold text-navy-900">{assessment.score}</p>
                <p className="text-[10px] text-muted-foreground">trên 100</p>
              </div>
            </div>

            <CardContent className="space-y-5 p-5 sm:p-6">
              <div>
                <div className="mb-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>Mức độ an toàn tài chính</span>
                  <span className="font-medium text-navy-700">{assessment.score}/100</span>
                </div>
                <Progress
                  value={assessment.score}
                  indicatorClassName={
                    assessment.decision === "BUY"
                      ? "bg-emerald-500"
                      : assessment.decision === "WAIT"
                        ? "bg-amber-500"
                        : assessment.decision === "INSUFFICIENT_DATA"
                          ? "bg-slate-400"
                          : "bg-rose-500"
                  }
                />
              </div>

              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                {affordability.map((item) => (
                  <div key={item.label} className="rounded-xl bg-muted/50 px-3 py-3">
                    <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
                      {item.label}
                    </p>
                    <p
                      className={`num mt-1 text-sm font-semibold ${item.tone === "rose"
                          ? "text-rose-600"
                          : item.tone === "amber"
                            ? "text-amber-600"
                            : "text-navy-900"
                        }`}
                    >
                      {item.value}
                    </p>
                  </div>
                ))}
              </div>

              <div className="space-y-2.5">
                {assessment.reasons.map((reason) => {
                  const config = REASON_ICONS[reason.tone];
                  const Icon = config.icon;
                  return (
                    <div key={reason.text} className="flex items-start gap-2.5 text-sm">
                      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${config.className}`} />
                      <span className="leading-relaxed text-navy-700">{reason.text}</span>
                    </div>
                  );
                })}
              </div>

              <div className="flex flex-col gap-2 border-t border-border/60 pt-4 sm:flex-row">
                <Button
                  className="flex-1"
                  onClick={() => setConfirmOpen(true)}
                  disabled={recording || !canRecord}
                >
                  {recording ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <ShoppingCart className="h-4 w-4" />
                  )}
                  {canRecord ? "Ghi nhận đã mua" : "Số dư không đủ để ghi nhận"}
                </Button>
                <Button variant="outline" asChild>
                  <Link href="/dashboard/transactions">
                    Xem giao dịch
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
              </div>
              {assessment.decision === "INSUFFICIENT_DATA" ? (
                <p className="flex items-start gap-2 rounded-lg bg-slate-100 px-3 py-2 text-[11px] leading-relaxed text-slate-700">
                  <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  Hãy thêm giao dịch hoặc cập nhật thu nhập trong Cài đặt để FinPilot đưa ra kết luận
                  BUY / WAIT / AVOID.
                </p>
              ) : assessment.decision !== "BUY" ? (
                <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-[11px] leading-relaxed text-amber-800">
                  <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  Nếu vẫn quyết định mua, hãy chờ thêm khoảng {assessment.waitMonths} tháng hoặc bù lại
                  quỹ an toàn trong 2–3 tháng tiếp theo.
                </p>
              ) : null}
            </CardContent>
          </Card>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Target className="h-4 w-4 text-brand-600" />
                  Tác động tới mục tiêu
                </CardTitle>
                <CardDescription>Với mức góp hiện tại của từng mục tiêu</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3.5">
                {assessment.goalImpacts.length > 0 ? (
                  assessment.goalImpacts.map((impact) => {
                    const goal = snapshot.goals.find((item) => item.id === impact.goalId);
                    const styles = GOAL_COLOR_STYLES[impact.color];
                    return (
                      <div key={impact.goalId}>
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="truncate font-medium text-navy-800">{impact.goalName}</span>
                          <Badge variant="warning">+{impact.delayMonths} tháng</Badge>
                        </div>
                        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
                          <div
                            className={`h-full rounded-full ${styles.bar}`}
                            style={{ width: `${goal ? Math.max(goalProgress(goal), 2) : 2}%` }}
                          />
                        </div>
                        {goal && (
                          <p className="mt-1 text-[11px] text-muted-foreground">
                            Đã đạt {goalProgress(goal)}% · góp {formatCurrency(goal.monthlyContribution)}/tháng
                          </p>
                        )}
                      </div>
                    );
                  })
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Không có mục tiêu đang hoạt động nào bị ảnh hưởng.
                  </p>
                )}
                <Button variant="ghost" size="sm" className="px-0 text-brand-600" asChild>
                  <Link href="/dashboard/goals">
                    Quản lý mục tiêu
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Wallet className="h-4 w-4 text-brand-600" />
                  Mô phỏng 6 tháng
                </CardTitle>
                <CardDescription>So sánh mua ngay và chờ thêm</CardDescription>
              </CardHeader>
              <CardContent>
                <ProjectionChart data={assessment.projection} />
                <p className="mt-2 text-[11px] leading-relaxed text-muted-foreground">
                  Giả định thu nhập và chi tiêu giữ nguyên như trung bình 3 tháng gần nhất. Chờ{" "}
                  {Math.max(assessment.waitMonths, 1)} tháng sẽ giúp số dư cuối kỳ cao hơn{" "}
                  {formatCurrency(
                    Math.abs(
                      (assessment.projection.at(-1)?.wait ?? 0) -
                      (assessment.projection.at(-1)?.buyNow ?? 0),
                    ),
                  )}
                  .
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <SlidersHorizontal className="h-4 w-4 text-brand-600" />
                    Mô phỏng giả định (What-if)
                  </CardTitle>
                  <CardDescription>
                    Thử chỉnh thu nhập hoặc chi tiêu để tính lại (chỉ đọc, không ghi dữ liệu).
                  </CardDescription>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (whatIfIncome === null) setWhatIfIncome(snapshot.profile.monthlyIncome);
                    setWhatIfOpen((v) => !v);
                  }}
                >
                  {whatIfOpen ? "Thu gọn" : "Thử giả định"}
                </Button>
              </div>
            </CardHeader>
            {whatIfOpen && (
              <CardContent className="space-y-4 border-t border-border/60 pt-4">
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <Label>Thu nhập/tháng</Label>
                      <span className="num font-semibold text-navy-900">
                        {formatCurrency(whatIfIncome ?? snapshot.profile.monthlyIncome)}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={5_000_000}
                      max={100_000_000}
                      step={1_000_000}
                      value={whatIfIncome ?? snapshot.profile.monthlyIncome}
                      onChange={(e) => setWhatIfIncome(Number(e.target.value))}
                      className="w-full accent-brand-600"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <Label>Biến động chi tiêu</Label>
                      <span className="num font-semibold text-navy-900">
                        {whatIfExpensePct > 0 ? `+${whatIfExpensePct}%` : `${whatIfExpensePct}%`}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-50}
                      max={50}
                      step={5}
                      value={whatIfExpensePct}
                      onChange={(e) => setWhatIfExpensePct(Number(e.target.value))}
                      className="w-full accent-brand-600"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <Label>Đổi góp mục tiêu</Label>
                      <span className="num font-semibold text-navy-900">
                        {whatIfGoalDelta >= 0 ? "+" : ""}
                        {formatCurrency(whatIfGoalDelta)}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-5_000_000}
                      max={10_000_000}
                      step={500_000}
                      value={whatIfGoalDelta}
                      onChange={(e) => setWhatIfGoalDelta(Number(e.target.value))}
                      className="w-full accent-brand-600"
                    />
                  </div>
                </div>

                {whatIfResult && (
                  <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Badge variant="outline" className="border-brand-300 bg-white text-brand-700">
                        {whatIfResult.label}
                      </Badge>
                      {whatIfResult.assessment && (
                        <span className="font-semibold text-navy-900">
                          Kết luận mới: {whatIfResult.assessment.decision} ({whatIfResult.assessment.score}/100)
                        </span>
                      )}
                    </div>
                    <div className="mt-3 grid gap-2 sm:grid-cols-3">
                      <div className="rounded-lg bg-white p-2.5">
                        <p className="text-[11px] text-muted-foreground">Dòng tiền ròng mới</p>
                        <p className="num font-semibold text-navy-900">
                          {formatCurrency(whatIfResult.monthlyNet)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-white p-2.5">
                        <p className="text-[11px] text-muted-foreground">Quỹ an toàn mới</p>
                        <p className="num font-semibold text-navy-900">
                          {formatCurrency(whatIfResult.safetyBuffer)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-white p-2.5">
                        <p className="text-[11px] text-muted-foreground">Chi an toàn mới</p>
                        <p className="num font-semibold text-brand-700">
                          {formatCurrency(whatIfResult.safeToSpend)}
                        </p>
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            )}
          </Card>

          <Card className="border-brand-100 bg-brand-50/40">
            <CardContent className="flex flex-col items-start gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white text-brand-600 shadow-sm">
                  <Sparkles className="h-5 w-5" />
                </span>
                <div>
                  <p className="text-sm font-medium text-navy-900">Muốn hiểu rõ hơn về quyết định này?</p>
                  <p className="text-xs text-muted-foreground">
                    Hỏi AI Coach về cách cân đối ngân sách để mua mà không ảnh hưởng mục tiêu.
                  </p>
                </div>
              </div>
              <Button variant="outline" size="sm" asChild>
                <Link href="/dashboard/coach">
                  Hỏi Coach
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="Ghi nhận giao dịch mua?"
        description={`Giao dịch ${formatCurrency(
          numericPrice,
        )} cho ${product.name} sẽ được thêm vào sổ giao dịch và số dư khả dụng sẽ giảm tương ứng.`}
        confirmLabel="Ghi nhận đã mua"
        loading={recording}
        onConfirm={() => void handleRecord()}
      />
    </div>
  );
}
