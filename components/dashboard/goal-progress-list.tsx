import Link from "next/link";
import { ChevronRight, Target } from "lucide-react";
import type { Goal } from "@/types";
import { goalProgress } from "@/lib/finance";
import { formatCurrency, formatDateShort } from "@/lib/format";
import { GOAL_COLOR_STYLES } from "@/lib/goal-options";
import { DynamicIcon } from "@/components/shared/dynamic-icon";

export function GoalProgressList({ goals }: { goals: Goal[] }) {
  if (!goals.length) {
    return (
      <div className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">
        Chưa có mục tiêu nào. Hãy tạo mục tiêu đầu tiên của bạn.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {goals.map((goal) => {
        const percent = goalProgress(goal);
        const styles = GOAL_COLOR_STYLES[goal.color];
        return (
          <div key={goal.id}>
            <div className="flex items-center gap-3">
              <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${styles.icon}`}>
                <DynamicIcon name={goal.icon} className="h-4 w-4" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate text-sm font-medium text-navy-900">{goal.name}</p>
                  <span className="num text-xs font-semibold text-navy-700">{percent}%</span>
                </div>
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  {formatCurrency(goal.savedAmount)} / {formatCurrency(goal.targetAmount)} · hạn{" "}
                  {formatDateShort(goal.deadline)}
                </p>
              </div>
            </div>
            <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-muted">
              <div
                className={`h-full rounded-full ${styles.bar}`}
                style={{ width: `${percent}%` }}
              />
            </div>
          </div>
        );
      })}

      <Link
        href="/dashboard/goals"
        className="inline-flex items-center gap-1 pt-1 text-sm font-medium text-brand-600 transition-colors hover:text-brand-700"
      >
        Quản lý mục tiêu
        <ChevronRight className="h-4 w-4" />
      </Link>
    </div>
  );
}

export function GoalEmptyIcon() {
  return <Target className="h-6 w-6" />;
}
