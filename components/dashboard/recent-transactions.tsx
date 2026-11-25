import Link from "next/link";
import { ArrowUpRight, ChevronRight } from "lucide-react";
import type { Transaction } from "@/types";
import { CATEGORY_MAP } from "@/mocks/categories";
import { DynamicIcon } from "@/components/shared/dynamic-icon";
import { formatCurrency, formatRelativeDay } from "@/lib/format";

export function RecentTransactions({ transactions }: { transactions: Transaction[] }) {
  return (
    <div className="divide-y divide-border/60">
      {transactions.map((transaction) => {
        const meta = CATEGORY_MAP[transaction.category];
        const income = transaction.type === "income";
        return (
          <div key={transaction.id} className="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
            <span
              className="grid h-10 w-10 shrink-0 place-items-center rounded-xl"
              style={{ backgroundColor: `${meta.color}14`, color: meta.color }}
            >
              <DynamicIcon name={meta.icon} className="h-[18px] w-[18px]" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-navy-900">{transaction.title}</p>
              <p className="truncate text-xs text-muted-foreground">
                {meta.label} · {formatRelativeDay(transaction.date)}
              </p>
            </div>
            <div className="text-right">
              <p
                className={`num text-sm font-semibold ${
                  income ? "text-emerald-600" : "text-navy-900"
                }`}
              >
                {income ? "+" : "−"}
                {formatCurrency(transaction.amount)}
              </p>
              <p className="text-[11px] text-muted-foreground">
                {transaction.merchant ?? meta.label}
              </p>
            </div>
          </div>
        );
      })}

      <div className="pt-4">
        <Link
          href="/dashboard/transactions"
          className="inline-flex items-center gap-1 text-sm font-medium text-brand-600 transition-colors hover:text-brand-700"
        >
          Xem tất cả giao dịch
          <ChevronRight className="h-4 w-4" />
        </Link>
      </div>
    </div>
  );
}

export function MiniTransactionLink() {
  return <ArrowUpRight className="h-4 w-4" />;
}
