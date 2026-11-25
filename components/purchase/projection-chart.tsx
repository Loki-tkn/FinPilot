"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ProjectionPoint } from "@/types";
import { formatCurrency, formatShortCurrency } from "@/lib/format";

interface ProjectionPayload {
  name?: string;
  value?: number;
  color?: string;
  dataKey?: string;
}

function ProjectionTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: ProjectionPayload[];
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border bg-white p-3 shadow-float">
      <p className="mb-2 text-xs font-medium text-muted-foreground">Tháng {label}</p>
      <div className="space-y-1.5">
        {payload.map((item) => (
          <div key={item.dataKey} className="flex items-center justify-between gap-6 text-xs">
            <span className="flex items-center gap-1.5 text-navy-700">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: item.color }} />
              {item.name}
            </span>
            <span className="num font-semibold text-navy-900">{formatCurrency(item.value ?? 0)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ProjectionChart({ data }: { data: ProjectionPoint[] }) {
  return (
    <div className="h-[260px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="#e8eef7" />
          <XAxis
            dataKey="month"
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
            width={58}
          />
          <Tooltip content={<ProjectionTooltip />} />
          <Legend
            verticalAlign="top"
            align="right"
            height={30}
            iconType="circle"
            iconSize={8}
            wrapperStyle={{ fontSize: 12 }}
          />
          <Line
            type="monotone"
            dataKey="buyNow"
            name="Mua ngay"
            stroke="#2563eb"
            strokeWidth={2.5}
            dot={{ r: 3, fill: "#2563eb" }}
            activeDot={{ r: 5 }}
          />
          <Line
            type="monotone"
            dataKey="wait"
            name="Chờ thêm"
            stroke="#f59e0b"
            strokeWidth={2.5}
            strokeDasharray="5 4"
            dot={{ r: 3, fill: "#f59e0b" }}
            activeDot={{ r: 5 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
