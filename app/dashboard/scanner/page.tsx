"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FileText,
  ImagePlus,
  Info,
  Loader2,
  PencilLine,
  ReceiptText,
  RotateCcw,
  ScanLine,
  Trash2,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import type { ReceiptField, ReceiptScanResult, ReceiptSummaryKind, TransactionCategory } from "@/types";
import { CATEGORY_MAP, EXPENSE_CATEGORIES } from "@/mocks/categories";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { scannerService } from "@/services/scanner.service";
import { USE_MOCK_API } from "@/services/api";
import { formatCurrency, todayISO } from "@/lib/format";
import { cn } from "@/lib/utils";

const MAX_BYTES = 8 * 1024 * 1024;
const CURRENCIES = ["VND", "USD", "EUR", "GBP"] as const;

type FieldKey = "merchant" | "date" | "amount" | "currency" | "category";

interface ReviewForm {
  title: string;
  merchant: string;
  date: string;
  amount: string; // digits only, VND
  currency: string;
  category: TransactionCategory | "";
  note: string;
}

interface SavedSummary {
  title: string;
  amount: number;
  category: TransactionCategory;
  date: string;
}

const EMPTY_FORM: ReviewForm = {
  title: "",
  merchant: "",
  date: "",
  amount: "",
  currency: "VND",
  category: "",
  note: "",
};

const SUMMARY_LABELS: Record<ReceiptSummaryKind, string> = {
  subtotal: "Tạm tính",
  discount: "Giảm giá",
  tax: "Thuế",
  service: "Phí dịch vụ",
  paid: "Khách đưa",
  change: "Tiền thừa",
};
const SUMMARY_ORDER: ReceiptSummaryKind[] = ["subtotal", "discount", "tax", "service", "paid", "change"];

function formatAmount(value: number | null, currency: string | null): string {
  if (value === null) return "—";
  if (!currency || currency === "VND") return formatCurrency(value);
  return formatOriginal(value, currency);
}

function formatOriginal(value: number, currency: string): string {
  try {
    return new Intl.NumberFormat("vi-VN", { style: "currency", currency }).format(value);
  } catch {
    return `${value} ${currency}`;
  }
}

function itemsNote(result: ReceiptScanResult): string {
  const lines = result.items.slice(0, 15).map((item) => {
    const qty = item.quantity ? `${item.quantity} × ` : "";
    const amount =
      item.amount === null
        ? ""
        : result.currency.value === "VND"
          ? ` – ${formatCurrency(item.amount)}`
          : ` – ${item.amount}`;
    return `• ${qty}${item.name}${amount}`;
  });
  const header = "Quét từ hóa đơn (OCR).";
  const original =
    result.currency.value && result.currency.value !== "VND" && result.total.value !== null
      ? `\nSố tiền gốc: ${formatOriginal(result.total.value, result.currency.value)}`
      : "";
  return (lines.length ? `${header}${original}\n${lines.join("\n")}` : `${header}${original}`).slice(0, 1000);
}

function formFromResult(result: ReceiptScanResult): ReviewForm {
  const merchant = result.merchant.value ?? "";
  return {
    title: merchant ? `Hóa đơn ${merchant}`.slice(0, 200) : "",
    merchant: merchant.slice(0, 160),
    date: result.date.value ?? "",
    amount: result.amountVnd ? String(result.amountVnd) : "",
    currency: result.currency.value ?? "",
    category: result.category.value ?? "",
    note: itemsNote(result),
  };
}

/** Confidence / review indicator shown next to each extracted field. */
function FieldStatus({
  field,
  edited,
  missingLabel = "Không đọc được",
}: {
  field?: ReceiptField<unknown> | null;
  edited: boolean;
  missingLabel?: string;
}) {
  if (!field) return null;
  if (edited) {
    return (
      <Badge variant="secondary" className="gap-1 text-[10px]">
        <PencilLine className="h-2.5 w-2.5" />
        Đã sửa
      </Badge>
    );
  }
  if (field.value === null) {
    return (
      <Badge variant="destructive" className="text-[10px]">
        {missingLabel}
      </Badge>
    );
  }
  const pct = Math.round(field.confidence * 100);
  return field.needsReview ? (
    <Badge variant="warning" className="gap-1 text-[10px]">
      <AlertTriangle className="h-2.5 w-2.5" />
      Cần kiểm tra · {pct}%
    </Badge>
  ) : (
    <Badge variant="success" className="text-[10px]">
      {pct}% tin cậy
    </Badge>
  );
}

