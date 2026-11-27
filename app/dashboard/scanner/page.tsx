"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ImagePlus,
  Info,
  Loader2,
  RotateCcw,
  ScanLine,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import type { ScanResult } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { scannerService } from "@/services/scanner.service";
import { USE_MOCK_API } from "@/services/api";
import { saveLastScan, readLastScan } from "@/lib/scanned-product";
import { formatCurrency } from "@/lib/format";
import { cn } from "@/lib/utils";

const SCAN_STEPS = [
  "Nhận diện khung hình sản phẩm",
  "Trích xuất thương hiệu & thông số",
  "Đối chiếu danh mục và giá thị trường",
];

export default function ScannerPage() {
  const { snapshot } = useFinance();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [manualName, setManualName] = useState("");
  const [price, setPrice] = useState("");
  const [scanning, setScanning] = useState(false);
  const [step, setStep] = useState(0);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [dragging, setDragging] = useState(false);

  const suggestions = scannerService.getCatalog().slice(0, 4);

  useEffect(() => {
    const previous = readLastScan();
    if (previous) setResult(previous);
  }, []);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const acceptFile = (next: File | undefined) => {
    if (!next) return;
    if (!next.type.startsWith("image/")) {
      toast.error("Vui lòng chọn tệp hình ảnh (JPG, PNG, WebP).");
      return;
    }
    if (next.size > 8 * 1024 * 1024) {
      toast.error("Hình ảnh tối đa 8MB.");
      return;
    }
    setFile(next);
    setResult(null);
  };

  const handleScan = async () => {
    if (!file && !manualName.trim()) {
      toast.error("Hãy tải ảnh sản phẩm hoặc nhập tên sản phẩm.");
      return;
    }
    setScanning(true);
    setResult(null);
    setStep(0);
    const timer = window.setInterval(() => {
      setStep((current) => Math.min(current + 1, SCAN_STEPS.length - 1));
    }, 620);

    try {
      const scanned = await scannerService.scan({
        file,
        name: manualName.trim() || undefined,
        price: Number(price.replace(/[^\d]/g, "")) || undefined,
      });
      setResult(scanned);
      saveLastScan(scanned);
      toast.success(`Đã nhận diện: ${scanned.product.name}`);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Quét sản phẩm thất bại.");
    } finally {
      window.clearInterval(timer);
      setScanning(false);
    }
  };

  const reset = () => {
    setFile(null);
    setManualName("");
    setPrice("");
    setResult(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  if (!snapshot) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="AI Product Scanner"
        title="Scan sản phẩm"
        description="Tải ảnh hoặc nhập tên món đồ bạn đang cân nhắc. FinPilot nhận diện sản phẩm và chuẩn bị phân tích BUY / WAIT / AVOID."
        actions={
          <Button variant="outline" asChild>
            <Link href="/dashboard/purchase">
              Mở Purchase Coach
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        }
      />

      <div className="grid gap-5 lg:grid-cols-[1.05fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Ảnh hoặc thông tin sản phẩm</CardTitle>
            <CardDescription>
              Kéo thả ảnh chụp sản phẩm, hoặc nhập nhanh tên và giá nếu bạn đã biết.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div
              role="button"
              tabIndex={0}
              onClick={() => inputRef.current?.click()}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
              }}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                acceptFile(event.dataTransfer.files?.[0]);
              }}
              className={cn(
                "relative flex min-h-[220px] cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed p-6 text-center transition-colors",
                dragging
                  ? "border-brand-400 bg-brand-50"
                  : "border-border bg-muted/30 hover:border-brand-300 hover:bg-brand-50/40",
              )}
            >
              {preview ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={preview}
                    alt="Ảnh sản phẩm đã tải lên"
                    className="absolute inset-0 h-full w-full object-cover"
                  />
                  <div className="absolute inset-0 bg-navy-950/35" />
                  <div className="relative flex flex-col items-center gap-2 text-white">
                    <ImagePlus className="h-6 w-6" />
                    <p className="text-sm font-medium">{file?.name}</p>
                    <p className="text-xs text-white/70">Nhấn để chọn ảnh khác</p>
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      className="mt-1"
                      onClick={(event) => {
                        event.stopPropagation();
                        reset();
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Xoá ảnh
                    </Button>
                  </div>
                </>
              ) : (
                <>
                  <span className="grid h-14 w-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-card">
                    <Upload className="h-6 w-6" />
                  </span>
                  <p className="mt-4 text-sm font-medium text-navy-900">
                    Kéo thả ảnh vào đây hoặc nhấn để chọn
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Hỗ trợ JPG, PNG, WebP · tối đa 8MB
                  </p>
                </>
              )}
            </div>

            <input
              ref={inputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(event) => acceptFile(event.target.files?.[0])}
            />

            <div className="flex items-center gap-3">
              <div className="h-px flex-1 bg-border" />
              <span className="text-[11px] uppercase tracking-wide text-muted-foreground">
                hoặc nhập thủ công
              </span>
              <div className="h-px flex-1 bg-border" />
            </div>

            <div className="grid gap-4 sm:grid-cols-[1.4fr_1fr]">
              <div className="space-y-2">
                <Label htmlFor="scan-name">Tên sản phẩm</Label>
                <Input
                  id="scan-name"
                  value={manualName}
                  onChange={(event) => setManualName(event.target.value)}
                  placeholder="Ví dụ: iPhone 16 Pro Max"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="scan-price">Giá (₫, tuỳ chọn)</Label>
                <Input
                  id="scan-price"
                  value={price ? new Intl.NumberFormat("vi-VN").format(Number(price)) : ""}
                  onChange={(event) => setPrice(event.target.value.replace(/[^\d]/g, ""))}
                  placeholder="0"
                  inputMode="numeric"
                  className="num"
                />
              </div>
            </div>

            <Button className="w-full" size="lg" onClick={() => void handleScan()} disabled={scanning}>
              {scanning ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Đang quét sản phẩm…
                </>
              ) : (
                <>
                  <ScanLine className="h-4 w-4" />
                  Quét sản phẩm
                </>
              )}
            </Button>

            <div>
              <p className="mb-2 text-xs font-medium text-muted-foreground">Thử nhanh với sản phẩm mẫu</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {suggestions.map((product) => (
                  <button
                    key={product.id}
                    type="button"
                    onClick={() => {
                      setManualName(product.name);
                      setPrice(String(product.price));
                      setFile(null);
                      setResult(null);
                    }}
                    className="flex items-center gap-2 rounded-xl border border-border bg-white px-3 py-2 text-left text-xs transition-colors hover:border-brand-300 hover:bg-brand-50/50"
                  >
                    <span className="text-base" aria-hidden>
                      {product.emoji}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium text-navy-800">{product.name}</span>
                      <span className="num block text-[11px] text-muted-foreground">
                        {formatCurrency(product.price)}
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <p className="flex items-start gap-2 rounded-xl bg-muted/60 px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {USE_MOCK_API
                ? "Bản demo mô phỏng nhận diện sản phẩm bằng dữ liệu mẫu. Chưa gọi AI hay dịch vụ ngoài nào."
                : "Ảnh được gửi tới máy chủ FinPilot để Gemini trích xuất thông tin sản phẩm. Quyết định mua được tính riêng bằng công thức tài chính."}
            </p>
          </CardContent>
        </Card>

        <div className="space-y-5">
          {scanning && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-brand-600" />
                  Đang phân tích hình ảnh
                </CardTitle>
                <CardDescription>Quá trình mô phỏng mất khoảng 2 giây</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {SCAN_STEPS.map((label, index) => {
                  const done = index < step;
                  const current = index === step;
                  return (
                    <div
                      key={label}
                      className={cn(
                        "flex items-center gap-3 rounded-xl border px-3.5 py-3 text-sm transition-colors",
                        done || current
                          ? "border-brand-100 bg-brand-50/60 text-navy-800"
                          : "border-border bg-white text-muted-foreground",
                      )}
                    >
                      <span
                        className={cn(
                          "grid h-7 w-7 place-items-center rounded-full",
                          done
                            ? "bg-emerald-100 text-emerald-600"
                            : current
                              ? "bg-brand-100 text-brand-600"
                              : "bg-muted text-muted-foreground",
                        )}
                      >
                        {done ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : current ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <span className="text-[11px]">{index + 1}</span>
                        )}
                      </span>
                      {label}
                    </div>
                  );
                })}
                <Progress value={((step + 1) / SCAN_STEPS.length) * 100} className="mt-2" />
              </CardContent>
            </Card>
          )}

          {result && !scanning && (
            <Card className="overflow-hidden">
              <div className="h-1.5 w-full bg-gradient-to-r from-brand-500 via-brand-400 to-sky-300" />
              <CardHeader className="flex-row items-start justify-between space-y-0">
                <div>
                  <CardTitle>Đã nhận diện sản phẩm</CardTitle>
                  <CardDescription>
                    {result.source === "image" ? "Từ hình ảnh bạn tải lên" : "Từ thông tin nhập tay"}
                  </CardDescription>
                </div>
                <Badge variant="success" className="gap-1">
                  <Sparkles className="h-3 w-3" />
                  {Math.round(result.confidence * 100)}% tin cậy
                </Badge>
              </CardHeader>
              <CardContent className="space-y-5">
                <div className="flex items-center gap-4">
                  <span className="grid h-16 w-16 shrink-0 place-items-center rounded-2xl bg-muted text-3xl">
                    {result.product.emoji}
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs text-muted-foreground">{result.product.brand}</p>
                    <p className="truncate text-base font-semibold text-navy-900">
                      {result.product.name}
                    </p>
                    <p className="num mt-1 text-lg font-semibold text-brand-700">
                      {formatCurrency(result.product.price)}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Badge variant="secondary">{result.product.categoryLabel}</Badge>
                  <Badge variant={result.product.intent === "need" ? "warning" : "outline"}>
                    {result.product.intent === "need" ? "Nhu cầu thiết yếu" : "Mong muốn"}
                  </Badge>
                </div>

                <div>
                  <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                    <span>Độ tin cậy nhận diện</span>
                    <span className="font-medium text-navy-700">
                      {Math.round(result.confidence * 100)}%
                    </span>
                  </div>
                  <Progress value={result.confidence * 100} className="mt-1.5" />
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {result.attributes.map((attribute) => (
                    <div key={attribute.label} className="rounded-xl bg-muted/50 px-3 py-2.5">
                      <p className="text-[10px] uppercase tracking-wide text-muted-foreground">
                        {attribute.label}
                      </p>
                      <p className="mt-0.5 truncate text-xs font-medium text-navy-800">
                        {attribute.value}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="rounded-xl border border-border bg-muted/30 px-3.5 py-3 text-xs leading-relaxed text-muted-foreground">
                  {result.product.description}
                </div>

                <div className="flex flex-col gap-2 sm:flex-row">
                  <Button className="flex-1 justify-between" asChild>
                    <Link href="/dashboard/purchase">
                      Phân tích khả năng mua
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </Button>
                  <Button variant="outline" onClick={reset}>
                    <RotateCcw className="h-4 w-4" />
                    Quét lại
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          {!result && !scanning && (
            <Card className="border-dashed">
              <CardContent className="flex flex-col items-center justify-center px-6 py-16 text-center">
                <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-brand-600">
                  <ScanLine className="h-6 w-6" />
                </span>
                <h3 className="mt-4 text-base font-semibold text-navy-900">
                  Kết quả sẽ xuất hiện ở đây
                </h3>
                <p className="mt-1.5 max-w-xs text-sm leading-relaxed text-muted-foreground">
                  FinPilot sẽ hiển thị tên sản phẩm, thương hiệu, giá tham khảo và độ tin cậy nhận diện.
                </p>
                {result === null && (
                  <p className="mt-4 rounded-full bg-muted px-3 py-1 text-[11px] text-muted-foreground">
                    Gợi ý: chọn một sản phẩm mẫu ở cột bên trái
                  </p>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
