"use client";

import { Area, AreaChart, ResponsiveContainer } from "recharts";
import { ArrowUpRight, ScanLine, Sparkles, Target } from "lucide-react";
import { SEED_BALANCE, SEED_PROFILE } from "@/mocks/profile";
import { SEED_TRANSACTIONS_MAPPED } from "@/mocks/transactions";
import { SEED_GOALS } from "@/mocks/goals";
import { PRODUCT_CATALOG } from "@/mocks/products";
import { buildOverview, goalProgress } from "@/lib/finance";
import { assessPurchase } from "@/lib/purchase-engine";
import { formatCurrency, formatPercent } from "@/lib/format";

const overview = buildOverview(
  SEED_PROFILE,
  SEED_BALANCE,
  SEED_TRANSACTIONS_MAPPED,
  SEED_GOALS,
);

const chartData = overview.cashflow.map((point) => ({
  label: point.label,
  balance: Math.max(point.income - point.expense, 0),
}));

const demoProduct = PRODUCT_CATALOG[1];
const decision = assessPurchase({
  product: demoProduct,
  price: demoProduct.price,
  profile: SEED_PROFILE,
  balance: SEED_BALANCE,
  transactions: SEED_TRANSACTIONS_MAPPED,
  goals: SEED_GOALS,
});

const featuredGoal = SEED_GOALS[2];
const featuredPercent = goalProgress(featuredGoal);

export function HeroPreview() {
  return (
    <div className="relative mx-auto max-w-[520px] lg:max-w-none">
      <div
        className="absolute -inset-6 -z-10 rounded-[40px] bg-gradient-to-tr from-brand-200/50 via-sky-100/60 to-transparent blur-2xl"
        aria-hidden
      />

      <div className="rounded-[26px] border border-border/80 bg-white p-3.5 shadow-float sm:p-4">
        <div className="flex items-center justify-between border-b border-border/60 px-1 pb-3">
          <div className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-rose-400" />
            <span className="h-2 w-2 rounded-full bg-amber-400" />
            <span className="h-2 w-2 rounded-full bg-emerald-400" />
          </div>
          <span className="rounded-full bg-muted px-2.5 py-0.5 text-[10px] text-muted-foreground">
            app.finpilot.vn/dashboard
          </span>
          <span className="grid h-6 w-6 place-items-center rounded-full bg-navy-900 text-[9px] font-semibold text-white">
            MA
          </span>
        </div>

        <div className="px-1 pt-4">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-[11px] text-muted-foreground">Tổng số dư khả dụng</p>
              <p className="num mt-1 text-2xl font-semibold tracking-tight text-navy-900 sm:text-[28px]">
                {formatCurrency(SEED_BALANCE)}
              </p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-medium text-emerald-700">
              <ArrowUpRight className="h-3 w-3" />
              {formatPercent(overview.savingsRate)} tiết kiệm
            </span>
          </div>

          <div className="mt-4 h-[104px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="heroFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2563eb" stopOpacity={0.28} />
                    <stop offset="100%" stopColor="#2563eb" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <Area
                  type="monotone"
                  dataKey="balance"
                  stroke="#2563eb"
                  strokeWidth={2.5}
                  fill="url(#heroFill)"
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-3 grid grid-cols-3 gap-2">
            {[
              { label: "Thu nhập", value: formatCurrency(overview.monthlyIncome), tone: "text-emerald-600" },
              { label: "Chi tiêu", value: formatCurrency(overview.monthlyExpense), tone: "text-navy-900" },
              { label: "Còn lại", value: formatCurrency(overview.monthlyNet), tone: "text-brand-700" },
            ].map((item) => (
              <div key={item.label} className="rounded-xl bg-muted/60 px-2.5 py-2">
                <p className="text-[9px] uppercase tracking-wide text-muted-foreground">{item.label}</p>
                <p className={`num mt-0.5 truncate text-[11px] font-semibold ${item.tone}`}>
                  {item.value}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-3 rounded-xl border border-border/70 p-3">
            <div className="flex items-center justify-between text-[10px]">
              <span className="flex items-center gap-1.5 font-medium text-navy-800">
                <Target className="h-3 w-3 text-violet-500" />
                {featuredGoal.name}
              </span>
              <span className="num text-muted-foreground">{featuredPercent}%</span>
            </div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-violet-500"
                style={{ width: `${featuredPercent}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="absolute -right-3 -top-6 z-20 hidden w-[196px] rounded-2xl border border-border bg-white p-3.5 shadow-float sm:block">
        <div className="flex items-center justify-between">
          <span className="text-[9px] uppercase tracking-wide text-muted-foreground">
            Purchase Coach
          </span>
          <span
            className={`rounded-full px-1.5 py-0.5 text-[9px] font-bold ${
              decision.decision === "BUY"
                ? "bg-emerald-500 text-white"
                : decision.decision === "WAIT"
                  ? "bg-amber-500 text-white"
                  : "bg-rose-600 text-white"
            }`}
          >
            {decision.decision}
          </span>
        </div>
        <div className="mt-2 flex items-center gap-2">
          <span className="text-lg" aria-hidden>
            {demoProduct.emoji}
          </span>
          <div className="min-w-0">
            <p className="truncate text-[11px] font-medium text-navy-900">{demoProduct.name}</p>
            <p className="num text-[10px] text-muted-foreground">{formatCurrency(demoProduct.price)}</p>
          </div>
        </div>
        <p className="mt-2 rounded-lg bg-amber-50 px-2 py-1.5 text-[9px] leading-relaxed text-amber-800">
          Nên chờ {decision.waitMonths} tháng để giữ quỹ an toàn.
        </p>
      </div>

      <div className="absolute -bottom-6 -left-4 z-20 hidden items-center gap-2.5 rounded-2xl border border-border bg-white px-3.5 py-2.5 shadow-float sm:flex">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-white">
          <Sparkles className="h-4 w-4" />
        </span>
        <div>
          <p className="text-[10px] font-semibold text-navy-900">Coach vừa phân tích xong</p>
          <p className="text-[9px] text-muted-foreground">Quỹ an toàn của bạn đang ổn định</p>
        </div>
      </div>

      <div className="absolute -bottom-4 right-4 z-10 hidden items-center gap-1.5 rounded-full border border-border bg-white px-3 py-1.5 text-[10px] text-muted-foreground shadow-sm sm:flex">
        <ScanLine className="h-3 w-3 text-brand-600" />
        Quét ảnh · nhận diện tức thì
      </div>
    </div>
  );
}
