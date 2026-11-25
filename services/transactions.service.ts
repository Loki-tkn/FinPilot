import type { FinanceSnapshot, Transaction, TransactionFilters, TransactionInput } from "@/types";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";
import { commitDb, createId, getDb } from "@/mocks/store";
import { filterTransactions } from "@/lib/finance";

function signedAmount(transaction: Pick<Transaction, "type" | "amount">): number {
  return transaction.type === "income" ? transaction.amount : -transaction.amount;
}

export const transactionsService = {
  async list(filters: TransactionFilters = {}): Promise<Transaction[]> {
    if (USE_MOCK_API) return mockDelay(filterTransactions(getDb().transactions, filters), 120);
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value && value !== "all") params.set(key, String(value));
    });
    return apiRequest<Transaction[]>(`/transactions?${params.toString()}`);
  },

  async create(input: TransactionInput): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>("/transactions", {
        method: "POST",
        body: JSON.stringify(input),
      });
    }

    return mockDelay(
      commitDb((db) => {
        const transaction: Transaction = { ...input, id: createId("txn") };
        db.transactions.unshift(transaction);
        db.balance += signedAmount(transaction);
      }),
      320,
    );
  },

  async update(id: string, input: TransactionInput): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>(`/transactions/${id}`, {
        method: "PUT",
        body: JSON.stringify(input),
      });
    }

    return mockDelay(
      commitDb((db) => {
        const index = db.transactions.findIndex((transaction) => transaction.id === id);
        if (index === -1) throw new Error("Không tìm thấy giao dịch cần sửa.");
        const previous = db.transactions[index];
        db.balance -= signedAmount(previous);
        const next: Transaction = { ...input, id };
        db.transactions[index] = next;
        db.balance += signedAmount(next);
      }),
      320,
    );
  },

  async remove(id: string): Promise<FinanceSnapshot> {
    if (!USE_MOCK_API) {
      return apiRequest<FinanceSnapshot>(`/transactions/${id}`, { method: "DELETE" });
    }

    return mockDelay(
      commitDb((db) => {
        const index = db.transactions.findIndex((transaction) => transaction.id === id);
        if (index === -1) throw new Error("Không tìm thấy giao dịch cần xoá.");
        db.balance -= signedAmount(db.transactions[index]);
        db.transactions.splice(index, 1);
      }),
      280,
    );
  },
};
