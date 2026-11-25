"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import type { Goal } from "@/types";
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
import { formatCurrency } from "@/lib/format";
import { goalRemaining } from "@/lib/finance";

const QUICK_AMOUNTS = [500_000, 1_000_000, 2_000_000, 5_000_000];

interface ContributeDialogProps {
  goal: Goal | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function ContributeDialog({ goal, open, onOpenChange }: ContributeDialogProps) {
  const { snapshot, contributeToGoal } = useFinance();
  const [amount, setAmount] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setAmount("");
    setError(null);
  }, [open, goal]);

  if (!goal || !snapshot) return null;

  const numeric = Number(amount.replace(/[^\d]/g, "")) || 0;
  const remaining = goalRemaining(goal);
  const newSaved = Math.min(goal.targetAmount, goal.savedAmount + numeric);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (numeric <= 0) {
      setError("Nhập số tiền bạn muốn góp.");
      return;
    }
    if (numeric > snapshot.balance) {
      setError("Số dư khả dụng không đủ cho khoản góp này.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await contributeToGoal(goal.id, numeric);
      toast.success(`Đã góp ${formatCurrency(numeric)} vào "${goal.name}".`);
      onOpenChange(false);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Không thể góp quỹ.";
      setError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Góp thêm vào mục tiêu</DialogTitle>
          <DialogDescription>
            {goal.name} · còn thiếu {formatCurrency(remaining)} để hoàn thành mục tiêu.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="rounded-xl bg-brand-50/70 p-4">
            <div className="flex items-center justify-between text-xs text-brand-800">
              <span>Đã tích luỹ</span>
              <span className="num font-semibold">
                {formatCurrency(goal.savedAmount)} / {formatCurrency(goal.targetAmount)}
              </span>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-white">
              <div
                className="h-full rounded-full bg-brand-500 transition-all"
                style={{ width: `${Math.min(100, (newSaved / goal.targetAmount) * 100)}%` }}
              />
            </div>
            <p className="mt-2 text-xs text-brand-700">
              Sau khi góp: <span className="num font-semibold">{formatCurrency(newSaved)}</span>
            </p>
          </div>

          <div className="space-y-2">
            <Label htmlFor="contribute-amount">Số tiền góp (₫)</Label>
            <Input
              id="contribute-amount"
              value={numeric ? new Intl.NumberFormat("vi-VN").format(numeric) : ""}
              onChange={(event) => setAmount(event.target.value.replace(/[^\d]/g, ""))}
              placeholder="0"
              inputMode="numeric"
              className="num"
              autoFocus
            />
            <p className="text-[11px] text-muted-foreground">
              Số dư khả dụng: {formatCurrency(snapshot.balance)}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {QUICK_AMOUNTS.map((value) => (
              <Button
                key={value}
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setAmount(String(value))}
                disabled={value > snapshot.balance}
              >
                {value / 1_000_000} triệu
              </Button>
            ))}
          </div>

          {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>}

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={submitting}
            >
              Huỷ
            </Button>
            <Button type="submit" disabled={submitting || numeric <= 0}>
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              Góp vào mục tiêu
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
