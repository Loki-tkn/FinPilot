import type { UserProfile } from "@/types";

/** Starting cash position for the demo persona. */
export const SEED_BALANCE = 84_500_000;

export const DEMO_CREDENTIALS = {
  email: "demo@finpilot.vn",
  password: "finpilot2026",
};

export const SEED_PROFILE: UserProfile = {
  id: "user-demo",
  name: "Nguyễn Minh Anh",
  email: "demo@finpilot.vn",
  phone: "0901 234 567",
  city: "TP. Hồ Chí Minh",
  jobTitle: "Product Designer",
  monthlyIncome: 32_000_000,
  joinedAt: "2024-03-12",
  plan: "Plus",
  settings: {
    currency: "VND",
    locale: "vi-VN",
    safetyBufferMonths: 3,
    savingsTargetPercent: 30,
    notifyBudgetAlerts: true,
    notifyWeeklyDigest: true,
    notifyGoalMilestones: false,
    hiddenBalance: false,
  },
};
