import type { Goal } from "@/types";

const today = new Date();

function addMonths(months: number): string {
  const date = new Date(today.getFullYear(), today.getMonth() + months, 15);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}-15`;
}

export const GOAL_CATEGORIES = [
  "An toàn",
  "Du lịch",
  "Thiết bị",
  "Phương tiện",
  "Học tập",
  "Nhà cửa",
  "Khác",
];

export const SEED_GOALS: Goal[] = [
  {
    id: "goal-emergency",
    name: "Quỹ khẩn cấp",
    targetAmount: 120_000_000,
    savedAmount: 78_500_000,
    deadline: addMonths(10),
    category: "An toàn",
    monthlyContribution: 2_500_000,
    color: "blue",
    icon: "ShieldCheck",
    note: "Mục tiêu 6 tháng chi phí sinh hoạt",
  },
  {
    id: "goal-japan",
    name: "Du lịch Nhật Bản",
    targetAmount: 60_000_000,
    savedAmount: 32_400_000,
    deadline: addMonths(8),
    category: "Du lịch",
    monthlyContribution: 1_800_000,
    color: "teal",
    icon: "Plane",
    note: "Tokyo – Kyoto – Osaka, 10 ngày",
  },
  {
    id: "goal-macbook",
    name: "MacBook Pro 14 inch",
    targetAmount: 45_000_000,
    savedAmount: 18_200_000,
    deadline: addMonths(5),
    category: "Thiết bị",
    monthlyContribution: 1_500_000,
    color: "violet",
    icon: "Laptop",
    note: "Nâng cấp máy phục vụ công việc thiết kế",
  },
  {
    id: "goal-car",
    name: "Đặt cọc mua xe",
    targetAmount: 200_000_000,
    savedAmount: 45_000_000,
    deadline: addMonths(18),
    category: "Phương tiện",
    monthlyContribution: 2_000_000,
    color: "amber",
    icon: "Car",
    note: "Xe hybrid tầm 700 – 800 triệu",
  },
  {
    id: "goal-ielts",
    name: "Khóa học IELTS 7.5",
    targetAmount: 18_000_000,
    savedAmount: 12_600_000,
    deadline: addMonths(2),
    category: "Học tập",
    monthlyContribution: 1_000_000,
    color: "emerald",
    icon: "GraduationCap",
    note: "Đăng ký khóa tháng tới",
  },
];
