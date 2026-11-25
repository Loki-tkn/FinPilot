"use client";

import { useEffect, useState } from "react";
import { Loader2, TrendingDown, TrendingUp } from "lucide-react";
import { toast } from "sonner";
import type { Transaction, TransactionCategory, TransactionInput, TransactionType } from "@/types";
import { CATEGORY_MAP, EXPENSE_CATEGORIES, INCOME_CATEGORIES } from "@/mocks/categories";
import { useFinance } from "@/components/providers/finance-provider";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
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
import { formatCurrency, todayISO } from "@/lib/format";
import { cn } from "@/lib/utils";

interface TransactionFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  transaction?: Transaction | null;
}

export function TransactionFormDialog({
  open,
  onOpenChange,
  transaction,
}: TransactionFormDialogProps) {
  const { addTransaction, updateTransaction } = useFinance();
  const [type, setType] = useState<TransactionType>("expense");
  const [title, setTitle] = useState("");
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState<TransactionCategory>("food");
  const [date, setDate] = useState(todayISO());
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setType(transaction?.type ?? "expense");
    setTitle(transaction?.title ?? "");
    setAmount(transaction ? String(transaction.amount) : "");
    setCategory(transaction?.category ?? "food");
    setDate(transaction?.date ?? todayISO());
    setNote(transaction?.note ?? "");
    setError(null);
  }, [open, transaction]);

  const numericAmount = Number(amount.replace(/[^\d]/g, ""));
  const isEditing = Boolean(transaction);

  const handleTypeChange = (next: TransactionType) => {
    setType(next);
    setCategory(next === "income" ? "salary" : "food");
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (title.trim().length < 2) {
      setError("Vui lòng nhập tên giao dịch (ít nhất 2 ký tự).");
      return;
    }
    if (!numericAmount || numericAmount <= 0) {
      setError("Số tiền phải lớn hơn 0.");
      return;
    }
    if (!date) {
      setError("Vui lòng chọn ngày giao dịch.");
      return;
    }

    const input: TransactionInput = {
      title: title.trim(),
      amount: numericAmount,
      type,
      category,
      date,
      note: note.trim() || undefined,
      merchant: transaction?.merchant ?? title.trim(),
    };

    setSubmitting(true);
    setError(null);
    try {
      if (transaction) {
        await updateTransaction(transaction.id, input);
        toast.success("Đã cập nhật giao dịch.");
      } else {
        await addTransaction(input);
        toast.success("Đã thêm giao dịch mới.");
      }
      onOpenChange(false);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Không lưu được giao dịch.";
      setError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  };

  const categories = type === "income" ? INCOME_CATEGORIES : EXPENSE_CATEGORIES;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{isEditing ? "Sửa giao dịch" : "Thêm giao dịch"}</DialogTitle>
          <DialogDescription>
            Ghi lại một khoản thu hoặc chi để FinPilot cập nhật số dư và phân tích ngay lập tức.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-2 rounded-xl bg-muted p-1">
            {(
              [
                { value: "expense", label: "Chi tiêu", icon: TrendingDown },
                { value: "income", label: "Thu nhập", icon: TrendingUp },
              ] as const
            ).map((option) => {
              const Icon = option.icon;
              return (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => handleTypeChange(option.value)}
                  className={cn(
                    "flex items-center justify-center gap-2 rounded-lg py-2 text-sm font-medium transition-all",
                    type === option.value
                      ? "bg-white text-navy-900 shadow-sm"
                      : "text-muted-foreground hover:text-navy-700",
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {option.label}
                </button>
              );
            })}
          </div>

          <div className="space-y-2">
            <Label htmlFor="txn-title">Tên giao dịch</Label>
            <Input
              id="txn-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Ví dụ: Bách Hóa Xanh, Lương tháng 11…"
              autoFocus
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="txn-amount">Số tiền (₫)</Label>
              <Input
                id="txn-amount"
                value={numericAmount ? new Intl.NumberFormat("vi-VN").format(numericAmount) : ""}
                onChange={(event) => setAmount(event.target.value.replace(/[^\d]/g, ""))}
                placeholder="0"
                inputMode="numeric"
                className="num"
              />
              {numericAmount > 0 && (
                <p className="text-[11px] text-muted-foreground">
                  {formatCurrency(numericAmount)}
                </p>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="txn-date">Ngày</Label>
              <Input
                id="txn-date"
                type="date"
                value={date}
                max={todayISO()}
                onChange={(event) => setDate(event.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Danh mục</Label>
            <Select
              value={category}
              onValueChange={(value) => setCategory(value as TransactionCategory)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {categories.map((categoryId) => (
                  <SelectItem key={categoryId} value={categoryId}>
                    {CATEGORY_MAP[categoryId].label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="txn-note">Ghi chú (tuỳ chọn)</Label>
            <Textarea
              id="txn-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Thêm ghi chú cho giao dịch này…"
              rows={2}
            />
          </div>

          {error && (
            <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>
          )}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={submitting}
            >
              Huỷ
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {isEditing ? "Lưu thay đổi" : "Thêm giao dịch"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
