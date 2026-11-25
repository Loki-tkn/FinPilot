"use client";

import { useEffect, useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { toast } from "sonner";
import type { Goal, GoalColor, GoalInput } from "@/types";
import { GOAL_CATEGORIES } from "@/mocks/goals";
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
import { GOAL_COLOR_OPTIONS, GOAL_COLOR_STYLES, GOAL_ICON_OPTIONS } from "@/lib/goal-options";
import { DynamicIcon } from "@/components/shared/dynamic-icon";
import { cn } from "@/lib/utils";

interface GoalFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  goal?: Goal | null;
}

function defaultDeadline(): string {
  const date = new Date();
  date.setMonth(date.getMonth() + 6);
  return date.toISOString().slice(0, 10);
}

function formatInput(value: string): string {
  const digits = value.replace(/[^\d]/g, "");
  return digits ? new Intl.NumberFormat("vi-VN").format(Number(digits)) : "";
}

function digits(value: string): number {
  return Number(value.replace(/[^\d]/g, "")) || 0;
}

export function GoalFormDialog({ open, onOpenChange, goal }: GoalFormDialogProps) {
  const { addGoal, updateGoal } = useFinance();
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [saved, setSaved] = useState("");
  const [contribution, setContribution] = useState("");
  const [deadline, setDeadline] = useState(defaultDeadline());
  const [category, setCategory] = useState(GOAL_CATEGORIES[0]);
  const [color, setColor] = useState<GoalColor>("blue");
  const [icon, setIcon] = useState<string>("PiggyBank");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(goal?.name ?? "");
    setTarget(goal ? String(goal.targetAmount) : "");
    setSaved(goal ? String(goal.savedAmount) : "");
    setContribution(goal ? String(goal.monthlyContribution) : "1000000");
    setDeadline(goal?.deadline ?? defaultDeadline());
    setCategory(goal?.category ?? GOAL_CATEGORIES[0]);
    setColor(goal?.color ?? "blue");
    setIcon(goal?.icon ?? "PiggyBank");
    setNote(goal?.note ?? "");
    setError(null);
  }, [open, goal]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const targetAmount = digits(target);
    const savedAmount = digits(saved);
    const monthly = digits(contribution);

    if (name.trim().length < 2) {
      setError("Vui lòng nhập tên mục tiêu (ít nhất 2 ký tự).");
      return;
    }
    if (targetAmount <= 0) {
      setError("Số tiền mục tiêu phải lớn hơn 0.");
      return;
    }
    if (savedAmount > targetAmount) {
      setError("Số tiền đã tích luỹ không thể lớn hơn mục tiêu.");
      return;
    }
    if (!deadline) {
      setError("Vui lòng chọn hạn hoàn thành.");
      return;
    }

    const input: GoalInput = {
      name: name.trim(),
      targetAmount,
      savedAmount,
      monthlyContribution: monthly,
      deadline,
      category,
      color,
      icon,
      note: note.trim() || undefined,
    };

    setSubmitting(true);
    setError(null);
    try {
      if (goal) {
        await updateGoal(goal.id, input);
        toast.success("Đã cập nhật mục tiêu.");
      } else {
        await addGoal(input);
        toast.success("Đã tạo mục tiêu tiết kiệm mới.");
      }
      onOpenChange(false);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Không lưu được mục tiêu.";
      setError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{goal ? "Chỉnh sửa mục tiêu" : "Tạo mục tiêu tiết kiệm"}</DialogTitle>
          <DialogDescription>
            Đặt mục tiêu rõ ràng và mức góp hàng tháng để FinPilot nhắc bạn giữ đúng tiến độ.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="goal-name">Tên mục tiêu</Label>
            <Input
              id="goal-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Ví dụ: Du lịch Nhật Bản, Quỹ khẩn cấp…"
              autoFocus
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="goal-target">Số tiền mục tiêu (₫)</Label>
              <Input
                id="goal-target"
                value={formatInput(target)}
                onChange={(event) => setTarget(event.target.value)}
                placeholder="0"
                inputMode="numeric"
                className="num"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="goal-saved">Đã tích luỹ (₫)</Label>
              <Input
                id="goal-saved"
                value={formatInput(saved)}
                onChange={(event) => setSaved(event.target.value)}
                placeholder="0"
                inputMode="numeric"
                className="num"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="goal-deadline">Hạn hoàn thành</Label>
              <Input
                id="goal-deadline"
                type="date"
                value={deadline}
                onChange={(event) => setDeadline(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="goal-monthly">Góp mỗi tháng (₫)</Label>
              <Input
                id="goal-monthly"
                value={formatInput(contribution)}
                onChange={(event) => setContribution(event.target.value)}
                placeholder="0"
                inputMode="numeric"
                className="num"
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Danh mục mục tiêu</Label>
            <Select value={category} onValueChange={setCategory}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {GOAL_CATEGORIES.map((option) => (
                  <SelectItem key={option} value={option}>
                    {option}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label>Màu sắc</Label>
            <div className="flex flex-wrap gap-2">
              {GOAL_COLOR_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-label={option.label}
                  onClick={() => setColor(option.value)}
                  className={cn(
                    "grid h-8 w-8 place-items-center rounded-full ring-offset-2 transition-all",
                    GOAL_COLOR_STYLES[option.value].dot,
                    color === option.value ? "ring-2 ring-navy-900" : "opacity-80 hover:opacity-100",
                  )}
                >
                  {color === option.value && <Check className="h-4 w-4 text-white" />}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <Label>Biểu tượng</Label>
            <div className="flex flex-wrap gap-2">
              {GOAL_ICON_OPTIONS.map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setIcon(option)}
                  className={cn(
                    "grid h-9 w-9 place-items-center rounded-xl border transition-colors",
                    icon === option
                      ? "border-brand-300 bg-brand-50 text-brand-700"
                      : "border-border bg-white text-muted-foreground hover:border-brand-200 hover:text-brand-600",
                  )}
                  aria-label={option}
                >
                  <DynamicIcon name={option} className="h-4 w-4" />
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="goal-note">Ghi chú (tuỳ chọn)</Label>
            <Textarea
              id="goal-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Ví dụ: Tokyo – Kyoto – Osaka, 10 ngày…"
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
              {goal ? "Lưu thay đổi" : "Tạo mục tiêu"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
