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

/** A value read from a receipt by OCR. `value` is null when it could not be read. */
export interface ReceiptField<T> {
  value: T | null;
  /** 0..1 */
  confidence: number;
  needsReview: boolean;
  /** The OCR text the value was read from. */
  source?: string | null;
}

export interface ReceiptItem {
  name: string;
  quantity: number | null;
  unitPrice: number | null;
  amount: number | null;
  /** Line discount printed next to the item (positive number). */
  discount?: number | null;
  confidence: number;
}

export type ReceiptSummaryKind = "subtotal" | "discount" | "tax" | "service" | "paid" | "change";

export interface ReceiptCheck {
  name: string;
  status: "ok" | "mismatch" | "info";
  message: string;
}

export interface OcrVariantInfo {
  name: string;
  psm: number;
  words: number;
  confidence: number;
  chosen: boolean;
}

/** One text box exactly as the OCR engine recognised it. */
export interface OcrBox {
  /** Position in reading order. */
  index: number;
  /** Index of the line (visual row) it belongs to. */
  row: number;
  text: string;
  confidence: number;
  /** [left, top, right, bottom] in OCR page pixels. */
  bbox: number[];
  /** Four corners [x, y] in OCR page pixels. */
  polygon: number[][];
}

/** A visual row of the receipt: boxes side by side, left to right. */
export interface OcrRawLine {
  index: number;
  text: string;
  confidence: number;
  bbox: number[] | null;
  boxIndexes: number[];
}

/** Complete OCR output in reading order (nothing filtered or corrected). */
export interface RawOcr {
  engine: string;
  models: string[];
  languages: string;
  text: string;
  lines: OcrRawLine[];
  boxes: OcrBox[];
  meanConfidence: number;
  wordCount: number;
  pageWidth: number | null;
  pageHeight: number | null;
  rotation: number;
  seconds: number | null;
}

/** Fields parsed from rawOcr; null when not identifiable (never guessed). */
export interface ExtractedReceiptData {
  merchant: ReceiptField<string>;
  date: ReceiptField<string>;
  total: ReceiptField<number>;
  currency: ReceiptField<string>;
  subtotal: ReceiptField<number> | null;
  tax: ReceiptField<number> | null;
  discount: ReceiptField<number> | null;
  items: ReceiptItem[];
}

export type ReceiptFieldName = "merchant" | "date" | "total" | "currency" | "category";

