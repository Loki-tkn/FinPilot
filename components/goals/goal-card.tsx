"use client";

import { CalendarClock, CheckCircle2, MoreHorizontal, Pencil, Plus, Trash2, TrendingUp } from "lucide-react";
import type { Goal } from "@/types";
import { DynamicIcon } from "@/components/shared/dynamic-icon";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { GOAL_COLOR_STYLES } from "@/lib/goal-options";
import { getGoalOutlook } from "@/lib/goals";
import { formatCurrency, formatDate, monthsUntil } from "@/lib/format";

interface GoalCardProps {
  goal: Goal;
  onEdit: (goal: Goal) => void;
  onContribute: (goal: Goal) => void;
  onDelete: (goal: Goal) => void;
}

export function GoalCard({ goal, onEdit, onContribute, onDelete }: GoalCardProps) {
  const outlook = getGoalOutlook(goal);
  const styles = GOAL_COLOR_STYLES[goal.color];
  const completed = outlook.percent >= 100;
  const monthsLeft = monthsUntil(goal.deadline);

  return (
    <div className="group relative overflow-hidden rounded-2xl border border-border/70 bg-white p-5 shadow-card transition-shadow hover:shadow-float/50">
      <div
        className={`pointer-events-none absolute inset-x-0 top-0 h-24 bg-gradient-to-b ${styles.glow} to-transparent`}
        aria-hidden
      />
      <div className="relative flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl ${styles.icon}`}>
            <DynamicIcon name={goal.icon} className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h3 className="truncate text-base font-semibold text-navy-900">{goal.name}</h3>
            <span className={`mt-1 inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${styles.chip}`}>
              {goal.category}
            </span>
          </div>
        </div>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label={`Thao tác với ${goal.name}`}>
              <MoreHorizontal className="h-4 w-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => onContribute(goal)} disabled={completed}>
              <Plus className="h-4 w-4" />
              Góp thêm tiền
            </DropdownMenuItem>
            <DropdownMenuItem onClick={() => onEdit(goal)}>
              <Pencil className="h-4 w-4" />
              Chỉnh sửa mục tiêu
            </DropdownMenuItem>
            <DropdownMenuItem
              onClick={() => onDelete(goal)}
              className="text-rose-600 focus:text-rose-700"
            >
              <Trash2 className="h-4 w-4" />
              Xoá mục tiêu
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      <div className="relative mt-5">
        <div className="flex items-end justify-between">
          <div>
            <p className="text-[11px] uppercase tracking-wide text-muted-foreground">Đã tích luỹ</p>
            <p className="num mt-0.5 text-xl font-semibold text-navy-900">
              {formatCurrency(goal.savedAmount)}
            </p>
          </div>
          <div className="text-right">
            <p className="text-[11px] text-muted-foreground">Mục tiêu</p>
            <p className="num mt-0.5 text-sm font-medium text-navy-700">
              {formatCurrency(goal.targetAmount)}
            </p>
          </div>
        </div>

        <div className="mt-3 flex items-center gap-2">
          <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
            <div
              className={`h-full rounded-full ${completed ? "bg-emerald-500" : styles.bar}`}
              style={{ width: `${Math.max(outlook.percent, 2)}%` }}
            />
          </div>
          <span className="num w-9 text-right text-xs font-semibold text-navy-800">
            {outlook.percent}%
          </span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-muted/50 p-3 text-xs">
          <div>
            <p className="text-muted-foreground">Còn thiếu</p>
            <p className="num mt-0.5 font-semibold text-navy-900">
              {formatCurrency(outlook.remaining)}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Góp mỗi tháng</p>
            <p className="num mt-0.5 font-semibold text-navy-900">
              {formatCurrency(goal.monthlyContribution)}
            </p>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <CalendarClock className="h-3.5 w-3.5" />
            {formatDate(goal.deadline)} · còn {monthsLeft} tháng
          </span>
          {completed ? (
            <Badge variant="success" className="gap-1">
              <CheckCircle2 className="h-3 w-3" />
              Hoàn thành
            </Badge>
          ) : outlook.onTrack ? (
            <Badge variant="success" className="gap-1">
              <TrendingUp className="h-3 w-3" />
              Đúng tiến độ
            </Badge>
          ) : (
            <Badge variant="warning" className="gap-1">
              <TrendingUp className="h-3 w-3" />
              Cần thêm {formatCurrency(Math.max(0, outlook.neededPerMonth - goal.monthlyContribution))}/tháng
            </Badge>
          )}
        </div>

        <Button
          variant="outline"
          size="sm"
          className="mt-4 w-full"
          onClick={() => onContribute(goal)}
          disabled={completed}
        >
          <Plus className="h-3.5 w-3.5" />
          {completed ? "Đã đạt mục tiêu" : "Góp thêm vào mục tiêu"}
        </Button>
      </div>
    </div>
  );
}
