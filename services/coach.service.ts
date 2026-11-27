import type { ChatMessage, CoachReply, FinanceSnapshot } from "@/types";
import { COACH_FALLBACK, COACH_INTENTS, COACH_STARTERS } from "@/mocks/coach";
import { createId } from "@/mocks/store";
import {
  buildOverview,
  getAverageMonthly,
  goalProgress,
  goalRemaining,
  monthKeysBack,
} from "@/lib/finance";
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

function fillTemplate(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}

/**
 * Short Latin keywords (“hi”, “mua”, “budget”) must match whole words, otherwise
 * “hi” would match inside “chi tiêu”. Vietnamese keywords are matched as substrings.
 */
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

export function buildCoachReply(message: string, snapshot: FinanceSnapshot): CoachReply {
  const normalized = message.toLowerCase();
  const intent = COACH_INTENTS.find((item) =>
    item.keywords.some((keyword) => matchesKeyword(normalized, keyword)),
  );
  const values = buildValues(snapshot);

  if (intent) {
    return { content: fillTemplate(intent.reply, values), suggestions: intent.suggestions };
  }

  return {
    content: fillTemplate(COACH_FALLBACK.reply, values),
    suggestions: COACH_FALLBACK.suggestions,
  };
}

export function initialCoachMessage(snapshot: FinanceSnapshot): ChatMessage {
  const overview = buildOverview(
    snapshot.profile,
    snapshot.balance,
    snapshot.transactions,
    snapshot.goals,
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
        },
        850,
      );
    }

    const response = await apiRequest<{ message: ChatMessage }>(
      `/coach/sessions/${sessionId}/messages`,
      { method: "POST", body: JSON.stringify({ content }) },
    );
    return response.message;
  },

  async reset(snapshot: FinanceSnapshot): Promise<CoachSessionBundle> {
    return this.startConversation(snapshot);
  },

  starters: COACH_STARTERS,
  monthKeys: monthKeysBack,
};
