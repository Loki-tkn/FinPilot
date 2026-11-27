export type TransactionType = "income" | "expense";

export type TransactionCategory =
  | "salary"
  | "freelance"
  | "investment"
  | "food"
  | "shopping"
  | "transport"
  | "bills"
  | "entertainment"
  | "health"
  | "education"
  | "housing"
  | "other";

export interface Transaction {
  id: string;
  title: string;
  amount: number;
  type: TransactionType;
  category: TransactionCategory;
  /** ISO date string (yyyy-mm-dd) */
  date: string;
  note?: string;
  merchant?: string;
}

export interface TransactionInput {
  title: string;
  amount: number;
  type: TransactionType;
  category: TransactionCategory;
  date: string;
  note?: string;
  merchant?: string;
}

export type GoalColor = "blue" | "teal" | "violet" | "amber" | "emerald" | "rose";

export interface Goal {
  id: string;
  name: string;
  targetAmount: number;
  savedAmount: number;
  /** ISO date string (yyyy-mm-dd) */
  deadline: string;
  category: string;
  monthlyContribution: number;
  color: GoalColor;
  icon: string;
  note?: string;
}

export type GoalInput = Omit<Goal, "id">;

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  phone: string;
  city: string;
  jobTitle: string;
  monthlyIncome: number;
  /** ISO date string */
  joinedAt: string;
  plan: "Free" | "Plus" | "Pro";
  settings: UserSettings;
}

export interface UserSettings {
  currency: "VND";
  locale: "vi-VN";
  safetyBufferMonths: number;
  savingsTargetPercent: number;
  notifyBudgetAlerts: boolean;
  notifyWeeklyDigest: boolean;
  notifyGoalMilestones: boolean;
  hiddenBalance: boolean;
}

export interface CategoryMeta {
  id: TransactionCategory;
  label: string;
  color: string;
  icon: string;
}

export interface MonthlyCashflowPoint {
  month: string;
  label: string;
  income: number;
  expense: number;
  net: number;
}

export interface CategorySpending {
  category: TransactionCategory;
  label: string;
  amount: number;
  color: string;
  share: number;
  icon: string;
}

export interface DashboardOverview {
  balance: number;
  monthlyIncome: number;
  monthlyExpense: number;
  monthlyNet: number;
  savingsRate: number;
  incomeChangePercent: number;
  expenseChangePercent: number;
  cashflow: MonthlyCashflowPoint[];
  spendingByCategory: CategorySpending[];
  goalTotalSaved: number;
  goalTotalTarget: number;
  activeGoals: number;
  upcomingGoal: Goal | null;
  safeToSpend: number;
}

export interface FinanceSnapshot {
  profile: UserProfile;
  balance: number;
  transactions: Transaction[];
  goals: Goal[];
}

export type ProductCategory =
  | "electronics"
  | "audio"
  | "home"
  | "fashion"
  | "fitness"
  | "education"
  | "other";

export type PurchaseIntent = "need" | "want";

export interface Product {
  id: string;
  name: string;
  brand: string;
  category: ProductCategory;
  categoryLabel: string;
  price: number;
  emoji: string;
  description: string;
  intent: PurchaseIntent;
  /** Typical useful life in months – used for the value estimate. */
  lifespanMonths: number;
}

export interface ScanAttribute {
  label: string;
  value: string;
}

export interface ScanResult {
  product: Product;
  confidence: number;
  source: "image" | "manual";
  scannedAt: string;
  attributes: ScanAttribute[];
}

export type PurchaseDecision = "BUY" | "WAIT" | "AVOID" | "INSUFFICIENT_DATA";

export interface PurchaseReason {
  tone: "positive" | "negative" | "neutral";
  text: string;
}

export interface GoalImpact {
  goalId: string;
  goalName: string;
  delayMonths: number;
  color: GoalColor;
}

export interface PurchaseAffordability {
  price: number;
  balance: number;
  remainingAfter: number;
  safetyBuffer: number;
  shortfall: number;
  percentOfBalance: number;
  percentOfIncome: number;
  monthlySavings: number;
  monthsToSave: number;
}

export interface ProjectionPoint {
  month: string;
  buyNow: number;
  wait: number;
}

export interface PurchaseAssessment {
  decision: PurchaseDecision;
  score: number;
  headline: string;
  summary: string;
  reasons: PurchaseReason[];
  affordability: PurchaseAffordability;
  goalImpacts: GoalImpact[];
  projection: ProjectionPoint[];
  waitMonths: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  suggestions?: string[];
}

export interface CoachReply {
  content: string;
  suggestions: string[];
}

export interface AuthSession {
  email: string;
  name: string;
  signedInAt: string;
  isDemo: boolean;
}

export interface TransactionFilters {
  search?: string;
  type?: TransactionType | "all";
  category?: TransactionCategory | "all";
  month?: string | "all";
  sort?: "newest" | "oldest" | "amount-desc" | "amount-asc";
}
