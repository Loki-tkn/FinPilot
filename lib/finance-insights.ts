import type {
  AnomalyItem,
  BootstrapForecast,
  ConfidenceLevel,
  DataQuality,
  Evidence,
  FinanceInsights,
  FinanceSnapshot,
  Methodology,
  Product,
  RecurringExpense,
  ScenarioPoint,
  SourceRef,
  Transaction,
  WhatIfInput,
  WhatIfResult,
} from "@/types";
import {
  buildOverview,
  currentMonthKey,
  getAverageMonthly,
  goalProgress,
  monthKeyOf,
  monthKeysBack,
  sumByType,
  transactionsInMonth,
} from "@/lib/finance";
import { assessPurchase } from "@/lib/purchase-engine";
import { PRODUCT_CATALOG } from "@/mocks/products";

export const METHODOLOGY_VERSION = "methodology-v1";

export const CLIENT_METHODOLOGY: Methodology = {
  version: METHODOLOGY_VERSION,
  disclaimer:
    "Các ngưỡng mang tính tham khảo/heuristic để hỗ trợ ra quyết định cá nhân, không phải lời khuyên đầu tư hay chuẩn tài chính bắt buộc.",
  params: [
    {
      name: "emergency_fund_min_months",
      group: "emergency_fund",
      label: "Quỹ khẩn cấp tối thiểu",
      value: 3,
      unit: "month",
      type: "heuristic",
      rationale:
        "Quy tắc kinh nghiệm phổ biến cho người đi làm có thu nhập tương đối ổn định là tối thiểu 3 tháng chi phí.",
    },
    {
      name: "emergency_fund_ideal_months",
      group: "emergency_fund",
      label: "Quỹ khẩn cấp lý tưởng",
      value: 6,
      unit: "month",
      type: "heuristic",
      rationale: "Mức 6 tháng giúp chống chịu tốt hơn khi thu nhập biến động hoặc làm việc tự do.",
    },
    {
      name: "savings_rate_low_threshold",
      group: "savings_rate",
      label: "Ngưỡng tỷ lệ tiết kiệm thấp",
      value: 10,
      unit: "percent",
      type: "heuristic",
      rationale: "Dưới 10% thu nhập dễ bị tổn thương khi phát sinh chi phí đột xuất.",
    },
    {
      name: "savings_rate_good_threshold",
      group: "savings_rate",
      label: "Ngưỡng tỷ lệ tiết kiệm khá",
      value: 20,
      unit: "percent",
      type: "heuristic",
      rationale: "Mức 20% gắn với quy tắc phân bổ 50/30/20 làm mốc cân bằng tham khảo.",
    },
    {
      name: "purchase_safety_buffer_buy_floor_ratio",
      group: "purchase_decision",
      label: "Hệ số bảo vệ quỹ an toàn cho BUY",
      value: 0.9,
      unit: "ratio",
      type: "policy",
      rationale: "Chỉ khuyến nghị BUY khi số dư sau mua vẫn đạt ít nhất 90% quỹ an toàn.",
    },
    {
      name: "purchase_price_to_income_avoid_threshold",
      group: "purchase_decision",
      label: "Ngưỡng giá / thu nhập buộc cân nhắc AVOID",
      value: 2.0,
      unit: "ratio",
      type: "policy",
      rationale: "Nếu giá vượt quá 2 lần thu nhập tháng và điểm chưa cao (WAIT), chuyển sang AVOID.",
    },
    {
      name: "purchase_buy_score_threshold",
      group: "purchase_decision",
      label: "Ngưỡng điểm tối thiểu để BUY",
      value: 68,
      unit: "score",
      type: "policy",
      rationale: "Từ 68 điểm trở lên thể hiện khả năng chi trả lành mạnh sau khi giữ quỹ an toàn.",
    },
    {
      name: "data_quality_high_threshold",
      group: "data_quality",
      label: "Ngưỡng điểm chất lượng dữ liệu High",
      value: 75,
      unit: "score",
      type: "policy",
      rationale: "Điểm từ 75/100 trở lên tương ứng độ tin cậy cao.",
    },
    {
      name: "anomaly_iqr_multiplier",
      group: "anomaly_detection",
      label: "Hệ số IQR phát hiện giao dịch bất thường",
      value: 1.5,
      unit: "ratio",
      type: "heuristic",
      rationale: "Sử dụng quy tắc Tukey (Q3 + 1.5*IQR) hoặc z-score log >= 2.0 trong cùng danh mục.",
    },
    {
      name: "bootstrap_simulations",
      group: "scenarios",
      label: "Số lần mô phỏng Bootstrap",
      value: 1000,
      unit: "count",
      type: "policy",
      rationale: "Lấy mẫu có hoàn lại 1.000 lượt với seed cố định để ước lượng khoảng P10/P50/P90.",
    },
  ],
};

