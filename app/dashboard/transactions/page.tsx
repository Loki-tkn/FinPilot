"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  Loader2,
  Plus,
  ReceiptText,
  Upload,
  Wallet,
} from "lucide-react";
import { toast } from "sonner";
import type { Transaction, TransactionFilters } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/shared/empty-state";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { TransactionFiltersBar } from "@/components/transactions/transaction-filters";
import { TransactionFormDialog } from "@/components/transactions/transaction-form-dialog";
import { TransactionTable } from "@/components/transactions/transaction-table";
import { availableMonths, filterTransactions, sumByType } from "@/lib/finance";
import { formatCurrency } from "@/lib/format";
import { transactionsService } from "@/services/transactions.service";
import { ApiError } from "@/services/api";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const IMPORT_ACCEPT = [
  ".csv",
  "text/csv",
  ".xlsx",
  ".xlsm",
  ".xls",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-excel",
  "application/vnd.ms-excel.sheet.macroEnabled.12",
].join(",");

const COLUMN_LABELS: Record<string, string> = {
  date: "Ngày",
  amount: "Số tiền",
  debit: "Ghi nợ",
  credit: "Ghi có",
  title: "Nội dung",
  merchant: "Đối tác",
  category: "Danh mục",
  type: "Thu/Chi",
  status: "Trạng thái",
  ref: "Mã GD",
};

const DEFAULT_FILTERS: TransactionFilters = {
  search: "",
  type: "all",
  category: "all",
  month: "all",
  sort: "newest",
};

const PAGE_SIZE = 12;