const LOW_OCR_CONFIDENCE = 0.6;

/** Complete OCR output in reading order: numbered lines, confidence, optional box coordinates. */
function RawOcrView({ result }: { result: ReceiptScanResult }) {
  const [showBoxes, setShowBoxes] = useState(false);
  const raw = result.rawOcr;
  if (!raw || raw.lines.length === 0) {
    return (
      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-muted-foreground">
        {result.rawText}
      </pre>
    );
  }
  const boxesByIndex = new Map(raw.boxes.map((box) => [box.index, box]));
  const lowCount = raw.lines.filter((line) => line.confidence < LOW_OCR_CONFIDENCE).length;
  return (
    <div className="mt-2 space-y-2">
      <p className="text-[11px] text-muted-foreground">
        {raw.engine === "paddleocr" ? "PaddleOCR" : raw.engine}
        {raw.models.length > 0 && ` (${raw.models.join(", ")})`} · {raw.lines.length} dòng · {raw.boxes.length} vùng chữ
        · độ tin cậy {Math.round(raw.meanConfidence * 100)}%{raw.seconds != null && ` · ${raw.seconds.toFixed(1)} giây`}
        {lowCount > 0 && ` · ${lowCount} dòng đọc chưa chắc (tô vàng)`}
      </p>
      <div className="flex flex-wrap gap-2">
        {raw.boxes.length > 0 && (
          <button
            type="button"
            className="rounded-md border border-border bg-background px-2 py-1 text-[11px] font-medium text-navy-800 hover:bg-muted"
            onClick={() => setShowBoxes((value) => !value)}
          >
            {showBoxes ? "Ẩn tọa độ vùng chữ" : "Hiện tọa độ vùng chữ"}
          </button>
        )}
        <button
          type="button"
          className="rounded-md border border-border bg-background px-2 py-1 text-[11px] font-medium text-navy-800 hover:bg-muted"
          onClick={() => {
            void navigator.clipboard?.writeText(raw.text).then(
              () => toast.success("Đã sao chép văn bản OCR."),
              () => toast.error("Không sao chép được."),
            );
          }}
        >
          Sao chép văn bản
        </button>
      </div>
      <ol className="max-h-72 space-y-0.5 overflow-auto rounded-lg border border-border bg-background p-2 font-mono text-[11px] leading-relaxed">
        {raw.lines.map((line) => {
          const low = line.confidence < LOW_OCR_CONFIDENCE;
          return (
            <li key={line.index} className={low ? "rounded bg-amber-50 text-amber-900" : "text-navy-800"}>
              <div className="flex gap-2">
                <span className="w-6 shrink-0 select-none text-right text-muted-foreground">{line.index + 1}</span>
                <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">{line.text}</span>
                <span className="shrink-0 select-none text-muted-foreground">{Math.round(line.confidence * 100)}%</span>
              </div>
              {showBoxes &&
                line.boxIndexes.map((index) => {
                  const box = boxesByIndex.get(index);
                  if (!box) return null;
                  return (
                    <div key={index} className="ml-8 flex gap-2 text-[10px] text-muted-foreground">
                      <span className="min-w-0 flex-1 truncate">“{box.text}”</span>
                      <span className="shrink-0">[{box.bbox.join(", ")}]</span>
                      <span className="w-8 shrink-0 text-right">{Math.round(box.confidence * 100)}%</span>
                    </div>
                  );
                })}
            </li>
          );
        })}
      </ol>
      {showBoxes && raw.pageWidth && raw.pageHeight && (
        <p className="text-[10px] text-muted-foreground">
          Tọa độ [trái, trên, phải, dưới] theo ảnh đã xử lý {raw.pageWidth}×{raw.pageHeight}px
          {raw.rotation ? `, xoay ${raw.rotation}°` : ""}.
        </p>
      )}
    </div>
  );
}