function simpleHash(input: string): string {
  let hash = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, "0");
}

export function makeClientEvidence(args: {
  tool: string;
  kind: Evidence["kind"];
  claimKey: string;
  label: string;
  value: number | string;
  unit: Evidence["unit"];
  formula: string;
  inputs: Record<string, number | string>;
  sources: SourceRef[];
  assumptions?: string[];
  confidence?: ConfidenceLevel;
}): Evidence {
  const asOf = new Date().toISOString().slice(0, 10);
  const id = `ev-${simpleHash(JSON.stringify({ t: args.tool, k: args.claimKey, i: args.inputs, d: asOf }))}`;
  return {
    id,
    kind: args.kind,
    claimKey: args.claimKey,
    label: args.label,
    value: typeof args.value === "number" && !Number.isInteger(args.value) ? Number(args.value.toFixed(1)) : args.value,
    unit: args.unit,
    formula: args.formula,
    inputs: args.inputs,
    sources: args.sources.slice(0, 20),
    asOf,
    methodVersion: METHODOLOGY_VERSION,
    assumptions: args.assumptions ?? [],
    confidence: args.confidence ?? "high",
  };
}

function seededRandom(seedStr: string): () => number {
  let state = Number.parseInt(simpleHash(seedStr), 16) || 1;
  return () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function percentile(sorted: number[], p: number): number {
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * p;
  const low = Math.floor(pos);
  const high = Math.min(sorted.length - 1, low + 1);
  const frac = pos - low;
  return Math.round(sorted[low] * (1 - frac) + sorted[high] * frac);
}

export function detectClientAnomaliesAndRecurring(transactions: Transaction[]): {
  anomalies: AnomalyItem[];
  recurring: RecurringExpense[];
} {
  const expenses = transactions.filter((t) => t.type === "expense" && t.amount > 0);
  const byCat = new Map<string, Transaction[]>();
  for (const t of expenses) {
    const arr = byCat.get(t.category) ?? [];
    arr.push(t);
    byCat.set(t.category, arr);
  }

  const anomalies: AnomalyItem[] = [];
  for (const [cat, items] of Array.from(byCat.entries())) {
    if (items.length < 4) continue;
    const amounts = [...items].map((t) => t.amount).sort((a, b) => a - b);
    const q1 = amounts[Math.floor(amounts.length / 4)];
    const q3 = amounts[Math.floor((3 * amounts.length) / 4)];
    const upperIqr = q3 + 1.5 * (q3 - q1);

    const logs = items.map((t) => Math.log1p(t.amount));
    const mean = logs.reduce((s, v) => s + v, 0) / logs.length;
    const std = Math.sqrt(logs.reduce((s, v) => s + (v - mean) ** 2, 0) / logs.length);

    for (const t of items) {
      const z = std > 1e-9 ? (Math.log1p(t.amount) - mean) / std : 0;
      if ((q3 - q1 > 0 && t.amount > upperIqr) || z >= 2.0) {
        anomalies.push({
          transactionId: t.id,
          title: t.title,
          category: cat,
          amount: t.amount,
          date: t.date,
          reason:
            q3 - q1 > 0 && t.amount > upperIqr
              ? `Vượt ngưỡng IQR danh mục (${new Intl.NumberFormat("vi-VN").format(Math.round(upperIqr))} ₫)`
              : `Lệch ${z.toFixed(1)} độ lệch chuẩn (log)`,
          zScore: Number(z.toFixed(2)),
        });
      }
    }
  }
  anomalies.sort((a, b) => b.amount - a.amount);

  const byMerchant = new Map<string, Transaction[]>();
  for (const t of expenses) {
    const key = (t.merchant || t.title)
      .toLowerCase()
      .replace(/[^a-z0-9\u00c0-\u1ef9\s]/gi, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!key) continue;
    const arr = byMerchant.get(key) ?? [];
    arr.push(t);
    byMerchant.set(key, arr);
  }

  const recurring: RecurringExpense[] = [];
  for (const [key, items] of Array.from(byMerchant.entries())) {
    if (items.length < 2) continue;
    const sorted = [...items].sort((a, b) => a.date.localeCompare(b.date));
    const intervals: number[] = [];
    for (let i = 1; i < sorted.length; i += 1) {
      const diff = (new Date(sorted[i].date).getTime() - new Date(sorted[i - 1].date).getTime()) / 86_400_000;
      intervals.push(diff);
    }
    const avgInt = intervals.reduce((s, v) => s + v, 0) / intervals.length;
    const avgAmt = sorted.reduce((s, t) => s + t.amount, 0) / sorted.length;
    const maxDev = Math.max(...sorted.map((t) => Math.abs(t.amount - avgAmt) / Math.max(avgAmt, 1)));
    if (avgInt >= 25 && avgInt <= 35 && maxDev <= 0.25) {
      const last = sorted[sorted.length - 1];
      recurring.push({
        merchantKey: key,
        title: last.title,
        category: last.category,
        averageAmount: Math.round(avgAmt),
        avgIntervalDays: Number(avgInt.toFixed(1)),
        occurrences: sorted.length,
        transactionIds: sorted.map((t) => t.id),
      });
    }
  }
  recurring.sort((a, b) => b.averageAmount - a.averageAmount);
  return { anomalies, recurring };
}

export function computeClientDataQuality(
  transactions: Transaction[],
  monthlyIncome: number,
): DataQuality {
  const monthsSeen = new Set(transactions.map((t) => monthKeyOf(t.date)));
  const monthsWithData = monthsSeen.size;
  const historyScore =
    monthsWithData >= 6 ? 35 : monthsWithData >= 3 ? 26 + (monthsWithData - 3) * 3 : monthsWithData * 7;

  const total = transactions.length;
  const uncat = transactions.filter((t) => t.category === "other").length;
  const uncatRatio = total ? uncat / total : 1;
  const catScore = total ? Math.max(0, Math.round(20 * (1 - Math.min(1, uncatRatio * 1.5)))) : 0;

  const last6 = monthKeysBack(6);
  const earliest = monthsSeen.size ? Array.from(monthsSeen).sort()[0] : "";
  const activeWin = earliest ? last6.filter((k) => k >= earliest) : last6;
  const gaps = monthsWithData ? activeWin.filter((k) => !monthsSeen.has(k)).length : 6;
  const continuityScore = monthsWithData ? Math.max(0, 15 - gaps * 4) : 0;

  const sigs = new Set<string>();
  let dups = 0;
  for (const t of transactions) {
    const sig = `${t.date}:${t.amount}:${t.title.trim().toLowerCase()}`;
    if (sigs.has(sig)) dups += 1;
    else sigs.add(sig);
  }
  const { anomalies } = detectClientAnomaliesAndRecurring(transactions);
  const cleanlinessScore = Math.max(0, 15 - dups * 3 - Math.min(6, anomalies.length * 2));

  const incByMonth = new Map<string, number>();
  for (const t of transactions) {
    if (t.type === "income") {
      const mk = monthKeyOf(t.date);
      incByMonth.set(mk, (incByMonth.get(mk) ?? 0) + t.amount);
    }
  }
  const incVals = Array.from(incByMonth.values()).filter((v) => v > 0);
  let incomeCv = 1;
  let stabilityScore = 0;
  if (incVals.length >= 2) {
    const mean = incVals.reduce((s, v) => s + v, 0) / incVals.length;
    const std = Math.sqrt(incVals.reduce((s, v) => s + (v - mean) ** 2, 0) / incVals.length);
    incomeCv = mean > 0 ? std / mean : 1;
    stabilityScore = Math.max(0, Math.min(15, Math.round(15 * (1 - Math.min(1, incomeCv)))));
  } else if (incVals.length === 1 || monthlyIncome > 0) {
    incomeCv = 0;
    stabilityScore = 8;
  }

  const score = Math.max(
    0,
    Math.min(100, historyScore + catScore + continuityScore + cleanlinessScore + stabilityScore),
  );
  const confidence: ConfidenceLevel = score >= 75 ? "high" : score >= 50 ? "medium" : "low";
  const todoList: string[] = [];
  if (monthsWithData < 3) todoList.push(`Thêm dữ liệu ${3 - monthsWithData} tháng nữa để đủ 3 tháng cơ sở`);
  if (uncat > 0 && uncatRatio > 0.15) todoList.push(`Phân loại ${uncat} giao dịch đang ở nhóm 'Khác'`);
  if (gaps > 0 && monthsWithData > 0) todoList.push(`Bổ sung giao dịch cho ${gaps} tháng bị trống trong 6 tháng gần đây`);

  return {
    score,
    confidence,
    isSufficient: score >= 25 && (total > 0 || monthlyIncome > 0),
    monthsWithData,
    uncategorizedRatio: Number(uncatRatio.toFixed(3)),
    incomeCv: Number(incomeCv.toFixed(3)),
    todoList,
    components: [
      {
        key: "history_depth",
        label: "Độ dày lịch sử giao dịch",
        score: historyScore,
        maxScore: 35,
        detail: `${monthsWithData} tháng có giao dịch (mục tiêu ≥ 3 tháng)`,
      },
      {
        key: "categorization",
        label: "Tỷ lệ đã phân loại danh mục",
        score: catScore,
        maxScore: 20,
        detail: `${uncat}/${total} giao dịch chưa phân loại cụ thể`,
      },
      {
        key: "continuity",
        label: "Độ liên tục theo tháng",
        score: continuityScore,
        maxScore: 15,
        detail: `${gaps} tháng trống trong cửa sổ hoạt động`,
      },
      {
        key: "cleanliness",
        label: "Ít trùng lặp & bất thường",
        score: cleanlinessScore,
        maxScore: 15,
        detail: `${dups} nghi trùng lặp, ${anomalies.length} bất thường`,
      },
      {
        key: "income_stability",
        label: "Độ ổn định thu nhập",
        score: stabilityScore,
        maxScore: 15,
        detail: `Hệ số biến động thu nhập CV = ${incomeCv.toFixed(2)}`,
      },
    ],
  };
}

export function buildClientScenarios(
  monthlyIncome: number,
  monthlyExpense: number,
  balance: number,
): ScenarioPoint[] {
  const configs: Array<[ScenarioPoint["scenario"], string, number, number]> = [
    ["bad", "Kịch bản thận trọng (xấu)", 0.85, 1.15],
    ["base", "Kịch bản cơ sở", 1, 1],
    ["good", "Kịch bản tích cực (tốt)", 1.1, 0.9],
  ];
  return configs.map(([scenario, label, incMul, expMul]) => {
    const inc = Math.max(0, Math.round(monthlyIncome * incMul));
    const exp = Math.max(0, Math.round(monthlyExpense * expMul));
    const net = inc - exp;
    return {
      scenario,
      label,
      monthlyIncome: inc,
      monthlyExpense: exp,
      monthlyNet: net,
      balance6m: Math.round(balance + net * 6),
      balance12m: Math.round(balance + net * 12),
    };
  });
}

export function buildClientBootstrap(
  transactions: Transaction[],
  balance: number,
  horizonMonths: number,
  userId: string,
): BootstrapForecast {
  const byMonth = new Map<string, Transaction[]>();
  for (const t of transactions) {
    const mk = monthKeyOf(t.date);
    const arr = byMonth.get(mk) ?? [];
    arr.push(t);
    byMonth.set(mk, arr);
  }
  const nets = Array.from(byMonth.keys())
    .sort()
    .map((mk) => {
      const s = sumByType(byMonth.get(mk) ?? []);
      return s.income - s.expense;
    });
  const asOf = new Date().toISOString().slice(0, 10);
  const seedKey = simpleHash(`${userId}:${asOf}:${horizonMonths}:${METHODOLOGY_VERSION}`);
  if (nets.length < 3) {
    return {
      sufficient: false,
      horizonMonths,
      simulations: 0,
      seedKey,
      p10EndBalance: 0,
      p50EndBalance: 0,
      p90EndBalance: 0,
      series: [],
      assumptions: [`Cần tối thiểu 3 tháng giao dịch (hiện có ${nets.length} tháng).`],
    };
  }

  const nSims = 1000;
  const rng = seededRandom(seedKey);
  const buckets: number[][] = Array.from({ length: horizonMonths }, () => []);
  for (let s = 0; s < nSims; s += 1) {
    let cur = balance;
    for (let m = 0; m < horizonMonths; m += 1) {
      cur += nets[Math.floor(rng() * nets.length)];
      buckets[m].push(cur);
    }
  }
  const now = new Date();
  const series = buckets.map((arr, idx) => {
    const sorted = [...arr].sort((a, b) => a - b);
    const monthNum = ((now.getMonth() + idx + 1) % 12) + 1;
    return {
      month: `T${monthNum}`,
      p10: percentile(sorted, 0.1),
      p50: percentile(sorted, 0.5),
      p90: percentile(sorted, 0.9),
    };
  });
  const last = series[series.length - 1];
  return {
    sufficient: true,
    horizonMonths,
    simulations: nSims,
    seedKey,
    p10EndBalance: last.p10,
    p50EndBalance: last.p50,
    p90EndBalance: last.p90,
    series,
    assumptions: [
      `Lấy mẫu có hoàn lại ${nSims} lần từ ${nets.length} tháng dòng tiền lịch sử.`,
      `Seed cố định (${seedKey}) để tái lập kết quả.`,
    ],
  };
}

export function buildClientInsights(snapshot: FinanceSnapshot): FinanceInsights {
  const asOf = new Date().toISOString().slice(0, 10);
  const quality = computeClientDataQuality(snapshot.transactions, snapshot.profile.monthlyIncome);
  const { anomalies, recurring } = detectClientAnomaliesAndRecurring(snapshot.transactions);
  const avg = getAverageMonthly(snapshot.transactions);
  const effInc = avg.income || snapshot.profile.monthlyIncome;
  const effExp = avg.expense || Math.round(effInc * 0.6);

  return {
    asOf,
    methodVersion: METHODOLOGY_VERSION,
    dataQuality: quality,
    anomalies,
    recurring,
    scenarios: buildClientScenarios(effInc, effExp, snapshot.balance),
    bootstrap6m: buildClientBootstrap(snapshot.transactions, snapshot.balance, 6, snapshot.profile.id),
    bootstrap12m: buildClientBootstrap(snapshot.transactions, snapshot.balance, 12, snapshot.profile.id),
    evidence: [
      makeClientEvidence({
        tool: "analytics",
        kind: "metric",
        claimKey: "data_quality_score",
        label: "Điểm chất lượng dữ liệu",
        value: quality.score,
        unit: "count",
        formula: "history(35) + categorization(20) + continuity(15) + cleanliness(15) + stability(15)",
        inputs: { months: quality.monthsWithData, score: quality.score },
        sources: [{ type: "profile", id: snapshot.profile.id, label: "Hồ sơ tài chính" }],
        confidence: quality.confidence,
      }),
    ],
  };
}

export function runClientWhatIf(
  snapshot: FinanceSnapshot,
  input: WhatIfInput,
  product?: Product | null,
): WhatIfResult {
  const avg = getAverageMonthly(snapshot.transactions);
  const baseInc = avg.income || snapshot.profile.monthlyIncome;
  const baseExp = avg.expense || Math.round(baseInc * 0.6);
  const adjInc = input.monthlyIncome ?? baseInc;
  const adjExp = Math.max(0, Math.round(baseExp * (1 + input.monthlyExpenseDeltaPercent / 100)));
  const adjNet = adjInc - adjExp;
  const safetyBuffer = Math.round(adjExp * snapshot.profile.settings.safetyBufferMonths);
  const activeGoalCommitments = snapshot.goals
    .filter((g) => goalProgress(g) < 100)
    .reduce((s, g) => s + g.monthlyContribution, 0);
  const adjCommitments = Math.max(0, activeGoalCommitments + input.goalContributionDelta);
  const safeToSpend = Math.max(0, Math.round(snapshot.balance - safetyBuffer - adjCommitments));

  const resolvedProduct: Product = product ??
    PRODUCT_CATALOG.find((p) => p.id === input.productId) ?? {
      id: input.productId ?? "whatif-item",
      name: input.productName ?? "Món đồ giả định",
      brand: "",
      category: "other",
      categoryLabel: "Khác",
      price: input.price ?? 0,
      emoji: "🛒",
      description: "",
      intent: input.intent ?? "want",
      lifespanMonths: 36,
    };

  const assessment =
    input.price && input.price > 0
      ? assessPurchase({
          product: resolvedProduct,
          price: input.price,
          profile: { ...snapshot.profile, monthlyIncome: adjInc },
          balance: snapshot.balance,
          transactions: snapshot.transactions,
          goals: snapshot.goals,
        })
      : null;

  return {
    isUserAdjusted: true,
    label: "Giả định do bạn chỉnh",
    monthlyIncome: adjInc,
    monthlyExpense: adjExp,
    monthlyNet: adjNet,
    safetyBuffer,
    safeToSpend,
    assessment,
    scenarios: buildClientScenarios(adjInc, adjExp, snapshot.balance),
    evidence: [
      makeClientEvidence({
        tool: "whatif",
        kind: "projection",
        claimKey: "whatif_safe_to_spend",
        label: "Số tiền chi an toàn (Giả định do bạn chỉnh)",
        value: safeToSpend,
        unit: "VND",
        formula: "max(0, balance - adjusted_expense * buffer_months - adjusted_goal_commitments)",
        inputs: {
          adjusted_income: adjInc,
          adjusted_expense: adjExp,
          safety_buffer: safetyBuffer,
        },
        sources: [{ type: "profile", id: snapshot.profile.id, label: "Giả định người dùng" }],
        assumptions: ["Giả định do bạn chỉnh (chỉ mô phỏng, không ghi vào dữ liệu)."],
        confidence: "medium",
      }),
    ],
  };
}

export function buildOverviewEvidence(snapshot: FinanceSnapshot): Evidence[] {
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
  );
  const avg = getAverageMonthly(snapshot.transactions);
  const mk = currentMonthKey();
  const monthTxns = transactionsInMonth(snapshot.transactions, mk);
  const expTxns = monthTxns.filter((t) => t.type === "expense");
  const incTxns = monthTxns.filter((t) => t.type === "income");
  const quality = computeClientDataQuality(snapshot.transactions, snapshot.profile.monthlyIncome);
  const safetyBuffer = Math.round(
    (avg.expense || snapshot.profile.monthlyIncome * 0.6) * snapshot.profile.settings.safetyBufferMonths,
  );
  const profileSrc: SourceRef[] = [{ type: "profile", id: snapshot.profile.id, label: "Hồ sơ tài chính" }];

  return [
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "balance",
      label: "Số dư khả dụng hiện tại",
      value: overview.balance,
      unit: "VND",
      formula: "profile.current_balance",
      inputs: { balance: overview.balance },
      sources: profileSrc,
      confidence: "high",
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "monthly_income",
      label: "Thu nhập tháng hiện tại",
      value: overview.monthlyIncome || snapshot.profile.monthlyIncome,
      unit: "VND",
      formula: "sum(income_transactions in current_month) or profile.monthlyIncome",
      inputs: { monthIncome: overview.monthlyIncome, declared: snapshot.profile.monthlyIncome },
      sources: incTxns.map((t) => ({ type: "transaction" as const, id: t.id, label: t.title })),
      confidence: quality.confidence,
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "monthly_expense",
      label: "Chi tiêu tháng hiện tại",
      value: overview.monthlyExpense,
      unit: "VND",
      formula: "sum(expense_transactions in current_month)",
      inputs: { count: expTxns.length, month: mk },
      sources: expTxns.map((t) => ({ type: "transaction" as const, id: t.id, label: t.title })),
      confidence: quality.confidence,
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "monthly_net",
      label: "Tiết kiệm ròng tháng hiện tại",
      value: overview.monthlyNet,
      unit: "VND",
      formula: "monthly_income - monthly_expense",
      inputs: { income: overview.monthlyIncome, expense: overview.monthlyExpense },
      sources: monthTxns.map((t) => ({ type: "transaction" as const, id: t.id, label: t.title })),
      confidence: quality.confidence,
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "savings_rate_percent",
      label: "Tỷ lệ tiết kiệm tháng hiện tại",
      value: Number(overview.savingsRate.toFixed(1)),
      unit: "percent",
      formula: "(monthly_net / monthly_income) * 100",
      inputs: { monthlyNet: overview.monthlyNet, monthlyIncome: overview.monthlyIncome },
      sources: profileSrc,
      confidence: quality.confidence,
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "safety_buffer",
      label: "Quỹ an toàn khuyến nghị",
      value: safetyBuffer,
      unit: "VND",
      formula: "avg_monthly_expense(3m) * safety_buffer_months",
      inputs: {
        avgExpense3m: avg.expense,
        bufferMonths: snapshot.profile.settings.safetyBufferMonths,
      },
      sources: profileSrc,
      confidence: quality.confidence,
    }),
    makeClientEvidence({
      tool: "get_finance_overview",
      kind: "metric",
      claimKey: "safe_to_spend",
      label: "Số tiền có thể chi tiêu an toàn",
      value: overview.safeToSpend,
      unit: "VND",
      formula: "max(0, balance - safety_buffer - active_goal_commitments)",
      inputs: { balance: overview.balance, safetyBuffer },
      sources: [
        ...profileSrc,
        ...snapshot.goals.slice(0, 5).map((g) => ({ type: "goal" as const, id: g.id, label: g.name })),
      ],
      confidence: quality.confidence,
    }),
  ];
}
