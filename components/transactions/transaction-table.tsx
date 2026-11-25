"use client";

import { MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import type { Transaction } from "@/types";
import { CATEGORY_MAP } from "@/mocks/categories";
import { DynamicIcon } from "@/components/shared/dynamic-icon";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatCurrency, formatDate } from "@/lib/format";

interface TransactionTableProps {
  transactions: Transaction[];
  onEdit: (transaction: Transaction) => void;
  onDelete: (transaction: Transaction) => void;
}

function ActionsMenu({
  transaction,
  onEdit,
  onDelete,
}: {
  transaction: Transaction;
  onEdit: (transaction: Transaction) => void;
  onDelete: (transaction: Transaction) => void;
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Thao tác giao dịch">
          <MoreHorizontal className="h-4 w-4" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onClick={() => onEdit(transaction)}>
          <Pencil className="h-4 w-4" />
          Sửa giao dịch
        </DropdownMenuItem>
        <DropdownMenuItem
          onClick={() => onDelete(transaction)}
          className="text-rose-600 focus:text-rose-700"
        >
          <Trash2 className="h-4 w-4" />
          Xoá giao dịch
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function TransactionTable({ transactions, onEdit, onDelete }: TransactionTableProps) {
  return (
    <>
      <div className="hidden md:block">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-6">Giao dịch</TableHead>
              <TableHead>Danh mục</TableHead>
              <TableHead>Ngày</TableHead>
              <TableHead className="text-right">Số tiền</TableHead>
              <TableHead className="w-[56px] pr-6" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {transactions.map((transaction) => {
              const meta = CATEGORY_MAP[transaction.category];
              const income = transaction.type === "income";
              return (
                <TableRow key={transaction.id}>
                  <TableCell className="pl-6">
                    <div className="flex items-center gap-3">
                      <span
                        className="grid h-9 w-9 shrink-0 place-items-center rounded-xl"
                        style={{ backgroundColor: `${meta.color}14`, color: meta.color }}
                      >
                        <DynamicIcon name={meta.icon} className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-navy-900">
                          {transaction.title}
                        </p>
                        <p className="truncate text-xs text-muted-foreground">
                          {transaction.merchant ?? "—"}
                          {transaction.note ? ` · ${transaction.note}` : ""}
                        </p>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge variant="secondary">{meta.label}</Badge>
                  </TableCell>
                  <TableCell className="text-sm text-muted-foreground">
                    {formatDate(transaction.date)}
                  </TableCell>
                  <TableCell
                    className={`num text-right text-sm font-semibold ${
                      income ? "text-emerald-600" : "text-navy-900"
                    }`}
                  >
                    {income ? "+" : "−"}
                    {formatCurrency(transaction.amount)}
                  </TableCell>
                  <TableCell className="pr-4 text-right">
                    <ActionsMenu transaction={transaction} onEdit={onEdit} onDelete={onDelete} />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      <div className="divide-y divide-border/60 md:hidden">
        {transactions.map((transaction) => {
          const meta = CATEGORY_MAP[transaction.category];
          const income = transaction.type === "income";
          return (
            <div key={transaction.id} className="flex items-start gap-3 px-4 py-3.5">
              <span
                className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl"
                style={{ backgroundColor: `${meta.color}14`, color: meta.color }}
              >
                <DynamicIcon name={meta.icon} className="h-4 w-4" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-navy-900">{transaction.title}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {meta.label} · {formatDate(transaction.date)}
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
                <ActionsMenu transaction={transaction} onEdit={onEdit} onDelete={onDelete} />
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
}
