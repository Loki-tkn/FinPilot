import type {
  Goal,
  GoalImpact,
  Product,
  ProjectionPoint,
  PurchaseAssessment,
  PurchaseDecision,
  PurchaseReason,
  Transaction,
  UserProfile,
} from "@/types";
import { formatCurrency, formatPercent } from "./format";
import { getAverageMonthly, goalProgress, goalRemaining } from "./finance";

interface AssessPurchaseArgs {
  product: Product;
  price: number;
  profile: UserProfile;
  balance: number;
  transactions: Transaction[];
  goals: Goal[];
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function projectionMonths(count: number): string[] {
  const now = new Date();
  return Array.from({ length: count }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() + index + 1, 1);
    return `T${date.getMonth() + 1}`;
  });
}

export function goalImpactsFor(price: number, goals: Goal[]): GoalImpact[] {
  return goals
    .filter((goal) => goal.monthlyContribution > 0 && goalProgress(goal) < 100)
    .map((goal) => ({
      goalId: goal.id,
      goalName: goal.name,
      delayMonths: Math.max(1, Math.round(price / goal.monthlyContribution)),
      color: goal.color,
    }))
    .sort((a, b) => b.delayMonths - a.delayMonths)
    .slice(0, 3);
}

export function assessPurchase({
  product,
  price,
  profile,
  balance,
  transactions,
  goals,
}: AssessPurchaseArgs): PurchaseAssessment {
  const average = getAverageMonthly(transactions);
  const monthlyIncome = Math.max(average.income, profile.monthlyIncome);
  const monthlyExpense = average.expense || profile.monthlyIncome * 0.6;
  const monthlySavings = Math.max(500_000, monthlyIncome - monthlyExpense);

  const bufferMonths = profile.settings.safetyBufferMonths;
  const safetyBuffer = Math.round(monthlyExpense * bufferMonths);
  const remainingAfter = balance - price;
  const shortfall = Math.max(0, safetyBuffer - remainingAfter);
  const percentOfBalance = balance ? (price / balance) * 100 : 100;
  const percentOfIncome = monthlyIncome ? (price / monthlyIncome) * 100 : 100;
  const priceToIncome = monthlyIncome ? price / monthlyIncome : 99;

  const goalImpacts = goalImpactsFor(price, goals);
  const maxDelay = goalImpacts[0]?.delayMonths ?? 0;

  let score = 100;
  score -= Math.min(40, priceToIncome * 25);
  if (remainingAfter < 0) score -= 55;
  else if (remainingAfter < safetyBuffer * 0.5) score -= 30;
  else if (remainingAfter < safetyBuffer) score -= 18;
  else if (remainingAfter < safetyBuffer * 1.3) score -= 8;
  score += product.intent === "need" ? 6 : -4;
  score -= Math.min(8, maxDelay * 0.8);
  score = Math.round(clamp(score, 8, 97));

  let decision: PurchaseDecision;
  if (price > balance || remainingAfter < 0) decision = "AVOID";
  else if (score < 45) decision = "AVOID";
  else if (score < 68) decision = "WAIT";
  else decision = "BUY";

  if (decision === "WAIT" && priceToIncome > 2) decision = "AVOID";
  if (decision === "BUY" && remainingAfter < safetyBuffer * 0.9) decision = "WAIT";

  const waitMonths =
    decision === "BUY"
      ? 0
      : clamp(
          Math.ceil(
            (decision === "AVOID" ? Math.max(0, price - balance) : shortfall) / monthlySavings,
          ) || 1,
          1,
          24,
        );

  const reasons: PurchaseReason[] = [];

  if (remainingAfter < 0) {
    reasons.push({
      tone: "negative",
      text: `Số dư hiện tại ${formatCurrency(balance)} không đủ cho món đồ ${formatCurrency(
        price,
      )}.`,
    });
  } else if (remainingAfter < safetyBuffer) {
    reasons.push({
      tone: "negative",
      text: `Sau khi mua, số dư còn ${formatCurrency(
        remainingAfter,
      )} – thấp hơn quỹ an toàn ${formatCurrency(safetyBuffer)} (${bufferMonths} tháng chi phí).`,
    });
  } else {
    reasons.push({
      tone: "positive",
      text: `Sau khi mua vẫn còn ${formatCurrency(
        remainingAfter,
      )}, cao hơn quỹ an toàn ${formatCurrency(safetyBuffer)}.`,
    });
  }

  reasons.push({
    tone: percentOfIncome > 100 ? "negative" : "neutral",
    text: `Giá trị món đồ bằng ${formatPercent(percentOfIncome)} thu nhập trung bình tháng (${formatCurrency(
      monthlyIncome,
    )}).`,
  });

  if (product.intent === "need") {
    reasons.push({
      tone: "positive",
      text: "Đây là nhu cầu thiết yếu, ưu tiên cao hơn các khoản mua sắm giải trí.",
    });
  } else {
    reasons.push({
      tone: "neutral",
      text: `Đây là khoản "mong muốn". Chi phí sở hữu khoảng ${formatCurrency(
        Math.round(price / product.lifespanMonths),
      )}/tháng trong ${product.lifespanMonths} tháng sử dụng.`,
    });
  }

  if (goalImpacts.length > 0) {
    reasons.push({
      tone: maxDelay >= 6 ? "negative" : "neutral",
      text: `Nếu mua, mục tiêu "${goalImpacts[0].goalName}" có thể chậm khoảng ${maxDelay} tháng với mức góp hiện tại.`,
    });
  }

  reasons.push({
    tone: "neutral",
    text: `Bạn đang tiết kiệm khoảng ${formatCurrency(
      monthlySavings,
    )}/tháng, tức ${Math.max(1, Math.ceil(price / monthlySavings))} tháng thu nhập ròng cho món đồ này.`,
  });

  const headline =
    decision === "BUY"
      ? "Có thể mua ngay"
      : decision === "WAIT"
        ? "Nên chờ thêm"
        : "Chưa nên mua";

  const summary =
    decision === "BUY"
      ? `Khoản mua này vẫn giữ được quỹ an toàn ${bufferMonths} tháng. Hãy thanh toán bằng tiền mặt và trích lại khoản tiết kiệm ngay trong tháng.`
      : decision === "WAIT"
        ? `Bạn đủ khả năng chi trả nhưng nên chờ khoảng ${waitMonths} tháng để quỹ an toàn không bị ảnh hưởng. Nếu mua ngay, hãy bù lại quỹ trong 2–3 tháng tới.`
        : `Món đồ này vượt quá vùng an toàn tài chính hiện tại. Hãy tăng thu nhập hoặc tiết kiệm thêm ${formatCurrency(
            Math.max(0, price - balance),
          )} trước khi quyết định.`;

  const monthLabels = projectionMonths(6);
  const projection: ProjectionPoint[] = monthLabels.map((month, index) => {
    const monthIndex = index + 1;
    return {
      month,
      buyNow: Math.round(remainingAfter + monthlySavings * monthIndex),
      wait: Math.round(
        balance + monthlySavings * monthIndex - (monthIndex >= Math.max(waitMonths, 1) ? price : 0),
      ),
    };
  });

  return {
    decision,
    score,
    headline,
    summary,
    reasons,
    affordability: {
      price,
      balance,
      remainingAfter,
      safetyBuffer,
      shortfall,
      percentOfBalance,
      percentOfIncome,
      monthlySavings,
      monthsToSave: Math.max(1, Math.ceil(price / monthlySavings)),
    },
    goalImpacts,
    projection,
    waitMonths,
  };
}

