"use client";

import { Search, SlidersHorizontal, X } from "lucide-react";
import type { TransactionFilters, TransactionCategory, TransactionType } from "@/types";
import { CATEGORIES, EXPENSE_CATEGORIES, INCOME_CATEGORIES } from "@/mocks/categories";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface TransactionFiltersBarProps {
  filters: TransactionFilters;
  onChange: (next: TransactionFilters) => void;
  months: { value: string; label: string }[];
  resultCount: number;
  onReset: () => void;
}

const TYPE_OPTIONS: { value: TransactionType | "all"; label: string }[] = [
  { value: "all", label: "Tất cả loại" },
  { value: "income", label: "Thu nhập" },
  { value: "expense", label: "Chi tiêu" },
];

const categoryOptions = (type: TransactionFilters["type"]): TransactionCategory[] => {
  if (type === "income") return INCOME_CATEGORIES;
  if (type === "expense") return EXPENSE_CATEGORIES;
  return CATEGORIES.map((category) => category.id);
};

export function TransactionFiltersBar({
  filters,
  onChange,
  months,
  resultCount,
  onReset,
}: TransactionFiltersBarProps) {
  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={filters.search ?? ""}
            onChange={(event) => onChange({ ...filters, search: event.target.value })}
            placeholder="Tìm theo tên, cửa hàng hoặc ghi chú…"
            className="pl-9"
            aria-label="Tìm giao dịch"
          />
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:w-auto">
          <Select
            value={filters.type ?? "all"}
            onValueChange={(value) =>
              onChange({
                ...filters,
                type: value as TransactionType | "all",
                category: "all",
              })
            }
          >
            <SelectTrigger className="w-full lg:w-[132px]" aria-label="Lọc theo loại">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {TYPE_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.category ?? "all"}
            onValueChange={(value) =>
              onChange({ ...filters, category: value as TransactionCategory | "all" })
            }
          >
            <SelectTrigger className="w-full lg:w-[140px]" aria-label="Lọc theo danh mục">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Tất cả danh mục</SelectItem>
              {categoryOptions(filters.type).map((categoryId) => {
                const meta = CATEGORIES.find((item) => item.id === categoryId);
                return (
                  <SelectItem key={categoryId} value={categoryId}>
                    {meta?.label ?? categoryId}
                  </SelectItem>
                );
              })}
            </SelectContent>
          </Select>

          <Select
            value={filters.month ?? "all"}
            onValueChange={(value) => onChange({ ...filters, month: value })}
          >
            <SelectTrigger className="w-full lg:w-[140px]" aria-label="Lọc theo tháng">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Mọi tháng</SelectItem>
              {months.map((month) => (
                <SelectItem key={month.value} value={month.value}>
                  {month.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.sort ?? "newest"}
            onValueChange={(value) =>
              onChange({ ...filters, sort: value as TransactionFilters["sort"] })
            }
          >
            <SelectTrigger className="w-full lg:w-[150px]" aria-label="Sắp xếp">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="newest">Mới nhất</SelectItem>
              <SelectItem value="oldest">Cũ nhất</SelectItem>
              <SelectItem value="amount-desc">Số tiền giảm dần</SelectItem>
              <SelectItem value="amount-asc">Số tiền tăng dần</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <SlidersHorizontal className="h-3.5 w-3.5" />
          Hiển thị <span className="font-semibold text-navy-800">{resultCount}</span> giao dịch
        </span>
        <Button variant="ghost" size="sm" onClick={onReset} className="h-7 text-xs">
          <X className="h-3.5 w-3.5" />
          Xoá bộ lọc
        </Button>
      </div>
    </div>
  );
}
