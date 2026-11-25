import type { CategoryMeta, TransactionCategory } from "@/types";

export const CATEGORIES: CategoryMeta[] = [
  { id: "salary", label: "Lương", color: "#2563eb", icon: "Briefcase" },
  { id: "freelance", label: "Freelance", color: "#0ea5e9", icon: "Laptop" },
  { id: "investment", label: "Đầu tư", color: "#14b8a6", icon: "TrendingUp" },
  { id: "food", label: "Ăn uống", color: "#f59e0b", icon: "UtensilsCrossed" },
  { id: "shopping", label: "Mua sắm", color: "#ec4899", icon: "ShoppingBag" },
  { id: "transport", label: "Di chuyển", color: "#8b5cf6", icon: "Car" },
  { id: "bills", label: "Hóa đơn", color: "#64748b", icon: "ReceiptText" },
  { id: "entertainment", label: "Giải trí", color: "#f97316", icon: "Clapperboard" },
  { id: "health", label: "Sức khỏe", color: "#10b981", icon: "HeartPulse" },
  { id: "education", label: "Giáo dục", color: "#6366f1", icon: "GraduationCap" },
  { id: "housing", label: "Nhà ở", color: "#0f766e", icon: "Home" },
  { id: "other", label: "Khác", color: "#94a3b8", icon: "CircleEllipsis" },
];

export const CATEGORY_MAP: Record<TransactionCategory, CategoryMeta> = CATEGORIES.reduce(
  (acc, category) => ({ ...acc, [category.id]: category }),
  {} as Record<TransactionCategory, CategoryMeta>,
);

export const INCOME_CATEGORIES: TransactionCategory[] = ["salary", "freelance", "investment"];
export const EXPENSE_CATEGORIES: TransactionCategory[] = [
  "food",
  "shopping",
  "transport",
  "bills",
  "entertainment",
  "health",
  "education",
  "housing",
  "other",
];