export interface ReceiptScanResult {
  scanId: string;
  engine: string;
  languages: string;
  ocrConfidence: number;
  merchant: ReceiptField<string>;
  /** ISO date YYYY-MM-DD */
  date: ReceiptField<string>;
  /** Total in the receipt currency (may have decimals for USD/EUR). */
  total: ReceiptField<number>;
  currency: ReceiptField<string>;
  category: ReceiptField<TransactionCategory>;
  /** Total in VND when the receipt is in VND; null otherwise (no conversion is invented). */
  amountVnd: number | null;
  items: ReceiptItem[];
  /** Subtotal, discount, tax, service charge, amount paid and change as printed (never computed). */
  summary?: Partial<Record<ReceiptSummaryKind, ReceiptField<number>>>;
  taxIncluded?: boolean;
  /** Consistency checks, e.g. "paid − change = total". */
  checks?: ReceiptCheck[];
  /** Money values printed on the receipt, largest first. Suggestions only, never auto-applied. */
  amountCandidates: ReceiptField<number>[];
  reviewFields: ReceiptFieldName[];
  warnings: string[];
  rawText: string;
  /** Image corrections applied before OCR (crop, perspective, rotation, scaling). */
  preprocessing?: string[];
  /** Every OCR pass that was compared. */
  ocrVariants?: OcrVariantInfo[];
  /** Complete OCR output: every line and box with bounding box and confidence. */
  rawOcr?: RawOcr | null;
  /** Parsed fields (same values as the top-level fields used by the review form). */
  extractedData?: ExtractedReceiptData | null;
  scannedAt: string;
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

export interface SourceRef {
  type: "transaction" | "goal" | "profile" | "reference";
  id: string;
  label?: string;
}

export type EvidenceKind = "metric" | "projection" | "rule" | "reference";
export type EvidenceUnit = "VND" | "month" | "percent" | "count" | "text";
export type ConfidenceLevel = "high" | "medium" | "low";

export interface Evidence {
  id: string;
  kind: EvidenceKind;
  claimKey: string;
  label: string;
  value: number | string;
  unit: EvidenceUnit;
  formula: string;
  inputs: Record<string, number | string>;
  sources: SourceRef[];
  asOf: string;
  methodVersion: string;
  assumptions: string[];
  confidence: ConfidenceLevel;
}

export interface VerificationSummary {
  status: "passed" | "repaired" | "blocked";
  orphanNumbers: number;
  reason?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  suggestions?: string[];
  evidence?: Evidence[];
  caveats?: string[];
  verification?: VerificationSummary | null;
  mode?: "gemini" | "fallback" | null;
}

export interface CoachReply {
  content: string;
  suggestions: string[];
  evidence?: Evidence[];
  caveats?: string[];
  verification?: VerificationSummary;
  mode?: "gemini" | "fallback";
}

export interface ToolCallLog {
  id: string;
  messageId: string;
  toolName: string;
  argsJson: Record<string, unknown>;
  resultJson: Record<string, unknown>;
  truncated: boolean;
  evidenceIds: string[];
  durationMs: number;
  createdAt: string;
}

export interface MethodologyParam {
  name: string;
  group: string;
  label: string;
  value: number | string;
  unit: string;
  type: "heuristic" | "policy" | "user_setting";
  rationale: string;
}

export interface Methodology {
  version: string;
  disclaimer: string;
  params: MethodologyParam[];
}

export interface DataQualityComponent {
  key: string;
  label: string;
  score: number;
  maxScore: number;
  detail: string;
}

export interface DataQuality {
  score: number;
  confidence: ConfidenceLevel;
  isSufficient: boolean;
  monthsWithData: number;
  uncategorizedRatio: number;
  incomeCv: number;
  todoList: string[];
  components: DataQualityComponent[];
}

export interface AnomalyItem {
  transactionId: string;
  title: string;
  category: string;
  amount: number;
  date: string;
  reason: string;
  zScore: number;
}

export interface RecurringExpense {
  merchantKey: string;
  title: string;
  category: string;
  averageAmount: number;
  avgIntervalDays: number;
  occurrences: number;
  transactionIds: string[];
}

export interface ScenarioPoint {
  scenario: "bad" | "base" | "good";
  label: string;
  monthlyIncome: number;
  monthlyExpense: number;
  monthlyNet: number;
  balance6m: number;
  balance12m: number;
}

export interface ForecastBandPoint {
  month: string;
  p10: number;
  p50: number;
  p90: number;
}

export interface BootstrapForecast {
  sufficient: boolean;
  horizonMonths: number;
  simulations: number;
  seedKey: string;
  p10EndBalance: number;
  p50EndBalance: number;
  p90EndBalance: number;
  series: ForecastBandPoint[];
  assumptions: string[];
}

export interface FinanceInsights {
  asOf: string;
  methodVersion: string;
  dataQuality: DataQuality;
  anomalies: AnomalyItem[];
  recurring: RecurringExpense[];
  scenarios: ScenarioPoint[];
  bootstrap6m: BootstrapForecast;
  bootstrap12m: BootstrapForecast;
  evidence: Evidence[];
}

export interface WhatIfInput {
  monthlyIncome?: number;
  monthlyExpenseDeltaPercent: number;
  goalContributionDelta: number;
  price?: number;
  productId?: string;
  productName?: string;
  intent?: PurchaseIntent;
}

export interface WhatIfResult {
  isUserAdjusted: boolean;
  label: string;
  monthlyIncome: number;
  monthlyExpense: number;
  monthlyNet: number;
  safetyBuffer: number;
  safeToSpend: number;
  assessment: PurchaseAssessment | null;
  scenarios: ScenarioPoint[];
  evidence: Evidence[];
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
