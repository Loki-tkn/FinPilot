import type { FinanceSnapshot } from "@/types";
import { buildOverview, goalProgress, goalRemaining } from "./finance";
import { formatCurrency, formatPercent, monthsUntil } from "./format";

export interface FinanceInsight {
  id: string;
  tone: "success" | "warning" | "info";
  title: string;
  description: string;
  href: string;
  cta: string;
}

export function buildInsights(snapshot: FinanceSnapshot): FinanceInsight[] {
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
  );
  const insights: FinanceInsight[] = [];
  const target = snapshot.profile.settings.savingsTargetPercent;

  insights.push({
    id: "savings",
    tone: overview.savingsRate >= target ? "success" : "warning",
    title:
      overview.savingsRate >= target
        ? `Bạn đang tiết kiệm ${formatPercent(overview.savingsRate)} thu nhập`
        : `Tỷ lệ tiết kiệm đang dưới mục tiêu ${formatPercent(target)}`,
    description:
      overview.savingsRate >= target
        ? `Tháng này bạn giữ lại được ${formatCurrency(
            overview.monthlyNet,
          )}. Hãy chuyển ngay vào quỹ mục tiêu trước khi chi tiêu.`
        : `Bạn cần thêm khoảng ${formatCurrency(
            Math.max(
              0,
              (overview.monthlyIncome * target) / 100 - overview.monthlyNet,
            ),
          )} tiết kiệm trong tháng này để đạt mục tiêu ${formatPercent(target)}.`,
    href: "/dashboard/coach",
    cta: "Hỏi Coach",
  });

  const top = overview.spendingByCategory[0];
  if (top) {
    insights.push({
      id: "top-category",
      tone: top.share > 35 ? "warning" : "info",
      title: `${top.label} chiếm ${formatPercent(top.share)} chi tiêu tháng`,
      description:
        top.share > 35
          ? `Đã chi ${formatCurrency(
              top.amount,
            )} cho ${top.label.toLowerCase()}. Giảm 10% danh mục này sẽ tiết kiệm thêm ${formatCurrency(
              Math.round(top.amount * 0.1),
            )}/tháng.`
          : `Chi tiêu cho ${top.label.toLowerCase()} là ${formatCurrency(
              top.amount,
            )}, vẫn trong vùng hợp lý so với thu nhập.`,
      href: "/dashboard/transactions",
      cta: "Xem giao dịch",
    });
  }

  const upcoming = overview.upcomingGoal;
  if (upcoming) {
    const remaining = goalRemaining(upcoming);
    const months = monthsUntil(upcoming.deadline);
    insights.push({
      id: "goal",
      tone: "info",
      title: `${upcoming.name} còn ${formatCurrency(remaining)}`,
      description: `Mục tiêu đạt ${goalProgress(upcoming)}% và còn ${months} tháng. Mức góp ${formatCurrency(
        upcoming.monthlyContribution,
      )}/tháng sẽ hoàn thành sau khoảng ${Math.ceil(
        remaining / Math.max(upcoming.monthlyContribution, 1),
      )} tháng.`,
      href: "/dashboard/goals",
      cta: "Xem mục tiêu",
    });
  }

  return insights;
}
