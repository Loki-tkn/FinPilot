import type {
  FinanceSnapshot,
  Transaction,
  TransactionCategory,
  TransactionFilters,
  TransactionInput,
} from "@/types";
import { apiRequest, apiUpload, mockDelay, USE_MOCK_API } from "./api";
import type { TransactionPageResponse } from "./api";
import { commitDb, createId, getDb, getSnapshot } from "@/mocks/store";
import { filterTransactions } from "@/lib/finance";
import { todayISO } from "@/lib/format";
import { CATEGORIES } from "@/mocks/categories";

export interface CsvImportSummary {
  imported: number;
  skipped: number;
  /** Rows already imported before (same transaction ID). */
  duplicates?: number;
  errors: string[];
  /** File column used for each field, e.g. { amount: "Số Tiền", date: "Thời gian" }. */
  columns?: Record<string, string>;
  snapshot: FinanceSnapshot;
}

const VALID_CATEGORIES = new Set<string>(CATEGORIES.map((category) => category.id));

function signedAmount(transaction: Pick<Transaction, "type" | "amount">): number {
  return transaction.type === "income" ? transaction.amount : -transaction.amount;
}

function parseCsv(text: string): CsvImportSummary {
  const lines = text.split(/\r?\n/).filter((line) => line.trim().length > 0);
  if (lines.length < 2) {
    return { imported: 0, skipped: 0, errors: ["Tệp CSV không có dữ liệu."], snapshot: getSnapshot() };
  }

  const header = lines[0].split(",").map((cell) => cell.trim().toLowerCase());
  const column = (name: string) => header.indexOf(name);
  const titleIndex = column("title");
  const amountIndex = column("amount");
  if (titleIndex === -1 || amountIndex === -1) {
    return {
      imported: 0,
      skipped: 0,
      errors: ["CSV cần cột title và amount."],
      snapshot: getSnapshot(),
    };
  }

  const parsed: TransactionInput[] = [];
  const errors: string[] = [];
  let skipped = 0;

  lines.slice(1).forEach((line, index) => {
    const cells = line.split(",").map((cell) => cell.trim());
    const title = cells[titleIndex];
    const rawAmount = cells[amountIndex] ?? "";
    const amount = Number(rawAmount.replace(/[^\d]/g, ""));
    const typeRaw = (cells[column("type")] ?? "expense").toLowerCase();
    const type = typeRaw === "income" || typeRaw === "thu" ? "income" : "expense";
    const categoryRaw = (cells[column("category")] ?? "other").toLowerCase();

    if (!title || !amount || rawAmount.includes("-")) {
      skipped += 1;
      if (errors.length < 20) errors.push(`Dòng ${index + 2}: dữ liệu không hợp lệ.`);
      return;
    }

    parsed.push({
      title,
      amount,
      type,
      category: (VALID_CATEGORIES.has(categoryRaw) ? categoryRaw : "other") as TransactionCategory,
      date: cells[column("date")] || todayISO(),
      merchant: cells[column("merchant")] || undefined,
      note: cells[column("note")] || undefined,
    });
  });

  if (!parsed.length) {
    return { imported: 0, skipped, errors, snapshot: getSnapshot() };
  }

  const snapshot = commitDb((db) => {
    parsed.forEach((input) => {
      const transaction: Transaction = { ...input, id: createId("txn") };
      db.transactions.unshift(transaction);
      db.balance += signedAmount(transaction);
    });
  });

  return { imported: parsed.length, skipped, errors, snapshot };
}

export const transactionsService = {
  async list(filters: TransactionFilters = {}): Promise<Transaction[]> {
    if (USE_MOCK_API) return mockDelay(filterTransactions(getDb().transactions, filters), 120);
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value && value !== "all") params.set(key, String(value));
    });
    const page = await apiRequest<TransactionPageResponse<Transaction>>(
      `/transactions?${params.toString()}`,
    );
    return page.items;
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
      return apiRequest<FinanceSnapshot>(`/transactions/${id}?confirm=true`, {
        method: "DELETE",
      });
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

  /** Import CSV / Excel (.xlsx, .xlsm, .xls) / bank & e-wallet statements.
   * `password` is only for password-protected Excel files; it is sent once and never stored. */
  async importCsv(file: File, password?: string): Promise<CsvImportSummary> {
    if (!USE_MOCK_API) {
      const form = new FormData();
      form.append("file", file);
      if (password) form.append("password", password);
      return apiUpload<CsvImportSummary>("/transactions/import", form);
    }

    if (/\.xls[xm]?$/i.test(file.name)) {
      // Excel parsing runs on the backend; the browser demo only reads CSV text.
      throw new Error("Chế độ demo (không có backend) chỉ nhập được CSV. Kết nối backend để nhập tệp Excel.");
    }
    const text = await file.text();
    return mockDelay(parseCsv(text), 400);
  },
};
