"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type {
  FinanceSnapshot,
  GoalInput,
  TransactionInput,
} from "@/types";
import { financeService } from "@/services/finance.service";
import { transactionsService } from "@/services/transactions.service";
import { goalsService } from "@/services/goals.service";
import { profileService, type ProfileUpdateInput } from "@/services/profile.service";

interface FinanceContextValue {
  snapshot: FinanceSnapshot | null;
  isLoading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  addTransaction: (input: TransactionInput) => Promise<void>;
  updateTransaction: (id: string, input: TransactionInput) => Promise<void>;
  deleteTransaction: (id: string) => Promise<void>;
  addGoal: (input: GoalInput) => Promise<void>;
  updateGoal: (id: string, input: GoalInput) => Promise<void>;
  deleteGoal: (id: string) => Promise<void>;
  contributeToGoal: (id: string, amount: number) => Promise<void>;
  saveProfile: (input: ProfileUpdateInput) => Promise<void>;
  resetDemoData: () => Promise<void>;
}

const FinanceContext = createContext<FinanceContextValue | null>(null);

export function FinanceProvider({ children }: { children: ReactNode }) {
  const [snapshot, setSnapshot] = useState<FinanceSnapshot | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const next = await financeService.getSnapshot();
      setSnapshot(next);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Không tải được dữ liệu.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const run = useCallback(
    async (action: () => Promise<FinanceSnapshot>) => {
      const next = await action();
      setSnapshot(next);
    },
    [],
  );

  const value = useMemo<FinanceContextValue>(
    () => ({
      snapshot,
      isLoading,
      error,
      refresh,
      addTransaction: (input) => run(() => transactionsService.create(input)),
      updateTransaction: (id, input) => run(() => transactionsService.update(id, input)),
      deleteTransaction: (id) => run(() => transactionsService.remove(id)),
      addGoal: (input) => run(() => goalsService.create(input)),
      updateGoal: (id, input) => run(() => goalsService.update(id, input)),
      deleteGoal: (id) => run(() => goalsService.remove(id)),
      contributeToGoal: (id, amount) => run(() => goalsService.contribute(id, amount)),
      saveProfile: (input) => run(() => profileService.update(input)),
      resetDemoData: () => run(() => financeService.resetDemoData()),
    }),
    [snapshot, isLoading, error, refresh, run],
  );

  return <FinanceContext.Provider value={value}>{children}</FinanceContext.Provider>;
}

export function useFinance(): FinanceContextValue {
  const context = useContext(FinanceContext);
  if (!context) throw new Error("useFinance phải được dùng bên trong FinanceProvider.");
  return context;
}
