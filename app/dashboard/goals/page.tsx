"use client";

import { useEffect, useMemo, useState } from "react";
import { PiggyBank, Plus, Target, TrendingUp, Wallet } from "lucide-react";
import { toast } from "sonner";
import type { Goal } from "@/types";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/shared/empty-state";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { GoalCard } from "@/components/goals/goal-card";
import { GoalFormDialog } from "@/components/goals/goal-form-dialog";
import { ContributeDialog } from "@/components/goals/contribute-dialog";
import { sortGoalsByDeadline } from "@/lib/goals";
import { formatCurrency, formatPercent } from "@/lib/format";

export default function GoalsPage() {
  const { snapshot, deleteGoal } = useFinance();
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Goal | null>(null);
  const [contributing, setContributing] = useState<Goal | null>(null);
  const [deleting, setDeleting] = useState<Goal | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [highlightId, setHighlightId] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const hl = new URLSearchParams(window.location.search).get("highlight");
    if (hl) setHighlightId(hl);
  }, []);

  const goals = useMemo(
    () => (snapshot ? sortGoalsByDeadline(snapshot.goals) : []),
    [snapshot],
  );

  const summary = useMemo(() => {
    if (!snapshot) return null;
    const saved = snapshot.goals.reduce((sum, goal) => sum + goal.savedAmount, 0);
    const target = snapshot.goals.reduce((sum, goal) => sum + goal.targetAmount, 0);
    const monthly = snapshot.goals.reduce((sum, goal) => sum + goal.monthlyContribution, 0);
    const completed = snapshot.goals.filter((goal) => goal.savedAmount >= goal.targetAmount).length;
    return {
      saved,
      target,
      monthly,
      completed,
      percent: target ? (saved / target) * 100 : 0,
    };
  }, [snapshot]);

  if (!snapshot || !summary) return null;

  const handleDelete = async () => {
    if (!deleting) return;
    setDeleteLoading(true);
    try {
      await deleteGoal(deleting.id);
      toast.success("Đã xoá mục tiêu.");
      setDeleting(null);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "Không xoá được mục tiêu.");
    } finally {
      setDeleteLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Kế hoạch tiết kiệm"
        title="Mục tiêu tài chính"
        description="Biến mong muốn thành kế hoạch có số liệu. Theo dõi tiến độ, góp quỹ và biết mục tiêu nào cần tăng tốc."
        actions={
          <Button
            onClick={() => {
              setEditing(null);
              setFormOpen(true);
            }}
          >
            <Plus className="h-4 w-4" />
            Tạo mục tiêu
          </Button>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">Tổng đã tích luỹ</p>
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand-600">
                <Wallet className="h-4 w-4" />
              </span>
            </div>
            <p className="num mt-3 text-xl font-semibold text-navy-900">
              {formatCurrency(summary.saved)}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              Trên tổng mục tiêu {formatCurrency(summary.target)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">Tiến độ tổng thể</p>
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-emerald-50 text-emerald-600">
                <TrendingUp className="h-4 w-4" />
              </span>
            </div>
            <p className="num mt-3 text-xl font-semibold text-navy-900">
              {formatPercent(summary.percent)}
            </p>
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
              <div className="h-full rounded-full bg-emerald-500" style={{ width: `${summary.percent}%` }} />
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">Góp mỗi tháng</p>
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-violet-50 text-violet-600">
                <PiggyBank className="h-4 w-4" />
              </span>
            </div>
            <p className="num mt-3 text-xl font-semibold text-navy-900">
              {formatCurrency(summary.monthly)}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              Cho {snapshot.goals.length} mục tiêu
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <p className="text-xs text-muted-foreground">Đã hoàn thành</p>
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-amber-50 text-amber-600">
                <Target className="h-4 w-4" />
              </span>
            </div>
            <p className="num mt-3 text-xl font-semibold text-navy-900">
              {summary.completed}/{snapshot.goals.length}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              {summary.completed > 0
                ? "Tuyệt vời, hãy đặt mục tiêu mới!"
                : "Mục tiêu đầu tiên đang chờ bạn"}
            </p>
          </CardContent>
        </Card>
      </div>

      {goals.length > 0 ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {goals.map((goal) => (
              <div
              key={goal.id}
              className = {
              highlightId === goal.id
              ? "rounded-2xl ring-2 ring-brand-500 ring-offset-2"
              : undefined
              }
            >
          <GoalCard
            goal={goal}
            onEdit={(item) => {
              setEditing(item);
              setFormOpen(true);
            }}
            onContribute={(item) => setContributing(item)}
            onDelete={(item) => setDeleting(item)}
          />
        </div>
      ))}
    </div>
  ) : (
    <EmptyState
      icon={Target}
      title="Chưa có mục tiêu nào"
      description="Tạo mục tiêu đầu tiên để FinPilot giúp bạn tính toán mức góp và nhắc tiến độ."
      action={
        <Button
          onClick={() => {
            setEditing(null);
            setFormOpen(true);
          }}
        >
          <Plus className="h-4 w-4" />
          Tạo mục tiêu
        </Button>
      }
    />
  )
}

      <GoalFormDialog open={formOpen} onOpenChange={setFormOpen} goal={editing} />
      <ContributeDialog
        goal={contributing}
        open={Boolean(contributing)}
        onOpenChange={(open) => !open && setContributing(null)}
      />
      <ConfirmDialog
        open={Boolean(deleting)}
        onOpenChange={(open) => !open && setDeleting(null)}
        title="Xoá mục tiêu?"
        description={
          deleting
            ? `Mục tiêu "${deleting.name}" và tiến độ tích luỹ ${formatCurrency(
                deleting.savedAmount,
              )} sẽ bị xoá khỏi kế hoạch. Số dư tài khoản không thay đổi.`
            : ""
        }
        confirmLabel="Xoá mục tiêu"
        destructive
        loading={deleteLoading}
        onConfirm={() => void handleDelete()}
      />
    </div >
  );
}
