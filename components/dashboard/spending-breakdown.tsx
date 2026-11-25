"use client";

import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import type { CategorySpending } from "@/types";
import { formatCurrency, formatPercent } from "@/lib/format";
import { DynamicIcon } from "@/components/shared/dynamic-icon";

interface SpendingBreakdownProps {
  data: CategorySpending[];
}

export function SpendingBreakdown({ data }: SpendingBreakdownProps) {
  const total = data.reduce((sum, item) => sum + item.amount, 0);

  if (!data.length) {
    return (
      <div className="flex h-[240px] items-center justify-center text-sm text-muted-foreground">
        Chưa có khoản chi nào trong tháng này.
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row sm:items-center">
      <div className="relative h-[188px] w-[188px] shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="amount"
              nameKey="label"
              innerRadius={60}
              outerRadius={86}
              paddingAngle={2}
              stroke="white"
              strokeWidth={2}
            >
              {data.map((item) => (
                <Cell key={item.category} fill={item.color} />
              ))}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-[10px] uppercase tracking-wide text-muted-foreground">Tổng chi</span>
          <span className="num mt-0.5 text-sm font-semibold text-navy-900">
            {formatCurrency(total)}
          </span>
        </div>
      </div>

      <div className="scrollbar-slim max-h-[220px] w-full flex-1 space-y-2.5 overflow-y-auto pr-1">
        {data.slice(0, 6).map((item) => (
          <div key={item.category} className="flex items-center gap-2.5">
            <span
              className="grid h-7 w-7 shrink-0 place-items-center rounded-lg"
              style={{ backgroundColor: `${item.color}14`, color: item.color }}
            >
              <DynamicIcon name={item.icon} className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-xs font-medium text-navy-800">{item.label}</span>
                <span className="num shrink-0 text-xs text-muted-foreground">
                  {formatPercent(item.share)}
                </span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${item.share}%`, backgroundColor: item.color }}
                />
              </div>
            </div>
            <span className="num w-[74px] shrink-0 text-right text-[11px] font-medium text-navy-700">
              {formatCurrency(item.amount)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
