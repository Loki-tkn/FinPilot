"use client";

import Link from "next/link";
import { useMemo } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  PiggyBank,
  ReceiptText,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { useFinance } from "@/components/providers/finance-provider";
import { PageHeader } from "@/components/shared/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { StatCard } from "@/components/dashboard/stat-card";
import { CashflowChart } from "@/components/dashboard/cashflow-chart";
import { SpendingBreakdown } from "@/components/dashboard/spending-breakdown";
import { RecentTransactions } from "@/components/dashboard/recent-transactions";
import { GoalProgressList } from "@/components/dashboard/goal-progress-list";
import { InsightList } from "@/components/dashboard/insight-list";
import { buildOverview } from "@/lib/finance";
import { buildInsights } from "@/lib/insights";
import { sortGoalsByDeadline, activeGoals } from "@/lib/goals";
import { formatCurrency, formatPercent } from "@/lib/format";

export default function DashboardPage() {
  const { snapshot } = useFinance();

  const overview = useMemo(
    () =>
      snapshot
        ? buildOverview(snapshot.profile, snapshot.balance, snapshot.transactions, snapshot.goals)
        : null,
    [snapshot],
  );

  const insights = useMemo(() => (snapshot ? buildInsights(snapshot) : []), [snapshot]);

  if (!snapshot || !overview) return null;

  const firstName = snapshot.profile.name.split(" ").slice(-1)[0];
  const recentTransactions = [...snapshot.transactions]
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 5);
  const topGoals = sortGoalsByDeadline(activeGoals(snapshot.goals)).slice(0, 3);
  const target = snapshot.profile.settings.savingsTargetPercent;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Tổng quan tài chính"
        title={`Xin chào, ${firstName} 👋`}
        description="Đây là bức tranh tài chính của bạn trong tháng này. Mọi con số được cập nhật ngay khi bạn thêm giao dịch hoặc góp quỹ."
        actions={
          <>
            <Button variant="outline" asChild>
              <Link href="/dashboard/scanner">
                <ReceiptText className="h-4 w-4" />
                Scan hóa đơn
              </Link>
            </Button>
            <Button asChild>
              <Link href="/dashboard/coach">
                <Sparkles className="h-4 w-4" />
                Hỏi AI Coach
              </Link>
            </Button>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Số dư khả dụng"
          value={
            snapshot.profile.settings.hiddenBalance
              ? "•••••• ₫"
              : formatCurrency(overview.balance)
          }
          icon={Wallet}
          emphasis
          hint={`Đã dành cho quỹ & mục tiêu: ${formatCurrency(
            overview.balance - overview.safeToSpend,
          )}`}
        />
        <StatCard
          label="Thu nhập tháng này"
          value={formatCurrency(overview.monthlyIncome)}
          icon={TrendingUp}
          accent="emerald"
          trend={overview.incomeChangePercent}
          trendLabel="so với tháng trước"
        />
        <StatCard
          label="Chi tiêu tháng này"
          value={formatCurrency(overview.monthlyExpense)}
          icon={TrendingDown}
          accent="rose"
          trend={overview.expenseChangePercent}
          trendLabel="so với tháng trước"
        />
        <StatCard
          label="Tỷ lệ tiết kiệm"
          value={formatPercent(overview.savingsRate)}
          icon={PiggyBank}
          accent="violet"
          hint={`Mục tiêu ${formatPercent(target)} · ${formatCurrency(overview.monthlyNet)} còn lại`}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle>Dòng tiền 6 tháng</CardTitle>
              <CardDescription>So sánh thu nhập và chi tiêu theo từng tháng</CardDescription>
            </div>
            <div className="hidden items-center gap-4 text-xs text-muted-foreground sm:flex">
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-sm bg-brand-600" /> Thu nhập
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-sm bg-brand-300" /> Chi tiêu
              </span>
            </div>
          </CardHeader>
          <CardContent>
            <CashflowChart data={overview.cashflow} />
            <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl bg-muted/60 px-3 py-2.5 text-xs text-muted-foreground">
              <Sparkles className="h-3.5 w-3.5 text-brand-600" />
              Tháng này bạn giữ lại được{" "}
              <span className="font-semibold text-navy-800">{formatCurrency(overview.monthlyNet)}</span>{" "}
              – tương đương {formatPercent(overview.savingsRate)} thu nhập.
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div>
              <CardTitle>Chi tiêu theo danh mục</CardTitle>
              <CardDescription>Tháng hiện tại</CardDescription>
            </div>
            <Badge variant="secondary">{overview.spendingByCategory.length} danh mục</Badge>
          </CardHeader>
          <CardContent>
            <SpendingBreakdown data={overview.spendingByCategory} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Giao dịch gần đây</CardTitle>
              <CardDescription>5 giao dịch mới nhất của bạn</CardDescription>
            </div>
            <Button variant="ghost" size="sm" asChild>
              <Link href="/dashboard/transactions">
                Tất cả
                <ArrowUpRight className="h-4 w-4" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            <RecentTransactions transactions={recentTransactions} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Mục tiêu tiết kiệm</CardTitle>
              <CardDescription>
                {overview.activeGoals} mục tiêu đang thực hiện
              </CardDescription>
            </div>
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand-600">
              <Target className="h-4 w-4" />
            </span>
          </CardHeader>
          <CardContent>
            <GoalProgressList goals={topGoals} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-brand-600" />
              Gợi ý từ AI Coach
            </CardTitle>
            <CardDescription>Phân tích dựa trên dữ liệu tài chính của bạn</CardDescription>
          </CardHeader>
          <CardContent>
            <InsightList insights={insights} />
          </CardContent>
        </Card>

        <Card className="border-brand-100 bg-gradient-to-b from-brand-50/70 to-white">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-brand-600" />
              Trước khi mua, hãy hỏi FinPilot
            </CardTitle>
            <CardDescription>
              Kiểm tra một món đồ để biết nên mua ngay, chờ thêm hay bỏ qua.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-xl border border-brand-100 bg-white p-4">
              <p className="text-xs text-muted-foreground">Có thể chi tiêu an toàn</p>
              <p className="num mt-1 text-2xl font-semibold text-navy-900">
                {formatCurrency(overview.safeToSpend)}
              </p>
              <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                Sau khi giữ quỹ an toàn {snapshot.profile.settings.safetyBufferMonths} tháng và phần
                góp mục tiêu hàng tháng.
              </p>
            </div>
            <div className="space-y-2">
              <Button className="w-full justify-between" asChild>
                <Link href="/dashboard/purchase">
                  Kiểm tra một món đồ
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button variant="outline" className="w-full justify-between" asChild>
                <Link href="/dashboard/goals">
                  Tăng mức góp mục tiêu
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