export default function TransactionsPage() {
  const { snapshot, deleteTransaction, refresh } = useFinance();
  const [filters, setFilters] = useState<TransactionFilters>(DEFAULT_FILTERS);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Transaction | null>(null);
  const [deleting, setDeleting] = useState<Transaction | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [highlightId, setHighlightId] = useState<string | null>(null);
  const [passwordPrompt, setPasswordPrompt] = useState<{ file: File; error: string | null } | null>(null);
  const [password, setPassword] = useState("");
  const importRef = useRef<HTMLInputElement>(null);

  const months = useMemo(
    () => (snapshot ? availableMonths(snapshot.transactions) : []),
    [snapshot],
  );

  const filtered = useMemo(() => {
    if (!snapshot) return [];
    const base = filterTransactions(snapshot.transactions, filters);
    if (!highlightId) return base;
    return base.filter((txn) => txn.id === highlightId);
  }, [snapshot, filters, highlightId]);

  const totals = useMemo(() => sumByType(filtered), [filtered]);
  const visible = filtered.slice(0, visibleCount);

  useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [filters]);

  useEffect(() => {
    if (typeof window === "undefined") return;
      const params = new URLSearchParams(window.location.search);
      if (params.get("new") === "1") {
        setEditing(null);
        setFormOpen(true);
        window.history.replaceState(null, "", "/dashboard/transactions");
      }
      const hl = params.get("highlight");
      if (hl) setHighlightId(hl);
    }, []);

  if (!snapshot) return null;

  const handleImport = async (file: File | undefined, password?: string) => {
    if (!file) return;
    setImporting(true);
    try {
      const result = await transactionsService.importCsv(file, password);
      setPasswordPrompt(null);
      await refresh();
      const parts = [`Đã nhập ${result.imported} giao dịch`];
      if (result.duplicates) parts.push(`bỏ qua ${result.duplicates} giao dịch đã nhập trước đó`);
      if (result.skipped) parts.push(`bỏ qua ${result.skipped} dòng lỗi/thất bại`);
      toast.success(`${parts.join(", ")}.`);
      const used = Object.entries(result.columns ?? {})
        .filter(([field]) => field in COLUMN_LABELS)
        .map(([field, column]) => `${COLUMN_LABELS[field]} ← “${column}”`);
      if (used.length) toast.message(`Cột đã dùng: ${used.join(" · ")}`);
      if (result.errors.length > 0) toast.message(result.errors.slice(0, 3).join("\n"));
    } catch (cause) {
      const code = cause instanceof ApiError ? cause.code : undefined;
      if (code === "file_password_required" || code === "file_password_invalid") {
        // Ask for the file password and retry; the password is kept only in this dialog.
        setPasswordPrompt({ file, error: code === "file_password_invalid" ? (cause as Error).message : null });
        setPassword("");
      } else {
        toast.error(cause instanceof Error ? cause.message : "Không nhập được tệp.");
      }
    } finally {
      setImporting(false);
      if (importRef.current) importRef.current.value = "";
    }
  };

  const handleDeleted = async () => {
    if (!deleting) return;
    setDeleteLoading(true);
    try {
      await deleteTransaction(deleting.id);
      toast.success("Đã xoá giao dịch.");
      setDeleting(null);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không xoá được giao dịch.");
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Quản lý dòng tiền"
        title="Giao dịch"
        description="Theo dõi mọi khoản thu chi, lọc theo danh mục hoặc tháng và cập nhật giao dịch chỉ trong vài giây."
        actions={
          <div className="flex flex-wrap gap-2">
            <input
              ref={importRef}
              type="file"
              accept={IMPORT_ACCEPT}
              className="hidden"
              onChange={(event) => void handleImport(event.target.files?.[0])}
            />
            <Button
              variant="outline"
              onClick={() => importRef.current?.click()}
              disabled={importing}
            >
              {importing ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Upload className="h-4 w-4" />
              )}
              Nhập CSV / Excel
            </Button>
            <Button
              onClick={() => {
                setEditing(null);
                setFormOpen(true);
              }}
            >
              <Plus className="h-4 w-4" />
              Thêm giao dịch
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <span className="grid h-11 w-11 place-items-center rounded-xl bg-emerald-50 text-emerald-600">
              <ArrowDownLeft className="h-5 w-5" />
            </span>
            <div>
              <p className="text-xs text-muted-foreground">Tổng thu (đã lọc)</p>
              <p className="num mt-0.5 text-lg font-semibold text-navy-900">
                {formatCurrency(totals.income)}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <span className="grid h-11 w-11 place-items-center rounded-xl bg-rose-50 text-rose-600">
              <ArrowUpRight className="h-5 w-5" />
            </span>
            <div>
              <p className="text-xs text-muted-foreground">Tổng chi (đã lọc)</p>
              <p className="num mt-0.5 text-lg font-semibold text-navy-900">
                {formatCurrency(totals.expense)}
              </p>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex items-center gap-4 p-5">
            <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-50 text-brand-600">
              <Wallet className="h-5 w-5" />
            </span>
            <div>
              <p className="text-xs text-muted-foreground">Chênh lệch</p>
              <p
                className={`num mt-0.5 text-lg font-semibold ${totals.income - totals.expense >= 0 ? "text-emerald-600" : "text-rose-600"
                  }`}
              >
                {totals.income - totals.expense >= 0 ? "+" : "−"}
                {formatCurrency(Math.abs(totals.income - totals.expense))}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="border-b border-border/60 pb-4">
          {highlightId && (
            <div className="mb-3 flex items-center justify-between rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-xs text-brand-800">
              <span>Đang mở giao dịch căn cứ từ Coach (ID: {highlightId.slice(0, 12)})</span>
              <Button
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                onClick={() => {
                  setHighlightId(null);
                  window.history.replaceState(null, "", "/dashboard/transactions");
                }}
              >
                Xem tất cả
              </Button>
            </div>
          )}
          <TransactionFiltersBar
            filters={filters}
            onChange={setFilters}
            months={months}
            resultCount={filtered.length}
            onReset={() => setFilters(DEFAULT_FILTERS)}
          />
        </CardHeader>
        <CardContent className="p-0">
          {visible.length > 0 ? (
            <>
              <TransactionTable
                transactions={visible}
                onEdit={(transaction) => {
                  setEditing(transaction);
                  setFormOpen(true);
                }}
                onDelete={(transaction) => setDeleting(transaction)}
              />
              <div className="flex flex-col items-center justify-between gap-3 border-t border-border/60 px-5 py-4 text-xs text-muted-foreground sm:flex-row">
                <span>
                  Hiển thị {visible.length} / {filtered.length} giao dịch
                </span>
                {visibleCount < filtered.length && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setVisibleCount((count) => count + PAGE_SIZE)}
                  >
                    Xem thêm
                  </Button>
                )}
              </div>
            </>
          ) : (
            <div className="p-5">
              <EmptyState
                icon={ReceiptText}
                title="Không tìm thấy giao dịch"
                description="Thử thay đổi bộ lọc hoặc thêm một giao dịch mới để bắt đầu theo dõi."
                action={
                  <Button
                    variant="outline"
                    onClick={() => {
                      setFilters(DEFAULT_FILTERS);
                    }}
                  >
                    Xoá bộ lọc
                  </Button>
                }
              />
            </div>
          )}
        </CardContent>
      </Card>

      <TransactionFormDialog open={formOpen} onOpenChange={setFormOpen} transaction={editing} />

      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Xoá giao dịch?"
        description={
          deleting
            ? `Giao dịch "${deleting.title}" trị giá ${formatCurrency(
              deleting.amount,
            )} sẽ bị xoá và số dư sẽ được điều chỉnh lại.`
            : ""
        }
        confirmLabel="Xoá giao dịch"
        destructive
        loading={deleteLoading}
        onConfirm={() => void handleDeleted()}
      />

      <Dialog
        open={Boolean(passwordPrompt)}
        onOpenChange={(open) => {
          if (!open && !importing) {
            setPasswordPrompt(null);
            setPassword("");
          }
        }}
      >
        <DialogContent className="max-w-md">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (passwordPrompt && password) void handleImport(passwordPrompt.file, password);
            }}
          >
            <DialogHeader>
              <DialogTitle>Tệp được bảo vệ bằng mật khẩu</DialogTitle>
              <DialogDescription>
                “{passwordPrompt?.file.name}” đã được mã hoá (thường gặp với sao kê ngân hàng và ví điện tử).
                Nhập mật khẩu của tệp để FinPilot đọc dữ liệu. Mật khẩu chỉ dùng để mở tệp lần này, không được lưu.
              </DialogDescription>
            </DialogHeader>
            <div className="mt-4 space-y-2">
              <Label htmlFor="import-password">Mật khẩu tệp</Label>
              <Input
                id="import-password"
                type="password"
                autoComplete="off"
                autoFocus
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              {passwordPrompt?.error && <p className="text-xs text-rose-600">{passwordPrompt.error}</p>}
            </div>
            <DialogFooter className="mt-5">
              <Button
                type="button"
                variant="outline"
                disabled={importing}
                onClick={() => {
                  setPasswordPrompt(null);
                  setPassword("");
                }}
              >
                Huỷ
              </Button>
              <Button type="submit" disabled={importing || !password}>
                {importing && <Loader2 className="h-4 w-4 animate-spin" />}
                Mở và nhập
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
