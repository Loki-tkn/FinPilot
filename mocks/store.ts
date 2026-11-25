import type { FinanceSnapshot, Goal, Transaction, UserProfile } from "@/types";
import { SEED_PROFILE, SEED_BALANCE } from "./profile";
import { SEED_TRANSACTIONS_MAPPED } from "./transactions";
import { SEED_GOALS } from "./goals";

const STORAGE_KEY = "finpilot.db.v1";
const DB_VERSION = 1;

export interface MockDatabase {
  version: number;
  profile: UserProfile;
  balance: number;
  transactions: Transaction[];
  goals: Goal[];
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function createSeedDatabase(): MockDatabase {
  return {
    version: DB_VERSION,
    profile: clone(SEED_PROFILE),
    balance: SEED_BALANCE,
    transactions: clone(SEED_TRANSACTIONS_MAPPED),
    goals: clone(SEED_GOALS),
  };
}

let memory: MockDatabase | null = null;

function canUseStorage(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

export function getDb(): MockDatabase {
  if (memory) return memory;

  if (canUseStorage()) {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as MockDatabase;
        if (
          parsed?.version === DB_VERSION &&
          parsed.profile &&
          Array.isArray(parsed.transactions) &&
          Array.isArray(parsed.goals)
        ) {
          memory = parsed;
          return memory;
        }
      }
    } catch {
      // Corrupted storage – fall back to a fresh demo database.
    }
  }

  memory = createSeedDatabase();
  persistDb();
  return memory;
}

export function persistDb(): void {
  if (!canUseStorage() || !memory) return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(memory));
  } catch {
    // Storage may be full or disabled; the in-memory demo still works.
  }
}

function syncFromStorage(): void {
  if (!canUseStorage()) return;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const parsed = JSON.parse(raw) as MockDatabase;
    if (
      parsed?.version === DB_VERSION &&
      parsed.profile &&
      Array.isArray(parsed.transactions) &&
      Array.isArray(parsed.goals)
    ) {
      memory = parsed;
    }
  } catch {
    // Keep the in-memory database if storage cannot be parsed.
  }
}

/**
 * Applies a mutation to the freshest persisted database. Re-syncing first avoids
 * an older tab overwriting changes made in another tab with its stale snapshot.
 */
export function commitDb(mutate: (db: MockDatabase) => void): FinanceSnapshot {
  syncFromStorage();
  const db = getDb();
  mutate(db);
  persistDb();
  return getSnapshot();
}

export function getSnapshot(): FinanceSnapshot {
  const db = getDb();
  return clone({
    profile: db.profile,
    balance: db.balance,
    transactions: db.transactions,
    goals: db.goals,
  });
}

export function resetMockDb(): FinanceSnapshot {
  memory = createSeedDatabase();
  persistDb();
  return getSnapshot();
}

export function createId(prefix: string): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `${prefix}-${Date.now().toString(36)}`;
}
