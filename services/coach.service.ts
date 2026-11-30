import type {
  ChatMessage,
  CoachReply,
  Evidence,
  FinanceSnapshot,
  ToolCallLog,
  VerificationSummary,
} from "@/types";
import { COACH_FALLBACK, COACH_INTENTS, COACH_STARTERS } from "@/mocks/coach";
import { PRODUCT_CATALOG } from "@/mocks/products";
import { createId } from "@/mocks/store";
import {
  buildOverview,
  currentMonthKey,
  getAverageMonthly,
  goalProgress,
  goalRemaining,
  monthKeysBack,
  transactionsInMonth,
} from "@/lib/finance";
import {
  buildOverviewEvidence,
  computeClientDataQuality,
  makeClientEvidence,
} from "@/lib/finance-insights";
import { assessPurchase } from "@/lib/purchase-engine";
import { formatCurrency, formatPercent, monthsUntil } from "@/lib/format";
import { apiRequest, mockDelay, USE_MOCK_API } from "./api";

export interface CoachSessionBundle {
  sessionId: string;
  messages: ChatMessage[];
}

interface ServerSession {
  id: string;
  messages: ChatMessage[];
}

interface ServerReplyEnvelope {
  sessionId: string;
  message: ChatMessage;
  mode: "gemini" | "fallback";
  toolsUsed: string[];
  evidence?: Evidence[];
  caveats?: string[];
  verification?: VerificationSummary;
}

function fillTemplate(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}

