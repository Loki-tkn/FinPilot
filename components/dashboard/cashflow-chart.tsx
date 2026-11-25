"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MonthlyCashflowPoint } from "@/types";
import { formatCurrency, formatShortCurrency } from "@/lib/format";

const SERIES = [
  { key: "income", label: "Thu nhập", color: "#2563eb" },
  { key: "expense", label: "Chi tiêu", color: "#93c5fd" },
] as const;

interface TooltipPayloadItem {
  name?: string;
  value?: number;
  color?: string;
  dataKey?: string;
}

function ChartTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border bg-white p-3 shadow-float">
      <p className="mb-2 text-xs font-medium text-muted-foreground">Tháng {label?.replace("T", "")}</p>
      <div className="space-y-1.5">
        {payload.map((item) => (
          <div key={item.dataKey} className="flex items-center justify-between gap-6 text-xs">
            <span className="flex items-center gap-1.5 text-navy-700">
              <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: item.color }} />
              {item.name}
            </span>
            <span className="num font-semibold text-navy-900">{formatCurrency(item.value ?? 0)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function CashflowChart({ data }: { data: MonthlyCashflowPoint[] }) {
  return (
    <div className="h-[264px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 4, left: -12, bottom: 0 }} barGap={5}>
          <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="#e8eef7" />
          <XAxis
            dataKey="label"
            axisLine={false}
            tickLine={false}
            tick={{ fill: "#7c8ba1", fontSize: 11 }}
            dy={8}
          />
          <YAxis
            axisLine={false}
            tickLine={false}
            tick={{ fill: "#7c8ba1", fontSize: 11 }}
            tickFormatter={(value: number) => formatShortCurrency(value)}
            width={56}
          />
          <Tooltip content={<ChartTooltip />} cursor={{ fill: "rgba(37, 99, 235, 0.04)" }} />
          {SERIES.map((series) => (
            <Bar
              key={series.key}
              dataKey={series.key}
              name={series.label}
              fill={series.color}
              radius={[6, 6, 2, 2]}
              maxBarSize={22}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