export function decisionStyle(decision: PurchaseDecision): {
  label: string;
  badgeClass: string;
  ringClass: string;
  textClass: string;
  description: string;
} {
  switch (decision) {
    case "BUY":
      return {
        label: "BUY",
        badgeClass: "bg-emerald-500 text-white",
        ringClass: "ring-emerald-200 bg-emerald-50",
        textClass: "text-emerald-700",
        description: "An toàn để mua ngay",
      };
    case "WAIT":
      return {
        label: "WAIT",
        badgeClass: "bg-amber-500 text-white",
        ringClass: "ring-amber-200 bg-amber-50",
        textClass: "text-amber-700",
        description: "Nên trì hoãn thêm",
      };
    case "INSUFFICIENT_DATA":
      return {
        label: "—",
        badgeClass: "bg-slate-500 text-white",
        ringClass: "ring-slate-200 bg-slate-50",
        textClass: "text-slate-600",
        description: "Cần thêm dữ liệu",
      };
    default:
      return {
        label: "AVOID",
        badgeClass: "bg-rose-600 text-white",
        ringClass: "ring-rose-200 bg-rose-50",
        textClass: "text-rose-700",
        description: "Vượt vùng an toàn",
      };
  }
}

export function goalImpactSummary(goals: Goal[], price: number): string {
  const impacts = goalImpactsFor(price, goals);
  if (!impacts.length) return "Không ảnh hưởng mục tiêu đang hoạt động.";
  return impacts
    .map((impact) => `${impact.goalName} (+${impact.delayMonths} tháng)`)
    .join(", ");
}

export function remainingGoalNeed(goals: Goal[]): number {
  return goals.reduce((sum, goal) => sum + goalRemaining(goal), 0);
}