function matchesKeyword(message: string, keyword: string): boolean {
  if (/^[a-z0-9 ]+$/.test(keyword)) {
    const escaped = keyword.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(^|[^a-z0-9])${escaped}([^a-z0-9]|$)`, "i").test(message);
  }
  return message.includes(keyword);
}

function buildValues(snapshot: FinanceSnapshot): Record<string, string> {
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
  );

  const activeGoals = snapshot.goals
    .filter((goal) => goalProgress(goal) < 100)
    .sort((a, b) => new Date(a.deadline).getTime() - new Date(b.deadline).getTime());
  const goal = overview.upcomingGoal ?? activeGoals[0] ?? snapshot.goals[0];

  const monthlyIncome = overview.monthlyIncome || snapshot.profile.monthlyIncome;
  const monthlyExpense = overview.monthlyExpense;
  const average = getAverageMonthly(snapshot.transactions);
  const top = overview.spendingByCategory[0];
  const safetyBuffer = Math.round(
    (average.expense || monthlyIncome * 0.6) * snapshot.profile.settings.safetyBufferMonths,
  );
  const savingsTarget = snapshot.profile.settings.savingsTargetPercent;
  const savingsRate = overview.savingsRate;
  const monthlySavings = Math.max(0, monthlyIncome - monthlyExpense);

  const goalMonths = goal ? monthsUntil(goal.deadline) : 0;
  const goalNeed = goal ? goalRemaining(goal) : 0;
  const monthsNeeded = goal
    ? Math.max(1, Math.ceil(goalNeed / Math.max(goal.monthlyContribution, 1)))
    : 0;

  const goalOutlook = !goal
    ? "chưa có mục tiêu nào đang hoạt động"
    : monthsNeeded <= goalMonths
      ? `đang đúng tiến độ (cần khoảng ${monthsNeeded} tháng, còn ${goalMonths} tháng)`
      : `cần thêm khoảng ${formatCurrency(
        Math.ceil(goalNeed / Math.max(goalMonths, 1)) - goal.monthlyContribution,
      )}/tháng để kịp hạn`;

  return {
    name: snapshot.profile.name,
    balance: formatCurrency(snapshot.balance),
    monthlyIncome: formatCurrency(monthlyIncome),
    monthlyExpense: formatCurrency(monthlyExpense),
    monthlyNet: formatCurrency(overview.monthlyNet),
    savingsRate: formatPercent(savingsRate),
    savingsTarget: formatPercent(savingsTarget),
    savingsComment:
      savingsRate >= savingsTarget
        ? `cao hơn mục tiêu ${formatPercent(savingsTarget)} – rất tốt`
        : `thấp hơn mục tiêu ${formatPercent(savingsTarget)} một chút`,
    expenseRatio: formatPercent(monthlyIncome ? (monthlyExpense / monthlyIncome) * 100 : 0),
    topCategory: top?.label ?? "Chưa có dữ liệu",
    topCategoryAmount: formatCurrency(top?.amount ?? 0),
    topCategoryShare: formatPercent(top?.share ?? 0),
    savingSuggestion: formatCurrency(Math.round(monthlyExpense * 0.12)),
    safetyBuffer: formatCurrency(safetyBuffer),
    bufMonths: String(snapshot.profile.settings.safetyBufferMonths),
    safeToSpend: formatCurrency(overview.safeToSpend),
    bufferStatus:
      snapshot.balance >= safetyBuffer
        ? "đang bao phủ đầy đủ quỹ an toàn"
        : `còn thiếu ${formatCurrency(safetyBuffer - snapshot.balance)} so với quỹ an toàn`,
    goalName: goal?.name ?? "Chưa có mục tiêu",
    goalSaved: formatCurrency(goal?.savedAmount ?? 0),
    goalTarget: formatCurrency(goal?.targetAmount ?? 0),
    goalProgress: formatPercent(goal ? goalProgress(goal) : 0),
    goalRemaining: formatCurrency(goalNeed),
    goalMonths: String(goalMonths),
    goalMonthly: formatCurrency(goal?.monthlyContribution ?? 0),
    goalOutlook,
    needBudget: formatCurrency(Math.round(monthlyIncome * 0.5)),
    wantBudget: formatCurrency(Math.round(monthlyIncome * 0.3)),
    futureBudget: formatCurrency(Math.round(monthlyIncome * 0.2)),
    monthlySavings: formatCurrency(monthlySavings),
  };
}

function buildIntentEvidence(
  intentId: string,
  message: string,
  snapshot: FinanceSnapshot,
): { evidence: Evidence[]; purchaseReply?: string } {
  const baseEv = buildOverviewEvidence(snapshot);
  const quality = computeClientDataQuality(snapshot.transactions, snapshot.profile.monthlyIncome);
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
  );

  if (intentId === "purchase") {
    const lowered = message.toLowerCase();
    const matched = PRODUCT_CATALOG.find((p) => {
      const tokens = p.name.toLowerCase().split(" ").slice(0, 2).join(" ");
      return lowered.includes(p.name.toLowerCase()) || lowered.includes(tokens);
    });
    if (matched) {
      const assessment = assessPurchase({
        product: matched,
        price: matched.price,
        profile: snapshot.profile,
        balance: snapshot.balance,
        transactions: snapshot.transactions,
        goals: snapshot.goals,
      });
      const purchaseEv: Evidence[] = [
        makeClientEvidence({
          tool: "simulate_purchase",
          kind: "rule",
          claimKey: "purchase_decision",
          label: `Kết luận mua sắm (${matched.name})`,
          value: assessment.decision,
          unit: "text",
          formula: "purchase_engine_decision(score, balance, safety_buffer, price_to_income)",
          inputs: {
            score: assessment.score,
            price: matched.price,
            balance: snapshot.balance,
          },
          sources: [
            { type: "profile", id: snapshot.profile.id, label: "Hồ sơ tài chính" },
            ...assessment.goalImpacts.map((g) => ({
              type: "goal" as const,
              id: g.goalId,
              label: g.goalName,
            })),
          ],
          confidence: quality.confidence,
        }),
        makeClientEvidence({
          tool: "simulate_purchase",
          kind: "metric",
          claimKey: "purchase_remaining_after",
          label: "Số dư còn lại sau khi mua",
          value: assessment.affordability.remainingAfter,
          unit: "VND",
          formula: "balance - price",
          inputs: { balance: snapshot.balance, price: matched.price },
          sources: [{ type: "profile", id: snapshot.profile.id, label: "Hồ sơ tài chính" }],
          confidence: "high",
        }),
        makeClientEvidence({
          tool: "simulate_purchase",
          kind: "metric",
          claimKey: "purchase_safety_buffer",
          label: "Quỹ an toàn yêu cầu",
          value: assessment.affordability.safetyBuffer,
          unit: "VND",
          formula: "avg_monthly_expense(3m) * safety_buffer_months",
          inputs: { bufferMonths: snapshot.profile.settings.safetyBufferMonths },
          sources: [{ type: "profile", id: snapshot.profile.id, label: "Cài đặt quỹ an toàn" }],
          confidence: quality.confidence,
        }),
      ];
      const goalNote = assessment.goalImpacts[0]
        ? `\n• Mục tiêu "${assessment.goalImpacts[0].goalName}" có thể chậm khoảng ${assessment.goalImpacts[0].delayMonths} tháng.`
        : "";
      const waitNote =
        assessment.decision !== "BUY"
          ? `\n• Thời gian chờ gợi ý: ${assessment.waitMonths} tháng (tiết kiệm ${formatCurrency(assessment.affordability.monthlySavings)}/tháng).`
          : "";
      const purchaseReply = `Kết quả mô phỏng mua ${matched.name} (${formatCurrency(matched.price)}): **${assessment.decision}** (điểm an toàn: ${assessment.score}).\n\n• Số dư còn lại sau mua: ${formatCurrency(assessment.affordability.remainingAfter)} (quỹ an toàn yêu cầu: ${formatCurrency(assessment.affordability.safetyBuffer)}).${waitNote}${goalNote}\n\nLưu ý: đây là gợi ý tham khảo, không phải lời khuyên đầu tư.`;
      return { evidence: purchaseEv, purchaseReply };
    }
  }

  if (intentId === "spending" && overview.spendingByCategory[0]) {
    const top = overview.spendingByCategory[0];
    const mk = currentMonthKey();
    const topTxns = transactionsInMonth(snapshot.transactions, mk).filter(
      (t) => t.type === "expense" && t.category === top.category,
    );
    return {
      evidence: [
        ...baseEv.slice(2, 5),
        makeClientEvidence({
          tool: "get_spending_summary",
          kind: "metric",
          claimKey: "top_category_amount",
          label: `Chi tiêu nhóm ${top.label}`,
          value: top.amount,
          unit: "VND",
          formula: "sum(expense in top_category)",
          inputs: { category: top.category, month: mk },
          sources: topTxns.map((t) => ({ type: "transaction" as const, id: t.id, label: t.title })),
          confidence: quality.confidence,
        }),
      ],
    };
  }

  if (intentId === "goals" && snapshot.goals.length > 0) {
    const active = [...snapshot.goals].sort((a, b) => a.deadline.localeCompare(b.deadline))[0];
    return {
      evidence: [
        makeClientEvidence({
          tool: "get_goals",
          kind: "metric",
          claimKey: "priority_goal_remaining",
          label: `Số tiền còn thiếu (${active.name})`,
          value: goalRemaining(active),
          unit: "VND",
          formula: "max(0, target_amount - saved_amount)",
          inputs: { targetAmount: active.targetAmount, savedAmount: active.savedAmount },
          sources: [{ type: "goal", id: active.id, label: active.name }],
          confidence: "high",
        }),
        makeClientEvidence({
          tool: "get_goals",
          kind: "metric",
          claimKey: "priority_goal_progress",
          label: `Tiến độ (${active.name})`,
          value: goalProgress(active),
          unit: "percent",
          formula: "(saved_amount / target_amount) * 100",
          inputs: { savedAmount: active.savedAmount, targetAmount: active.targetAmount },
          sources: [{ type: "goal", id: active.id, label: active.name }],
          confidence: "high",
        }),
      ],
    };
  }

  return { evidence: baseEv };
}

export function buildCoachReply(message: string, snapshot: FinanceSnapshot): CoachReply {
  const normalized = message.toLowerCase();
  const intent = COACH_INTENTS.find((item) =>
    item.keywords.some((keyword) => matchesKeyword(normalized, keyword)),
  );
  const values = buildValues(snapshot);
  const quality = computeClientDataQuality(snapshot.transactions, snapshot.profile.monthlyIncome);
  const caveats = quality.todoList.slice(0, 2);
  const verification: VerificationSummary = { status: "passed", orphanNumbers: 0 };

  if (intent) {
    const { evidence, purchaseReply } = buildIntentEvidence(intent.id, message, snapshot);
    return {
      content: purchaseReply ?? fillTemplate(intent.reply, values),
      suggestions: intent.suggestions,
      evidence,
      caveats,
      verification,
      mode: "fallback",
    };
  }

  const { evidence } = buildIntentEvidence("fallback", message, snapshot);
  return {
    content: fillTemplate(COACH_FALLBACK.reply, values),
    suggestions: COACH_FALLBACK.suggestions,
    evidence,
    caveats,
    verification,
    mode: "fallback",
  };
}

export function initialCoachMessage(snapshot: FinanceSnapshot): ChatMessage {
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
  );
  const evidence = buildOverviewEvidence(snapshot).filter((e) =>
    ["monthly_net", "savings_rate_percent", "safe_to_spend"].includes(e.claimKey),
  );
  return {
    id: createId("msg"),
    role: "assistant",
    createdAt: new Date().toISOString(),
    content: `Chào ${snapshot.profile.name} 👋 Mình là FinPilot Coach. Mình đã đọc dữ liệu tài chính của bạn.\n\nTháng này bạn đã tiết kiệm ${formatCurrency(
      overview.monthlyNet,
    )} (${formatPercent(overview.savingsRate)}), và còn khoảng ${formatCurrency(
      overview.safeToSpend,
    )} có thể chi tiêu an toàn.\n\nBạn muốn mình phân tích điều gì trước?`,
    suggestions: COACH_STARTERS.slice(0, 3),
    evidence,
    caveats: [],
    verification: { status: "passed", orphanNumbers: 0 },
    mode: "fallback",
  };
}

export const coachService = {
  async startConversation(snapshot: FinanceSnapshot): Promise<CoachSessionBundle> {
    if (USE_MOCK_API) {
      return mockDelay(
        { sessionId: "local", messages: [initialCoachMessage(snapshot)] },
        180,
      );
    }

    const session = await apiRequest<ServerSession>("/coach/sessions", { method: "POST" });
    return { sessionId: session.id, messages: session.messages };
  },

  async send(
    sessionId: string,
    content: string,
    snapshot: FinanceSnapshot,
  ): Promise<ChatMessage> {
    if (USE_MOCK_API) {
      const reply = buildCoachReply(content, snapshot);
      return mockDelay(
        {
          id: createId("msg"),
          role: "assistant",
          content: reply.content,
          createdAt: new Date().toISOString(),
          suggestions: reply.suggestions,
          evidence: reply.evidence,
          caveats: reply.caveats,
          verification: reply.verification,
          mode: reply.mode,
        },
        650,
      );
    }

    const response = await apiRequest<ServerReplyEnvelope>(
      `/coach/sessions/${sessionId}/messages`,
      { method: "POST", body: JSON.stringify({ content }) },
    );
    return {
      ...response.message,
      evidence: response.evidence ?? response.message.evidence ?? [],
      caveats: response.caveats ?? response.message.caveats ?? [],
      verification: response.verification ?? response.message.verification ?? null,
      mode: response.mode ?? response.message.mode ?? "fallback",
    };
  },

  async listToolCalls(sessionId: string): Promise<ToolCallLog[]> {
    if (USE_MOCK_API || sessionId === "local") return [];
    return apiRequest<ToolCallLog[]>(`/coach/sessions/${sessionId}/tool-calls`);
  },

  async reset(snapshot: FinanceSnapshot): Promise<CoachSessionBundle> {
    return this.startConversation(snapshot);
  },

  starters: COACH_STARTERS,
  monthKeys: monthKeysBack,
};
