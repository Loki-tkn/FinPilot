import type {
  DashboardOverview,
  Goal,
  MonthlyCashflowPoint,
  Transaction,
  TransactionFilters,
  CategorySpending,
  UserProfile,
} from "@/types";
import { CATEGORY_MAP } from "@/mocks/categories";
import { formatMonthLabel } from "./format";

export function monthKeyOf(value: string | Date): string {
  const date = typeof value === "string" ? new Date(value) : value;
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export function currentMonthKey(): string {
  return monthKeyOf(new Date());
}

export function monthKeysBack(count: number): string[] {
  const now = new Date();
  return Array.from({ length: count }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - (count - 1 - index), 1);
    return monthKeyOf(date);
  });
}

export function sumByType(transactions: Transaction[]): { income: number; expense: number } {
  return transactions.reduce(
    (totals, transaction) => {
      if (transaction.type === "income") totals.income += transaction.amount;
      else totals.expense += transaction.amount;
      return totals;
    },
    { income: 0, expense: 0 },
  );
}

export function transactionsInMonth(transactions: Transaction[], monthKey: string): Transaction[] {
  return transactions.filter((transaction) => transaction.date.startsWith(monthKey));
}

export function getCashflowSeries(transactions: Transaction[], months = 6): MonthlyCashflowPoint[] {
  const keys = monthKeysBack(months);
  return keys.map((key) => {
    const { income, expense } = sumByType(transactionsInMonth(transactions, key));
    const [year, month] = key.split("-");
    return {
      month: key,
      label: `T${Number(month)}/${year.slice(2)}`,
      income,
      expense,
      net: income - expense,
    };
  });
}

export function getCategorySpending(
  transactions: Transaction[],
  monthKey: string,
): CategorySpending[] {
  const monthTransactions = transactionsInMonth(transactions, monthKey).filter(
    (transaction) => transaction.type === "expense",
  );
  const total = monthTransactions.reduce((sum, transaction) => sum + transaction.amount, 0);

  const totals = new Map<string, number>();
  for (const transaction of monthTransactions) {
    totals.set(transaction.category, (totals.get(transaction.category) ?? 0) + transaction.amount);
  }

  return Array.from(totals.entries())
    .map(([category, amount]) => {
      const meta = CATEGORY_MAP[category as keyof typeof CATEGORY_MAP];
      return {
        category: meta.id,
        label: meta.label,
        amount,
        color: meta.color,
        icon: meta.icon,
        share: total ? (amount / total) * 100 : 0,
      };
    })
    .sort((a, b) => b.amount - a.amount);
}

export function getAverageMonthly(
  transactions: Transaction[],
  months = 3,
): { income: number; expense: number; net: number } {
  const keys = monthKeysBack(months);
  const totals = keys.reduce(
    (acc, key) => {
      const sums = sumByType(transactionsInMonth(transactions, key));
      return { income: acc.income + sums.income, expense: acc.expense + sums.expense };
    },
    { income: 0, expense: 0 },
  );
  return {
    income: Math.round(totals.income / months),
    expense: Math.round(totals.expense / months),
    net: Math.round((totals.income - totals.expense) / months),
  };
}

export function goalProgress(goal: Goal): number {
  if (!goal.targetAmount) return 0;
  return Math.min(100, Math.round((goal.savedAmount / goal.targetAmount) * 100));
}

export function goalRemaining(goal: Goal): number {
  return Math.max(0, goal.targetAmount - goal.savedAmount);
}

export function totalGoalContributions(goals: Goal[]): number {
  return goals.reduce((sum, goal) => sum + goal.monthlyContribution, 0);
}

export function buildOverview(
  profile: UserProfile,
  balance: number,
  transactions: Transaction[],
  goals: Goal[],
): DashboardOverview {
  const currentKey = currentMonthKey();
  const previousKey = monthKeysBack(2)[0];

  const current = sumByType(transactionsInMonth(transactions, currentKey));
  const previous = sumByType(transactionsInMonth(transactions, previousKey));
  const monthlyNet = current.income - current.expense;
  const average = getAverageMonthly(transactions);

  const changePercent = (now: number, before: number) =>
    before === 0 ? (now > 0 ? 100 : 0) : ((now - before) / before) * 100;

  const safetyBuffer = average.expense * profile.settings.safetyBufferMonths;
  const goalCommitments = totalGoalContributions(goals.filter((goal) => goalProgress(goal) < 100));
  const safeToSpend = Math.max(0, Math.round(balance - safetyBuffer - goalCommitments));

  const activeGoals = goals.filter((goal) => goalProgress(goal) < 100);
  const upcomingGoal =
    [...activeGoals].sort(
      (a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime(),
    )[0] ?? null;

  return {
    balance,
    monthlyIncome: current.income,
    monthlyExpense: current.expense,
    monthlyNet,
    savingsRate: current.income ? (monthlyNet / current.income) * 100 : 0,
    incomeChangePercent: changePercent(current.income, previous.income),
    expenseChangePercent: changePercent(current.expense, previous.expense),
    cashflow: getCashflowSeries(transactions),
    spendingByCategory: getCategorySpending(transactions, currentKey),
    goalTotalSaved: goals.reduce((sum, goal) => sum + goal.savedAmount, 0),
    goalTotalTarget: goals.reduce((sum, goal) => sum + goal.targetAmount, 0),
    activeGoals: activeGoals.length,
    upcomingGoal,
    safeToSpend,
  };
}

export function filterTransactions(
  transactions: Transaction[],
  filters: TransactionFilters,
): Transaction[] {
  const query = filters.search?.trim().toLowerCase() ?? "";
  const result = transactions.filter((transaction) => {
    if (filters.type && filters.type !== "all" && transaction.type !== filters.type) return false;
    if (
      filters.category &&
      filters.category !== "all" &&
      transaction.category !== filters.category
    ) {
      return false;
    }
    if (filters.month && filters.month !== "all" && !transaction.date.startsWith(filters.month)) {
      return false;
    }
    if (query) {
      const haystack = `${transaction.title} ${transaction.merchant ?? ""} ${
        transaction.note ?? ""
      }`.toLowerCase();
      if (!haystack.includes(query)) return false;
    }
    return true;
  });

  const sort = filters.sort ?? "newest";
  return result.sort((a, b) => {
    switch (sort) {
      case "oldest":
        return a.date.localeCompare(b.date);
      case "amount-desc":
        return b.amount - a.amount;
      case "amount-asc":
        return a.amount - b.amount;
      default:
        return b.date.localeCompare(a.date);
    }
  });
}

export function availableMonths(transactions: Transaction[]): { value: string; label: string }[] {
  const keys = Array.from(new Set(transactions.map((transaction) => monthKeyOf(transaction.date))))
    .sort()
    .reverse();
  return keys.map((key) => ({ value: key, label: formatMonthLabel(key) }));
}

export function growthRate(values: number[]): number {
  if (values.length < 2 || values[0] === 0) return 0;
  return ((values[values.length - 1] - values[0]) / values[0]) * 100;
}