export default function ScannerPage() {
  const { snapshot, addTransaction } = useFinance();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const [result, setResult] = useState<ReceiptScanResult | null>(null);
  const [reviewing, setReviewing] = useState(false);
  const [form, setForm] = useState<ReviewForm>(EMPTY_FORM);
  const [edited, setEdited] = useState<Set<FieldKey>>(new Set());
  const [reviewConfirmed, setReviewConfirmed] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<keyof ReviewForm, string>>>({});
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<SavedSummary | null>(null);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const fieldFor = (key: FieldKey): ReceiptField<unknown> | null => {
    if (!result) return null;
    if (key === "amount") return result.total;
    return result[key];
  };

  const pendingReview = useMemo(() => {
    if (!result) return [] as FieldKey[];
    const keys: FieldKey[] = ["merchant", "date", "amount", "currency", "category"];
    return keys.filter((key) => {
      const field = fieldFor(key);
      return field?.needsReview && !edited.has(key);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result, edited]);

  const acceptFile = (next: File | undefined) => {
    if (!next) return;
    if (!next.type.startsWith("image/")) {
      toast.error("Vui lòng chọn ảnh hóa đơn (JPG, PNG, WebP). PDF chưa được hỗ trợ.");
      return;
    }
    if (next.size > MAX_BYTES) {
      toast.error("Hình ảnh tối đa 8MB.");
      return;
    }
    setFile(next);
    setScanError(null);
    setSaved(null);
  };

  const resetAll = () => {
    setFile(null);
    setResult(null);
    setScanError(null);
    setReviewing(false);
    setForm(EMPTY_FORM);
    setEdited(new Set());
    setReviewConfirmed(false);
    setErrors({});
    setSaved(null);
    if (inputRef.current) inputRef.current.value = "";
  };

  const startManual = () => {
    setResult(null);
    setScanError(null);
    setForm({ ...EMPTY_FORM, date: todayISO(), note: file ? "Nhập thủ công từ hóa đơn." : "" });
    setEdited(new Set());
    setReviewConfirmed(false);
    setErrors({});
    setSaved(null);
    setReviewing(true);
  };

  const handleScan = async () => {
    if (!file) {
      toast.error("Hãy chọn ảnh hóa đơn trước.");
      return;
    }
    setScanning(true);
    setScanError(null);
    setResult(null);
    setReviewing(false);
    setSaved(null);
    try {
      const scanned = await scannerService.scanReceipt(file);
      setResult(scanned);
      setForm(formFromResult(scanned));
      setEdited(new Set());
      setReviewConfirmed(false);
      setErrors({});
      setReviewing(true);
      if (scanned.reviewFields.length) {
        toast.warning(`Đã đọc hóa đơn. ${scanned.reviewFields.length} trường cần bạn kiểm tra.`);
      } else {
        toast.success("Đã đọc hóa đơn. Hãy kiểm tra lại trước khi lưu.");
      }
    } catch (cause) {
      setScanError(cause instanceof Error ? cause.message : "Không đọc được hóa đơn.");
    } finally {
      setScanning(false);
    }
  };

  const update = (key: keyof ReviewForm, value: string, fieldKey?: FieldKey) => {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
    if (fieldKey) setEdited((current) => new Set(current).add(fieldKey));
  };

  const amountNumber = Number(form.amount.replace(/[^\d]/g, "")) || 0;
  const foreignCurrency = Boolean(form.currency && form.currency !== "VND");
  const currencyOptions = Array.from(
    new Set<string>([...CURRENCIES, ...(result?.currency.value ? [result.currency.value] : [])]),
  );
  // Suggested amounts are only offered as one-click VND values when the receipt is (or may be)
  // in VND and whole numbers; foreign amounts need a user-entered conversion.
  const vndCandidates = (result?.amountCandidates ?? []).filter(
    (candidate) => candidate.value !== null && Number.isInteger(candidate.value),
  );
  const showCandidates =
    !!result &&
    vndCandidates.length > 0 &&
    (result.total.value === null || result.total.needsReview) &&
    !foreignCurrency;
  const summaryRows = result
    ? SUMMARY_ORDER.flatMap((kind) => {
        const field = result.summary?.[kind];
        return field && field.value !== null ? [{ kind, field }] : [];
      })
    : [];

  const validate = (): boolean => {
    const next: Partial<Record<keyof ReviewForm, string>> = {};
    if (!form.title.trim()) next.title = "Nhập tiêu đề giao dịch.";
    if (amountNumber <= 0) next.amount = "Nhập số tiền (VND) lớn hơn 0.";
    if (amountNumber > 100_000_000_000) next.amount = "Số tiền quá lớn.";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(form.date) || Number.isNaN(Date.parse(form.date))) {
      next.date = "Chọn ngày giao dịch hợp lệ.";
    }
    if (!form.category) next.category = "Chọn danh mục.";
    if (!form.currency) next.currency = "Chọn đơn vị tiền tệ của hóa đơn.";
    setErrors(next);
    if (Object.keys(next).length) return false;
    if (pendingReview.length && !reviewConfirmed) {
      toast.error("Hãy kiểm tra các trường được đánh dấu và xác nhận trước khi lưu.");
      return false;
    }
    return true;
  };

  const handleSave = async () => {
    if (!form.category) return;
    setSaving(true);
    try {
      await addTransaction({
        title: form.title.trim(),
        amount: amountNumber,
        type: "expense",
        category: form.category,
        date: form.date,
        merchant: form.merchant.trim() || undefined,
        note: form.note.trim() || undefined,
      });
      setSaved({ title: form.title.trim(), amount: amountNumber, category: form.category, date: form.date });
      setConfirmOpen(false);
      setReviewing(false);
      setResult(null);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      toast.success("Đã lưu giao dịch từ hóa đơn.");
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không lưu được giao dịch.");
    } finally {
      setSaving(false);
    }
  };

  if (!snapshot) return null;

  const reviewClass = (key: FieldKey) => {
    const field = fieldFor(key);
    if (!field || edited.has(key)) return undefined;
    if (field.value === null) return "border-rose-300 bg-rose-50/40 focus-visible:ring-rose-300";
    if (field.needsReview) return "border-amber-300 bg-amber-50/40 focus-visible:ring-amber-300";
    return undefined;
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Smart Receipt Scanner"
        title="Scan hóa đơn"
        description="Chụp hoặc tải ảnh hóa đơn. FinPilot đọc tên cửa hàng, ngày, tổng tiền và danh sách món bằng OCR chạy trên máy chủ của bạn, sau đó bạn kiểm tra và lưu thành giao dịch."
        actions={
          <Button variant="outline" asChild>
            <Link href="/dashboard/transactions">
              Xem giao dịch
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
        }
      />

      <div className="grid gap-5 lg:grid-cols-[0.95fr_1.05fr]">
        <Card className="lg:self-start">
          <CardHeader>
            <CardTitle>Ảnh hóa đơn</CardTitle>
            <CardDescription>
              Chụp thẳng, đủ sáng, thấy rõ dòng tổng tiền. Hỗ trợ hóa đơn tiếng Việt và tiếng Anh.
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
                "relative flex min-h-[260px] cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed p-6 text-center transition-colors",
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
                    alt="Ảnh hóa đơn đã tải lên"
                    className="absolute inset-0 h-full w-full bg-white object-contain"
                  />
                  <div className="absolute inset-x-0 bottom-0 flex flex-col items-center gap-2 bg-navy-950/60 px-3 py-3 text-white">
                    <p className="max-w-full truncate text-sm font-medium">{file?.name}</p>
                    <div className="flex gap-2">
                      <Button type="button" size="sm" variant="secondary">
                        <ImagePlus className="h-3.5 w-3.5" />
                        Chọn ảnh khác
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        onClick={(event) => {
                          event.stopPropagation();
                          resetAll();
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Xoá ảnh
                      </Button>
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <span className="grid h-14 w-14 place-items-center rounded-2xl bg-white text-brand-600 shadow-card">
                    <Upload className="h-6 w-6" />
                  </span>
                  <p className="mt-4 text-sm font-medium text-navy-900">
                    Kéo thả ảnh hóa đơn vào đây hoặc nhấn để chọn
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">JPG, PNG, WebP · tối đa 8MB</p>
                </>
              )}
            </div>

            <input
              ref={inputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp,image/bmp,image/tiff"
              className="hidden"
              onChange={(event) => acceptFile(event.target.files?.[0])}
            />

            <Button className="w-full" size="lg" onClick={() => void handleScan()} disabled={scanning || !file}>
              {scanning ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Đang đọc hóa đơn…
                </>
              ) : (
                <>
                  <ScanLine className="h-4 w-4" />
                  Quét hóa đơn
                </>
              )}
            </Button>

            <Button variant="outline" className="w-full" onClick={startManual} disabled={scanning}>
              <PencilLine className="h-4 w-4" />
              Nhập thủ công
            </Button>

            <p className="flex items-start gap-2 rounded-xl bg-muted/60 px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {USE_MOCK_API
                ? "Chế độ demo không có máy chủ nên không chạy OCR. Bạn vẫn có thể nhập giao dịch thủ công."
                : "Ảnh được đọc bằng PaddleOCR chạy ngay trên máy chủ FinPilot, không gửi tới dịch vụ AI bên ngoài. Quét không tự lưu giao dịch."}
            </p>
          </CardContent>
        </Card>

        <div className="space-y-5">
          {scanning && (
            <Card>
              <CardContent className="flex items-center gap-3 px-6 py-10">
                <Loader2 className="h-5 w-5 animate-spin text-brand-600" />
                <div>
                  <p className="text-sm font-medium text-navy-900">Đang đọc hóa đơn bằng OCR</p>
                  <p className="text-xs text-muted-foreground">
                    Thường mất vài giây; ảnh lớn có thể lâu hơn.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {scanError && !scanning && (
            <Card className="border-rose-200">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-rose-700">
                  <AlertTriangle className="h-4 w-4" />
                  Không đọc được hóa đơn
                </CardTitle>
                <CardDescription className="text-rose-700/90">{scanError}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-2 sm:flex-row">
                <Button variant="outline" onClick={() => inputRef.current?.click()}>
                  <ImagePlus className="h-4 w-4" />
                  Chọn ảnh khác
                </Button>
                <Button onClick={startManual}>
                  <PencilLine className="h-4 w-4" />
                  Nhập thủ công
                </Button>
              </CardContent>
            </Card>
          )}

          {saved && !scanning && (
            <Card className="border-emerald-200">
              <CardContent className="space-y-4 px-6 py-6">
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-600" />
                  <div>
                    <p className="text-sm font-semibold text-navy-900">Đã lưu giao dịch</p>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {saved.title} · <span className="num">{formatCurrency(saved.amount)}</span> ·{" "}
                      {CATEGORY_MAP[saved.category].label} · {saved.date}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Tổng quan, Giao dịch và AI Coach đã dùng số liệu mới.
                    </p>
                  </div>
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Button asChild>
                    <Link href="/dashboard/transactions">
                      Xem trong Giao dịch
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </Button>
                  <Button variant="outline" onClick={resetAll}>
                    <RotateCcw className="h-4 w-4" />
                    Quét hóa đơn khác
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          {reviewing && !scanning && (
            <Card className="overflow-hidden">
              <div className="h-1.5 w-full bg-gradient-to-r from-brand-500 via-brand-400 to-sky-300" />
              <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
                <div>
                  <CardTitle>{result ? "Kiểm tra thông tin hóa đơn" : "Nhập giao dịch thủ công"}</CardTitle>
                  <CardDescription>
                    {result
                      ? "Sửa lại nếu OCR đọc sai. Chỉ những gì bạn xác nhận mới được lưu."
                      : "Điền thông tin từ hóa đơn của bạn."}
                  </CardDescription>
                </div>
                {result && (
                  <Badge variant={result.ocrConfidence >= 0.8 ? "success" : "warning"} className="shrink-0">
                    OCR {Math.round(result.ocrConfidence * 100)}%
                  </Badge>
                )}
              </CardHeader>
              <CardContent className="space-y-4">
                {result && result.warnings.length > 0 && (
                  <ul className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
                    {result.warnings.map((warning) => (
                      <li key={warning} className="flex gap-2">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        {warning}
                      </li>
                    ))}
                  </ul>
                )}

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label htmlFor="rc-merchant">Cửa hàng / người bán</Label>
                    <FieldStatus field={fieldFor("merchant")} edited={edited.has("merchant")} />
                  </div>
                  <Input
                    id="rc-merchant"
                    value={form.merchant}
                    maxLength={160}
                    onChange={(event) => update("merchant", event.target.value, "merchant")}
                    placeholder="Ví dụ: Highlands Coffee"
                    className={reviewClass("merchant")}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="rc-title">Tiêu đề giao dịch</Label>
                  <Input
                    id="rc-title"
                    value={form.title}
                    maxLength={200}
                    onChange={(event) => update("title", event.target.value)}
                    placeholder="Ví dụ: Cà phê sáng"
                  />
                  {errors.title && <p className="text-xs text-rose-600">{errors.title}</p>}
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <Label htmlFor="rc-date">Ngày giao dịch</Label>
                      <FieldStatus field={fieldFor("date")} edited={edited.has("date")} />
                    </div>
                    <Input
                      id="rc-date"
                      type="date"
                      value={form.date}
                      max={todayISO()}
                      onChange={(event) => update("date", event.target.value, "date")}
                      className={reviewClass("date")}
                    />
                    {errors.date && <p className="text-xs text-rose-600">{errors.date}</p>}
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <Label>Đơn vị tiền tệ</Label>
                      <FieldStatus field={fieldFor("currency")} edited={edited.has("currency")} />
                    </div>
                    <Select
                      value={form.currency || undefined}
                      onValueChange={(value) => update("currency", value, "currency")}
                    >
                      <SelectTrigger className={reviewClass("currency")}>
                        <SelectValue placeholder="Chọn đơn vị" />
                      </SelectTrigger>
                      <SelectContent>
                        {currencyOptions.map((code) => (
                          <SelectItem key={code} value={code}>
                            {code}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    {result?.currency.value && result.currency.needsReview && !edited.has("currency") && (
                      <p className="text-[11px] text-muted-foreground">{result.currency.source}</p>
                    )}
                    {errors.currency && <p className="text-xs text-rose-600">{errors.currency}</p>}
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label htmlFor="rc-amount">
                      {foreignCurrency ? "Số tiền đã quy đổi (₫)" : "Tổng tiền (₫)"}
                    </Label>
                    <FieldStatus
                      field={fieldFor("amount")}
                      edited={edited.has("amount")}
                      missingLabel="Không tìm thấy tổng"
                    />
                  </div>
                  <Input
                    id="rc-amount"
                    value={form.amount ? new Intl.NumberFormat("vi-VN").format(Number(form.amount)) : ""}
                    onChange={(event) => update("amount", event.target.value.replace(/[^\d]/g, ""), "amount")}
                    inputMode="numeric"
                    placeholder="0"
                    className={cn("num", reviewClass("amount"))}
                  />
                  {result?.total.value !== null && result?.total.value !== undefined && foreignCurrency && (
                    <p className="text-xs text-muted-foreground">
                      Hóa đơn ghi{" "}
                      <span className="num font-medium text-navy-800">
                        {formatOriginal(result.total.value, form.currency)}
                      </span>
                      . FinPilot lưu bằng VND, hãy nhập số tiền đã quy đổi (không tự đoán tỷ giá).
                    </p>
                  )}
                  {result?.total.source && (
                    <p className="truncate text-[11px] text-muted-foreground">
                      Đọc từ dòng: “{result.total.source}”
                    </p>
                  )}
                  {showCandidates && result && (
                    <div className="space-y-1.5">
                      <p className="text-[11px] text-muted-foreground">
                        Số tiền đọc được trên hóa đơn – chọn nếu đúng với tổng tiền:
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {vndCandidates.map((candidate) => (
                            <button
                              key={`${candidate.value}-${candidate.source}`}
                              type="button"
                              title={candidate.source ?? undefined}
                              onClick={() => update("amount", String(candidate.value), "amount")}
                              className={cn(
                                "num rounded-full border px-2.5 py-1 text-[11px] transition-colors",
                                String(candidate.value) === form.amount
                                  ? "border-brand-400 bg-brand-50 text-brand-700"
                                  : "border-border bg-white text-navy-700 hover:border-brand-300",
                              )}
                            >
                              {formatCurrency(candidate.value ?? 0)}
                            </button>
                          ))}
                      </div>
                    </div>
                  )}
                  {errors.amount && <p className="text-xs text-rose-600">{errors.amount}</p>}
                </div>

                {result && (summaryRows.length > 0 || (result.checks ?? []).length > 0) && (
                  <div className="space-y-2 rounded-xl border border-border bg-muted/30 px-3.5 py-3">
                    <p className="text-xs font-medium text-navy-800">Đối chiếu số tiền trên hóa đơn</p>
                    {summaryRows.length > 0 && (
                      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
                        {summaryRows.map(({ kind, field }) => (
                          <div key={kind} className="flex items-center justify-between gap-2">
                            <dt className="text-muted-foreground">
                              {SUMMARY_LABELS[kind]}
                              {kind === "tax" && result.taxIncluded ? " (đã gồm)" : ""}
                            </dt>
                            <dd className={cn("num font-medium", field.needsReview ? "text-amber-700" : "text-navy-800")}>
                              {formatAmount(field.value, result.currency.value)}
                              {field.needsReview && <span title="Cần kiểm tra"> ⚠</span>}
                            </dd>
                          </div>
                        ))}
                      </dl>
                    )}
                    {(result.checks ?? []).map((check) => (
                      <p
                        key={check.name}
                        className={cn(
                          "flex items-start gap-1.5 text-[11px]",
                          check.status === "ok"
                            ? "text-emerald-700"
                            : check.status === "mismatch"
                              ? "text-amber-800"
                              : "text-muted-foreground",
                        )}
                      >
                        {check.status === "ok" ? (
                          <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0" />
                        ) : check.status === "mismatch" ? (
                          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                        ) : (
                          <Info className="mt-0.5 h-3 w-3 shrink-0" />
                        )}
                        {check.message}
                      </p>
                    ))}
                  </div>
                )}

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <Label>Danh mục</Label>
                    <FieldStatus
                      field={fieldFor("category")}
                      edited={edited.has("category")}
                      missingLabel="Chưa có gợi ý"
                    />
                  </div>
                  <Select
                    value={form.category || undefined}
                    onValueChange={(value) => update("category", value, "category")}
                  >
                    <SelectTrigger className={reviewClass("category")}>
                      <SelectValue placeholder="Chọn danh mục" />
                    </SelectTrigger>
                    <SelectContent>
                      {EXPENSE_CATEGORIES.map((id) => (
                        <SelectItem key={id} value={id}>
                          {CATEGORY_MAP[id].label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {result?.category.value && !edited.has("category") && (
                    <p className="text-[11px] text-muted-foreground">
                      Gợi ý tự động ({result.category.source}). Bạn có thể đổi danh mục khác.
                    </p>
                  )}
                  {errors.category && <p className="text-xs text-rose-600">{errors.category}</p>}
                </div>

                {result && result.items.length > 0 && (
                  <div className="space-y-2">
                    <Label>Món đã mua (đọc được {result.items.length})</Label>
                    <div className="max-h-48 overflow-y-auto rounded-xl border border-border">
                      <table className="w-full text-xs">
                        <tbody>
                          {result.items.map((item, index) => (
                            <tr key={`${item.name}-${index}`} className="border-b border-border/60 last:border-0">
                              <td className="px-3 py-1.5 text-navy-800">
                                {item.quantity ? `${item.quantity} × ` : ""}
                                {item.name}
                                {item.discount ? (
                                  <span className="num ml-1 text-[10px] text-emerald-700">
                                    (giảm {formatAmount(item.discount, result.currency.value)})
                                  </span>
                                ) : null}
                              </td>
                              <td className="num px-3 py-1.5 text-right text-navy-700">
                                {item.amount === null
                                  ? "—"
                                  : result.currency.value === "VND"
                                    ? formatCurrency(item.amount)
                                    : item.amount}
                              </td>
                              <td className="w-10 px-2 py-1.5 text-right text-[10px] text-muted-foreground">
                                {Math.round(item.confidence * 100)}%
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Danh sách món là ước lượng từ OCR và được thêm vào ghi chú; bạn có thể sửa ghi chú.
                    </p>
                  </div>
                )}

                <div className="space-y-2">
                  <Label htmlFor="rc-note">Ghi chú</Label>
                  <Textarea
                    id="rc-note"
                    value={form.note}
                    maxLength={1000}
                    rows={4}
                    onChange={(event) => update("note", event.target.value)}
                  />
                </div>

                {result && (
                  <details className="rounded-xl border border-border bg-muted/30 px-3.5 py-2.5 text-xs">
                    <summary className="flex cursor-pointer items-center gap-2 font-medium text-navy-800">
                      <FileText className="h-3.5 w-3.5" />
                      Văn bản OCR đọc được ({result.languages})
                    </summary>
                    {(result.preprocessing ?? []).length > 0 && (
                      <p className="mt-2 text-[11px] text-muted-foreground">
                        Xử lý ảnh: {(result.preprocessing ?? []).join(" · ")}
                      </p>
                    )}
                    {(result.ocrVariants ?? []).length > 1 && (
                      <p className="mt-1 text-[11px] text-muted-foreground">
                        Đã so sánh {(result.ocrVariants ?? []).length} lần đọc:{" "}
                        {(result.ocrVariants ?? [])
                          .map((v) => `${v.name}${v.chosen ? " ★" : ""} (${v.words} từ, ${Math.round(v.confidence * 100)}%)`)
                          .join(", ")}
                      </p>
                    )}
                    <RawOcrView result={result} />
                  </details>
                )}

                {pendingReview.length > 0 && (
                  <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50/60 px-3.5 py-3 text-xs text-amber-900">
                    <input
                      type="checkbox"
                      className="mt-0.5 h-4 w-4 accent-amber-600"
                      checked={reviewConfirmed}
                      onChange={(event) => setReviewConfirmed(event.target.checked)}
                    />
                    <span>
                      Tôi đã kiểm tra {pendingReview.length} trường được đánh dấu và xác nhận thông tin đúng với hóa đơn.
                    </span>
                  </label>
                )}

                <div className="flex flex-col gap-2 sm:flex-row">
                  <Button
                    className="flex-1"
                    onClick={() => {
                      if (validate()) setConfirmOpen(true);
                    }}
                  >
                    <ReceiptText className="h-4 w-4" />
                    Lưu thành giao dịch
                  </Button>
                  <Button variant="outline" onClick={resetAll}>
                    Huỷ
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          {!reviewing && !scanning && !scanError && !saved && (
            <Card className="border-dashed">
              <CardContent className="flex flex-col items-center justify-center px-6 py-16 text-center">
                <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-brand-600">
                  <ReceiptText className="h-6 w-6" />
                </span>
                <h3 className="mt-4 text-base font-semibold text-navy-900">Thông tin hóa đơn sẽ hiện ở đây</h3>
                <p className="mt-1.5 max-w-xs text-sm leading-relaxed text-muted-foreground">
                  FinPilot đọc cửa hàng, ngày, tổng tiền, đơn vị tiền và danh sách món. Trường nào chưa chắc
                  chắn sẽ được đánh dấu để bạn kiểm tra.
                </p>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="Lưu giao dịch từ hóa đơn?"
        description={`Chi tiêu ${formatCurrency(amountNumber)} – ${form.title.trim()} (${
          form.category ? CATEGORY_MAP[form.category].label : ""
        }, ${form.date}) sẽ được thêm vào sổ giao dịch và số dư sẽ giảm tương ứng.`}
        confirmLabel="Lưu giao dịch"
        loading={saving}
        onConfirm={() => void handleSave()}
      />
    </div>
  );
}
